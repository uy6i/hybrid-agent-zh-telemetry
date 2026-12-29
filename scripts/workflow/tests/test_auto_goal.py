from dataclasses import replace as replace_settings
"""No external services. Check dispatch, review, failure and replay evidence."""
import json
import os
import tempfile
import time
import unittest
import threading
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"]="1"
from starlette.datastructures import FormData
from hybrid_agent.web import Desk
from hybrid_agent.config import Settings
from hybrid_agent import flows,planner
from hybrid_agent.file_input import FileInputError
from hybrid_agent.router import HybridRouter


class AutoGoals(unittest.TestCase):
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

    def start(self,**data):
        return self.api("send",**dict({"auto_plan":"1","text":"为大学开放日制定接待方案"},**data))

    def wait(self,job,timeout=15):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            r=self.api("flow_get",**job)
            if r["state"]!="running":
                return r
            time.sleep(.035)
        self.fail("timeout")

    def test_simulated_goal_retry_and_delivery(self):
        job=self.start(simulate_return="1")
        r=self.api("flow_get",**job)
        self.assertEqual(r["nodes"],[])
        t=self.api("detail",room=job["room"])["turns"][-1]
        self.assertTrue(t["automatic_plan"])
        r=self.wait(job)
        self.assertEqual(r["state"],"delivered")
        self.assertIn("模拟流程",r["summary"])
        self.assertEqual(r["nodes"][-1]["after"],[0,1])
        self.assertEqual([n["reviewer"] for n in r["nodes"]],["opus","fable","fable"])
        self.assertEqual([h["role"] for h in r["nodes"][0]["history"]],["execute","review"]*2)
        self.assertEqual([e["seq"] for e in r["events"]],list(range(1,r["version"]+1)))
        self.assertIn("checking",[e["phase"] for e in r["events"]])
        self.assertTrue(any(e["phase"]=="working" and e["revision"]==1 for e in r["events"]))
        self.assertNotIn("refs",r)
        self.assertEqual(self.api("list")["rooms"][0]["status"],"done")
        with self.assertRaises(FileInputError):
            self.api("approve",version=r["version"],**job)
        self.assertEqual(self.api("flow_get",**job)["state"],"delivered")

    def test_legacy_mcp_auto(self):
        job=self.api("send",source="mcp",mode="mock",text="/工作流 修复登录按钮并编写测试")
        self.assertIn("tid",job)
        r=self.wait(job)
        self.assertEqual(r["state"],"delivered")
        self.assertEqual(r["nodes"][-1]["title"],"整合实现与测试")
        self.assertEqual(r["goal"],"修复登录按钮并编写测试")
        self.assertTrue(self.api("inbox")["items"])

    def test_rejection_and_anti_injection(self):
        with patch.object(planner,"propose",return_value=("{bad","交付",65,4,21)),patch.object(flows,"invoke_model") as worker:
            r=self.wait(self.start())
        self.assertEqual((r["state"],r["cost"]),("blocked",21))
        worker.assert_not_called()
        sample,_=planner.local_outline("写演讲稿")
        for field,value in [('after',[1]),('after',[-1]),('tier','T3'),('tool','exec'),('grant','full')]:
            changed=json.loads(json.dumps(sample))
            changed["steps"][0][field]=value
            with self.assertRaises(ValueError):
                planner.assign(HybridRouter(self.opts),changed,'tiered',flows.exact_reviewer)

    def test_provider_transport_offline(self):
        router=HybridRouter(self.opts)
        router.settings=Settings(execution_mode="hybrid")
        plan,_=planner.local_outline("写演讲稿")
        with patch.object(router,'is_available',return_value=(True,'')),patch.object(planner.direct,'stream_text',
                return_value=(json.dumps(plan),dict(input_tokens=10,output_tokens=100))) as request:
            p=planner.propose(router,dict(planning=dict(model="sol"),input="设计应用",refs="测试资料"),threading.Event())
            self.assertIn('设计应用',request.call_args.args[0])
            self.assertIn('测试资料',request.call_args.args[0])
            self.assertEqual(p[2:4],(10,100))
            nodes=planner.assign(router,planner.decode(p[0]),'tiered',flows.exact_reviewer)
            self.assertEqual(nodes[-1]["after"],[0,1])

    def test_no_authorization_no_request(self):
        with patch.object(planner,'propose') as p:
            with self.assertRaises(FileInputError):
                self.start(mode="hybrid")
            with self.assertRaises(FileInputError):
                self.start(steps='[{"task":"伪造"}]')
            p.assert_not_called()

    def test_stop_planning(self):
        job=self.start()
        self.api("stop",**job)
        self.assertEqual(self.wait(job)["state"],"cancelled")
        self.assertFalse(self.api("flow_get",**job)["nodes"])

    def test_pause_during_planning(self):
        event,gate=threading.Event(),threading.Event()
        def paused(*args):
            event.set();gate.wait(2)
            plan,title=planner.local_outline("研究股票")
            return plan,title,100,10,0
        with patch.object(planner,'propose',paused):
            job=self.start();self.assertTrue(event.wait(2))
            r=self.api('flow_get',**job)
            self.api("flow_control",**job,version=r['version'],action="pause")
            gate.set()
            for _ in range(100):
                if self.d.flows.idle(job["tid"]):
                    break
                time.sleep(.025)
        r=self.wait(job)
        self.assertEqual(r["state"],"paused")
        self.assertTrue(r["nodes"] and all(n["state"]=="queued" for n in r["nodes"]))
        self.api("stop",**job)

    def test_branched_simulations(self):
        titles=set()
        for question in ["汇报路演","编写代码","活动策划","调查研究","创作小说","整理表格","润色文章","日常工作"]:
            p,title=planner.local_outline(question)
            self.assertTrue(question in p["steps"][0]["task"])
            titles.add(title)
        self.assertEqual(len(titles),8)


    def test_custom_goal_shape_and_dependencies(self):
        plan,_=planner.local_outline("整理已有资料；对比三种方案；最后给出建议")
        self.assertEqual(len(plan["steps"]),3)
        self.assertEqual(plan["steps"][-1]["after"],[0,1])
        self.assertIn("经济",planner.local_outline("研究修仙世界的经济系统")[1])

    def test_full_live_protocol_with_no_network(self):
        fake=replace_settings(self.opts,execution_mode="hybrid",openai_api_key="not-real",anthropic_api_key="not-real")
        self.d.settings=fake
        responses=[]
        def transport(prompt,model,timeout,emit,cancel):
            if "任务规划员" in prompt:
                out={"steps":[{"title":"取样","task":"收集材料","tier":"T1","after":[]},
                              {"title":"比对","task":"依据材料归纳差异","tier":"T2","after":[0]}],"deliverable":"交付摘要"}
            elif "独立审查员" in prompt:
                out={"result":"pass","comments":"符合要求"}
            else:
                out={"answer":"最终稿" if "独立整合" in prompt else "已经归纳的资料"}
            responses.append((prompt,model.spec.key))
            return json.dumps(out),dict(input_tokens=30,output_tokens=10)
        with patch.object(planner.direct,"stream_text",transport):
            job=self.start(mode="hybrid",confirm_cost="确认真实调用")
            r=self.wait(job)
        self.assertEqual((r["state"],r["summary"]),("delivered","最终稿"))
        self.assertEqual(len(responses),7)
        self.assertIn("已经归纳的资料",responses[3][0])
        self.assertEqual(r["incoming"],210)
        self.assertEqual(r["outgoing"],70)
        self.assertEqual(r["nodes"][-1]["reviewer"],"fable")

    def test_auto_same_request_summaries_for_all_tiers(self):
        self.d.settings=replace_settings(self.opts,execution_mode="hybrid",openai_api_key="placeholder-a",anthropic_api_key="placeholder-b")
        def transport(prompt,model,*args):
            if "任务规划员" in prompt:
                out=dict(steps=[dict(title="整理",task="整理问题",tier="T1",after=[]),
                                dict(title="对比",task="形成对照",tier="T2",after=[0])],deliverable="编写报告")
            elif "独立审查员" in prompt:
                out=dict(result="pass",comments="已核对原文")
            else:
                out=dict(answer="最终报告全文" if "独立整合" in prompt else "执行原文")
            out.update(title="回收成果",summary="本次摘要"+model.spec.key,
                       key_findings=["发现一"],open_questions=["问题一"])
            return json.dumps(out),dict(input_tokens=100,output_tokens=50)
        with patch.object(planner.direct,"stream_text",side_effect=transport) as send:
            ref=self.start(mode="hybrid",confirm_cost="确认真实调用")
            run=self.wait(ref)
            self.assertEqual(run["state"],"delivered")
            self.assertEqual(send.call_count,7)
            self.assertTrue(all("open_questions" in call.args[0] for call in send.call_args_list))
        self.assertEqual(run["summary"],"最终报告全文")
        self.assertEqual(run["final_recap"]["summary"],"本次摘要opus")
        self.assertEqual(run["summary_by"],"opus")
        rows=run["monitor"]["rows"]
        self.assertEqual({row["tier"] for row in rows},{"T1","T2","T3"})
        self.assertEqual(len(rows),7)
        for row in rows:
            self.assertEqual(row["recap"]["summary"],"本次摘要"+row["model"])
