"""仅限本机的聊天工作台。对话索引指向 LangGraph 线程，不复制检查点。"""
import argparse
import asyncio
import difflib
import json
import secrets
import socket
import sqlite3
import tempfile
import threading
import time
import uuid
import webbrowser
from http.client import HTTPConnection
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import uvicorn
from langgraph.types import Command
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from hybrid_agent.live import LiveUpdates
from hybrid_agent.recap import for_reader
from hybrid_agent import handoff

from hybrid_agent.audit import AuditLogger
from hybrid_agent.config import get_settings
from hybrid_agent.capabilities import CLI_LEVELS, request_options, ProviderParameterError, PROFILES, output_for
from hybrid_agent.edits import check_text, digest, original, proposal, replacement, restore_pair, write_change
from hybrid_agent.projects import Projects, browse, project_path
from hybrid_agent.file_access import Access, new_target
from hybrid_agent.preferences import Preferences
from hybrid_agent.file_input import (ATTACHMENT_NOTICE, CREDENTIAL,
                                      FileInputError, _validate, read_files)
from hybrid_agent.context_limits import input_budget, select_history
from hybrid_agent.graph import build_graph
from hybrid_agent.router import HybridRouter
from hybrid_agent.file_input import IMAGES, OFFICE, _read_bytes
from hybrid_agent.media import office, patch, jpeg, photo
from hybrid_agent import local_tools, direct, workbench, flows, journal, toolbox

UI = Path(__file__).parent / "ui"


def require(ok, message="请求已过期，请刷新页面。"):
    if not ok:
        raise FileInputError(message)


def config(tid):
    return {"configurable": {"thread_id": tid}}


def safe(value):
    return "内容可能包含凭据，已隐藏。" if CREDENTIAL.search(value) else value


def can_continue(state):
    return not state.get("edit") and (state.get("context") or {}).get("web_chat") is True


def answer(state):
    artifact = state.get("artifact", {})
    if state.get("status") in ("rejected", "degraded"):
        if state["status"] == "rejected":
            return "本轮已取消。"
        if state.get("context",{}).get("receive_error") or state.get("last_error","").startswith("请求超时"):
            return safe(state["last_error"])
        if state.get("context_guard_action") == "blocked":
            return state["context_guard_note"]
        if state.get("last_error","").startswith(("模型服务拒绝请求","请在 API 配置")):
            return state["last_error"]
        if "身份验证" in state.get("last_error", ""):
            return "模型鉴权失败，已停止重试。请检查服务配置。"
        if state.get("context",{}).get("engine")=="codex":
            return "Codex 未返回符合要求的答复，请检查本机 CLI 版本、账户登录和额度。"
        if state.get("context",{}).get("engine")=="stream":
            return "流式直答中断或格式不兼容。请检查模型、接口和用量，再尝试标准工作流。"
        return "本轮未通过检查或执行失败。请检查模型服务与请求格式。"
    if artifact.get("answer"):
        return safe(artifact["answer"])
    if not artifact:
        return safe(state.get("final_output", ""))
    lines = [artifact.get("summary", "")]
    for field, label in [("key_findings", "关键发现"), ("recommended_actions", "建议行动"), ("risks", "注意事项")]:
        if artifact.get(field):
            lines.extend(["", "### " + label, *["- " + item for item in artifact[field]]])
    return safe("\n".join(lines))


def office_source(root,name,limit):
    path=project_path(root,name)
    raw=_read_bytes(path,limit)
    text=office(raw,path.suffix.lower(),limit)
    check_text(text)
    require(len(text)<=limit,"文档内容太长，请先拆分。")
    return path,raw,text


def attachment_data(uploads, limit, images=None):
    names = []
    with tempfile.TemporaryDirectory() as folder:
        paths = []
        for i, upload in enumerate(uploads):
            name = upload.filename
            require(name and name not in (".", "..") and not any(c in name for c in "/\\:"),
                    "文件名无效。")
            _validate(Path(name))
            require(upload.size is not None and upload.size <= limit, "附件过大。")
            target = Path(folder) / str(i) / name
            target.parent.mkdir()
            target.write_bytes(upload.file.read(limit + 1))
            paths.append(str(target))
            names.append(name)
        if images is not None:
            for filename in paths:
                p=Path(filename)
                require(p.suffix.lower() in IMAGES,"视觉模式请仅选择图片。")
                images.append(jpeg(photo(_read_bytes(p,limit)),1600))
            return "",names
        return read_files(paths, limit), names


class Desk:
    def __init__(self, settings, root=None, preferences=None, notify=None):
        self.notify = notify
        self.progress = {}
        self.stops, self.partials = {}, {}
        self.shared = preferences is not None
        self.preferences = preferences or Preferences(settings)
        self.root = root or Path.cwd() / "workspace"
        self.settings = settings
        self.audit = AuditLogger(settings.audit_log_path)
        self.db = sqlite3.connect(settings.checkpoint_db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS web_turns(
              tid TEXT PRIMARY KEY, room TEXT, title TEXT, created REAL, mode TEXT,
              files TEXT DEFAULT '[]', problem TEXT DEFAULT '');
            CREATE INDEX IF NOT EXISTS web_room ON web_turns(room,created);
            CREATE TABLE IF NOT EXISTS web_rooms(
              room TEXT PRIMARY KEY, name TEXT DEFAULT '', pinned INTEGER DEFAULT 0,
              archived INTEGER DEFAULT 0);
        """)
        workbench.setup(self.db)
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.running = set()
        self.access = Access(self)
        self.reader = build_graph(settings)
        self.reader.checkpointer.setup()
        self.import_threads()
        self.flows = flows.Workflows(self)
        self.journal = journal.Journal(self)

    def close(self):
        with self.lock:
            self.flows.closed=True
        self.pool.shutdown()
        if not self.shared:
            self.preferences.db.close()
        self.reader.checkpointer.conn.close()
        self.db.close()

    def snapshot(self, tid):
        if self.flows_id(tid):
            return self.flows.snapshot(tid)
        return self.reader.get_state(config(tid))

    def flows_id(self,tid):
        return bool(tid and tid.startswith('flow-') and hasattr(self,'flows') and self.db.execute('SELECT 1 FROM hf_runs WHERE tid=?',(tid,)).fetchone())

    def import_threads(self):
        rows = list(self.db.execute("SELECT DISTINCT thread_id FROM checkpoints EXCEPT SELECT tid FROM web_turns"))
        for row in rows:
            tid = row[0]
            snap = self.snapshot(tid)
            s = snap.values or {}
            if not s.get("task"):
                continue
            from datetime import datetime
            ts = datetime.fromisoformat(snap.created_at).timestamp() if snap.created_at else time.time()
            mode = s.get("edit", {}).get("mode") or ("mock" if "模拟用量" in s.get("usage_panel", "") else "cli")
            self.db.execute("INSERT OR IGNORE INTO web_turns(tid,room,title,created,mode) VALUES(?,?,?,?,?)",
                            (tid, tid, safe(s["task"][:100]), ts, mode))
        self.db.commit()

    def rows(self, room):
        return list(self.db.execute("SELECT * FROM web_turns WHERE room=? ORDER BY created", (room,)))

    def status(self, row, snap):
        if self.flows_id(row["tid"]):
            return flows.web_status(self.flows.get(row["tid"]))
        if row["room"] in self.running:
            return "running"
        if row["problem"]:
            return "rejected" if row["problem"]=="本轮已停止。" else "failed"
        if snap.next == ("human_approval",):
            return "pending"
        return {"completed": "done", "rejected": "rejected", "degraded": "failed"}.get(
            (snap.values or {}).get("status"), "interrupted")

    def rooms(self):
        self.import_threads()
        result = []
        for row in self.db.execute("""
            SELECT t.*,r.name,r.pinned,r.archived,
              (SELECT title FROM web_turns WHERE room=t.room ORDER BY created LIMIT 1) AS first_title
            FROM web_turns t LEFT JOIN web_rooms r ON t.room=r.room
            WHERE t.rowid=(SELECT rowid FROM web_turns WHERE room=t.room ORDER BY created DESC LIMIT 1)
            ORDER BY coalesce(r.pinned,0) DESC,created DESC"""):
            result.append(dict(id=row["room"], name=row["name"] or row["first_title"],
                               pinned=bool(row["pinned"]), archived=bool(row["archived"]),
                               time=row["created"], status=self.status(row, self.snapshot(row["tid"]))))
            if self.flows_id(row["tid"]):
                latest=self.flows.get(row["tid"])
                result[-1]["flow_label"]=flows.LABELS.get(latest["state"],"协作中")
            elif result[-1]["status"]=="pending":
                prev=self.snapshot(row["tid"]).values or {}
                result[-1]["followup"]=can_continue(prev) and not (prev.get("context") or {}).get("confirm_chain")
        return workbench.merge_rooms(self.db, result)

    def diff(self, s, undo=False):
        edit=s["edit"]
        ext=Path(edit["path"]).suffix.lower()
        if ext in OFFICE:
            limit=self.settings.max_file_bytes
            path,raw,text=office_source(self.root,edit["office_name"],limit)
            if undo:
                path,raw,data=restore_pair(self.settings,self.audit,s,root=self.root)
            else:
                require(digest(raw)==edit["sha"],"原文已经变化。")
                require(s.get("context_guard_action") not in ("compressed","blocked"),"不能保存不完整的原文。")
                local=edit["mode"]=="mock"
                request=(s.get("human_feedback") or edit["instruction"]) if local else s["artifact"]["revised_text"]
                data=office(raw,ext,limit,patch(text,request,local))
                require(len(data)<=limit,"修改后文档超限。")
            updated=office(data,ext,limit)
            check_text(updated)
            require(text!=updated,"内容未变化。")
            return raw,data,"\n".join(difflib.unified_diff(text.splitlines(),updated.splitlines(),"当前","待确认",lineterm=""))
        if undo:
            path, raw, data = restore_pair(self.settings, self.audit, s, root=self.root)
        else:
            edit = s["edit"]
            if edit.get("create"):
                path = new_target(self.root, edit["create"])
                raw, text = b"", ""
            else:
                path, raw, text = original(edit["path"], self.settings.max_file_bytes, self.root)
            require(digest(raw) == edit["sha"], "原文已改变，请重新开始。")
            local = edit["mode"] == "mock"
            require(local or s.get("context_guard_action") != "compressed", "原稿被截断，不能保存。")
            instruction = s.get("human_feedback") or edit["instruction"]
            if local:
                draft = instruction if edit.get("create") or edit.get("canvas") else replacement(text, instruction)
            else:
                draft = s["artifact"].get("revised_text", "")
            data = proposal(path, raw, draft, self.settings.max_file_bytes, local and not edit.get("canvas"))
            require(data != raw, "没有内容变化，请修订或取消。")
        lines = difflib.unified_diff(raw.decode("utf-8-sig").split("\n"),
                                     data.decode("utf-8-sig").split("\n"), "当前", "待确认", lineterm="")
        return raw, data, "\n".join(lines)

    def detail(self, room, *, focus=None, single=None):
        turns = []
        rows = self.rows(room)
        visible = {focus, rows[-1]["tid"]} if rows and focus is not None else None
        saved = {r[0] for r in self.db.execute("SELECT tid FROM web_flags WHERE saved=1")}
        for row in rows:
            tid = row["tid"]
            if single is not None and single != tid:
                continue
            if visible is not None and tid not in visible:
                turns.append(dict(id=tid, task=safe(row["title"] or "")[:100], created=row["created"],
                                  mode=row["mode"], index_only=True))
                continue
            if self.flows_id(tid):
                view=self.flows.view(self.flows.get(tid), reading=visible is not None)
                view["bookmarked"]=tid in saved
                turns.append(workbench.reader_preview(view) if visible is not None else view)
                continue
            snap = self.snapshot(tid)
            s = snap.values or {}
            edit = s.get("edit", {})
            status = self.status(row, snap) if row == rows[-1] else "done"
            if row != rows[-1]:
                status = "failed" if row["problem"] else {"degraded": "failed", "rejected": "rejected", "completed":"done"}.get(s.get("status"), "interrupted")
            if row["problem"]=="本轮已停止。" and status!="running":
                status="rejected"
            ctx = s.get("context") or {}
            view = dict(id=tid, persistent=bool(ctx.get("persistent") and ctx.get("session")), created=row["created"], bookmarked=tid in saved, canvas=bool(edit.get("canvas")),
                        engine=ctx.get("engine","crew"), source=ctx.get("source",""),
                        task_mode=ctx.get("task_mode","chat"), effort=ctx.get("effort",""), web=ctx.get("web",False),
                        api_effort=ctx.get("api_effort",""),max_output_tokens=ctx.get("max_output_tokens"),
                        model_params=ctx.get("model_params",{}).get(s.get("current_model_key",""),{}),
                        unverified=safe(ctx.get("unverified","")) if status=="failed" else "",
                        tier=s.get("current_tier",""), status=status, followup=status=="pending" and can_continue(s) and not ctx.get("confirm_chain"), confirm_chain=bool(ctx.get("confirm_chain")), mode=row["mode"], files=json.loads(row["files"]),
                        api=(s.get("context") or {}).get("api_name",""),
                        task=safe(s.get("context", {}).get("question") or s.get("task") or row["title"]),
                        reply=row["problem"] or answer(s), model=s.get("current_model_key",""),
                        meter=s.get("usage_snapshot",{}),
                        context_usage=s.get("usage_snapshot",{}).get("context_usage") or s.get("context_forecast"),
                        agent_contexts=s.get("agent_contexts",[]),
                        incoming=s.get("total_tokens_in",0), outgoing=s.get("total_tokens_out",0),
                        history_count=(s.get("context") or {}).get("history_count"),
                        history_mode=(s.get("context") or {}).get("history_mode"),
                        usage=s.get("usage_panel",""), guard=s.get("context_guard_note",""),
                        tokens=s.get("total_tokens_in",0)+s.get("total_tokens_out",0),
                        cost=s.get("total_cost_usd",0), edit=str(Path(edit["path"]).relative_to(self.root)) if edit and Path(edit["path"]).is_relative_to(self.root) else ("旧版编辑" if edit else ""),
                        create=edit.get("create",""), automatic=False,
                        feedback=safe(s.get("human_feedback","")), version=snap.created_at)
            if (status in ("failed", "rejected", "interrupted") and view["context_usage"]
                    and view["context_usage"].get("source") == "派单前估算"):
                view["context_usage"] = handoff.measure(view["model"], view["context_usage"]["window_tokens"],
                                                        None, None, "用量未返回", view["context_usage"])
            view["context_percent"] = (view["context_usage"] or {}).get("percent")
            if view["engine"]=="codex" and view["usage"]:
                view["usage"] = ("Codex CLI · 本机账户\n"
                    f"输入 {view['incoming']:,} / 输出 {view['outgoing']:,} tokens\n"
                    "美元费用未知，实际消耗以账户为准。")
                view["guard"] = "由 Codex 账户和当前模型决定实际用量。"
            if status == "running":
                view["progress"] = self.progress.get(room, "")
                view["stoppable"] = tid in self.stops and not self.stops[tid].is_set()
                view["stopping"] = tid in self.stops and self.stops[tid].is_set()
                view["partial"] = safe(self.partials.get(tid,""))
            if edit and status == "pending":
                try:
                    view["diff"] = self.diff(s)[2]
                except (ValueError, OSError):
                    view["reply"] = "无法安全写入。请检查原稿是否变动、内容是否有效，或重新修订。"
            if edit and status == "done":
                records = self.audit.read_thread(tid)
                view["automatic"] = any(e["node"]=="write_permission" and e["status"]=="automatic" for e in records)
                steps = [e["status"] for e in records if e["node"].startswith("file_")]
                view["saved"] = steps[-1] if steps else ""
                if edit.get("canvas") and view["saved"] in ("saved","created","restored"):
                    view["written_sha"] = next((e["details"]["after"] for e in reversed(records)
                        if e["node"].startswith("file_") and (e.get("details") or {}).get("after")),"")
                if edit.get("create") and view["saved"] == "created" and not Path(edit["path"]).exists():
                    if self.db.execute("SELECT 1 FROM web_bin WHERE name=?", (edit["create"],)).fetchone():
                        view["saved"] = "trashed"
            if not edit and status in ("done","pending"):
                recap = for_reader(s.get("artifact"))
                if recap and recap["summary"] != view["reply"]:
                    view["recap"] = recap
                    view["brief"] = recap["summary"]
            if visible is not None:
                workbench.reader_preview(view)
            turns.append(view)
        return turns

    def job(self, row, payload, save=None, opts=None, grant="", *, project="default", external=False, form=None):
        tid, room = row["tid"], row["room"]
        if opts is None:
            mode = row["mode"] if row["mode"] != "cli" else self.settings.execution_mode
            if payload.resume["decision"] == "revise":
                previous = self.snapshot(tid).values.get("context") or {}
                if previous.get("engine") == "codex":
                    opts = direct.codex_options(self.settings, self.preferences, form or {})
                else:
                    opts = self.preferences.options(self.settings, mode, previous.get("api_revision",""), True)
                    opts = request_options(opts,previous.get("api_effort","auto"),previous.get("max_output_tokens"),previous.get("api_target",""))
                    if previous.get("engine") == "stream":
                        opts = replace(opts, max_step_retries=0)
            else:
                opts = replace(self.settings, execution_mode=mode)
        cancel = threading.Event()
        if not isinstance(payload,Command) or payload.resume["decision"]=="revise":
            self.stops[tid] = cancel
        self.running.add(room)
        self.journal.announce(project, room, external)

        def on_model(tier, key):
            with self.lock:
                self.progress[room] = f"{tier} · {key}"
            if self.notify:
                self.notify("progress", project, room)

        def on_text(text):
            if not cancel.is_set():
                with self.lock:
                    self.partials[tid] = text
                if self.notify:
                    self.notify("text",project,room)

        def work():
            error = ""
            try:
                graph = build_graph(opts, on_model=on_model, on_text=on_text, cancel=cancel)
                with closing(graph.checkpointer.conn):
                    final = graph.invoke(payload, config(tid))
                    with self.lock:
                        self.stops.pop(tid,None)
                        if cancel.is_set():
                            if graph.get_state(config(tid)).next == ("human_approval",):
                                graph.invoke(Command(resume={"decision":"reject"}), config(tid))
                            raise direct.Stopped()
                    if grant or save:
                        with self.lock, self.preferences.lock:
                            if grant:
                                snap = graph.get_state(config(tid))
                                if snap.next != ("human_approval",) or not self.access.granted(grant):
                                    return
                                state = snap.values
                                try:
                                    raw, data, _ = self.diff(state)
                                except (OSError, ValueError):
                                    # 无法安全写入时保留待审稿，允许重新修订。
                                    return
                                final = graph.invoke(Command(resume={"decision":"approve",
                                                     "source":"project_auto"}), config(tid))
                            else:
                                state, raw, data = save
                            require(final.get("status") == "completed" and final.get("artifact") == state["artifact"])
                            self.access.save(state, raw, data, automatic=bool(grant))
            except direct.Stopped:
                error = "本轮已停止。"
                self.audit.log(run_id=tid,thread_id=tid,node="cancel",status="stopped")
            except Exception:
                error = "保存未确认，请核对原文件和备份。" if (save or grant) else "任务执行中断，请检查配置或重试。"
            finally:
                with self.lock:
                    self.db.execute("UPDATE web_turns SET problem=? WHERE tid=?", (error, tid))
                    self.db.commit()
                    self.running.discard(room)
                    self.progress.pop(room, None)
                    self.stops.pop(tid, None)
                    self.partials.pop(tid, None)
                    if self.notify:
                        self.notify("finish", project, room)
        self.pool.submit(work)
        return {"room":room, "tid":tid}

    def send(self, form):
        question = form.get("text","")
        if (form.get("create") != "1" and form.get("canvas") != "1") or form.get("mode","mock") != "mock":
            question = question.strip()
        # Legacy mock clients can request goal-only dispatch without adding a new tool.
        prefix=next((x for x in ("/工作流演示 ","/工作流 ","/workflow ","总任务：","总任务:","总目标：","总目标:") if question.startswith(x)),None)
        automatic=form.get("auto_plan")=="1"
        if prefix and not form.get("edit") and form.get("source")=="mcp" and form.get("mode","mock")=="mock":
            automatic=True
            question=question[len(prefix):].strip()
        require(question and not CREDENTIAL.search(question), "请输入任务，请勿发送密钥。")
        room = form.get("room") or uuid.uuid4().hex
        require(len(room) <= 255)
        require(room not in self.running, "当前对话仍在运行。")
        rows = self.rows(room)
        branch = workbench.branch(self.db,room)
        if form.get("room"):
            require(rows or branch["origin"], "会话不存在，请新建对话。")
        previous = rows[-1] if rows else None
        if previous and self.flows_id(previous["tid"]):
            require(self.flows.get(previous["tid"])["state"] in flows.TERMINAL|{"delivered"},"请先完成、取消或另开对话。")
        snap = self.snapshot(previous["tid"]) if previous else None
        pending = snap is not None and snap.next == ("human_approval",)
        followup = form.get("confirm_tid")
        if followup:
            require(pending and previous["tid"] == followup and snap.created_at == form.get("confirm_version"),
                    "上一条回复已变化，请重新打开对话后发送。")
            require(can_continue(snap.values) and not snap.values.get("context",{}).get("confirm_chain") and not previous["problem"] and not form.get("edit"),
                    "此任务需要单独确认。")
        else:
            require(not pending, "请先处理待审批任务。")
        mode = form.get("mode", "mock")
        require(mode in ("mock", "hybrid"))
        profile = form.get("profile","experiment")
        require(profile in ("experiment","creative"))
        model = form.get("model","")
        engine = form.get("engine","crew")
        task_mode = form.get("task_mode","chat")
        require(task_mode in {"chat","plan","review","explain","test","write"} and engine in {"crew","stream","codex"})
        if form.get("edit") or form.get("vision")=="1":
            require(engine=="crew" and task_mode=="chat", "文件编辑和视觉任务请使用标准工作流。")
        if engine == "codex":
            require(mode=="hybrid" and form.get("effort") in CLI_LEVELS)
            opts = direct.codex_options(self.settings, self.preferences, form)
            model = "codex"
        else:
            opts = self.preferences.options(self.settings, mode, form.get("revision",""), True)
            opts = request_options(opts,form.get("api_effort","auto"),form.get("max_output_tokens"),model)
            if engine == "stream":
                require(mode=="hybrid", "流式直答仅用于真实文本模型。")
                opts = replace(opts,max_step_retries=0)
        router = HybridRouter(opts)
        require(any(router.is_available(k)[0] for k in router.models), "没有可用模型，请检查配置。")
        require(not model or router.is_available(model)[0], "所选模型不可用，请切换模型。")
        if engine=="stream":
            require(model and router.models[model].provider in {"openai","anthropic"},
                    "流式直答请指定 OpenAI 兼容或 Anthropic 文本模型。")
        name = form.get("edit","")
        canvas = form.get("canvas")=="1"
        require(not canvas or (name and mode=="mock" and not form.get("grant") and Path(name).suffix.lower() not in OFFICE),
                "画布保存必须先审阅差异。")
        create = form.get("create") == "1"
        require(not create or name, "请指定新文件名。")
        grant = form.get("grant","") if name else ""
        if grant:
            require(self.access.granted(grant), "完全访问授权已失效，请刷新并重新选择权限。")
        tid = "edit-" + uuid.uuid4().hex[:16] if name else "web-" + uuid.uuid4().hex
        task = ("编辑文件：" if name else "用户提问：") + question
        directive = {"plan":"只提供分阶段计划、依赖和验收步骤，使用 Markdown 待办列表。不要执行改动。",
                     "review":"进行代码审查，按严重程度列出有证据的问题、文件行号、复现步骤和建议。",
                     "explain":"结合具体文件和关键行解释执行路径，给出最小示例。",
                     "test":"写出可运行的测试、边界情形和预期结果，明确未运行的内容。",
                     "write":"根据要求撰写可以直接使用的文稿，保留原文事实。"}
        if task_mode in directive:
            task = directive[task_mode]+"\n"+task
        instructions=form.get("instructions","").strip()
        require(not CREDENTIAL.search(instructions) and not (instructions and name),
                "项目指令不能含凭据，仅用于对话。")
        if instructions:
            task += "\n本轮附加指令：\n"+instructions
        payload = dict(thread_id=tid, task=task, forced_model=model, profile=profile,
                       context={"question":("画布保存 · "+name if canvas else question), "web_chat": not name,
                                "engine":engine, "task_mode":task_mode, "effort":form.get("effort","medium"),
                                "api_effort":opts.api_effort,"api_target":opts.api_target,
                                "max_output_tokens":opts.output_request,
                                "web":engine=="codex" and form.get("web")=="1",
                                "source":form.get("source") if form.get("source") in ("web","mcp","schedule") else "api",
                                "api_revision":form.get("revision",""),
                                "api_name":(opts.web_provider or {}).get("name","原有配置")})
        if engine!="codex" and mode=="hybrid":
            payload["context"]["model_params"]={key:dict(effort=m.effort,output=output_for(m))
                for key,m in router.models.items() if m.enabled}
        if form.get("source")=="schedule":
            payload["context"]["confirm_chain"]=form.get("confirm_chain","1")=="1"
        if engine=="codex" and form.get("persistent")=="1":
            payload["context"]["persistent"]=True
            old_info=((snap.values or {}).get("context") or {}) if snap else {}
            if (old_info.get("engine")=="codex" and old_info.get("persistent") and old_info.get("session")
                    and old_info.get("web")==payload["context"]["web"] and not previous["problem"]
                    and (pending or snap.values.get("status")=="completed")):
                payload["context"]["session"]=old_info["session"]
        names = []
        refs = form.getlist("refs")
        require(len(refs) + len(form.getlist("files")) <= 4, "每次最多添加 4 个附件。")
        vision = form.get("vision")=="1"
        if vision:
            require(not name and mode=="hybrid" and model and router.models[model].provider in ("openai","anthropic"),
                    "请在真实模式选择支持图像的 OpenAI 兼容或 Anthropic 模型。")
        if name:
            self.access.writable()
            require(not refs and not form.getlist("files"), "请选择一份项目原稿。")
            if create:
                path, raw, text = new_target(self.root, name), b"", ""
                check_text(question)
                require(len(question.encode()) <= self.settings.max_file_bytes, "新文件超过大小上限。")
                payload["task"] = f"新建 {path.suffix} 文件，完整内容写入 revised_text。要求：{question}"
            elif Path(name).suffix.lower() in OFFICE:
                path,raw,text=office_source(self.root,name,self.settings.max_file_bytes)
                payload["task"]="编辑 Office 文档："+question
                if mode=="mock":
                    office(raw,path.suffix.lower(),self.settings.max_file_bytes,patch(text,question,True))
            else:
                path, raw, text = original(project_path(self.root, name), self.settings.max_file_bytes, self.root)
                if canvas:
                    require(digest(raw)==form.get("sha"),"磁盘上的文件已更新，请重新打开后合并改动。")
                elif mode == "mock":
                    replacement(text, question)
            if canvas:
                proposal(path,raw,question,self.settings.max_file_bytes)
                payload["task"]="画布保存 · "+name
            payload.update(edit=dict(path=str(path), office_name=name, sha=digest(raw), mode=mode, instruction=question,
                                     create=name if create else "", canvas="yes" if canvas else "", automatic="yes" if grant else ""),
                           file_context=ATTACHMENT_NOTICE + "\n" + text)
        else:
            images=[] if vision else None
            context, names = attachment_data(form.getlist("files"), self.settings.max_file_bytes,images)
            if refs:
                selected = [str(project_path(self.root, ref)) for ref in refs]
                if vision:
                    for filename in selected:
                        p=Path(filename)
                        require(p.suffix.lower() in IMAGES,"视觉模式请仅选择图片。")
                        images.append(jpeg(photo(_read_bytes(p,self.settings.max_file_bytes)),1600))
                else:
                    context += "\n" + read_files(selected, self.settings.max_file_bytes)
            if vision:
                require(images,"请先选择图片。")
                payload["context"]["vision_images"]=images
            names.extend(refs)
            policy = form.get("history_mode", "balanced")
            require(policy in ("off","compact","balanced","full"), "请选择有效的历史范围。")
            plan = router.plan_initial(task=task, profile=profile, forced_model=model)
            budget = input_budget(router.models[plan.initial_model_key].context_window)

            def previous_turns():
                for prev in reversed(rows):
                    if prev["mode"] != mode or prev["problem"]:
                        continue
                    old = self.snapshot(prev["tid"]).values or {}
                    info = old.get("context") or {}
                    if ((old.get("status") == "completed" or prev["tid"] == followup) and not old.get("edit")
                            and (info.get("engine")=="codex") == (engine=="codex")
                            and info.get("api_revision","") == form.get("revision","")):
                        artifact = old.get("artifact") or {}
                        last = (old.get("usage_snapshot") or {}).get("context_usage") or {}
                        yield (safe(info.get("question") or old.get("task","")), answer(old),
                               artifact.get("recap") or artifact, *handoff.previous(info, last))

                for item in reversed(branch["items"]):
                    if (item["mode"]==mode and item["revision"]==form.get("revision","")
                            and (item.get("engine")=="codex")== (engine=="codex")):
                        yield safe(item["task"]), safe(item["reply"]), {}, False, None

            if payload["context"].get("session"):
                policy="off"
            if engine == "codex":
                history, count = select_history(((q,a) for q,a,*_ in previous_turns()), task, context, budget,
                                                opts.max_context_chars_in_node, policy)
            else:
                history, pack = handoff.collect(previous_turns(), policy)
                recent = pack.pop("recent", [])
                count = pack.get("count", 0)
                if pack:
                    payload["context"]["history_pack"] = pack
            payload["context"].update(history_mode=policy, history_count=count)
            payload["file_context"] = context + history
        collaboration=automatic or form.get("collaboration")=="1"
        if collaboration:
            require(not name and not vision and engine=="crew","逐级审查用于标准文本任务。文件写入仍需单独审批。")
            require(mode=="mock" or form.get("confirm_cost")=="确认真实调用","请先确认协作可能发起多次真实模型调用。")
            if automatic:
                require(not json.loads(form.get("steps") or "[]"),"自动编排与手动分工只能选一种。")
                require(form.get("review_policy","tiered")=="tiered","自动工作流当前使用逐级审查。")
                nodes,review_policy=[],"tiered"
                payload["context"]["planner_model"]=flows.planner.choose(router,model)
                if mode=="mock" and prefix=="/工作流演示 " and form.get("source")=="mcp":
                    payload["context"]["demo_return"]=True
            else:
                nodes,review_policy=flows.layout_plan(form,router,plan.initial_model_key,question)
            payload["context"]["engine"]="flow"
        # Check the actual intake model before acknowledging an earlier draft, creating
        # a room, or issuing any request. A child is useful only if a smaller handoff fits.
        link = None
        ctx = payload["context"]
        if not name and engine != "codex":
            key = ctx["planner_model"] if automatic else nodes[0]["model"] if collaboration else plan.initial_model_key
            spec = router.models[key]
            if collaboration:
                def render(data, deps):
                    if automatic:
                        return flows.planner.planning_prompt(task,data)
                    return flows.Workflows.prompt({"input":task},nodes[0],False,data,deps)
                _, preview, prepared_refs = handoff.prepare(key,spec.context_window,output_for(spec),
                                             render,payload["file_context"],pack)
            else:
                _, preview, prepared_refs = handoff.chat(key,spec.context_window,output_for(spec),
                                          task,payload["file_context"],ctx)
            require(not preview["too_large"], handoff.OVERSIZE)
            if preview["compacted"]:
                # The initial checkpoint and workflow store only the authorized handoff,
                # never another copy of the full transcript that triggered it.
                cut = router.estimate_tokens(payload["file_context"]) - router.estimate_tokens(prepared_refs)
                pack.update(rolled=True, due=False, chars=len(prepared_refs)-len(context),
                            intake_kind=preview["compacted"][0], intake_cut=cut)
                payload["file_context"] = prepared_refs
            if previous and preview["needs_room"]:
                existing = workbench.next_room(self.db, previous["tid"])
                require(not existing, "该轮已有接续对话，请打开接续对话核对结果，避免重复派单。")
                items = [dict(task=q, reply=summary, mode=mode, revision=ctx["api_revision"],
                              engine=ctx["engine"], model=key) for q,summary in reversed(recent)]
                link = dict(origin=room,anchor=previous["tid"],title=question[:45],items=items)
                ctx["continued_from"] = room
        # 新消息和附件校验成功后才确认，使用同一分区锁串行处理并发请求。
        if followup:
            current = self.snapshot(followup)
            require(current.created_at == snap.created_at and current.next == ("human_approval",)
                    and can_continue(current.values), "上一条回复已变化，请重新打开对话。")
            result = self.reader.invoke(Command(resume={"decision":"approve","source":"followup"}), config(followup))
            require(result.get("status") == "completed", "上一条回复未能确认，请刷新查看。")
        if link:
            room = uuid.uuid4().hex
        if collaboration:
            job = self.flows.create(form,payload,mode,room,router,nodes,review_policy,names,link)
        else:
            with self.db:
                workbench.add_continuation(self.db,room,link)
                self.db.execute("INSERT INTO web_turns(tid,room,title,created,mode,files) VALUES(?,?,?,?,?,?)",
                                (tid,room,ctx["question"][:100],time.time(),mode,json.dumps(names,ensure_ascii=False)))
            job = self.job(self.rows(room)[-1], payload, opts=opts, grant=grant,
                           project=form.get("project", "default"), external=form.get("source") != "web")
        if link:
            job.update(continued_from=link["origin"],anchor=link["anchor"])
            if self.notify:
                self.notify("finish",form.get("project","default"),link["origin"])
        return job

    def handle(self, form):
        if form.get("op") in toolbox.OPS:
            return toolbox.handle(self,form)
        with self.lock:
            op, room = form["op"], form.get("room","")
            if op in flows.OPS or (op in {"stop","approve","reject"} and self.flows_id(form.get("tid"))):
                result = self.flows.handle(form)
                if form.get("source") != "web" and op in {
                        "flow_control", "flow_review", "flow_summary", "flow_local", "flow_choice"}:
                    self.journal.announce(form.get("project", "default"), room, True, "focus")
                return result
            if op in journal.OPS:
                return self.journal.handle(form)
            if op in {"git_list", "git_diff"}:
                from hybrid_agent import gitview
                return gitview.handle(self.root,form)
            if op in {"file_index","source_text","trace","partial","stop","bookmark","saved_turns","fork","search_text"}:
                return workbench.handle(self, form, answer, safe)
            if op in ("local_log","local_preview","local_save","local_undo"):
                with self.preferences.lock:
                    try:
                        return local_tools.handle(self,form)
                    except FileInputError:
                        raise
                    except (ValueError,IndexError,KeyError):
                        raise FileInputError("参数无效，请按示例核对格式和范围。") from None
            if op in ("inspect","thumbnail"):
                limit=self.settings.max_file_bytes
                if op=="thumbnail":
                    path=project_path(self.root,form["name"])
                    require(path.suffix.lower() in IMAGES)
                    return dict(src=jpeg(photo(_read_bytes(path,limit)),200))
                require(len(form.getlist("files"))+len(form.getlist("refs"))==1)
                text,_=attachment_data(form.getlist("files"),limit)
                if form.getlist("refs"):
                    path=project_path(self.root,form["refs"])
                    text=read_files([str(path)],limit)
                    if path.suffix.lower()==".pptx":
                        from pptx import Presentation
                        from io import BytesIO
                        pres=Presentation(BytesIO(_read_bytes(path,limit)))
                        text+="\n形状序号\n"+"\n".join(f"第{i}页 · {j} {shape.name}" for i,slide in enumerate(pres.slides,1) for j,shape in enumerate(slide.shapes,1))
                text=text.removeprefix(ATTACHMENT_NOTICE+"\n\n")
                return dict(text=text[:150000]+("…预览已截短" if len(text)>150000 else ""))
            if op == "set_access":
                self.local_preview=None
                return self.access.set_mode(form)
            if op in ("bin","preview_delete","delete_file","recover_file"):
                with self.preferences.lock:
                    return self.access.recycle(form)
            if op == "usage":
                self.import_threads()
                groups = {}
                for row in self.db.execute("SELECT tid,mode,created FROM web_turns"):
                    state = self.snapshot(row["tid"]).values or {}
                    mode = "codex" if (state.get("context") or {}).get("engine") == "codex" else row["mode"]
                    totals = groups.setdefault(mode, dict(incoming=0,outgoing=0,cost=0.0))
                    day = time.strftime("%Y-%m-%d", time.localtime(row["created"]))
                    daily = totals.setdefault("daily", {})
                    daily[day] = daily.get(day,0) + state.get("total_tokens_in",0) + state.get("total_tokens_out",0)
                    totals["incoming"] += state.get("total_tokens_in",0)
                    totals["outgoing"] += state.get("total_tokens_out",0)
                    totals["cost"] += state.get("total_cost_usd",0)
                return groups
            if op == "files":
                return {"entries": browse(self.root, form.get("folder",""))}
            if op == "list":
                models = {}
                for mode in ("mock","hybrid"):
                    models[mode] = HybridRouter(self.preferences.options(self.settings, mode)).summary_table()
                return dict(rooms=self.rooms(), models=models, model_profiles=PROFILES, codex=bool(direct.codex_path()), limit=self.settings.max_file_bytes,
                            project_readonly=self.access.readonly(),
                            full=self.access.granted(form.get("grant","")), **self.preferences.state())
            if op == "send":
                return self.send(form)
            if op == "read_text":
                return workbench.read_text(self, form)
            if op == "detail":
                if form.get("view") == "mcp_turn" and form.get("source") == "mcp":
                    # A page of one reply must not re-serialize every earlier long document.
                    rows = self.rows(room)
                    pos = int(form.get("turn", "-1"))
                    if pos < 0:
                        pos += len(rows)
                    require(0 <= pos < len(rows), "找不到该对话或轮次。")
                    tid = rows[pos]["tid"]
                    links = workbench.room_links(self.db, room)
                    links["continuation_room"] = workbench.next_room(self.db, tid)
                    return dict(turns=self.detail(room, single=tid), count=len(rows), turn=pos, **links)
                if form.get("view") == "reading" and form.get("source") == "web":
                    # Avoid pulling inherited documents and prior workflow bodies on each event.
                    branch = self.db.execute("SELECT origin,anchor FROM web_forks WHERE room=?", (room,)).fetchone()
                    return dict(turns=self.detail(room, focus=form.get("tid","")),
                                branch={**(dict(branch) if branch else {}), **workbench.room_links(self.db, room)})
                if form.get("view") == "turn" and form.get("source") == "web":
                    turns = self.detail(room, single=form["tid"])
                    require(len(turns) == 1)
                    return dict(turns=turns)
                link=workbench.branch(self.db,room)
                link.update(workbench.room_links(self.db,room))
                for item in link["items"]:
                    item.pop("revision",None)
                return dict(turns=self.detail(room), branch=link)
            rows = self.rows(room)
            require((rows or self.db.execute("SELECT 1 FROM web_forks WHERE room=?", (room,)).fetchone())
                    and room not in self.running)
            if op in ("name","pinned","archived"):
                value = form["value"].strip()[:80] if op == "name" else int(form["value"] == "1")
                self.db.execute("INSERT OR IGNORE INTO web_rooms(room) VALUES(?)",(room,))
                self.db.execute(f"UPDATE web_rooms SET {op}=? WHERE room=?", (value,room))
                self.db.commit()
                return {}
            row = next((r for r in rows if r["tid"] == form.get("tid")),None)
            require(row)
            snap = self.snapshot(row["tid"])
            s = snap.values
            require(snap.created_at == form["version"])
            if s.get("edit") and op in ("approve","restore","revise"):
                self.access.writable()
            if op in ("undo","restore"):
                require(s.get("edit") and not s["edit"].get("create") and s.get("status") == "completed")
                raw, data, diff = self.diff(s, True)
                if op == "undo":
                    return {"diff":diff}
                with self.preferences.lock:
                    self.access.writable()
                    write_change(self.settings, self.audit, s, raw, data, undo=True, root=self.root)
                return {}
            require(row == rows[-1] and snap.next == ("human_approval",))
            require(op in ("approve","revise","reject"))
            feedback = form.get("feedback","")
            require(not (op=="revise" and s.get("edit",{}).get("canvas")), "请返回画布修改后重新审阅。")
            if not (s.get("edit",{}).get("create") and row["mode"] == "mock"):
                feedback = feedback.strip()
            save = None
            if op == "revise":
                require(feedback and not CREDENTIAL.search(feedback), "请填写修订意见，勿包含凭据。")
                if s.get("edit",{}).get("mode") == "mock" and not s["edit"].get("create"):
                    if Path(s["edit"]["path"]).suffix.lower() in OFFICE:
                        self.diff({**s,"human_feedback":feedback})
                    else:
                        replacement(original(s["edit"]["path"], self.settings.max_file_bytes, self.root)[2],feedback)
            if op == "approve" and s.get("edit"):
                raw, data, _ = self.diff(s)
                save = (s,raw,data)
            return self.job(row, Command(resume=dict(decision=op,feedback=feedback)), save,
                            project=form.get("project", "default"),form=form)


def create_app(settings, port):
    prefs = Preferences(settings)
    token = secrets.token_hex(24)
    host = f"127.0.0.1:{port}"
    live = LiveUpdates(host, token)
    desk = Projects(settings, lambda opts, root: Desk(opts, root, prefs, live.notify))

    async def home(request):
        html = (UI/"index.html").read_text(encoding="utf8").replace("__SESSION__",token)
        return Response(html,media_type="text/html")

    async def asset(request):
        name = request.path_params["name"]
        if name not in ("reading.js","reading.css","monitor.js","monitor.css","autoflow.js","autoflow.css","dagre.min.js","dagre-LICENSE.txt","app.js","live.js","flow.js","flow.css","tools.js","studio.js","studio.css","rich.js","panels.js","marked.umd.js","Marked-LICENSE.txt","style.css","settings.js","floating-core.js","floating-dom.js","Floating-UI-LICENSE.txt"):
            return Response(status_code=404)
        mime = {"css":"text/css","js":"text/javascript","txt":"text/plain"}
        return Response((UI/name).read_bytes(),media_type=mime[name.rsplit(".",1)[1]])

    async def api(request):
        if request.headers.get("x-desk") != token or request.headers.get("origin") != "http://"+host:
            return Response(status_code=403)
        if not 0 < int(request.headers.get("content-length",0)) <= settings.max_file_bytes*4+1048576:
            return JSONResponse({"error":"请求过大，请分批提交。"},413)
        try:
            async with request.form(max_files=4,max_fields=60,max_part_size=settings.max_file_bytes*4+1048576) as form:
                ops = {"save_connection","activate","remove_connection","save_prefs","discover","probe","preferences"}
                handler = prefs.handle if form.get("op") in ops else desk.handle
                result = await run_in_threadpool(handler,form)
                op = form["op"]
                if op=="journal_write":
                    live.publish("journal",form.get("project","default"),form.get("kind",""))
                elif op in {"fork","bookmark","name", "pinned", "archived", "restore", "delete_file", "recover_file"}:
                    live.publish("changed", form.get("project", "default"), form.get("room", ""))
                elif op in {"pick_project", "rename_project", "hide_project", "show_project"}:
                    live.publish("projects", "default")
                elif op in {"save_connection", "activate", "remove_connection", "save_prefs"}:
                    live.publish("settings", "default")
                return JSONResponse(result)
        except (FileInputError,ProviderParameterError) as exc:
            return JSONResponse({"error":str(exc)},400)
        except Exception:
            return JSONResponse({"error":"操作未完成，请检查文件、任务状态或服务配置。"},400)

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def lifespan(app):
        live.loop = asyncio.get_running_loop()
        tick=asyncio.create_task(journal.schedule_loop(desk))
        yield
        tick.cancel()
        try:
            await tick
        except asyncio.CancelledError:
            pass
        live.loop = None
        desk.close()
        prefs.db.close()

    app = Starlette(routes=[Route("/",home),WebSocketRoute("/ws",live.connect),Route("/api",api,methods=["POST"]),Route("/{name}",asset)],
                    lifespan=lifespan)

    from starlette.middleware.base import BaseHTTPMiddleware
    async def local(request, call_next):
        if request.headers.get("host") != host:
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = f"default-src 'self'; connect-src 'self' ws://{host}; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        return response
    app.add_middleware(BaseHTTPMiddleware, dispatch=local)
    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--open",action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"本地工作台 {url}  运行期间请保留此窗口。按 Ctrl+C 退出。",flush=True)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1",args.port))
        except OSError:
            with closing(HTTPConnection("127.0.0.1", args.port, timeout=2)) as client:
                client.request("GET", "/")
                if b'name="session"' in client.getresponse().read(1500) and args.open:
                    webbrowser.open(url)
                    return
            raise SystemExit("端口被占用，请使用 --port 指定其他端口。")
        app = create_app(get_settings(), args.port)
        if args.open:
            threading.Timer(1, webbrowser.open, args=(url,)).start()
        uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning")).run(sockets=[sock])


if __name__ == "__main__":
    main()
