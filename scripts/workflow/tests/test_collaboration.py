"""Offline regression coverage. Paid transports always replaced with local fakes."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace

os.environ["PYTHON_DOTENV_DISABLED"]="1"

from starlette.datastructures import FormData
from hybrid_agent.web import Desk
from hybrid_agent.config import Settings
from hybrid_agent import flows,direct,graph
from hybrid_agent.file_input import FileInputError
from hybrid_agent.router import HybridRouter
from hybrid_agent.capabilities import output_capacity


class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.opts=Settings(execution_mode="mock",checkpoint_db_path=self.root/"db.sqlite",
                           audit_log_path=self.root/"audit.jsonl",require_human_approval=True)
        self.d=Desk(self.opts,self.root)
        self.addCleanup(lambda:self.d.close())

    def api(self,op,**data):
        return self.d.handle(FormData({"op":op,"source":"web",**data}))

    def run_flow(self,model="sol",**data):
        return self.api("send",text="研究流程",collaboration="1",model=model,**data)

    def wait(self,job,states=None):
        for _ in range(450):
            r=self.api("flow_get",**job)
            if r["state"]!="running" and (not states or r["state"] in states):
                return r
            time.sleep(.016)
        self.fail(str(r)[:400])

    def test_review_one_tier_only(self):
        for key,reviewer in [("sol","opus"),("opus","fable"),("opus55","fable")]:
            job=self.run_flow(key)
            r=self.wait(job)
            self.assertEqual(r["state"],"delivered")
            self.assertEqual([q["model"] for q in r["nodes"][0]["history"]],[key,reviewer])
            self.assertEqual(r["incoming"],640)
            with self.assertRaises(FileInputError):
                self.api("approve",**job,version=r["version"],source="mcp")
            with self.assertRaises(FileInputError):
                self.api("approve",**job,version=r["version"])
            self.assertEqual(self.api("detail",room=job["room"])["turns"][0]["status"],"done")
            child=self.api("send",room=job["room"],text="继续")
            self.assertEqual(child["room"],job["room"])

    def test_codex_handoff_and_summary(self):
        job=self.run_flow("fable",source="mcp")
        r=self.wait(job)
        self.assertEqual(r["state"],"external")
        with self.assertRaises(FileInputError):
            self.api("approve",**job,version=r["version"])
        with self.assertRaises(FileInputError):
            self.api("flow_review",**job,version=r["version"],node=0,result="pass",reviewer="Codex",comments="test")
        self.api("flow_review",**job,source="mcp",version=r["version"],node=0,result="pass",reviewer="Codex",comments="检查记录")
        r=self.wait(job)
        self.assertEqual(r["state"],"summary")
        self.api("flow_summary",**job,source="mcp",version=r["version"],text="结合审查意见")
        t=self.api("detail",room=job["room"])["turns"][0]
        self.assertEqual((t["reply"],t["status"]),("结合审查意见","done"))

    def test_rework_once_and_pause(self):
        def revise(router,key,prompt,review,stop):
            if review:
                return dict(result="revise",comments="缺少证据"),125,130,100
            return dict(answer="修订稿" if "上稿" in prompt else "初稿"),500,9,.3
        with patch.object(flows,"invoke_model",revise):
            run=self.wait(self.run_flow())
        self.assertEqual(run["state"],"attention")
        self.assertEqual(run["nodes"][0]["revision"],1)
        self.assertEqual([e["model"] for e in run["nodes"][0]["history"]],["sol","opus","sol","opus"])
        self.assertGreater(run["cost"],200)

    def test_unavailable_reviewer_cannot_self_review(self):
        with patch.object(HybridRouter,"is_available",lambda router,key:(key=="sol","")):
            job=self.run_flow()
            r=self.wait(job)
        self.assertEqual(r["state"],"blocked")
        self.assertEqual(len(r["nodes"][0]["history"]),1)
        self.api("flow_control",**job,version=r["version"],action="resume")
        self.assertEqual(self.wait(job)["state"],"delivered")

    def test_early_validation(self):
        for args in [dict(steps='[{"task":"a","after":[1]},{"task":"b","after":[0]}]'),
                     dict(steps='[{"task":"a","after":[5]}]'),dict(model="not-found"),dict(edit="q.md",create="1")]:
            with self.assertRaises(FileInputError):
                self.run_flow(**args)
        self.assertFalse(self.api("flow_list")["runs"])

    def test_parallel_dependency_and_selective_rerun(self):
        steps=json.dumps([dict(model="sol",task="甲"),dict(model="opus",task="乙")])
        barrier=threading.Barrier(2)
        original=flows.invoke_model
        calls=[]
        def dispatch(router,key,prompt,review,stop):
            calls.append(prompt)
            if not review and "对照各独立" not in prompt:
                barrier.wait(timeout=2)
            return original(router,key,prompt,review,stop)
        with patch.object(flows,"invoke_model",dispatch):
            job=self.run_flow(steps=steps,cross="1")
            r=self.wait(job)
        self.assertEqual(r["state"],"delivered")
        self.assertTrue(any(x.count("前置成果")==2 for x in calls))
        self.api("flow_control",**job,action="reassign",node=0,model="opus",text="重做",version=r["version"])
        rerun=self.wait(job)
        self.assertEqual([x["cycle"] for x in rerun["nodes"]],[1,0,1])
        self.assertEqual(len(rerun["nodes"][1]["history"]),2)
        self.assertEqual(rerun["nodes"][0]["reviewer"],"fable")
        with self.assertRaises(FileInputError):
            self.api("flow_control",**job,version=r["version"],action="cancel")

    def test_pause_resume_and_abort(self):
        started,finish=threading.Event(),threading.Event()
        original=flows.invoke_model
        def hold(*args):
            started.set()
            finish.wait(2)
            return original(*args)
        with patch.object(flows,"invoke_model",hold):
            job=self.run_flow()
            self.assertTrue(started.wait(2))
            r=self.api("flow_get",**job)
            self.api("flow_control",**job,version=r["version"],action="pause")
            finish.set()
            for _ in range(100):
                if self.d.flows.idle(job["tid"]):
                    break
                time.sleep(.01)
        r=self.wait(job)
        self.assertEqual(r["state"],"paused")
        self.assertEqual(r["nodes"][0]["state"],"review")
        self.api("flow_control",**job,version=r["version"],action="resume")
        self.api("stop",**job)
        self.assertEqual(self.wait(job)["state"],"cancelled")

    def test_restart_no_silent_reissue(self):
        job=self.run_flow()
        r=self.wait(job)
        with self.d.lock:
            raw=self.d.flows.get(job["tid"])
            raw["state"]="running"
            raw["nodes"][0]["state"]="checking"
            self.d.flows.save(raw,"模拟掉线")
        self.d.close()
        with patch.object(flows,"invoke_model") as cb:
            self.d=Desk(self.opts,self.root)
            rr=self.wait(job)
            self.assertEqual(rr["state"],"interrupted")
            cb.assert_not_called()
        self.api("flow_control",**job,version=rr["version"],action="resume")
        self.assertEqual(self.wait(job)["state"],"delivered")

    def test_shared_notes_and_conflict(self):
        version=self.api("journal_write",kind="memory",value='[{"text":"共同决策"}]',version="0")["version"]
        self.assertEqual(version,1)
        with self.assertRaises(FileInputError):
            self.api("journal_write",kind="memory",value="[]",version="0")
        self.d.close()
        self.d=Desk(self.opts,self.root)
        self.assertEqual(self.api("journal")["items"]["memory"]["value"][0]["text"],"共同决策")

    def test_schedule_runs_once_and_waits_for_approval(self):
        self.api("schedule_create",due=str(time.time()+30),mode="mock",model="sol",text="定时测试",
                 interval="3600",rounds="2",chain="1",collaboration="1")
        with self.d.lock, self.d.db:
            self.d.db.execute("UPDATE hf_schedules SET due=0")
        self.d.journal.tick()
        self.d.journal.tick()
        row=self.api("schedule_list")["items"][0]
        self.assertEqual(row["completed"],1)
        with self.d.lock, self.d.db:
            self.d.db.execute("UPDATE hf_schedules SET due=0")
        self.d.journal.tick()
        self.assertEqual(self.api("schedule_list")["items"][0]["state"],"blocked")
        self.assertEqual(len(self.api("flow_list")["runs"]),1)
        with self.assertRaises(FileInputError):
            self.api("schedule_create",due=str(time.time()+20),mode="hybrid",model="sol",text="未授权")

    def test_tool_and_project_boundaries(self):
        for cmd in ("ls ../","cat .env","python x.py","git push","pwd;whoami","cat ../outside.txt"):
            with self.assertRaises((FileInputError,OSError)):
                self.api("console",cmd=cmd)
        (self.root/"a.py").write_text("x=1\n",encoding="utf8")
        self.assertIn("通过",self.api("console",cmd="check a.py")["text"])
        self.assertIn("a.py",self.api("console",cmd="ls")["text"])
        with self.assertRaises(FileInputError):
            self.api("tool_discover",id="mcp:hybrid",confirm="1")

    def test_provider_and_unknown_amount(self):
        router=HybridRouter(self.opts)
        model=router.pick_model(profile="experiment",tier="T2")
        self.assertEqual(output_capacity(replace(model,spec=replace(model.spec,output=57431))),57431)
        with patch("hybrid_agent.graph.run_execution_crew",side_effect=RuntimeError("HTTP 429")) as mock:
            room=self.api("send",text="测试上游限流")["room"]
            for _ in range(120):
                if room not in self.d.running:
                    break
                time.sleep(.02)
            self.assertIn("模型服务拒绝",self.d.detail(room)[0]["reply"])
            mock.assert_called_once()

    def test_queue_survives_restart(self):
        ids=[self.api("send",source="mcp",text=f"队列测试 {i}")["room"] for i in range(3)]
        self.d.close()
        self.d=Desk(self.opts,self.root)
        rows=self.api("inbox")["items"]
        self.assertEqual([r["room"] for r in rows],ids)
        self.assertEqual(len(self.api("inbox",after=rows[0]["seq"])["items"]),2)

    def test_persistent_codex_cli_never_receives_other_room_id(self):
        called=[]
        def fake(prompt,ctx,cancel,timeout):
            called.append(ctx.get("session"))
            ctx["session"]="11111111-1111-1111-1111-111111111111"
            return json.dumps(dict(answer="测试",summary="摘要",recommended_actions=["ok"],confidence=.91)),{"input_tokens":5,"output_tokens":5}
        def ask(room=""):
            job=self.api("send",text="持续会话测试",room=room,mode="hybrid",engine="codex",allow_cli="1",effort="medium",persistent="1")
            for _ in range(200):
                if job["room"] not in self.d.running:
                    break
                time.sleep(.02)
            t=self.api("detail",room=job["room"])["turns"][-1]
            self.assertTrue(t["persistent"])
            self.api("approve",room=job["room"],tid=t["id"],version=t["version"])
            for _ in range(200):
                if job["room"] not in self.d.running:
                    break
                time.sleep(.02)
            return job["room"]
        with patch.object(direct,"codex_path",return_value="dummy"),patch.object(direct,"run_codex",fake):
            first=ask()
            ask(first)
            ask()
        self.assertEqual(called,[None,"11111111-1111-1111-1111-111111111111",None])

    def test_protocol_and_legacy_settings(self):
        self.d.preferences.save_prefs({"budget":.30,"profile":"creative"})
        self.d.preferences.db.commit()
        self.d.close()
        self.d=Desk(self.opts,self.root)
        self.assertNotIn("budget",self.d.preferences.prefs())
        self.assertEqual(self.d.preferences.prefs()["profile"],"creative")
        with self.assertRaises(FileInputError):
            self.run_flow(mode="hybrid")
        r=self.wait(self.run_flow(review_policy="antigravity"))
        self.assertEqual(r["state"],"external")
        self.assertEqual(r["nodes"][0]["reviewer"],"Antigravity")
        self.assertEqual(len(r["nodes"][0]["history"]),1)


    def test_edited_dependencies_reject_cycles(self):
        steps=json.dumps([dict(task="A"),dict(task="B",after=[0])])
        job=self.run_flow(steps=steps)
        r=self.wait(job)
        with self.assertRaises(FileInputError):
            self.api("flow_control",**job,version=r["version"],action="reassign",node=0,after="[1]")
        self.assertEqual(self.wait(job)["version"],r["version"])
        self.api("flow_control",**job,version=r["version"],action="reassign",node=1,after="[]")
        self.assertEqual(self.wait(job)["nodes"][1]["after"],[])

    def test_two_rejections_do_not_use_codex_fallback(self):
        job=self.run_flow("fable")
        for _ in range(2):
            r=self.wait(job)
            self.api("flow_review",**job,source="mcp",version=r["version"],node=0,result="revise",reviewer="Codex",comments="需要修订")
        r=self.wait(job)
        self.assertEqual(r["state"],"attention")
        self.assertEqual([x["role"] for x in r["nodes"][0]["history"]],["execute","review"]*2)

    def test_provider_output_discovery(self):
        r=HybridRouter(self.opts).pick_model(profile="experiment",tier="T2")
        r=replace(r,spec=replace(r.spec,model="anthropic/test-v9",output=None),api_key="fake",base_url="https://mock.invalid")
        with patch("hybrid_agent.capabilities.httpx.get") as get:
            get.return_value.status_code=200
            get.return_value.json.return_value={"max_output_tokens":71321}
            self.assertEqual(output_capacity(r),71321)
            get.assert_called_once()
