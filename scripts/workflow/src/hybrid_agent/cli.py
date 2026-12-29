from __future__ import annotations

import argparse
import json
import uuid

from langgraph.types import Command

from hybrid_agent.audit import AuditLogger
from hybrid_agent.config import get_settings
from hybrid_agent.capabilities import API_LEVELS, request_options
from hybrid_agent.file_input import FileInputError, read_files
from hybrid_agent.graph import build_graph
from hybrid_agent.router import HybridRouter


def _parse_overrides(raw_list: list[str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for item in raw_list:
        if "=" not in item:
            raise ValueError(f"--override 格式应为 T2=neon，收到: {item}")
        tier, model_key = item.split("=", 1)
        overrides[tier.strip().upper()] = model_key.strip()
    return overrides


def _print_result(graph, config: dict) -> None:
    snapshot = graph.get_state(config)
    values = snapshot.values or {}
    if snapshot.next:
        print(f"\n【等待人工审批】线程已保存，下一节点为 {snapshot.next}")
        if snapshot.tasks:
            for task in snapshot.tasks:
                for intr in getattr(task, "interrupts", ()):
                    payload = dict(intr.value)
                    payload.pop("usage_panel", None)
                    print(json.dumps(payload, ensure_ascii=False, indent=2))
        print(
            "\n继续执行示例:\n"
            f"  hybrid-agent resume --thread-id {config['configurable']['thread_id']} --decision approve"
        )
        if values.get("usage_panel"):
            print("\n" + values["usage_panel"])
        return

    status = {"completed": "已完成", "rejected": "已拒绝", "degraded": "已降级"}
    print(f"\n【流程结束】{status.get(values.get('status'), '未知状态')}")
    print(values.get("final_output", ""))


def main() -> None:
    parser = argparse.ArgumentParser(description="混合智能体命令行工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("models", help="查看 models.yaml 中所有模型的档位、单价与当前可用状态")

    p_run = sub.add_parser("run", help="启动一个新的工作流线程")
    p_run.add_argument("--task", required=True, help="任务描述")
    p_run.add_argument("--file", action="append", default=[], metavar="路径",
                       help="只读附件，可重复传入，默认每个最多 17.5 MiB。内容会保存到本地检查点，hybrid 下会发送给模型。")
    p_run.add_argument("--thread-id", default=uuid.uuid4().hex, help="持久化线程 ID")
    p_run.add_argument("--profile", choices=["experiment", "creative"], default="experiment", help="业务线（experiment 或 creative）")
    p_run.add_argument("--tier", choices=["T1", "T2", "T3"], default="", help="强制从指定档位起步")
    p_run.add_argument("--model", default="", help="强制指定模型 key（如 luna/opus/fable/hydrogen/neon/carbon）")
    p_run.add_argument("--override", action="append", default=[], help="跨线覆盖某档模型，例如 --override T2=neon（可多次传入）")
    p_run.add_argument("--simulate-fail", action="append", default=[], help="仅 mock 模式：模拟某档失败以测试自动升档，例如 --simulate-fail T1")

    p_resume = sub.add_parser("resume", help="从 SQLite checkpoint 恢复并提交人工审批决定")
    p_resume.add_argument("--thread-id", required=True, help="线程 ID")
    p_resume.add_argument("--decision", choices=["approve", "revise", "reject"], required=True)
    p_resume.add_argument("--feedback", default="", help="人工修订意见")

    p_inspect = sub.add_parser("inspect", help="查看指定线程当前的 checkpoint 状态")
    p_inspect.add_argument("--thread-id", required=True, help="线程 ID")

    p_audit = sub.add_parser("audit", help="查看指定线程的 JSONL 审计轨迹与成本汇总")
    p_audit.add_argument("--thread-id", required=True, help="线程 ID")

    edit = sub.add_parser("edit", help="交互式修改文件，查看差异后决定是否保存")
    edit.add_argument("--file", help="workspace 内的文本文件，不填则从列表选择")
    edit.add_argument("--task", help="修改要求，不填则逐步提示")
    for name, title in [("review", "继续审批文件修改"), ("undo", "预览并撤销一次文件修改")]:
        sub.add_parser(name, help=title).add_argument("thread_id")

    for command in (p_run,p_resume,edit):
        command.add_argument("--effort",choices=("auto",*API_LEVELS),default="auto",help="本次 API 推理强度")
        command.add_argument("--max-output-tokens",type=int,help="本次最大输出，留空使用模型声明值")
    args = parser.parse_args()
    settings = get_settings()
    if hasattr(args,"effort"):
        try:
            settings=request_options(settings,args.effort,args.max_output_tokens,getattr(args,"model",""))
            HybridRouter(settings)
        except ValueError as exc:
            parser.error(str(exc))

    if args.command in {"edit", "review", "undo"}:
        from hybrid_agent.edit_cli import wizard
        try:
            wizard(args, settings)
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。未确认的修改不会写入。")
        except UnicodeError:
            parser.error("请选择 UTF-8 编码的文本文件。")
        except FileInputError as exc:
            parser.error(str(exc))
        except OSError:
            parser.error("文件操作失败，请检查文件是否存在、被占用，或目录是否可写。")
        return

    if args.command == "models":
        router = HybridRouter(settings)
        print(f"当前运行模式: EXECUTION_MODE={settings.execution_mode}\n")
        for row in router.summary_table():
            print(
                f"{row['tier']} | {row['key']:9s} | {row['model']:28s} | "
                f"${row['price_in_1m']:4.2f}/${row['price_out_1m']:5.2f} | "
                f"模型窗口={row['context_window']:,} tokens | 加价阈值={row['context_cliff_tokens']:7d} | {row['status_note']} | "
                f"推理={row['effort'] or '默认'} ({','.join(row['efforts'])}) | 最大输出={row['max_output_tokens'] or '未声明'}"
            )
        return

    if args.command == "audit":
        audit = AuditLogger(settings.audit_log_path)
        events = audit.read_thread(args.thread_id)
        if not events:
            print(f"未找到 thread_id={args.thread_id} 的审计记录。")
            return
        total_in = sum(e.get("tokens_in", 0) for e in events)
        total_out = sum(e.get("tokens_out", 0) for e in events)
        total_cost = sum(e.get("est_cost_usd", 0.0) for e in events)
        for e in events:
            print(
                f"{e['timestamp']} | {e['node']:16s} | {e['status']:15s} | "
                f"档位={e.get('tier','-'):3s} | 模型={e.get('model','-'):9s} | "
                f"费用=${e.get('est_cost_usd',0.0):.6f} | 错误={e.get('error','')}"
            )
        print(f"\n合计：输入 {total_in} / 输出 {total_out} tokens，估算费用 {total_cost:.6f} USD")
        return

    if args.command == "run":
        try:
            file_context = read_files(args.file, settings.max_file_bytes)
        except FileInputError as exc:
            parser.error(str(exc))

    graph = build_graph(settings)
    config = {"configurable": {"thread_id": args.thread_id}}
    if args.command in {"run", "resume"} and graph.get_state(config).values.get("edit"):
        parser.error("此编号用于文件审批。请使用 hybrid-agent review 编号，或另选新线程。")

    if args.command == "run":
        if graph.get_state(config).values:
            parser.error("该线程已存在。请用 resume 恢复审批，或为新任务选择新线程。")
        overrides = _parse_overrides(args.override)
        graph.invoke(
            {
                "thread_id": args.thread_id,
                "task": args.task,
                "file_context": file_context,
                "profile": args.profile,
                "forced_tier": args.tier,
                "forced_model": args.model,
                "tier_overrides": overrides,
                "simulate_fail_tiers": [t.strip().upper() for t in args.simulate_fail],
            },
            config=config,
        )
        _print_result(graph, config)
    elif args.command == "resume":
        if graph.get_state(config).next != ("human_approval",):
            parser.error("该线程当前没有待审批的任务。")
        graph.invoke(
            Command(resume={"decision": args.decision, "feedback": args.feedback}),
            config=config,
        )
        _print_result(graph, config)
    elif args.command == "inspect":
        snapshot = graph.get_state(config)
        print(
            json.dumps(
                {
                    "next": list(snapshot.next),
                    "values": snapshot.values,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
