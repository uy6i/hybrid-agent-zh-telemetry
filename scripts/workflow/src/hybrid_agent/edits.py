"""编辑入口的磁盘操作。模型只提供文本，不能选择文件或触发保存。"""
import ast
import codecs
import hashlib
import json
import os
import re
import stat
import tempfile
import time
from pathlib import Path

from hybrid_agent.file_input import CREDENTIAL, TEXT, FileInputError, _read_bytes, _validate


def digest(data):
    return hashlib.sha256(data).hexdigest()


def target_for(name, root=None, *, binary=False):
    root = root or Path.cwd() / "workspace"
    path = Path(name)
    if not path.is_absolute():
        path = (Path.cwd() if path.parts[:1] == ("workspace",) else root) / path
    if (".." in path.parts or not path.is_relative_to(root)
            or (not binary and path.suffix.lower() not in TEXT)):
        raise FileInputError("只能修改当前项目内已有的文本和源代码文件。")
    _validate(path)
    for item in (path, *path.parents):
        if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
            raise FileInputError("编辑路径不能包含链接或目录联接。")
        if item == root:
            break
    if root.resolve(strict=True) != root or not path.resolve(strict=True).is_relative_to(root):
        raise FileInputError("文件不在工作目录内。")
    return path


def original(name, limit, root=None):
    path = target_for(name, root)
    raw = _read_bytes(path, limit)
    text = raw.decode("utf-8-sig")
    check_text(text)
    return path, raw, text


def check_text(text):
    if not text.strip() or CREDENTIAL.search(text):
        raise FileInputError("内容为空或疑似包含凭据，已停止编辑。")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", text):
        raise FileInputError("内容含不可安全预览的控制字符。")


def replacement(text, instruction):
    old, sep, new = instruction.partition("=>")
    if not sep or not old.strip() or not new.strip() or old.strip() not in text:
        raise FileInputError("请用“原文 => 新文字”格式，原文必须在文件中。")
    return text.replace(old.strip(), new.strip())


def proposal(path, raw, draft, limit, local=False):
    check_text(draft)
    before = raw.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in before else "\n"
    text = draft.replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)
    if local:
        text = draft
    if before.endswith("\n") and not text.endswith("\n"):
        text += newline
    data = (codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b"") + text.encode()
    if len(data) > limit:
        raise FileInputError("修改后超过单文件上限。")
    try:
        if path.suffix.lower() == ".json":
            json.loads(text)
        if path.suffix.lower() == ".py":
            ast.parse(text)
    except (ValueError, SyntaxError, RecursionError):
        raise FileInputError("修改后的文件语法检查未通过，请重新修订。") from None
    return data


def backup_for(settings, thread):
    if not re.fullmatch(r"edit-[a-f0-9]{16}", thread):
        raise FileInputError("请使用编辑时显示的编号。")
    folder = settings.checkpoint_db_path.absolute().parent / "edit-backups"
    if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
        raise FileInputError("备份目录不能是链接。")
    return folder / (thread + ".bak")


def write_change(settings, audit, state, expected, data, undo=False, *, root=None):
    thread = state["thread_id"]
    path = target_for(state["edit"]["path"], root, binary=True)
    backup = backup_for(settings, thread)
    node = "file_rollback" if undo else "file_save"

    def log(status):
        audit.log(run_id=state["run_id"], thread_id=thread, node=node, status=status,
                  details={"before": digest(expected), "after": digest(data)})

    def verify():
        if _read_bytes(target_for(path, root, binary=True), settings.max_file_bytes) != expected:
            raise FileInputError("文件已被修改，为保护新内容已停止。请重新发起编辑。")

    temp = None
    try:
        verify()
        if not undo:
            backup.parent.mkdir(parents=True, exist_ok=True)
            with backup.open("xb") as f:
                f.write(expected)
                f.flush()
                os.fsync(f.fileno())
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        for delay in (0, .08, .2, .4):
            if delay:
                time.sleep(delay)
            verify()
            try:
                os.replace(temp,path)
                break
            except PermissionError:
                if os.name!="nt" or delay==.4:
                    raise FileInputError("文件正被占用或不可写，请关闭文件并检查权限。") from None
    except (OSError, FileInputError):
        log("blocked")
        raise
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    log("restored" if undo else "saved")


def restore_pair(settings, audit, state, *, root=None):
    thread = state["thread_id"]
    events = [e for e in audit.read_thread(thread) if e["status"] in ("saved", "restored")]
    if not events or events[-1]["status"] != "saved":
        raise FileInputError("没有可撤销的保存记录，或已经撤销。")
    backup = backup_for(settings, thread)
    if backup.is_symlink() or backup.stat().st_nlink != 1:
        raise FileInputError("备份不安全。")
    with backup.open("rb") as f:
        data = f.read(settings.max_file_bytes + 1)
    path = target_for(state["edit"]["path"], root, binary=True)
    raw = _read_bytes(path,settings.max_file_bytes)
    if digest(data) != state["edit"]["sha"] or digest(raw) != events[-1]["details"]["after"]:
        raise FileInputError("备份或当前文件已变化，已停止回滚。")
    return path, raw, data
