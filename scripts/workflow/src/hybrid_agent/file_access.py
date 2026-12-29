"""网页项目的写入授权与可恢复删除。只有显式文件操作可以使用授权。"""
import os
import secrets
import time
import uuid
from datetime import datetime
from pathlib import Path

from hybrid_agent.edits import backup_for, digest, original, write_change
from hybrid_agent.file_input import FileInputError, TEXT, _validate
from hybrid_agent.projects import project_path


def check(ok, message):
    if not ok:
        raise FileInputError(message)


def new_target(root, name):
    relative = Path(name)
    check(bool(name) and not relative.anchor and ".." not in relative.parts
          and "\\" not in name and ":" not in name and relative.as_posix() == name
          and relative.suffix.lower() in TEXT and not relative.name.startswith("."),
          "请填写项目内的文件名，请使用支持的文本或源代码扩展名。")
    parent = project_path(root, relative.parent.as_posix(), folder=True)
    path = parent / relative.name
    _validate(path)
    check(not os.path.lexists(path), "同名文件已存在，请换一个文件名。")
    return path


def create_exclusive(root, name, data):
    path = new_target(root, name)
    # 独占创建，即使预览后出现同名文件也绝不覆盖。
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


class Access:
    """每个分区独立保存只读偏好。自动写入授权仅在当前页面内存中使用。"""

    def __init__(self, desk):
        self.desk = desk
        self.token = ""
        self.ticket = None
        self.epoch = 0
        desk.db.executescript("""
            CREATE TABLE IF NOT EXISTS web_access(id INTEGER PRIMARY KEY, readonly INTEGER);
            CREATE TABLE IF NOT EXISTS web_bin(
                id TEXT PRIMARY KEY, name TEXT, stamp TEXT, content BLOB, sha TEXT);
        """)

    def readonly(self):
        row = self.desk.db.execute("SELECT readonly FROM web_access WHERE id=1").fetchone()
        return bool((row and row[0]) or self.desk.preferences.prefs()["readonly"])

    def writable(self):
        check(not self.readonly(), "当前是只读模式，无法写入文件。")

    def granted(self, token):
        return bool(token and self.token and secrets.compare_digest(token, self.token)
                    and self.epoch == self.desk.preferences.permission_epoch and not self.readonly())

    def set_mode(self, form):
        mode = form.get("access")
        check(mode in {"read", "review", "full"}, "未知权限。")
        with self.desk.preferences.lock:
            if mode != "read":
                check(not self.desk.preferences.prefs()["readonly"], "请先在全局设置中关闭项目文件只读。")
            if mode == "full":
                check(form.get("confirm_root") == str(self.desk.root), "请核对并确认当前项目路径。")
                project_path(self.desk.root, "", folder=True)
            self.token = secrets.token_urlsafe(32) if mode == "full" else ""
            self.epoch = self.desk.preferences.permission_epoch
            self.ticket = None
            with self.desk.db:
                self.desk.db.execute("INSERT OR REPLACE INTO web_access VALUES(1,?)", (int(mode=="read"),))
            return {"grant": self.token}

    def save(self, state, raw, data, automatic=False):
        self.writable()
        desk = self.desk
        edit = state["edit"]
        if edit.get("create"):
            backup = backup_for(desk.settings, state["thread_id"])
            backup.parent.mkdir(parents=True, exist_ok=True)
            with backup.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            create_exclusive(desk.root, edit["create"], data)
            desk.audit.log(run_id=state["run_id"], thread_id=state["thread_id"],
                           node="file_create", status="created", details={"after":digest(data)})
        else:
            write_change(desk.settings, desk.audit, state, raw, data, root=desk.root)
        desk.audit.log(run_id=state["run_id"],thread_id=state["thread_id"], node="write_permission",
                       status="automatic" if automatic else "approved")

    def recycle(self, form):
        desk = self.desk
        db = desk.db
        op = form["op"]
        if op == "bin":
            return {"items":[dict(r) for r in db.execute(
                "SELECT id,name,stamp FROM web_bin ORDER BY rowid DESC")]}
        self.writable()
        item = form.get("item")
        limit = desk.settings.max_file_bytes
        if op == "recover_file":
            row = db.execute("SELECT * FROM web_bin WHERE id=?", (item,)).fetchone()
            check(row and digest(row["content"]) == row["sha"], "无法核对回收站中的文件。")
            check(len(row["content"]) <= limit, "备份超过文件上限。")
            create_exclusive(desk.root, row["name"], row["content"])
            with db:
                db.execute("DELETE FROM web_bin WHERE id=?", (item,))
            desk.audit.log(run_id=item,thread_id=item,node="recycle",status="recovered")
            return {}
        name = form.get("name","")
        path, raw, _ = original(project_path(desk.root, name), limit, desk.root)
        if op == "preview_delete":
            if form.get("tid"):
                events = desk.audit.read_thread(form["tid"])
                state = desk.snapshot(form["tid"]).values
                check(state.get("edit",{}).get("create") == name and any(
                    e["node"]=="file_create" and e["details"]["after"]==digest(raw) for e in events
                ), "文件已被修改，不能直接撤销新建。")
            token = secrets.token_urlsafe(32)
            self.ticket = (token, name, digest(raw), time.monotonic()+120)
            return {"ticket":token, "bytes":len(raw)}
        ticket, self.ticket = self.ticket, None
        check(op=="delete_file" and ticket and ticket[0]==form.get("ticket")
              and ticket[1]==name and ticket[2]==digest(raw) and ticket[3]>=time.monotonic(),
              "确认已失效或原文件发生了变化，请重新核对。")
        ident = uuid.uuid4().hex
        with db:
            db.execute("INSERT INTO web_bin VALUES(?,?,?,?,?)",
                       (ident,name,datetime.now().strftime("%Y-%m-%d %H:%M"),raw,digest(raw)))
        check(original(path, limit, desk.root)[1]==raw, "文件已变化，未移除原文。")
        path.unlink()
        desk.audit.log(run_id=ident,thread_id=ident,node="recycle",status="moved")
        return {}
