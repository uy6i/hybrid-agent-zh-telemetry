"""Project-local, read-only projections of recorded work. Never call providers here."""
from collections import defaultdict, deque
import re
import time

from .workbench import check
from . import handoff
from .capabilities import output_for

# v0.3 recorded model keys, without the tier of the previous assignee.
LEGACY = {"sol":"T1", "terra":"T1", "luna":"T1", "hydrogen":"T1", "opus":"T2", "opus55":"T2",
          "neon":"T2", "fable":"T3", "carbon":"T3"}
STOPPED = {"blocked", "interrupted", "attention"}
PROMPT = "可用的外部模型未能完成这项工作。要由 Codex 接手，还是等接口恢复？"


def catalog(router):
    return {k: dict(tier=m.tier, name=m.model.split("/", 1)[-1], window=m.context_window,
                    effort=m.effort, max_output_tokens=output_for(m))
            for k, m in router.models.items() if m.enabled}


def decision(run):
    if run["state"] not in STOPPED:
        return ""
    return run.get("choice", {}).get("value", "")


def record(manager,run,form,clean):
    """An instruction for this chat only. No provider calls, acceptance or model retries."""
    source=form.get("source")
    if form["op"]=="flow_choice":
        choice=form.get("choice")
        check(run["state"] in STOPPED and manager.idle(run["id"]),"请等本轮请求结束后再选择。")
        check(choice in ("codex","wait") and (source=="web" or source=="mcp" and
              form.get("confirmed")=="user"),"请由用户明确选择。")
        origin="工作台" if source=="web" else "当前对话"
        if decision(run)!=choice:
            run["choice"]=dict(value=choice,source=origin,at=time.time())
            manager.save(run,origin+" · "+("选择 Codex 接手" if choice=="codex" else "选择等待接口恢复"),
                         decision=choice)
    else:
        check(source=="mcp","仅当前 Codex 可回报本地进度。")
        stage=form.get("stage")
        labels={"working":"本机执行中","done":"本机已交付","failed":"本机受阻"}
        check(stage in labels,"本地工作状态无效。")
        check(run["state"] not in STOPPED or decision(run)=="codex",
              "外部流程已停止，请等用户选择后再接手。")
        check(run["state"]!="paused","用户已暂停。")
        task=clean(form.get("task",""))
        text=clean(form.get("text",""))
        value=form.get("context_percent","")
        check(value=="" or re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,4})?",str(value))
              and float(value)<=100,"上下文比例无效。")
        local=dict(stage=stage,task=task,text=text,context_percent=float(value) if value!="" else None)
        manager.save(run,"Codex · "+labels[stage],local=local)
    return dict(tid=run["id"],room=run["room"],state=run["state"],
                version=run["version"],choice=decision(run))


def trace(run, *, compact=False):
    """Match starts to verdicts, preserving failed attempts across retries and reassignment."""
    nodes = run["nodes"]
    plan = run.get("planning") or {}
    models = run.get("participants", {})
    events = run.get("events", [])
    rows, active = [], {}
    history = defaultdict(deque)
    prior = defaultdict(deque)
    for change in run.get("history", []):
        prior[change["index"]].append(change["task"])
    for n in nodes:
        for h in n.get("history", []):
            history[n["index"],h["cycle"],h["revision"],h["role"],h["model"]].append(h)
    old_planning = None

    def begin(e, key, role, task, tier=None):
        meta = models.get(key, {})
        item = dict(seq=e["seq"], at=e["at"], node=e.get("node"), role=role, model=key,
                    tier=meta.get("tier") or (e.get("tier") if role=="execute" else None) or tier or LEGACY.get(key, "unknown"),
                    name=meta.get("name", key), window=meta.get("window"),
                    effort=meta.get("effort"), max_output_tokens=meta.get("max_output_tokens"),
                    estimate=e.get("estimate"), task=task, status="running", forecast=e.get("forecast"))
        rows.append(item)
        active[e.get("node")] = item
        return item

    for e in events:
        i, phase = e.get("node"), e.get("phase")
        note = e["event"]
        if e.get("local"):
            local = e["local"]
            rows.append(dict(seq=e["seq"], at=e["at"], node=None, tier="Codex",
                             model="Codex", role="local", task=local["task"],
                             status=local["stage"], text=local["text"],
                             context_percent=local.get("context_percent")))
            continue
        if i is None:
            phase = e.get("planning")
            if phase == "working" and old_planning != phase:
                simulated = plan.get("kind") == "local"
                begin(e, "本机模拟" if simulated else plan.get("model"), "plan", run["goal"],
                      "mock" if simulated else None)
            if phase in ("blocked", "passed", "cancelled") and None in active:
                item = active.pop(None)
                item["status"] = {"passed":"returned","blocked":"failed","cancelled":"unknown"}[phase]
                item["text"] = ("\n".join(n.get("title") or n["task"] for n in nodes)
                                if phase == "passed" else note)
                if "usage" in e:
                    item.update(e["usage"])
                elif phase == "passed":
                    item.update({k: plan.get(k) for k in ("incoming","outgoing","cost")})
                if phase == "passed" and plan.get("recap"):
                    item["recap"] = plan["recap"]
                if e.get("failure"):
                    item["failure"]=e["failure"]
            old_planning = phase
            if e.get("summary_by") == "Codex" or note == "已收到 Codex 汇总，等待人工验收":
                rows.append(dict(seq=e["seq"],at=e["at"],node=None,tier="Codex",model="Codex",
                                 role="summary",task="整理通过审查的成果",status="returned",
                                 text=e.get("summary_text",run.get("summary","")),
                                 recap=e.get("summary_recap",{})))
            if e.get("state") in ("interrupted","cancelled"):
                for item in active.values():
                    item.update(status="unknown",text=note)
                active.clear()
            continue
        if not (0 <= i < len(nodes)):
            continue
        n = nodes[i]
        if phase == "queued" and note.startswith("重新分派") and prior[i]:
            prior[i].popleft()
        task = prior[i][0] if prior[i] else n["task"]
        if phase in ("working","checking"):
            review = phase == "checking"
            key = e.get("reviewer" if review else "model")
            tier = n["tier"] if not review and key == n["model"] else None
            item = begin(e, key,"review" if review else "execute",task,tier)
            item.update(revision=e.get("revision",0),cycle=e.get("cycle",0))
            continue
        if note == "Codex 已提交意见":
            begin(e,"Codex","review",task,"Codex")
        item = active.get(i)
        if not item:
            continue
        if phase == "blocked":
            item.update(status="failed",text=note)
            item.update(e.get("usage") or {})
            if e.get("failure"):
                item["failure"]=e["failure"]
        elif phase == "cancelled":
            item.update(status="unknown",text=note)
        elif phase in ("review","passed","queued","attention"):
            key=(i,e.get("cycle",0),item.get("revision",e.get("revision",0)),item["role"],item["model"])
            # A revise verdict is logged after incrementing the node revision.
            if item["tier"] == "Codex" and phase == "queued":
                key=(i,key[1],max(0,key[2]-1),key[3],key[4])
            item.update(cycle=key[1],revision=key[2])
            if not history[key]:
                item.update(status="unknown",text="缺少对应版本的结果")
            else:
                answer=history[key].popleft()
                item.update(status="returned",text=answer.get("answer") or answer.get("comments",""))
                item.update({k:answer[k] for k in ("incoming","outgoing","cost","result","seconds","normalized","usage_source","recap") if k in answer})
        else:
            continue
        active.pop(i,None)
    if run["state"] not in ("running","paused"):
        for item in active.values():
            item["status"]="unknown"

    for row in rows:
        forecast = row.pop("forecast", None)
        if not forecast:
            continue
        if row.get("incoming") is None:
            info = dict(forecast)
            if row["status"] != "running":
                info = handoff.measure(forecast["model"], forecast["window_tokens"], None, None,
                                       "用量未返回", forecast)
        else:
            origin = row.get("usage_source") or ("模拟用量" if run["mode"] == "mock" else "平台上报")
            info = handoff.measure(forecast["model"], forecast["window_tokens"],
                                   row["incoming"], row["outgoing"], origin, forecast)
        info.update(role=row["role"], node=row["node"], seq=row["seq"], tier=row["tier"])
        row.update(context_usage=info, context_percent=info["percent"])

    # Count failed lanes only for the same unresolved node, never across projects or jobs.
    failures = defaultdict(set)
    for row in rows:
        if row["role"] == "local":
            continue
        if row["status"] == "returned":
            failures[row["node"]].clear()
        elif row["status"] == "failed":
            failures[row["node"]].add(row["tier"])
    stopped = run["state"] in STOPPED
    exhausted = stopped and run["mode"]=="hybrid" and any(
        {"T1","T2","T3"}.issubset(tiers) and (i is None or nodes[i]["state"]=="blocked")
        for i,tiers in failures.items())
    choice = decision(run)
    if compact:
        for row in rows:
            for k in ("task","text"):
                if len(row.get(k,""))>200:
                    row[k+"_length"]=len(row[k])
                    row[k]=row[k][:200]+"…"
                    row["more"]=True
    return dict(rows=rows, all_tiers_failed=exhausted,
                choice=run.get("choice") if choice else None, blocked=stopped,
                ask_user=stopped and not choice, question=PROMPT if stopped and not choice else "")
