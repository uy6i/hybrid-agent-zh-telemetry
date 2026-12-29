"""本地项目目录登记。浏览器提交项目编号，只有本机文件夹选择器可以登记目录。"""
import json
import sqlite3
import subprocess
import sys
import threading
import uuid
from dataclasses import replace
from pathlib import Path

from hybrid_agent.file_input import FileInputError, SENSITIVE, SUPPORTED, TEXT, OFFICE, _validate


def pick_directory():
    # 单独进程拥有 Tk 主线程。取消时不接收浏览器提供的替代路径。
    script = """
import json
from tkinter import Tk, filedialog
app = Tk()
app.withdraw()
app.attributes("-topmost", True)
try:
    path = filedialog.askdirectory(parent=app, mustexist=True, title="选择项目文件夹")
    print(json.dumps(path or "", ensure_ascii=True))
finally:
    app.destroy()
"""
    try:
        result = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True,
                                timeout=300, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        raise FileInputError("无法打开本机文件夹选择器或等待超时，请在本机桌面重试。") from None


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def usable(root):
    try:
        return root.is_dir() and not linked(root) and root.resolve(strict=True) == root
    except (OSError, RuntimeError):
        return False


def project_path(root, name, *, folder=False):
    if not usable(root):
        raise FileInputError("项目文件夹已移动或不可访问。历史记录仍可查看。")
    relative = Path(name)
    if relative.anchor or ".." in relative.parts or "\\" in name or ":" in name:
        raise FileInputError("只能选择当前项目内的文件。")
    path = root
    for part in relative.parts:
        path = path / part
        if (part.startswith(".") or part.endswith((" ", ".")) or SENSITIVE.search(part)
                or part.lower() in {"node_modules", "__pycache__", "venv", "edit-backups"}
                or any(ord(c) < 32 for c in part) or linked(path)):
            raise FileInputError("不能使用此目录、链接或敏感文件。")
    if not path.resolve(strict=True).is_relative_to(root):
        raise FileInputError("文件不在当前项目内。")
    if folder:
        if not path.is_dir():
            raise FileInputError("未找到该文件夹。")
    else:
        _validate(path)
        if not path.is_file() or path.stat().st_nlink != 1:
            raise FileInputError("请选择普通文件。")
    return path


def browse(root, name):
    directory = project_path(root, name, folder=True)
    entries = []
    for item in directory.iterdir():
        try:
            if linked(item):
                continue
            folder = item.is_dir()
            if not folder and item.suffix.lower() not in SUPPORTED:
                continue
            relative = item.relative_to(root).as_posix()
            project_path(root, relative, folder=folder)
            entries.append(dict(name=item.name, path=relative, folder=folder,
                                editable=not folder and item.suffix.lower() in (TEXT | OFFICE)))
        except (OSError, FileInputError, RuntimeError):
            continue
    return sorted(entries, key=lambda e: (not e["folder"], e["name"].casefold()))


class Projects:
    def __init__(self, settings, factory):
        self.settings = settings
        self.factory = factory
        self.lock = threading.RLock()
        self.picker = threading.Lock()
        self.home = settings.checkpoint_db_path.absolute().parent / "projects"
        self.default = (Path.cwd() / "workspace").absolute()
        self.desks = {"default": factory(settings, self.default)}
        self.db = sqlite3.connect(settings.checkpoint_db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS web_projects(
            id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
            hidden INTEGER NOT NULL DEFAULT 0)""")
        self.db.commit()

    def register(self, selected):
        root = Path(selected)
        if (not root.is_absolute() or str(root).startswith(("\\\\", "//")) or linked(root)
                or root == Path(root.anchor) or not root.is_dir()):
            raise FileInputError("请选择本机的普通项目文件夹，不能使用盘符根目录或链接。")
        root = root.resolve(strict=True)
        if root == self.default:
            return "default"
        if (root == Path.home() or root == Path.cwd() or any(p.startswith(".") or SENSITIVE.search(p) for p in root.parts)
                or root.is_relative_to(self.home.parent) or self.home.parent.is_relative_to(root)
                or root.is_relative_to(self.default) or self.default.is_relative_to(root)):
            raise FileInputError("请选择独立的项目目录，避开用户主目录、工作台数据和敏感目录。")
        with self.lock, self.db:
            for row in self.db.execute("SELECT * FROM web_projects"):
                existing = Path(row["path"])
                if existing == root or (usable(existing) and existing.samefile(root)):
                    self.db.execute("UPDATE web_projects SET hidden=0 WHERE id=?", (row["id"],))
                    return row["id"]
                if root.is_relative_to(existing) or existing.is_relative_to(root):
                    raise FileInputError("这个目录与已有项目重叠，请选用独立文件夹。")
            pid = uuid.uuid4().hex
            self.db.execute("INSERT INTO web_projects(id,path,name) VALUES(?,?,?)",
                            (pid, str(root), root.name))
            return pid

    def catalog(self):
        result = [dict(id="default", name="默认分区", path=str(self.default), hidden=False)]
        result.extend(dict(row) for row in self.db.execute("SELECT * FROM web_projects ORDER BY rowid DESC"))
        for item in result:
            item["available"] = usable(Path(item["path"]))
        return result

    def handle(self, form):
        op = form["op"]
        if op == "pick_project":
            if not self.picker.acquire(blocking=False):
                raise FileInputError("请先完成已打开的文件夹选择。")
            try:
                name = pick_directory()
                return {"id": self.register(name) if name else None}
            finally:
                self.picker.release()
        pid = form.get("project", "default")
        with self.lock:
            if op == "projects":
                return {"projects": self.catalog()}
            if pid != "default":
                row = self.db.execute("SELECT * FROM web_projects WHERE id=?", (pid,)).fetchone()
                if not row:
                    raise FileInputError("分区不存在，请切回默认分区。")
                if op in ("rename_project", "hide_project", "show_project"):
                    with self.db:
                        if op == "rename_project":
                            name = form.get("value","").strip()
                            if not 1 <= len(name) <= 60 or not name.isprintable():
                                raise FileInputError("请输入不超过 60 个字符的分区名称。")
                            self.db.execute("UPDATE web_projects SET name=? WHERE id=?", (name, pid))
                        else:
                            if op == "hide_project" and pid in self.desks:
                                with self.desks[pid].lock:
                                    self.desks[pid].access.token = ""
                            self.db.execute("UPDATE web_projects SET hidden=? WHERE id=?",
                                            (int(op == "hide_project"), pid))
                    return {}
                if row["hidden"]:
                    raise FileInputError("此分区已收起，请从分区管理恢复。")
                if pid not in self.desks:
                    location = self.home / pid
                    settings = replace(self.settings, checkpoint_db_path=location / "checkpoints.sqlite",
                                       audit_log_path=location / "audit.jsonl")
                    settings.ensure_dirs()
                    self.desks[pid] = self.factory(settings, Path(row["path"]))
            desk = self.desks[pid]
        return desk.handle(form)

    def close(self):
        for desk in self.desks.values():
            desk.close()
        self.db.close()
