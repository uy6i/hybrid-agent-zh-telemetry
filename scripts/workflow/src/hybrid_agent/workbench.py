"""Project-scoped, non-executable views over conversations and approved files."""
import json
import time
import uuid
from pathlib import Path

from .file_input import CREDENTIAL, FileInputError, TEXT
from .edits import digest, original
from .projects import project_path, browse


def check(ok, msg="此操作已过期，请重新打开对话。"):
    if not ok:
        raise FileInputError(msg)


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS web_forks(
            room TEXT PRIMARY KEY, origin TEXT NOT NULL, anchor TEXT NOT NULL,
            created REAL NOT NULL, title TEXT NOT NULL, items TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS web_flags(
            tid TEXT PRIMARY KEY, saved INTEGER NOT NULL DEFAULT 0);
    """)


def branch(db, room):
    row = db.execute("SELECT origin,anchor,items FROM web_forks WHERE room=?", (room,)).fetchone()
    return (dict(origin=row[0], anchor=row[1], items=json.loads(row[2])) if row else
            dict(origin="", anchor="", items=[]))


def merge_rooms(db, records):
    origins = {r["room"]: r for r in db.execute("""
        SELECT f.room,f.origin,f.title,f.created,r.name,r.pinned,r.archived FROM web_forks f
        LEFT JOIN web_rooms r ON f.room=r.room""")}
    for record in records:
        link = origins.pop(record["id"], None)
        if link:
            record["origin"] = link["origin"]
            if not link["name"]:
                record["name"] = link["title"]
    for link in origins.values():
        records.append(dict(id=link["room"], origin=link["origin"], time=link["created"],
                            name=link["name"] or link["title"], status="done",
                            pinned=bool(link["pinned"]), archived=bool(link["archived"])))
    return sorted(records, key=lambda r: (not r["pinned"], -r["time"]))


def fork(desk, form):
    """Freeze text only. A fork never copies a mutable checkpoint, approval, grant or attachment."""
    origin = form["room"]
    items = branch(desk.db, origin)["items"]
    found = False
    title = ""
    for turn in desk.detail(origin):
        chosen = turn["id"] == form.get("tid")
        if chosen:
            check(not turn["edit"] and turn["status"] != "running" and
                  turn["version"] == form.get("version"))
            title = turn["task"][:45]
            found = True
            if form.get("before") == "1":
                break
            check(turn["status"] in ("pending", "done"), "此轮没有可继承的回复。")
        if turn["status"] in ("done", "pending") and not turn["edit"]:
            context = desk.snapshot(turn["id"]).values.get("context", {})
            items.append(dict(id=turn["id"], task=turn["task"], reply=turn["reply"],
                              mode=turn["mode"], model=turn["model"], revision=context.get("api_revision", ""),
                              engine=context.get("engine", "crew"), created=turn["created"]))
        if chosen:
            break
    check(found)
    packed = json.dumps(items, ensure_ascii=False)
    check(len(packed.encode()) <= 16_777_216, "分支历史超过 16 MiB，请引用需要的段落新建对话。")
    new = uuid.uuid4().hex
    with desk.db:
        desk.db.execute("INSERT INTO web_forks VALUES(?,?,?,?,?,?)",
                        (new, origin, form["tid"], time.time(), "分支 · " + title, packed))
    return {"room":new}


def search(desk, form, answer, safe):
    q = form.get("q", "").strip().casefold()
    check(0 < len(q) <= 160, "请输入 1 到 160 个字符。")
    matches = []
    # Search only visible question/answer fields, never attachment bodies, credentials or raw logs.
    for row in desk.db.execute("SELECT tid,room,title FROM web_turns ORDER BY created DESC"):
        state = desk.snapshot(row["tid"]).values or {}
        question = safe((state.get("context") or {}).get("question") or state.get("task") or row["title"])
        for kind, text in [("提问", question), ("回复", answer(state))]:
            at = text.casefold().find(q)
            if at != -1:
                matches.append(dict(room=row["room"], tid=row["tid"], kind=kind,
                                    snippet=text[max(0,at-30):at+len(q)+55]))
                break
        if len(matches) >= 120:
            break
    return dict(matches=matches, limited=len(matches) == 120)


def file_index(root, query):
    paths, queue, seen = [], [""], 0
    start = time.monotonic()
    while queue and seen < 220 and len(paths) < 240 and time.monotonic() - start < 2:
        folder = queue.pop(0)
        seen += 1
        try:
            children = browse(root, folder)
        except (OSError, ValueError):
            continue
        for item in children:
            if item["folder"]:
                if item["name"] not in {"dist","build","target","vendor"}:
                    queue.append(item["path"])
            elif query in item["path"].casefold():
                paths.append(item["path"])
                if len(paths) == 240:
                    return dict(paths=paths, limited=True)
    return dict(paths=paths, limited=bool(queue))


def handle(desk, form, answer, safe):
    op, room, tid = form["op"], form.get("room", ""), form.get("tid","")
    if op == "search_text":
        return search(desk, form, answer, safe)
    if op == "file_index":
        return file_index(desk.root, form.get("q","").strip().casefold()[:150])
    if op == "source_text":
        path = project_path(desk.root, form["name"])
        check(path.suffix.lower() in TEXT, "请使用文档预览。")
        _, raw, text = original(path, desk.settings.max_file_bytes, desk.root)
        check(len(raw) <= 1_500_000, "源文件超过 1.5 MB，请改用只读附件。")
        return dict(text=text, sha=digest(raw))
    if op == "fork":
        return fork(desk, form)
    if op == "saved_turns":
        return dict(items=[dict(r) for r in desk.db.execute("""
            SELECT t.room,t.tid,t.title,t.created FROM web_flags f
            JOIN web_turns t USING(tid) WHERE f.saved=1 ORDER BY created DESC""")])
    check(desk.db.execute("SELECT 1 FROM web_turns WHERE room=? AND tid=?", (room,tid)).fetchone())
    if op == "bookmark":
        with desk.db:
            desk.db.execute("INSERT OR REPLACE INTO web_flags VALUES(?,?)",
                            (tid, int(form.get("value") == "1")))
        return {}
    if op == "trace":
        # Only this subset is displayable. Audit details can include human feedback and private paths.
        events = []
        for e in desk.audit.read_thread(tid):
            events.append({k:e.get(k) for k in ("timestamp", "node", "status", "tier", "model",
                                               "tokens_in", "tokens_out", "latency_ms", "est_cost_usd")})
        return {"events": events}
    if op == "partial":
        return dict(text=safe(desk.partials.get(tid, "")))
    if op == "stop":
        check(tid in desk.stops and room in desk.running, "任务已结束或正在保存，无法停止。")
        desk.stops[tid].set()
        return {"stopping": True}
    raise FileInputError("操作无效。")
