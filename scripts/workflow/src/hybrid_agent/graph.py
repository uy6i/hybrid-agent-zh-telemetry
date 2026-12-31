from __future__ import annotations

import re
import sqlite3
import uuid
from dataclasses import replace
from typing import Any, Literal

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from hybrid_agent.audit import AuditLogger
from hybrid_agent import direct, handoff
from hybrid_agent.capabilities import ProviderParameterError, output_for
from hybrid_agent.receipts import ReceiptError
from hybrid_agent.config import Settings
from hybrid_agent.context_limits import guard_input, input_budget, feedback_block
from hybrid_agent.crews.execution_crew import run_execution_crew
from hybrid_agent.router import HybridRouter
from hybrid_agent.state import AgentState, ChatArtifact, ExecutionArtifact, TierName
from hybrid_agent.telemetry import usage_update


def _validated_artifact(raw):
    schema = ChatArtifact if "answer" in raw else ExecutionArtifact
    return schema.model_validate(raw)


def build_graph(settings: Settings, *, on_model=None, on_text=None, cancel=None):
    """确定性 LangGraph 骨架：路由 -> 长上下文守卫 -> CrewAI 协作 -> 质量门禁 -> 自动升档(T1→T2→T3) -> 人工审批 -> 结束/降级。"""
    router = HybridRouter(settings)
    audit = AuditLogger(settings.audit_log_path)

    def _bump_step(state: AgentState) -> int:
        return int(state.get("step_count", 0)) + 1

    def intake_validate(state: AgentState) -> dict[str, Any]:
        run_id = state.get("run_id") or str(uuid.uuid4())
        thread_id = state.get("thread_id", "default")
        task = (state.get("task") or "").strip()
        step_count = _bump_step(state)

        if len(task) < 4:
            audit.log(
                run_id=run_id,
                thread_id=thread_id,
                node="intake_validate",
                status="error",
                error="任务描述过短（至少 4 个字符）",
            )
            return {
                "run_id": run_id,
                "step_count": step_count,
                "status": "degraded",
                "circuit_breaker_tripped": True,
                "last_error": "任务描述过短，拒绝进入推理流程以节省资源。",
            }

        profile = state.get("profile") or "experiment"
        audit.log(
            run_id=run_id,
            thread_id=thread_id,
            node="intake_validate",
            status="ok",
            details={"task_length": len(task), "profile": profile},
        )
        return {
            "run_id": run_id,
            "profile": profile,
            "step_count": step_count,
            "retry_count": int(state.get("retry_count", 0)),
            "total_tokens_in": int(state.get("total_tokens_in", 0)),
            "total_tokens_out": int(state.get("total_tokens_out", 0)),
            "total_cost_usd": float(state.get("total_cost_usd", 0.0)),
            "escalation_history": list(state.get("escalation_history") or []),
            "status": "initialized",
            "circuit_breaker_tripped": False,
            "last_error": "",
        }

    def plan_route(state: AgentState) -> dict[str, Any]:
        try:
            plan = router.plan_initial(
                task=state["task"],
                profile=state.get("profile", "experiment"),
                forced_tier=state.get("forced_tier", ""),
                forced_model=state.get("forced_model", ""),
                tier_overrides=state.get("tier_overrides") or {},
            )
        except RuntimeError as exc:
            audit.log(
                run_id=state["run_id"], thread_id=state["thread_id"],
                node="plan_route", status="error", error=str(exc),
            )
            return {
                "step_count": _bump_step(state), "status": "degraded",
                "last_error": str(exc), "circuit_breaker_tripped": True,
            }
        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="plan_route",
            status="fallback" if plan.fallback_note else "ok",
            tier=plan.initial_tier,
            model=plan.initial_model_key,
            details=plan.model_dump(),
        )
        return {
            "step_count": _bump_step(state),
            "route_plan": plan.model_dump(),
            "current_tier": plan.initial_tier,
            "current_model_key": plan.initial_model_key,
            "status": "planned",
        }

    def context_guard(state: AgentState) -> dict[str, Any]:
        """长上下文守卫：估算 token 和加价阈值，完整保留输入。"""
        task = state["task"]
        refs = state.get("file_context", "")
        ctx = state.get("context") or {}
        extra = {}
        current_model_key = state.get("current_model_key") or router.pick_model(
            profile=state.get("profile","experiment"),tier=state.get("current_tier","T1")).spec.key
        spec = router.models[current_model_key]
        budget = input_budget(spec.context_window)
        if ctx.get("web_chat") and ctx.get("engine") != "codex":
            pack = ctx.get("history_pack") or {}
            last = (state.get("usage_snapshot") or {}).get("context_usage") or {}
            task, forecast, compact_refs = handoff.chat(spec.key, budget, output_for(spec), task, refs, ctx,
                feedback=feedback_block(state.get("human_feedback", "")),
                force=bool(last.get("pending")))
            if ctx.get("continued_from"):
                forecast["continued_from"] = ctx["continued_from"]
            extra.update(context_forecast=forecast, usage_snapshot={})
            if forecast["compacted"]:
                compact_chars = len(compact_refs) - (len(refs) - pack["chars"])
                extra["file_context"] = compact_refs
                extra["context"] = dict(ctx, history_pack=dict(pack, chars=compact_chars, rolled=True))
        elif refs:
            task += "\n\n" + refs
        guarded = guard_input(
            task, state.get("human_feedback", ""), budget, settings.max_context_chars_in_node,
            editing=state.get("edit", {}).get("mode") == "hybrid",
        )
        action, note = guarded.action, guarded.note
        est_tokens = guarded.estimated
        forecast = extra.get("context_forecast", {})
        if forecast.get("handoff"):
            note += "。已整理历史，保留当前问题和附件"
        if forecast.get("still_high"):
            note += "。本轮必要材料或输出预留仍较大，未裁剪正文"
        cliff = spec.context_cliff_tokens
        if cliff > 0 and est_tokens >= int(cliff * settings.context_warn_ratio):
            level = "已达到或超过" if est_tokens >= cliff else "已接近"
            note += f"；原始输入{level} {current_model_key} 加价阈值（{cliff:,}）"
            if action == "pass":
                action = "warn"

        if state.get("file_context"):
            note = ("已包含所选资料，" if ctx.get("web_chat") else "已包含附件，") + note
        if forecast.get("too_large"):
            action = "blocked"
            note = handoff.OVERSIZE
        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="context_guard",
            status=action,
            tier=state.get("current_tier", "T1"),
            model=current_model_key,
            details={"est_tokens": est_tokens, "cliff": cliff, "note": note,
                     "context_forecast":forecast,
                     "input_token_budget": budget, "effective_tokens_est": guarded.used},
        )
        return {
            "step_count": _bump_step(state),
            **extra,
            "effective_task": guarded.text,
            "input_token_budget": budget,
            "effective_tokens_est": guarded.used,
            **({"last_error": note, "circuit_breaker_tripped": True} if action == "blocked" else {}),
            "context_tokens_est": est_tokens,
            "context_guard_action": action,
            "context_guard_note": note,
            "status": "context_checked",
        }

    def record_usage(state, spec, result):
        update = usage_update(state, spec, result, settings.context_warn_ratio)
        forecast = state.get("context_forecast")
        if not forecast:
            return update
        rows = []
        parts = getattr(result, "windows", ()) or (dict(role="execute", input_tokens=result.tokens_in,
                         output_tokens=result.tokens_out, source=result.usage_source),)
        for part in parts:
            is_review = part["role"] == "review"
            row = handoff.measure(spec.key, spec.context_window, part["input_tokens"], part["output_tokens"],
                                  part["source"], None if is_review else forecast)
            row.update(role=part["role"], tier=spec.tier)
            rows.append(row)
        peak = max(rows, key=lambda x: x["used_tokens"])
        meter = dict(peak, handoff=forecast["handoff"], pending=any(x["pending"] for x in rows))
        for field in ("before_percent", "projected_percent", "reserved_output_tokens", "forecast_action",
                      "compacted", "still_high", "previous_due", "continued_from"):
            if field in forecast:
                meter[field] = forecast[field]
        update["usage_snapshot"]["context_usage"] = meter
        update["agent_contexts"] = [*state.get("agent_contexts", []), *rows]
        return update

    def execute_crew(state: AgentState) -> dict[str, Any]:
        step_count = _bump_step(state)
        retry_count = int(state.get("retry_count", 0))

        # 仅防止异常工作流循环，费用只记账
        if step_count > settings.max_graph_steps:
            msg = f"超过最大工作流步数 ({settings.max_graph_steps})，触发熔断。"
            audit.log(
                run_id=state["run_id"],
                thread_id=state["thread_id"],
                node="execute_crew",
                status="circuit_breaker",
                error=msg,
            )
            return {
                "step_count": step_count,
                "circuit_breaker_tripped": True,
                "last_error": msg,
                "status": "degraded",
            }

        tier: TierName = state.get("current_tier", "T1")
        forced_model = state.get("forced_model", "") if retry_count == 0 else ""
        resolved = router.pick_model(
            profile=state.get("profile", "experiment"),
            tier=tier,
            tier_overrides=state.get("tier_overrides") or {},
            forced_model=forced_model,
        )

        if cancel and cancel.is_set():
            raise direct.Stopped()
        if on_model:
            on_model(resolved.spec.tier, resolved.spec.key)
        simulate_fail_tiers = set(state.get("simulate_fail_tiers") or [])
        should_simulate_fail = tier in simulate_fail_tiers

        try:
            images = state.get("context", {}).get("vision_images")
            if state.get("context",{}).get("engine") in {"stream","codex"} and settings.execution_mode=="hybrid":
                result = direct.run(state, resolved, router, on_text, cancel)
            elif images:
                from hybrid_agent.vision import analyze
                if settings.execution_mode != "hybrid" or resolved.spec.key != state.get("forced_model"):
                    raise ValueError("视觉模型已变化")
                result = analyze(state.get("effective_task") or state["task"], state.get("human_feedback",""),
                                 images, resolved, router)
            else:
                result = run_execution_crew(
                    task=state.get("effective_task") or state["task"],
                    resolved=resolved,
                    human_feedback=state.get("human_feedback", ""),
                    settings=settings,
                    router=router,
                    simulate_fail=should_simulate_fail,
                    editing=bool(state.get("edit")),
                    chat=state.get("context", {}).get("web_chat", False),
                )
            if state.get("edit", {}).get("mode") == "mock":
                result = replace(result, tokens_in=0, tokens_out=0, est_cost_usd=0.0,
                                 usage_source="本地替换，未调用模型")
        except direct.Stopped:
            raise
        except Exception as exc:
            if cancel and cancel.is_set():
                raise direct.Stopped()
            code = getattr(exc,"status_code",None) or getattr(getattr(exc,"response",None),"status_code",None)
            rejected = code in (400,402,403,413,429) or bool(re.search(r"\b(402|413|429)\b",str(exc)))
            auth_failed = (
                getattr(exc, "status_code", None) == 401
                or re.search(r"\b401\b", str(exc)) is not None
                or "invalid token" in str(exc).lower()
                or code==401 or type(exc).__name__ == "AuthenticationError"
            )
            err_msg = ("模型身份验证失败，已停止重试和升档。" if auth_failed
                       else f"模型执行失败（{type(exc).__name__}），请检查接口与模型配置。")
            if rejected:
                err_msg = f"模型服务拒绝请求（HTTP {code or '额度或请求限制'}）。请核对 API 额度、频率和模型参数。"
            if isinstance(exc, ProviderParameterError):
                err_msg, rejected = str(exc), True
            extra={}
            if isinstance(exc,ReceiptError):
                err_msg,rejected=str(exc),True
                extra["context"]={**state.get("context",{}),"receive_error":exc.meta,"unverified":exc.text}
                receipt=exc.accounting(router,resolved.spec.key,state.get("effective_task") or state["task"])
                if receipt:
                    from types import SimpleNamespace
                    totals=SimpleNamespace(tokens_in=receipt["incoming"],tokens_out=receipt["outgoing"],
                                           est_cost_usd=receipt["cost"],usage_source=receipt["usage_source"])
                    extra.update(record_usage(state,resolved.spec,totals))
            elif isinstance(exc,TimeoutError):
                err_msg,rejected="请求超时，结果未确认，请核对原记录再继续。",True
            audit.log(
                run_id=state["run_id"],
                thread_id=state["thread_id"],
                node="execute_crew",
                status="error",
                tier=resolved.spec.tier,
                model=resolved.spec.key,
                error=err_msg,
                tokens_in=extra.get("last_tokens_in",0),tokens_out=extra.get("last_tokens_out",0),
                est_cost_usd=extra.get("last_cost_usd",0),
                details={"retry_count": retry_count, "fallback_note": resolved.fallback_note,
                         "receipt":extra.get("context",{}).get("receive_error")},
            )
            return {
                **extra,
                "step_count": step_count,
                "current_tier": resolved.spec.tier,
                "current_model_key": resolved.spec.key,
                "retry_count": retry_count + 1,
                "last_error": err_msg,
                "quality_passed": False,
                "quality_issues": [err_msg],
                "circuit_breaker_tripped": auth_failed or rejected,
                "status": "degraded" if auth_failed or rejected else "executed",
            }

        if cancel and cancel.is_set():
            audit.log(run_id=state["run_id"],thread_id=state["thread_id"],node="execute_crew",
                      status="stopped", tier=resolved.spec.tier, model=resolved.spec.key,
                      tokens_in=result.tokens_in,tokens_out=result.tokens_out,est_cost_usd=result.est_cost_usd)
            return {"status":"degraded", "circuit_breaker_tripped":True, "last_error":"已请求停止",
                    **record_usage(state, resolved.spec, result)}
        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="execute_crew",
            status="ok",
            tier=resolved.spec.tier,
            model=resolved.spec.key,
            latency_ms=result.latency_ms,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            est_cost_usd=result.est_cost_usd,
            details={
                "usage_source": result.usage_source,
                "confidence": result.artifact.confidence,
                "full_model": resolved.spec.model,
                "fallback_note": resolved.fallback_note,
            },
        )
        return {
            "step_count": step_count,
            "current_tier": resolved.spec.tier,
            "current_model_key": resolved.spec.key,
            **record_usage(state, resolved.spec, result),
            **({"context":dict(state["context"])} if state.get("context",{}).get("persistent") else {}),
            "artifact": result.artifact.model_dump(),
            "last_error": "",
            "status": "executed",
        }

    def quality_gate(state: AgentState) -> dict[str, Any]:
        issues: list[str] = []
        raw_artifact = state.get("artifact")
        if state.get("last_error"):
            issues.append(state["last_error"])
        elif not raw_artifact:
            issues.append("CrewAI 节点未产出结构化 artifact。")
        else:
            artifact = _validated_artifact(raw_artifact)
            if artifact.confidence < settings.confidence_threshold and (state.get("current_tier") != "T3" or not state.get("context",{}).get("web_chat")):
                issues.append(
                    f"置信度 {artifact.confidence:.2f} 低于门禁阈值 {settings.confidence_threshold:.2f}。"
                )
            if not artifact.recommended_actions:
                issues.append("缺少可执行建议 (recommended_actions)。")

        passed = len(issues) == 0
        current_tier: TierName = state.get("current_tier", "T1")
        escalation_history = list(state.get("escalation_history") or [])
        updates: dict[str, Any] = {
            "step_count": _bump_step(state),
            "quality_passed": passed,
            "quality_issues": issues,
        }

        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="quality_gate",
            status="pass" if passed else "fail",
            tier=current_tier,
            model=state.get("current_model_key", ""),
            details={"issues": issues, "retry_count": state.get("retry_count", 0)},
        )

        # 执行异常已在 execute_crew 计数，质量不达标的成功调用也要占用重试预算。
        failures = int(state.get("retry_count", 0))
        if not passed and not state.get("last_error"):
            failures += 1
            updates["retry_count"] = failures

        if not passed and failures <= settings.max_step_retries and not state.get("context", {}).get("vision_images"):
            nxt = router.next_tier(current_tier)
            if nxt is not None:
                resolved_next = router.pick_model(
                    profile=state.get("profile", "experiment"),
                    tier=nxt,
                    tier_overrides=state.get("tier_overrides") or {},
                )
                note = f"{current_tier}({state.get('current_model_key','')}) -> {nxt}({resolved_next.spec.key})"
                if resolved_next.fallback_note:
                    note += f" [{resolved_next.fallback_note}]"
                escalation_history.append(note)
                updates["current_tier"] = nxt
                updates["current_model_key"] = resolved_next.spec.key
                updates["escalation_history"] = escalation_history
                audit.log(
                    run_id=state["run_id"],
                    thread_id=state["thread_id"],
                    node="auto_escalate",
                    status="escalated",
                    tier=nxt,
                    model=resolved_next.spec.key,
                    details={"transition": note},
                )
        elif passed and (settings.require_human_approval or state.get('edit')):
            audit.log(
                run_id=state["run_id"],
                thread_id=state["thread_id"],
                node="human_approval",
                status="awaiting_human",
                tier=current_tier,
                model=state.get("current_model_key", ""),
            )

        return updates

    def human_approval(state: AgentState) -> dict[str, Any]:
        payload = {
            "thread_id": state["thread_id"],
            "profile": state.get("profile", "experiment"),
            "current_tier": state.get("current_tier", "T1"),
            "current_model_key": state.get("current_model_key", ""),
            "escalation_history": state.get("escalation_history", []),
            "context_guard": f"{state.get('context_guard_action','pass')} | {state.get('context_guard_note','')}",
            "artifact": state.get("artifact"),
            "total_cost_usd": round(float(state.get("total_cost_usd", 0.0)), 6),
            "usage_panel": state.get("usage_panel", ""),
            "prompt": "请选择通过（approve）、修订（revise）或拒绝（reject），可附上反馈。",
        }
        if state.get("edit"):
            payload["edit_path"] = state["edit"]["path"]
        resume_value = interrupt(payload)
        decision = str((resume_value or {}).get("decision", "reject")).strip().lower()
        feedback = str((resume_value or {}).get("feedback", ""))
        if not (state.get("edit",{}).get("create") and state["edit"]["mode"] == "mock"):
            feedback = feedback.strip()
        if decision not in {"approve", "revise", "reject"}:
            decision = "reject"

        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="human_approval",
            status="resumed",
            tier=state.get("current_tier", "T1"),
            model=state.get("current_model_key", ""),
            details={"decision": decision, "feedback": "" if state.get("edit") else feedback,
                     "source": (resume_value or {}).get("source") if (resume_value or {}).get("source") in ("project_auto","followup") else "human"},
        )
        return {
            "step_count": _bump_step(state),
            "human_decision": decision,
            "human_feedback": feedback,
            "status": "approved" if decision == "approve" else "awaiting_human",
        }

    def finalize(state: AgentState) -> dict[str, Any]:
        artifact = _validated_artifact(state["artifact"])
        escalations = state.get("escalation_history") or []
        profile = "创作线" if state.get("profile") == "creative" else "实验线"
        guard = {"pass": "通过", "compressed": "已压缩", "warn": "预警"}.get(state.get("context_guard_action"), "未检查")
        lines = [
            f"结论摘要: {artifact.summary}" if artifact.summary else "完整回复见正文。",
            f"业务线: {profile} | 最终档位: {artifact.used_tier}:{artifact.used_model_key} ({artifact.used_model})",
            f"置信度: {artifact.confidence:.2f} | 累计成本: ${float(state.get('total_cost_usd', 0.0)):.6f}",
            f"上下文守卫: {guard} ({state.get('context_guard_note', '')})",
        ]
        if escalations:
            lines.append("自动升档轨迹: " + " | ".join(escalations))
        lines.append("关键发现:")
        lines.extend(f"- {item}" for item in artifact.key_findings)
        lines.append("建议行动:")
        lines.extend(f"- {item}" for item in artifact.recommended_actions)
        if artifact.risks:
            lines.append("已知风险:")
            lines.extend(f"- {item}" for item in artifact.risks)
        if state.get("usage_panel"):
            lines.extend(["", state["usage_panel"]])

        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="finalize",
            status="completed",
            tier=artifact.used_tier,
            model=artifact.used_model_key,
        )
        return {
            "step_count": _bump_step(state),
            "status": "completed",
            "final_output": "\n".join(lines),
        }

    def fallback_degrade(state: AgentState) -> dict[str, Any]:
        reason = state.get("last_error") or "; ".join(state.get("quality_issues", [])) or "人工拒绝或触发熔断"
        status = "rejected" if state.get("human_decision") == "reject" else "degraded"
        spec = router.models.get(state.get("current_model_key", ""))
        usage = {}
        if not state.get("usage_panel") or (state.get("last_error") and
                                             not state.get("usage_snapshot", {}).get("context_usage")):
            usage = usage_update(state, spec)
        panel = usage.get("usage_panel") or state["usage_panel"]
        outcome = "已拒绝" if status == "rejected" else "已安全降级"
        msg = (
            f"流程{outcome}。\n"
            f"原因: {reason}\n"
            f"已完成步数: {state.get('step_count', 0)} | 累计成本: ${float(state.get('total_cost_usd', 0.0)):.6f}\n"
            f"你可通过 `inspect` / `audit` 查看完整 checkpoint 与审计轨迹。"
        )
        audit.log(
            run_id=state["run_id"],
            thread_id=state["thread_id"],
            node="fallback_degrade",
            status=status,
            tier=state.get("current_tier", "T1"),
            model=state.get("current_model_key", ""),
            error=reason,
        )
        return {
            "step_count": _bump_step(state),
            "status": status,
            **usage,
            "final_output": msg + "\n\n" + panel,
        }

    def route_after_intake(state: AgentState) -> Literal["plan_route", "fallback_degrade"]:
        return "fallback_degrade" if state.get("circuit_breaker_tripped") else "plan_route"

    def route_after_execute(state: AgentState) -> Literal["quality_gate", "fallback_degrade"]:
        return "fallback_degrade" if state.get("circuit_breaker_tripped") else "quality_gate"

    def route_after_quality(
        state: AgentState,
    ) -> Literal["human_approval", "context_guard", "finalize", "fallback_degrade"]:
        if state.get("quality_passed"):
            return "human_approval" if settings.require_human_approval or state.get("edit") else "finalize"
        if state.get("context",{}).get("vision_images"):
            return "fallback_degrade"
        if int(state.get("retry_count", 0)) <= settings.max_step_retries:
            return "context_guard"
        return "fallback_degrade"

    def route_after_human(
        state: AgentState,
    ) -> Literal["finalize", "context_guard", "fallback_degrade"]:
        decision = state.get("human_decision", "reject")
        if decision == "approve":
            return "finalize"
        if decision == "revise":
            return "context_guard"
        return "fallback_degrade"

    builder = StateGraph(AgentState)
    builder.add_node("intake_validate", intake_validate)
    builder.add_node("plan_route", plan_route)
    builder.add_node("context_guard", context_guard)
    builder.add_node("execute_crew", execute_crew)
    builder.add_node("quality_gate", quality_gate)
    builder.add_node("human_approval", human_approval)
    builder.add_node("finalize", finalize)
    builder.add_node("fallback_degrade", fallback_degrade)

    builder.add_edge(START, "intake_validate")
    builder.add_conditional_edges("intake_validate", route_after_intake)
    builder.add_conditional_edges(
        "plan_route",
        lambda state: "fallback_degrade" if state.get("circuit_breaker_tripped") else "context_guard",
        ["context_guard", "fallback_degrade"],
    )
    builder.add_conditional_edges(
        "context_guard",
        lambda state: "fallback_degrade" if state["context_guard_action"] == "blocked" else "execute_crew",
        ["execute_crew", "fallback_degrade"],
    )
    builder.add_conditional_edges("execute_crew", route_after_execute)
    builder.add_conditional_edges("quality_gate", route_after_quality)
    builder.add_conditional_edges("human_approval", route_after_human)
    builder.add_edge("finalize", END)
    builder.add_edge("fallback_degrade", END)

    conn = sqlite3.connect(str(settings.checkpoint_db_path), check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return builder.compile(checkpointer=checkpointer)
