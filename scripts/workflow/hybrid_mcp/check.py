"""Run an isolated end-to-end test or a read-only probe of the local Hybrid service."""
import argparse
import asyncio
import os
import socket
import threading
import sys
import tempfile
import time
from contextlib import contextmanager, chdir
from pathlib import Path

from unittest.mock import patch
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOLS = {"list_projects", "list_models", "list_chats", "read_turn", "send_mock", "send_live","workflow_live","workflow_mock","list_workflows","workflow_status","submit_review","submit_summary","control_workflow","project_memory","report_codex"}


@contextmanager
def isolated():
    import uvicorn
    with tempfile.TemporaryDirectory(prefix="hybrid-mcp-check-") as temp, chdir(temp), socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        Path("workspace").mkdir()
        sys.path.insert(0, str(ROOT / "src"))
        with patch.dict(os.environ, PYTHON_DOTENV_DISABLED="1", MODELS_CONFIG_PATH=str(ROOT / "models.yaml"),
                        EXECUTION_MODE="mock", LANGGRAPH_CHECKPOINT_DB="./data/checkpoints.sqlite",
                        AUDIT_LOG_PATH="./data/audit.jsonl", REQUIRE_HUMAN_APPROVAL="1",
                        OTEL_SDK_DISABLED="true", CREWAI_DISABLE_TELEMETRY="true"):
            from hybrid_agent.web import create_app, get_settings
            app = create_app(get_settings(), port)
            web = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            worker = threading.Thread(target=web.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 15
                while not web.started:
                    if not worker.is_alive() or time.monotonic() >= deadline:
                        raise RuntimeError("临时工作台启动失败")
                    time.sleep(.05)
                yield f"http://127.0.0.1:{port}"
            finally:
                web.should_exit = True
                worker.join(timeout=12)

async def check(origin=None):
    args = ["-B", "-X", "utf8"]
    if origin:
        args += ["-c", f"import server;server.ORIGIN={origin!r};server.mcp.run(transport='stdio')"]
    else:
        args += ["-I", str(HERE / "server.py")]
    params = StdioServerParameters(command=sys.executable, args=args, cwd=HERE)
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        catalog = {t.name: t for t in (await session.list_tools()).tools}
        assert set(catalog) == TOOLS
        assert catalog["send_live"].annotations.openWorldHint
        assert "confirm_cost" in catalog["send_live"].inputSchema["required"]
        assert not catalog["send_mock"].annotations.readOnlyHint
        print("MCP stdio OK:", ", ".join(sorted(catalog)), flush=True)

        async def call(name, **args):
            result = await session.call_tool(name, args)
            if result.isError:
                raise RuntimeError(result.content[0].text[:300])
            return result.structuredContent

        projects = (await call("list_projects"))["projects"]
        assert any(p["id"] == "default" for p in projects)
        assert all(set(p) == {"id", "name", "available"} for p in projects)
        models = await call("list_models")
        assert "connections" not in models and models["models"]
        live = await call("list_models", mode="hybrid")
        assert live["mode"] == "hybrid"
        print("Projects:", len(projects), "models:", len(models["models"]), flush=True)
        if not origin:
            print("Read-only probe passed. No tasks submitted.")
            return
        for key, params in [
            ("send_live", {"text": "test", "model": "luna"}),
            ("send_live", {"text": "test", "model": "luna", "confirm_cost": "no"}),
            ("send_mock", {"text": "test", "model": "unknown-key"}),
            ("read_turn", {"room": "missing"}),
            ("list_chats", {"project": "../"}),
        ]:
            assert (await session.call_tool(key, params)).isError, key
        assert (await call("list_chats"))["total"] == 0
        question = "MCP 联调，请简述项目管理流程。"
        model = next(m["key"] for m in models["models"] if m["available"])
        result = await call("send_mock", model=model, text=question)
        room = result["room"]
        assert result["url"] == f"{origin}/?project=default#{room}"
        assert result["monitor_url"] == f"{origin}/?project=default&view=team&tid={result['tid']}#{room}"
        turn = await call("read_turn", room=room, wait_seconds=20)
        assert turn["monitor_url"] == result["monitor_url"] and turn["id"] == result["tid"]
        assert turn["status"] == "pending" and turn["mode"] == "mock", turn["status"]
        assert turn["text"]
        assert turn["context_percent"] == turn["context_usage"]["percent"]
        assert turn["agent_contexts"][0]["model"] == model
        assert turn["context_usage"]["window_tokens"] > 0
        assert (await call("read_turn", room=room, field="task"))["text"] == question
        part = await call("read_turn", room=room, size=3)
        assert part["next_offset"] == 3
        rest = await call("read_turn", room=room, offset=3)
        assert part["text"] + rest["text"] == turn["text"]
        chats = await call("list_chats", search="MCP")
        assert chats["total"] == 1 and chats["chats"][0]["url"] == result["url"]
        rejected = await session.call_tool("send_mock", {"room": room, "text": "续写"})
        assert rejected.isError
        assert (await call("read_turn", room=room))["count"] == 1
        first=next(m["key"] for m in models["models"] if m["tier"]=="T1" and m["available"])
        job=await call("workflow_mock",text="模拟多角色",steps=[dict(task="分析",model=first),dict(task="复核",model="fable")])
        ref={k:job[k] for k in ("tid","room")}
        run=await call("workflow_status",**ref,wait_seconds=8)
        assert run["state"]=="external",run["state"]
        assert all(row["context_usage"]["percent"] == row["context_percent"] for row in run["monitor"]["rows"])
        review_brief=dict(title="模拟复核",summary="已核对模拟产物。",key_findings=["步骤齐全"],open_questions=[])
        await call("submit_review",**ref,node=1,version=run["version"],result="pass",comments="模拟检查",recap=review_brief)
        run=await call("workflow_status",**ref)
        assert run["state"]=="summary"
        assert any(x.get("recap")==review_brief and x["text"]=="模拟检查" for x in run["monitor"]["rows"])
        final_brief=dict(title="任务汇总",summary="各步骤已模拟完成。",key_findings=["模拟流程已验证"],open_questions=["待实测"])
        await call("submit_summary",**ref,version=run["version"],text="汇总材料",recap=final_brief)
        delivered=await call("read_turn",room=job["room"])
        assert delivered["status"]=="done" and delivered["text"]=="汇总材料"
        assert delivered["recap"]==final_brief
        assert "steps" not in catalog["workflow_live"].inputSchema.get("required",[])
        assert "confirm_cost" in catalog["workflow_live"].inputSchema["required"]
        auto=await call("workflow_mock",text="为校园开放日设计接待方案和物资清单")
        assert auto["automatic"]
        result=await call("workflow_status",room=auto["room"],tid=auto["tid"],wait_seconds=18)
        assert result["state"]=="delivered" and result["summary"] and result["nodes"][-1]["after"]==[0,1]
        assert result["nodes"][0]["reviewer"]=="opus" and result["nodes"][1]["reviewer"]=="fable"
        print("Goal-only MCP verified:",len(result["nodes"]),"assignments,",len(result["events"]),"events")
        print("Isolated test passed. Mock submission, search, link, paging and approval checks OK.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true", help="只读检查已运行的本机 Hybrid")
    if parser.parse_args().probe:
        asyncio.run(check())
    else:
        with isolated() as test_origin:
            asyncio.run(check(test_origin))
