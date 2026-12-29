"""Read the local HEAD tree and compare allowed text files. Never run project scripts or filters."""
import difflib
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

from .file_input import FileInputError, TEXT, _read_bytes, CREDENTIAL
from .projects import linked, project_path
from .workbench import check, file_index

LIMIT = 750000


def git(root, *args):
    exe = shutil.which("git")
    check(exe and Path(exe).is_absolute() and not Path(exe).resolve().is_relative_to(root),
          "未找到可用的本机 Git。")
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_NO_REPLACE_OBJECTS="1",GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="")
    try:
        return subprocess.run([exe, "--no-pager", "-c", "core.fsmonitor=false", "-c",
                              "core.hooksPath="+os.devnull, "--git-dir="+str(root/".git"), *args],
                              cwd=root, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True, timeout=5, env=env,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).stdout
    except (OSError,subprocess.SubprocessError):
        raise FileInputError("无法读取 Git 提交，请确认仓库已有本地提交。") from None


def tree(root):
    raw=git(root,"ls-tree","-rlz","--full-tree","HEAD")
    entries={}
    for line in raw.split(b"\x00"):
        if not line:
            continue
        meta,_,name=line.partition(b"\t")
        mode,kind,oid,size=meta.split()
        if (mode not in (b"100644",b"100755") or kind!=b"blob"
                or not re.fullmatch(b"[a-f0-9]{40}|[a-f0-9]{64}",oid)):
            continue
        try:
            entries[name.decode("utf8")]=(oid.decode("ascii"),int(size))
        except UnicodeError:
            continue
    return entries


def handle(root,form):
    project_path(root,"",folder=True)
    listing=form["op"]=="git_list"
    folder=root/".git"
    if not folder.is_dir() or linked(folder):
        if listing:
            return dict(items=[], message="当前项目根目录没有独立 Git 仓库。")
        raise FileInputError("此文件夹没有独立 Git 仓库。")
    entries=tree(root)
    def read(name):
        path=project_path(root,name)
        check(path.suffix.lower() in TEXT,"只支持源代码和文本文件。")
        data=_read_bytes(path,LIMIT)
        text=data.decode("utf8")
        check(not CREDENTIAL.search(text) and "\0" not in text,"文件内容不适合预览。")
        return data,text
    if listing:
        index=file_index(root,"")
        changes=[]
        for name in index["paths"]:
            try:
                data,_=read(name)
            except (ValueError,OSError):
                continue
            entry=entries.get(name)
            if entry:
                oid,size=entry
                if size>LIMIT:
                    continue
                def matches(raw):
                    hasher=hashlib.sha1 if len(oid)==40 else hashlib.sha256
                    return hasher(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==oid
                if matches(data) or matches(data.replace(b"\r\n",b"\n")):
                    continue
            changes.append(dict(name=name,kind="修改" if entry else "新增"))
        return dict(items=changes,message="与 HEAD 对比 · "+str(len(changes))+" 个新增或修改文件，仅显示可读文本"+
                    ("，列表已截短" if index["limited"] else ""))
    name=form["name"]
    _,current=read(name)
    before=""
    if name in entries:
        oid,size=entries[name]
        check(size<=LIMIT,"原版过大。")
        before=git(root,"cat-file","blob",oid).decode("utf8")
        check(not CREDENTIAL.search(before) and "\0" not in before,"原版内容不适合预览。")
    lines=difflib.unified_diff(before.splitlines(),current.splitlines(),"HEAD/"+name,"工作区/"+name,lineterm="")
    return {"diff":"\n".join(lines)}
