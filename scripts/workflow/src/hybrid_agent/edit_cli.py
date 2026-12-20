"""编辑向导。仅此入口在用户确认后执行磁盘写入。"""
import difflib
import json
import uuid
from contextlib import ExitStack
from datetime import datetime
from dataclasses import replace
from pathlib import Path

from langgraph.types import Command

from hybrid_agent.audit import AuditLogger
from hybrid_agent.edits import (
    backup_for, check_text, digest, original, proposal, replacement, restore_pair, write_change,
)
from hybrid_agent.file_input import ATTACHMENT_NOTICE, SENSITIVE, TEXT, FileInputError
from hybrid_agent.graph import build_graph


def choose(items, label):
    if not items:
        raise FileInputError("没有可选文件或备份。请先把文本文件放入 workspace。")
    for i, (_, title) in enumerate(items, 1):
        print(f"  {i}. {title}")
    value = input(f"{label}编号（回车退出）：").strip()
    if not value:
        return None
    if len(value) < 10 and value.isdecimal() and 1 <= int(value) <= len(items):
        return items[int(value) - 1][0]
    raise FileInputError("请填写列表中的编号。")


def local_input():
    old = input("要替换的原文：").strip()
    if "=>" in old:
        return old
    return old + " => " + input("替换成：").strip()


def preview(path, raw, data):
    print(f"\n文件：{path}\n  - 删除的内容    + 新增的内容")
    lines = difflib.unified_diff(
        raw.decode("utf-8-sig").split("\n"), data.decode("utf-8-sig").split("\n"),
        fromfile="当前版本", tofile="待确认版本", lineterm="", n=2,
    )
    for line in lines:
        print(line.rstrip("\r"))


def history(settings, graph, undo):
    """每个编辑编号只显示最后一次仍待处理的操作。"""
    items = {}
    if settings.audit_log_path.exists():
        with settings.audit_log_path.open(encoding="utf8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                event = json.loads(line)
                tid = event["thread_id"]
                if tid.startswith("edit-"):
                    items[tid] = event
    options = []
    for tid, event in reversed(items.items()):
        if event["status"] != ("saved" if undo else "awaiting_human"):
            continue
        snap = graph.get_state({"configurable": {"thread_id": tid}})
        if snap.values.get("edit") and (undo or snap.next == ("human_approval",)):
            name = Path(snap.values["edit"]["path"]).name
            stamp = datetime.fromisoformat(event["timestamp"]).astimezone().strftime("%m-%d %H:%M:%S")
            options.append((tid, f"{name}  {stamp}  {tid}"))
    if not options:
        print("当前没有可撤销的保存。" if undo else "当前没有待审批的修改。")
        return None
    return choose(options, "请选择记录")


def wizard(args, settings):
    with ExitStack() as stack:
        def connect(options):
            graph = build_graph(options)
            stack.callback(graph.checkpointer.conn.close)
            return graph
        _run(args, settings, connect)


def _run(args, settings, connect):
    graph = connect(settings)
    audit = AuditLogger(settings.audit_log_path)
    print("\n文件审批  ·  仅限 workspace 内的 UTF-8 文本")
    command = args.command
    if command == "edit" and not args.file and not args.task:
        mode = input("1 修改文件    2 继续审批    3 撤销保存    回车退出\n请选择：").strip()
        if mode in ("2", "3"):
            command = "review" if mode == "2" else "undo"
            args.thread_id = history(settings, graph, mode == "3")
            if not args.thread_id:
                return
        elif mode != "1":
            return

    if command == "edit":
        name = args.file
        if not name:
            root = Path.cwd() / "workspace"
            names = [(p, str(p.relative_to(root))) for p in sorted(root.rglob("*"))
                     if p.suffix.lower() in TEXT and p.is_file() and not p.is_symlink()
                     and not any(SENSITIVE.search(x) for x in p.relative_to(root).parts)]
            name = choose(names, "请选择文件")
            if not name:
                return
        path, raw, text = original(name, settings.max_file_bytes)
        print(f"已选：{path.name}（{len(text)} 字符）")
        local = True
        if settings.execution_mode == "hybrid":
            mode = input("1 本地替换（免费）    2 AI 修改（会发送文件给模型，可能计费）    回车退出\n请选择：").strip()
            if mode not in ("1", "2"):
                return
            local = mode == "1"
        if local:
            print("本地替换会修改所有匹配处。比如先输入 林舟，再输入 林川。")
            instruction = args.task or local_input()
            replacement(text, instruction)
        else:
            instruction = args.task or input("希望怎么修改？例如：润色对话，保留原有情节。\n> ")
        check_text(instruction)
        thread = "edit-" + uuid.uuid4().hex[:16]
        task = "编辑文件：" + instruction
        context = ATTACHMENT_NOTICE + "\n" + text
        if not local and len(task) + len(context) + 2 > settings.max_context_chars_in_node:
            raise FileInputError("文件超出单次编辑范围。为防止截断后覆盖原文，请先拆分文件。")
        edit = {"path": str(path), "sha": digest(raw), "mode": "mock" if local else "hybrid",
                "instruction": instruction}
        config = {"configurable": {"thread_id": thread}}
        if local and settings.execution_mode != "mock":
            graph = connect(replace(settings, execution_mode="mock"))
        print(f"审批编号：{thread}\n正在生成预览…", flush=True)
        graph.invoke({"thread_id": thread, "task": task, "file_context": context, "edit": edit}, config)
    else:
        thread = args.thread_id
        backup_for(settings, thread)
        config = {"configurable": {"thread_id": thread}}
        state = graph.get_state(config).values
        if not state.get("edit"):
            raise FileInputError("找不到这次编辑，请核对编号。")
        if command == "undo":
            path, raw, data = restore_pair(settings, audit, state)
            preview(path, raw, data)
            if input("输入 1 恢复备份，其他输入取消：").strip() == "1":
                write_change(settings, audit, state, raw, data, undo=True)
                print("已恢复保存前的版本。")
            else:
                print("已取消恢复。")
            return
        if state["edit"]["mode"] == "mock":
            graph = connect(replace(settings, execution_mode="mock"))

    while True:
        snap = graph.get_state(config)
        state = snap.values
        if snap.next != ("human_approval",):
            print(state.get("final_output") if state.get("status") == "degraded" else "这次编辑已结束。")
            return
        edit = state["edit"]
        path, raw, text = original(edit["path"], settings.max_file_bytes)
        if edit["mode"] != "mock" and state.get("context_guard_action") == "compressed":
            raise FileInputError("原文已被截断，不能覆盖原文件，请先拆分。")
        if digest(raw) != edit["sha"]:
            raise FileInputError("原文件发生变化，请重新发起编辑。")
        local = edit["mode"] == "mock"
        draft = (replacement(text, state.get("human_feedback") or edit["instruction"])
                 if local else state["artifact"].get("revised_text", ""))
        data = None
        try:
            data = proposal(path, raw, draft, settings.max_file_bytes, local)
        except FileInputError as exc:
            print(exc)
        if data == raw:
            print("没有差异，请调整要求或取消。")
            data = None
        if data:
            preview(path, raw, data)
        print("\n本地替换 · 未调用模型，费用为零" if local else "\n" + state["usage_panel"])
        print(f"稍后可重新打开向导，选 2 继续审批。编号：{thread}")
        choice = input(("1 保存并备份    " if data else "") +
                       "2 重新修改    3 取消修改    回车稍后处理\n请选择：").strip()
        feedback = ""
        if choice == "1" and data:
            decision = "approve"
        elif choice == "2":
            if not local and settings.execution_mode != "hybrid":
                raise FileInputError("继续 AI 修订需要原来的 hybrid 模式。")
            feedback = local_input() if local else input("对原稿的新要求（将再次调用模型）：")
            check_text(feedback)
            if local:
                replacement(text, feedback)
            elif len(feedback) + len(state["effective_task"]) + 12 > settings.max_context_chars_in_node:
                raise FileInputError("原文和修订意见超过编辑范围，请缩短意见或拆分文件。")
            decision = "revise"
        elif choice == "3":
            decision = "reject"
        else:
            print("文件未改动，已保留待审批版本。")
            return
        result = graph.invoke(Command(resume={"decision": decision, "feedback": feedback}), config)
        if decision == "revise":
            continue
        if decision == "approve":
            if result.get("status") != "completed" or result.get("artifact") != state["artifact"]:
                raise FileInputError("审批状态已变化，未写入。")
            write_change(settings, audit, state, raw, data)
            print(f"已保存：{path}\n原文备份：{backup_for(settings, thread)}\n撤销：hybrid-agent undo {thread}")
        else:
            print("已取消，原文件保持不变。")
        if not local:
            print(state["usage_panel"])
        return
