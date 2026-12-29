"""Human-operated local toolbox. No arbitrary command strings or project executables."""
import ast
import asyncio
import json
import os
import sys
import tomllib
from pathlib import Path

from .file_input import CREDENTIAL, FileInputError, TEXT, _read
from .projects import project_path, browse, linked
from .workbench import check
from . import gitview

OPS={"tool_catalog","tool_toggle","tool_read","tool_discover","tool_call","console"}
HOME=Path(__file__).resolve().parents[2]
ALLOWED={"list_projects","list_models","list_chats","read_turn","list_workflows","workflow_status","project_memory"}


def catalog():
    result={}
    root=HOME.parent.parent
    if (root/"SKILL.md").is_file() and not linked(root/"SKILL.md"):
        result["skill:hybrid-agent-zh-telemetry"]=dict(name="hybrid-agent-zh-telemetry",kind="skill",path=root/"SKILL.md")
    if os.getenv("HYBRID_MOCK_ONLY")=="1":
        return result
    for p in (HOME/"skills").glob("*/SKILL.md"):
        if p.is_file() and not linked(p.parent) and not linked(p) and p.resolve().is_relative_to(HOME/"skills"):
            result["skill:"+p.parent.name]=dict(name=p.parent.name,kind="skill",path=p)
    config=HOME/"hybrid-tools.toml"
    if config.is_file() and not linked(config):
        for name,item in tomllib.loads(config.read_text("utf-8-sig")).get("servers",{}).items():
            exe=Path(item["command"])
            if (not exe.is_absolute() or not exe.is_file() or linked(exe) or
                str(exe).startswith(("\\\\","//")) or not all(isinstance(x,str) for x in item.get("args",[]))):
                continue
            result["mcp:"+name]=dict(name=name,kind="mcp",path=exe,args=item.get("args",[]),
                                      allowed=set(item.get("tools",[])))
    result["mcp:hybrid"]=dict(name="Hybrid",kind="mcp",path=Path(sys.executable),
                  args=["-I","-B",str(HOME/"hybrid_mcp/server.py")],allowed=ALLOWED)
    return result


def terminal(d,cmd):
    verb,_,arg=cmd.strip().partition(" ")
    arg=arg.strip()
    if cmd=="pwd":
        return str(d.root)
    if verb=="ls":
        return "\n".join(x["path"]+("/" if x["folder"] else "") for x in browse(d.root,arg)) or "空目录"
    if verb in ("cat","check"):
        path=project_path(d.root,arg)
        check(path.suffix.lower() in TEXT,"只支持文本文件。")
        text=_read(path,d.settings.max_file_bytes)
        if verb=="cat":
            return text
        try:
            if path.suffix.lower()==".py":
                ast.parse(text)
            elif path.suffix.lower()==".json":
                json.loads(text)
            else:
                return "已验证 UTF-8 文本可读，未执行代码。"
        except (SyntaxError,ValueError) as exc:
            return "语法检查失败，行 "+str(getattr(exc,"lineno","?"))
        return "语法检查通过，未执行代码。"
    if cmd=="git status":
        data=gitview.handle(d.root,{"op":"git_list"})
        return data["message"]+"\n"+"\n".join(x["kind"]+" "+x["name"] for x in data["items"])
    if cmd.startswith("git diff "):
        return gitview.handle(d.root,{"op":"git_diff","name":cmd[9:].strip()})["diff"]
    if cmd=="git log":
        check((d.root/".git").is_dir() and not linked(d.root/".git"),"此项目没有独立 Git 仓库。")
        return gitview.git(d.root,"log","-20","--format=%h %s").decode("utf8","replace")
    raise FileInputError("仅支持 pwd、ls、cat、check、git status、git log 和 git diff。")


async def invoke(entry,tool,params):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    args=StdioServerParameters(command=str(entry["path"]),args=entry["args"],cwd=str(HOME))
    async with stdio_client(args) as (reader,writer),ClientSession(reader,writer) as session:
        await session.initialize()
        available=(await session.list_tools()).tools
        if not tool:
            return dict(tools=[dict(name=t.name,help=t.description or "",schema=t.inputSchema,
                        allowed=t.name in entry["allowed"] and bool(t.annotations and t.annotations.readOnlyHint))
                        for t in available])
        check(any(t.name==tool and tool in entry["allowed"] and t.annotations and t.annotations.readOnlyHint for t in available),
              "此工具未登记为可调用的只读工具。")
        result=await session.call_tool(tool,params)
        text="\n".join(getattr(c,"text","") for c in result.content)
        return dict(text="包含疑似凭据，已隐藏。" if CREDENTIAL.search(text) else text)


def handle(d,form):
    op=form["op"]
    check(form.get("source")=="web","请在网页操作本地工具。")
    with d.lock:
        d.db.execute("CREATE TABLE IF NOT EXISTS hf_tools(id TEXT PRIMARY KEY,enabled INTEGER)")
        state=dict(d.db.execute("SELECT id,enabled FROM hf_tools"))
        if op=="console":
            cmd=form["cmd"].strip()
            result=terminal(d,cmd)
            d.audit.log(run_id="local",thread_id="terminal",node="console",status="read",details={"verb":cmd.split()[0]})
            return dict(text="含凭据，已隐藏。" if CREDENTIAL.search(result) else result)
        entries=catalog()
        if op=="tool_catalog":
            return dict(items=[dict(id=k,name=x["name"],kind=x["kind"],enabled=bool(state.get(k,0))) for k,x in entries.items()])
        key=form["id"]
        check(key in entries,"请检查本机工具登记。")
        item=entries[key]
        if op=="tool_toggle":
            with d.db:
                d.db.execute("INSERT OR REPLACE INTO hf_tools VALUES(?,?)",(key,int(form.get("enabled")=="1")))
            return {}
        check(state.get(key),"当前项目未启用此工具。")
        if op=="tool_read":
            check(item["kind"]=="skill")
            return dict(text=_read(item["path"],d.settings.max_file_bytes))
        check(item["kind"]=="mcp" and form.get("confirm")=="1","请确认启动已登记的 MCP 进程。")
        tool=form.get("tool","") if op=="tool_call" else ""
        params=json.loads(form.get("params","{}"))
        check(isinstance(params,dict) and not CREDENTIAL.search(json.dumps(params)),"参数无效或包含疑似凭据。")
        if key=="mcp:hybrid" and tool:
            check(tool in ALLOWED)
            if tool!="list_projects":
                params["project"]=form.get("project","default")
            params.pop("wait_seconds",None)
    try:
        return asyncio.run(asyncio.wait_for(invoke(item,tool,params),timeout=30))
    except Exception:
        raise FileInputError("本地工具未能完成，请检查服务配置、工具权限和参数。") from None
