"""Offline replays. No accounts, project data, model endpoints or timers required."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from starlette.datastructures import FormData
from hybrid_agent import direct, handoff, planner
from hybrid_agent.config import Settings
from hybrid_agent.crews import execution_crew
from hybrid_agent.streaming import StreamReader, Limits
from hybrid_agent.telemetry import read_usage
from hybrid_agent.web import Desk


class ContextTests(unittest.TestCase):
    def test_native_caching_and_cumulative_stream(self):
        usage = dict(input_tokens=13, cache_read_input_tokens=510, cache_creation_input_tokens=130)
        stream = StreamReader(True, Limits(2,2,2), time.monotonic, None, None)
        stream.packet("data: " + json.dumps(dict(type="message_start", message={"usage":usage})))
        stream.packet("data: " + json.dumps(dict(usage=dict(**usage,output_tokens=19))))
        stream.packet("data: " + json.dumps(dict(usage=dict(output_tokens=21))))
        self.assertEqual(read_usage(stream.usage, "", "", len),(653,21,"平台上报"))
        self.assertEqual(read_usage(dict(input_tokens=0, cache_read_input_tokens=80, output_tokens=2),
                                    "x", "y", len),(80,2,"平台上报"))
        for usage in (dict(prompt_tokens=653,completion_tokens=21,cached_prompt_tokens=510,
                           cache_creation_tokens=130,prompt_tokens_details=dict(cached_tokens=510)),
                      dict(prompt_tokens=653,completion_tokens=21,cache_read_input_tokens=510)):
            self.assertEqual(read_usage(usage,"","",len),(653,21,"平台上报"))

    def test_boundary_and_unknown(self):
        self.assertEqual([handoff.action(n,100) for n in (64,65,75,80)],
                         ["normal","prepare","prioritize_handoff","handoff_first"])
        self.assertIsNone(handoff.measure("x",0,3,2,"test")["percent"])
        self.assertIsNone(handoff.measure("x",100,None,None,"test")["remaining_tokens"])
        raw, pack = handoff.collect([("原任务", "材料"*2400, {}, False, None)], "full")
        render = lambda refs, _: "新问题"+refs
        size = handoff.estimate_tokens(render(raw,[]))
        _, below, _ = handoff.prepare("x",10000,7999-size,render,raw,pack)
        self.assertTrue(below["handoff"])
        self.assertFalse(below["needs_room"])
        text, at, _ = handoff.prepare("x",10000,8000-size,render,raw,pack)
        self.assertTrue(at["handoff"])
        self.assertTrue(at["needs_room"])
        self.assertIn("原文摘录",text)
        self.assertIn("新问题",text)
        self.assertLess(at["projected_percent"],80)
        self.assertEqual(at["before_percent"],80)

    def test_history_scope_and_anchor(self):
        items = [(str(i),"可用",{},False,"更早授权的背景" if i == 0 else None) for i in range(9)]
        for policy,expected in [("off",0),("compact",1),("balanced",5),("full",1)]:
            history, pack = handoff.collect(items,policy)
            self.assertEqual(pack.get("count",0),expected)
            self.assertEqual("更早授权的背景" in history,policy=="full")
            self.assertEqual("更早授权的背景" in pack.get("brief",""),policy=="full")
        fresh, info, _ = handoff.prepare("sol",2000,100,lambda ref, _: "新任务"+ref, "附件"*1300)
        self.assertFalse(info["handoff"])
        self.assertTrue(info["pending"])
        self.assertEqual(fresh, "新任务"+"附件"*1300)


class DeskHandoffTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.settings=Settings(execution_mode="mock", require_human_approval=False,
            openai_api_key="offline-local",anthropic_api_key="offline-local",
            openai_base_url="http://127.0.0.1:1",anthropic_base_url="http://127.0.0.1:1",
            checkpoint_db_path=self.root/"db.sqlite",audit_log_path=self.root/"audit.jsonl")
        self.d=Desk(self.settings,self.root)
        self.addCleanup(lambda:self.d.close())
        self.prompts=[]
        self.large="首条原文"+"正文"*2500+"末条原文"
        self.high=True
        mock=patch.object(direct,"stream_text",side_effect=self.fake)
        mock.start()
        self.addCleanup(mock.stop)

    def fake(self,prompt,model,*args):
        self.prompts.append((model.spec.key,prompt))
        usage=dict(input_tokens=70,output_tokens=30)
        if "任务规划员" in prompt:
            data,_=planner.local_outline("检验输入")
        elif "独立审查员" in prompt:
            data=dict(result="pass",comments="审查完整通过")
        else:
            data=dict(answer="新的完整结果",summary="新的阶段摘要",confidence=.98,recommended_actions=["核对"])
            if len(self.prompts)==1:
                data.update(answer=self.large,summary="保留进度",key_findings=["已验证第七项"],
                            open_questions=["待核对第八项"])
                if self.high:
                    usage.update(cache_read_input_tokens=759900,cache_creation_input_tokens=40000)
        return json.dumps(data,ensure_ascii=False),usage

    def send(self,text="本轮核对",room="",**params):
        data=dict(op="send",mode="hybrid",source="mcp",text=text,model="fable",
                  room=room,engine="stream",history_mode="full",confirm_cost="确认真实调用")
        data.update(params)
        ref=self.d.handle(FormData(data))
        for _ in range(600):
            if self.d.flows_id(ref["tid"]):
                if self.d.flows.get(ref["tid"])["state"]!="running":
                    break
            elif ref["room"] not in self.d.running:
                break
            time.sleep(.01)
        else:
            self.fail("timed out")
        view=self.d.detail(ref["room"])[-1]
        self.assertEqual(view["status"],"done",view["reply"][:100])
        return ref["room"],view

    def test_at_eighty_then_restart_then_same_room(self):
        room,first=self.send("先验证第七项")
        self.assertEqual(first["context_percent"],80)
        self.assertEqual(first["context_usage"]["remaining_tokens"],200000)
        self.assertTrue(first["context_usage"]["pending"])
        self.assertEqual(len(self.prompts),1)
        self.d.close()
        self.d=Desk(self.settings,self.root)
        (self.root/"evidence.md").write_text("本轮证据必须保留",encoding="utf8")
        again,second=self.send(room=room,text="继续第八项",refs="evidence.md",instructions="只检查新增材料")
        self.assertEqual(room,again)
        self.assertTrue(second["context_usage"]["handoff"])
        self.assertEqual(second["agent_contexts"][0]["model"],"fable")
        for message in ["先验证第七项","继续第八项","已验证第七项","待核对第八项","本轮证据必须保留","只检查新增材料"]:
            self.assertIn(message,self.prompts[1][1])
        self.assertNotIn("正文"*500,self.prompts[1][1])
        _,third=self.send(room=room,text="继续核对第九项")
        self.assertIn("已验证第七项",self.prompts[2][1])
        self.assertNotIn("正文"*500,self.prompts[2][1])
        self.assertNotIn("正文"*500,self.d.snapshot(second["id"]).values["file_context"])
        self.assertFalse(third["context_usage"]["handoff"])
        self.assertEqual(len(self.prompts),3)
        self.assertEqual(len(self.d.rooms()),1)
        self.assertEqual(len(self.d.detail(room)),3)
        self.assertEqual(self.d.detail(room)[0]["reply"],self.large)
        self.assertEqual([model for model,_ in self.prompts],["fable"]*3)

    def test_crew_windows_are_independent_of_combined_usage(self):
        # 55% + 45% is two requests. No 100% handoff should be scheduled.
        def client(tokens):
            stats = SimpleNamespace(prompt_tokens=tokens-250,completion_tokens=250,successful_requests=1)
            return SimpleNamespace(get_token_usage_summary=lambda:stats)
        def kickoff():
            result=dict(answer="验证完成",summary="进度",confidence=.96,recommended_actions=["复核"])
            return SimpleNamespace(pydantic=None,raw=json.dumps(result),
                                   token_usage=dict(prompt_tokens=999500,completion_tokens=500))
        crew = SimpleNamespace(Agent=SimpleNamespace, Task=SimpleNamespace,
                    Crew=lambda **_:SimpleNamespace(kickoff=kickoff),Process=SimpleNamespace(sequential="seq"))
        with patch.dict("sys.modules",{"crewai":crew}),patch.object(execution_crew,"build_llm",
                                      side_effect=[client(550000),client(450000)]):
            _,row=self.send(engine="crew")
        self.assertEqual(row["tokens"],1000000)
        self.assertEqual(row["context_percent"],55)
        self.assertEqual([w["percent"] for w in row["agent_contexts"]],[55,45])
        self.assertFalse(row["context_usage"]["pending"])
        self.assertEqual(row["meter"]["used"],550000)

    def test_disabled_history_and_other_rooms(self):
        room,_=self.send()
        _,second=self.send(room=room,history_mode="off")
        self.assertFalse(second["context_usage"]["handoff"])
        self.send()
        for _,prompt in self.prompts[1:]:
            self.assertNotIn("保留进度",prompt)
            self.assertNotIn("首条原文",prompt)

    def test_forecast_uses_request_not_cumulative_spend(self):
        self.high=False
        self.large="全文甲"*210000
        room,first=self.send()
        self.assertFalse(first["context_usage"]["pending"])
        child,second=self.send(room=room,text="本轮任务保留")
        self.assertNotEqual(child,room)
        self.assertEqual(second["context_usage"]["continued_from"],room)
        meter=second["context_usage"]
        self.assertGreater(meter["before_percent"],80)
        self.assertLess(meter["projected_percent"],80)
        self.assertTrue(meter["handoff"])
        self.assertIn("保留进度",self.prompts[1][1])
        self.assertNotIn("全文甲",self.prompts[1][1])
        self.assertEqual(second["tokens"],100)
        self.assertEqual(self.d.detail(room)[0]["reply"],self.large)
        self.assertEqual(len(self.d.detail(room)),1)
        self.assertEqual(len(self.d.detail(child)),1)
        self.d.close()
        self.d=Desk(self.settings,self.root)
        old=self.d.handle(FormData(dict(op="detail",room=room,view="mcp_turn",source="mcp")))
        self.assertEqual(old["continuation_room"],child)
        new=self.d.handle(FormData(dict(op="detail",room=child,view="reading",source="web")))
        self.assertEqual(new["branch"]["continued_from"],room)
        self.assertEqual(new["branch"]["anchor"],first["id"])
        self.assertNotIn("全文甲",str(new))
        from hybrid_agent.file_input import FileInputError
        with self.assertRaisesRegex(FileInputError,"接续"):
            self.send(room=room,text="本轮任务保留")
        self.assertEqual(len(self.prompts),2)
        again,third=self.send(room=child,text="在接续结果上再核对")
        self.assertEqual(again,child)
        self.assertEqual(len(self.d.rooms()),2)
        self.assertIn("已验证第七项",self.prompts[-1][1])
        self.assertNotIn("全文甲",self.prompts[-1][1])

    def test_old_history_is_reduced_first_and_latest_is_verbatim(self):
        self.high=False
        self.large="需要先整理的记录"*78000
        room,_=self.send()
        again,_=self.send(room=room,text="先只看本轮",history_mode="off")
        self.assertEqual(room,again)
        after,row=self.send(room=room,text="依据前面两轮核对")
        self.assertEqual(after,room)
        self.assertEqual(row["context_usage"]["compacted"],["earlier"])
        self.assertIn("新的完整结果",self.prompts[-1][1])
        self.assertIn("已验证第七项",self.prompts[-1][1])
        self.assertNotIn("需要先整理的记录",self.prompts[-1][1])
        self.assertEqual(len(self.d.rooms()),1)

    def test_oversize_new_input_never_creates_or_sends(self):
        from hybrid_agent.file_input import FileInputError
        with self.assertRaisesRegex(FileInputError,"未发出"):
            self.send(text="大"*900000)
        self.assertFalse(self.prompts)
        self.assertFalse(self.d.rooms())

    def test_flow_continues_only_before_new_run(self):
        self.high=False
        self.large="旧原文"*210000
        room,first=self.send()
        child,view=self.send(room=room,engine="crew",model="opus",auto_plan="1")
        self.assertNotEqual(child,room)
        self.assertEqual(view["workflow"]["room"],child)
        self.assertEqual(len(self.prompts),8)
        self.assertEqual(len(self.d.rooms()),2)
        self.assertEqual(len(self.d.detail(child)),1)
        for _,prompt in self.prompts[1:]:
            self.assertIn("已验证第七项",prompt)
            self.assertNotIn("旧原文",prompt)
        self.assertEqual(self.d.detail(room)[0]["id"],first["id"])

    def test_planner_and_reviews_do_not_reuse_raw_history(self):
        room,_=self.send()
        again,view=self.send(room=room,engine="crew",model="opus",auto_plan="1")
        self.assertEqual(again,room)
        rows=view["workflow"]["monitor"]["rows"]
        self.assertEqual(len(self.prompts),len(rows)+1)
        self.assertEqual(len(rows),7)
        for row in rows:
            self.assertTrue(row["context_usage"]["handoff"])
            self.assertEqual(row["context_usage"]["model"],row["model"])
            self.assertEqual(row["context_usage"]["used_tokens"],100)
        for _,prompt in self.prompts[1:]:
            self.assertIn("保留进度",prompt)
            self.assertNotIn("首条原文",prompt)
            if "独立审查员" in prompt:
                self.assertIn("待审稿：\n新的完整结果",prompt)
        self.assertEqual(view["tokens"],700)
        self.assertEqual(len(view["agent_contexts"]),7)
        self.assertEqual(self.d.detail(room)[0]["reply"],self.large)
        self.assertNotIn("history_pack",json.dumps(view))

    def test_large_dependency_shortens_only_for_next_executor(self):
        self.high=False
        self.large="原样保留"*168000
        _,view=self.send(engine="crew",source="web",model="sol",collaboration="1",
            steps=json.dumps([dict(task="取样",model="sol"),dict(task="整理",model="opus",after=[0])]))
        self.assertEqual(len(self.prompts),4)
        self.assertIn(self.large,self.prompts[1][1])
        self.assertNotIn("原样保留",self.prompts[2][1])
        self.assertIn("已验证第七项",self.prompts[2][1])
        self.assertIn("待审稿：\n新的完整结果",self.prompts[3][1])
        rows=view["workflow"]["monitor"]["rows"]
        self.assertEqual(rows[2]["context_usage"]["compacted"],["dependencies"])
        self.assertEqual(rows[0]["text_length"],len(self.large))
        run=self.d.handle(FormData(dict(op="flow_get",room=view["workflow"]["room"],tid=view["id"])))
        self.assertEqual(run["monitor"]["rows"][0]["text"],self.large)
        self.assertEqual(view["workflow"]["nodes"][0]["state"],"passed")
