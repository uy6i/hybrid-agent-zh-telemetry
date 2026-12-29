"""Exercise the real flow controller with an offline model failure."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"]="1"
from starlette.datastructures import FormData
from hybrid_agent.config import Settings
from hybrid_agent.web import Desk
from hybrid_agent.file_input import FileInputError
from hybrid_agent import flows
from hybrid_agent.workbench import text_page


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.opts=Settings(execution_mode="mock",checkpoint_db_path=self.root/"test.sqlite",
                           audit_log_path=self.root/"test.jsonl",require_human_approval=True)
        self.d=Desk(self.opts,self.root)
        self.addCleanup(lambda:self.d.close())

    def ask(self,op,**data):
        return self.d.handle(FormData({"op":op,"source":"mcp",**data}))

    def wait(self,ref):
        for _ in range(260):
            r=self.ask("flow_get",**ref)
            if r["state"]!="running":
                return r
            time.sleep(.025)
        self.fail("job did not settle")

    def start(self,model="sol",**kw):
        return self.ask("send",text="核对原始表格并说明结果",collaboration="1",model=model,**kw)

    def test_reading_pages_are_lossless(self):
        for text in ("", "行\r\n"*5000, "😀"*10201, ("第一段\n\n"+"长"*1800+"\n")*12):
            count=text_page(text,0)["count"]
            parts=[text_page(text,i)["text"] for i in range(count)]
            self.assertEqual("".join(parts),text)
            self.assertLessEqual(max(map(len,parts)),3400)
            with self.assertRaises(FileInputError):
                text_page(text,count)

    def test_reader_is_scoped_small_and_does_not_touch_delivery(self):
        question="需要核对的目标\n"+"长文本材料"*18000
        job=self.ask("send",text=question,collaboration="1",model="fable")
        run=self.wait(job)
        comments="核对意见\n\n"*2000
        self.ask("flow_review",**job,version=run["version"],source="mcp",node=0,
                 result="pass",comments=comments,reviewer="Codex")
        summary="保留全部格式\n\n"*4000
        self.ask("flow_summary",**job,version=self.wait(job)["version"],text=summary)
        version=str(self.wait(job)["version"])
        detail=self.ask("detail",source="web",view="reading",room=job["room"])
        self.assertLess(len(flows.packed(detail)),10000)
        turn=detail["turns"][0]
        self.assertEqual(turn["task_length"],len(question))
        self.assertEqual(turn["reply_length"],len(summary.strip()))
        row=next(r for r in turn["workflow"]["monitor"]["rows"] if r["role"]=="review")
        read=dict(**job,field="item",source="web",version=version,seq=str(row["seq"]))
        first=self.ask("read_text",**read)
        self.assertEqual("".join(self.ask("read_text",**read,page=str(i))["text"] for i in range(first["count"])),comments.strip())
        for change in ({"room":"missing"},{"version":"0"},{"seq":"-1"},{"source":"mcp"},{"field":"refs"}):
            with self.assertRaises(FileInputError):
                self.ask("read_text",**(read|change))
        self.assertEqual(self.ask("read_text",**(read|{"field":"reply","whole":"1"}))["text"],summary.strip())
        self.assertEqual(self.ask("detail",room=job["room"])["turns"][0]["task"],question)
        self.assertEqual(str(self.wait(job)["version"]),version)
        second=self.start("sol",room=job["room"])
        self.wait(second)
        current=self.ask("detail",source="web",view="reading",room=job["room"])["turns"]
        self.assertTrue(current[0]["index_only"])
        self.assertFalse("reply" in current[0])
        self.assertEqual(current[1]["id"],second["tid"])
        self.assertEqual(self.ask("detail",**job,source="web",view="turn")["turns"][0]["reply"],summary.strip())
        self.assertEqual(self.ask("detail",**job,source="web",view="reading")["turns"][0]["workflow"]["id"],job["tid"])

    def test_failed_routes_and_user_control(self):
        with patch.dict(os.environ,OPENAI_API_KEY="local-example",ANTHROPIC_API_KEY="local-example"), \
             patch.object(flows,"invoke_model",side_effect=RuntimeError("Do not echo this")) as calls:
            ref=self.start(mode="hybrid",confirm_cost="确认真实调用")
            r=self.wait(ref)
            self.assertFalse(r["monitor"]["all_tiers_failed"])
            for key in ("opus55","fable"):
                self.ask("flow_control",**ref,version=r["version"],action="reassign",
                         model=key,node=0,confirm_cost="确认真实调用")
                r=self.wait(ref)
            self.assertTrue(r["monitor"]["all_tiers_failed"])
            self.assertTrue(r["monitor"]["ask_user"])
            self.assertEqual([(x["tier"],x["status"]) for x in r["monitor"]["rows"]],
                             [("T1","failed"),("T2","failed"),("T3","failed")])
            self.assertNotIn("Do not echo this",str(r))
            self.assertEqual(r["summary"],"")
            def blocked_local():
                with self.assertRaises(FileInputError):
                    self.ask("flow_local",**ref,version=r["version"],stage="working",task="核对",text="开始执行")
            def no_resume():
                with self.assertRaises(FileInputError):
                    self.ask("flow_control",**ref,version=r["version"],action="resume",confirm_cost="确认真实调用")
            no_resume()
            blocked_local()
            with self.assertRaises(FileInputError):
                self.ask("flow_choice",**ref,version=r["version"],choice="codex")
            old=r["version"]
            self.ask("flow_choice",**ref,version=old,source="web",choice="wait")
            r=self.wait(ref)
            self.assertFalse(r["monitor"]["ask_user"])
            self.assertEqual(r["monitor"]["choice"]["value"],"wait")
            no_resume()
            blocked_local()
            with self.assertRaises(FileInputError):
                self.ask("flow_choice",**ref,version=old,source="web",choice="codex")
            self.ask("flow_choice",**ref,version=r["version"],choice="codex",confirmed="user")
            r=self.wait(ref)
            self.ask("flow_local",**ref,version=r["version"],stage="done",task="本机复算",text="只核对本机表格",context_percent="27.6")
            r=self.wait(ref)
            self.assertEqual(r["monitor"]["rows"][-1]["context_percent"],27.6)
            self.assertEqual(r["state"],"blocked")
            self.assertEqual(r["summary"],"")
            self.assertEqual(calls.call_count,3)
            self.d.flows.cache.clear()
            self.assertEqual(self.wait(ref)["monitor"],r["monitor"])

    def test_legacy_reviewed_text_is_delivered_without_forging_user_approval(self):
        ref=self.start()
        r=self.wait(ref)
        self.ask("flow_summary",**ref,version=r["version"],text="之前的总结")
        original=self.d.flows.get(ref["tid"])
        original["state"]="pending"
        self.d.flows.save(original,"等待人工验收")
        version=original["version"]
        self.d.flows.cache.clear()
        r=self.wait(ref)
        self.assertEqual((r["state"],r["version"]),("delivered",version))
        self.assertFalse(any(e["event"]=="人工验收完成" for e in r["events"]))
        self.assertEqual(self.ask("list")["rooms"][0]["status"],"done")
        self.assertEqual(self.ask("send",room=ref["room"],text="直接再问")["room"],ref["room"])

    def test_panel_receipt_expires_and_never_mutates(self):
        ref=self.start()
        r=self.wait(ref)
        self.assertFalse(r["panel"]["current"])
        self.ask("flow_visible",**ref,version=str(r["version"]),source="web",pane="team",following="1")
        now=self.wait(ref)
        self.assertTrue(now["panel"]["current"])
        self.assertEqual(now["version"],r["version"])
        self.assertEqual(r["events"],now["events"])
        with patch("hybrid_agent.flows.time.monotonic",return_value=time.monotonic()+25):
            self.assertFalse(self.ask("flow_get",**ref)["panel"]["recent"])
        self.assertEqual([(x["model"],x["role"]) for x in r["monitor"]["rows"]],
                         [("sol","execute"),("opus","review")])
        self.assertTrue(all(x["text"] and x["estimate"]>0 for x in r["monitor"]["rows"]))
        self.assertEqual(sum(x["incoming"]+x["outgoing"] for x in r["monitor"]["rows"]),
                         r["incoming"]+r["outgoing"])

    def test_codex_verdict_and_summary_are_distinct(self):
        ref=self.start(model="fable")
        r=self.wait(ref)
        self.assertEqual(len(r["monitor"]["rows"]),1)
        for result in ("revise","pass"):
            self.ask("flow_review",**ref,version=r["version"],node=0,reviewer="Codex",
                     result=result,comments="补充依据" if result=="revise" else "证据齐全")
            r=self.wait(ref)
        self.ask("flow_summary",**ref,version=r["version"],text="汇总本轮结果")
        r=self.wait(ref)
        self.assertEqual([x["role"] for x in r["monitor"]["rows"]],["execute","review","execute","review","summary"])
        self.assertEqual([x["text"] for x in r["monitor"]["rows"] if x["tier"]=="Codex"],
                         ["补充依据","证据齐全","汇总本轮结果"])
        self.assertEqual(r["state"],"delivered")
