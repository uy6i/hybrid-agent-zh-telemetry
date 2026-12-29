"""Offline workspace regression tests. No provider credentials or remote requests."""
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.datastructures import FormData

os.environ["PYTHON_DOTENV_DISABLED"]="1"

from hybrid_agent import direct, gitview, graph
from hybrid_agent.config import Settings
from hybrid_agent.context_limits import estimate_tokens
from hybrid_agent.file_input import FileInputError
from hybrid_agent.router import HybridRouter
from hybrid_agent.web import Desk


class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.opts=Settings(execution_mode="mock",checkpoint_db_path=self.root/"db.sqlite",
                           audit_log_path=self.root/"audit.jsonl", require_human_approval=True)
        self.desk=Desk(self.opts,self.root)
        self.addCleanup(self.desk.close)

    def api(self,op,**kw):
        return self.desk.handle(FormData(dict(op=op,**kw)))

    def wait(self,room):
        for _ in range(600):
            if room not in self.desk.running:
                return self.api("detail",room=room)["turns"][-1]
            time.sleep(.01)
        self.fail("timeout")

    def send(self,**kw):
        room=self.api("send",**kw)["room"]
        return room,self.wait(room)

    @staticmethod
    def ref(room,t):
        return dict(room=room,tid=t["id"],version=t["version"])

    def test_fork_freezes_visible_context(self):
        room,t=self.send(text="原问题",source="mcp")
        ref=self.ref(room,t)
        self.assertEqual(t['source'],'mcp')
        with self.assertRaises(FileInputError):
            self.api("fork",**{**ref,"version":"bad"})
        other=self.api("fork",**ref)["room"]
        link=self.api("detail",room=other)["branch"]
        self.assertEqual(link["items"][0]["task"],"原问题")
        self.assertNotIn("revision",link["items"][0])
        self.api("name",room=other,value="分支标题")
        self.assertTrue(any(r["name"]=="分支标题" for r in self.api("list")["rooms"]))
        _,t2=self.send(room=other,text="新的问题")
        self.assertEqual(t2["history_count"],1)
        self.assertEqual(self.wait(room)["status"],"pending")
        empty=self.api("fork",before="1",**ref)["room"]
        self.assertFalse(self.api("detail",room=empty)["branch"]["items"])

    def test_history_off_and_instructions(self):
        room,t=self.send(text="原始内容",task_mode="plan",instructions="统一使用这个模板")
        state=self.desk.snapshot(t["id"]).values
        self.assertIn("验收",state["task"])
        self.assertIn("统一使用",state["task"])
        other=self.api("fork",**self.ref(room,t))["room"]
        _,t2=self.send(room=other,text="继续",history_mode="off")
        self.assertEqual(t2["history_count"],0)

    def test_search_trace_and_bookmark(self):
        room,t=self.send(text="搜索词",task_mode="review")
        self.assertEqual(self.api("search_text",q="LangGraph")["matches"][0]["kind"],"回复")
        self.assertFalse(self.api("search_text",q="__absent__")["matches"])
        self.api("bookmark",value="1",**self.ref(room,t))
        self.assertEqual(self.api("saved_turns")["items"][0]["room"],room)
        self.assertTrue(self.wait(room)["bookmarked"])
        with self.assertRaises(FileInputError):
            self.api("trace",room="unknown",tid=t["id"])
        events=self.api("trace",room=room,tid=t["id"])["events"]
        self.assertEqual(events[-1]["node"],"human_approval")
        self.assertNotIn("details",events[0])
        self.assertNotIn("搜索词",json.dumps(events,ensure_ascii=False))

    def test_canvas_approval_undo_and_file_guard(self):
        path=self.root/"app.ts"
        path.write_bytes(b"const sum=1;\r\n")
        (self.root/"secret.ts").write_bytes(b"test")
        self.assertEqual(self.api("file_index",q=".ts")["paths"],["app.ts"])
        with self.assertRaises(FileInputError):
            self.api("source_text",name="../app.ts")
        sha=self.api("source_text",name="app.ts")["sha"]
        data=dict(edit="app.ts",canvas="1",text="const sum=2;\n")
        for bad in [{"sha":"old"},{"sha":sha,"grant":"unsafe"}]:
            with self.assertRaises(FileInputError):
                self.api("send",**data,**bad)
        room,t=self.send(**data,sha=sha)
        self.assertIn("+const sum=2;",t["diff"])
        self.assertEqual(path.read_bytes(),b"const sum=1;\r\n")
        with self.assertRaises(FileInputError):
            self.api("fork",**self.ref(room,t))
        self.api("approve",**self.ref(room,t))
        saved=self.wait(room)
        self.assertEqual(saved["written_sha"],self.api("source_text",name="app.ts")["sha"])
        self.assertEqual(path.read_bytes(),b"const sum=2;\r\n")
        self.api("restore",**self.ref(room,saved))
        self.assertEqual(path.read_bytes(),b"const sum=1;\r\n")

    def test_canvas_refuses_external_edits(self):
        path=self.root/"index.html"
        path.write_text("<p>initial</p>",encoding="utf8")
        sha=self.api("source_text",name=path.name)["sha"]
        room,t=self.send(edit=path.name,canvas="1",sha=sha,text="<p>new</p>")
        path.write_bytes(b"external edit")
        with self.assertRaises(FileInputError):
            self.api("approve",**self.ref(room,t))
        self.assertEqual(path.read_bytes(),b"external edit")

    def test_cancel_blocks_automatic_save(self):
        start,finish=threading.Event(),threading.Event()
        original=graph.run_execution_crew
        def block(**args):
            start.set()
            finish.wait(3)
            return original(**args)
        token=self.api("set_access",access="full",confirm_root=str(self.root))["grant"]
        with patch.object(graph,"run_execution_crew",block):
            room=self.api("send",edit="never.txt",create="1",text="内容",grant=token)["room"]
            self.assertTrue(start.wait(3))
            t=self.api("detail",room=room)["turns"][-1]
            self.assertTrue(t["stoppable"])
            self.api("stop",room=room,tid=t["id"])
            finish.set()
            self.assertEqual(self.wait(room)["status"],"rejected")
            self.assertFalse((self.root/"never.txt").exists())

    def test_cli_confirmation_and_isolation(self):
        data=dict(mode="hybrid",source="web",engine="codex",text="测试",effort="high")
        reply=json.dumps(dict(answer="本地测试",summary="摘要",recommended_actions=["下一步"],confidence=0.9))
        with patch.object(direct,"codex_path",return_value="dummy"),patch.object(direct,"run_codex",return_value=(reply,dict(input_tokens=8,output_tokens=4))) as fake:
            with self.assertRaises(FileInputError):
                self.api("send",**data)
            with self.assertRaises(FileInputError):
                self.api("send",allow_cli="1",**{**data,"source":"mcp"})
            fake.assert_not_called()
            room,t=self.send(**data,allow_cli="1",web="1")
            self.assertEqual(t["reply"],"本地测试")
            self.assertTrue(fake.call_args.args[1]["web"])
            self.assertEqual(t["tokens"],12)
            self.assertEqual(self.api("usage")["codex"]["incoming"],8)
            self.assertEqual(t['engine'],'codex')
            with self.assertRaises(FileInputError):
                self.api("revise",feedback="再次",**self.ref(room,t))
            self.api("approve",**self.ref(room,t))
            self.assertEqual(self.wait(room)["status"],"done")
            _,follow=self.send(text="模拟问题",room=room)
            self.assertEqual(follow["history_count"],0)
            self.assertEqual(fake.call_count,1)

    def test_streams_both_protocols(self):
        model=HybridRouter(self.opts).pick_model(profile="experiment",tier="T1")
        for provider in ["openai","anthropic"]:
            resolved=replace(model,spec=replace(model.spec,provider=provider,output=120000),base_url='https://test.invalid')
            def response(r):
                pieces=['{"answer":"逐步', '显示","confidence":0.8}']
                lines=[]
                for s in pieces:
                    item={"delta":{"type":"text_delta","text":s}} if provider=="anthropic" else {"choices":[{"delta":{"content":s}}]}
                    lines.append("data: "+json.dumps(item)+"\n\n")
                return httpx.Response(200,text="".join(lines)+"data: [DONE]\n\n")
            partial=[]
            text,_=direct.stream_text("测试",resolved,5,partial.append,None,transport=httpx.MockTransport(response))
            self.assertEqual(json.loads(text)["answer"],"逐步显示")
            self.assertEqual(partial,["逐步"])

    def test_git_text_review_without_writes(self):
        if not __import__('shutil').which("git"):
            self.skipTest("No Git")
        def git(*args):
            subprocess.run(["git",*args],cwd=self.root,check=True,capture_output=True)
        self.assertEqual(self.api("git_list")["items"],[])
        git("init","-q")
        path=self.root/"sample.js";path.write_bytes(b"let n = 1;\n")
        git("add","sample.js")
        git("-c","user.name=Test","-c","user.email=local@example.invalid","-c","commit.gpgsign=false","commit","-q","-m","test")
        path.write_bytes(b"let n = 2;\n")
        self.assertIn("sample.js",[x["name"] for x in self.api("git_list")["items"]])
        self.assertIn("+let n = 2;",self.api("git_diff",name="sample.js")["diff"])
        self.assertEqual(path.read_bytes(),b"let n = 2;\n")
