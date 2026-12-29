"""No provider credentials or live traffic. Use the production async reader and flow controller."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch
import unittest
from types import SimpleNamespace

os.environ["PYTHON_DOTENV_DISABLED"]="1"
import httpx
from starlette.datastructures import FormData
from hybrid_agent import config, direct, flows, monitor, planner, streaming
from hybrid_agent.crews import execution_crew
from hybrid_agent.file_input import FileInputError
from hybrid_agent.receipts import validate, ReceiptError
from hybrid_agent.router import HybridRouter
from hybrid_agent.web import Desk


class Packets(httpx.AsyncByteStream):
    def __init__(self,steps):
        self.steps=steps
    async def __aiter__(self):
        for step in self.steps:
            if isinstance(step,Exception):
                raise step
            if isinstance(step,float):
                await asyncio.sleep(step)
            elif isinstance(step,str):
                yield (step+"\n\n").encode()
            else:
                yield ("data: "+json.dumps(step)+"\n\n").encode()


class Offline(httpx.AsyncBaseTransport):
    def __init__(self,steps,code=200):
        self.steps=steps
        self.code=code
        self.requests=[]
    async def handle_async_request(self,request):
        self.requests.append(request)
        return httpx.Response(self.code,stream=Packets(self.steps),headers={"content-type":"text/event-stream"})


def token(text):
    return {"delta":{"type":"text_delta","text":text}}


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.opts=config.Settings(execution_mode="hybrid",openai_api_key="fake-sol-test",
                                  anthropic_api_key="fake-claude-test")
        self.router=HybridRouter(self.opts)
        self.opus=self.router.pick_model(profile="experiment",tier="T2",forced_model="opus")

    def play(self,steps,limits=None,code=200):
        transport=Offline(steps,code)
        try:
            return direct.stream_text("模拟测试",self.opus,limits or direct.Limits.configured(self.opts),
                                      None,threading.Event(),transport=transport)
        finally:
            self.assertEqual(len(transport.requests),1)
            self.assertEqual(transport.requests[0].extensions['timeout']['connect'],(limits or direct.Limits.configured(self.opts)).connect)

    def test_end_markers_and_errors_never_become_verdicts(self):
        for steps,expected in [
            ([token('{"result":"pass","comments":"a"}')],"stream_cut"),
            ([token("未完"),httpx.ReadTimeout("test")],"idle_timeout"),
            ([httpx.ConnectTimeout("example")],"connect_timeout"),
            ([httpx.ConnectError("example")],"connect"),
            ([httpx.RemoteProtocolError("example")],"network"),
            ([token("已知"),"data: {invalid"],"protocol"),
            ([token("已知"),{"type":"error","error":{"message":"sensitive data"}}],"upstream_event"),
            ([token("截断"),{"delta":{"stop_reason":"max_tokens"}},{"type":"message_stop"}],"output_limit"),
            ([{"type":"message_stop"}],"empty_text")]:
            with self.subTest(expected=expected):
                with self.assertRaises(ReceiptError) as ctx:self.play(steps)
                self.assertEqual(ctx.exception.kind,expected)
                self.assertNotIn("sensitive data",str(ctx.exception))
        with self.assertRaises(ReceiptError) as http:self.play([],code=502)
        self.assertEqual((http.exception.kind,http.exception.status_code),("http",502))

    def test_wall_deadline_includes_silent_read(self):
        with self.assertRaises(ReceiptError) as ctx:
            self.play([token("保留我"),1.0,{"type":"message_stop"}],direct.Limits(.04,.5,.10))
        self.assertEqual(ctx.exception.kind,"total_timeout")
        self.assertEqual(ctx.exception.text,"保留我")
        self.assertLess(ctx.exception.meta["seconds"],.85)

    def test_long_response_with_heartbeats(self):
        clock=[0.]
        class Long(httpx.SyncByteStream):
            def __iter__(self):
                for n in [15,39,60,88,90.4]:
                    clock[0]=n
                    yield b'data: {"type":"ping"}\n\n'
                clock[0]=94
                yield b'data: {"delta":{"type":"text_delta","text":"OK"}}\n\ndata: {"type":"message_stop"}\n\n'
        model=httpx.MockTransport(lambda r:httpx.Response(200,stream=Long()))
        with patch.object(direct,'time',type("Clock",(),{"monotonic":lambda:clock[0]})):
            text,_=direct.stream_text("x",self.opus,direct.Limits.configured(self.opts),None,None,model)
        self.assertEqual(text,"OK")

    def test_normalize_only_unambiguous_comments(self):
        for value in (["甲","乙"],{"证据":"甲","方法":"乙"}):
            raw="\ufeff"+chr(96)*3+"JSON\n"+json.dumps({"comments":value,"result":"revise"})+"\n"+chr(96)*3
            obj,changed=validate(raw,flows.Verdict,review=True)
            self.assertTrue(changed)
            self.assertEqual(obj.result,"revise")
            self.assertIn("甲",obj.comments)
            self.assertIn("乙",obj.comments)
        for raw in ('{"result":"pass","comments":[]}', '{"result":"pass","comments":" "}',
                    '{"comments":"好"}','{"result":"yes","comments":"好"}',
                    '{"result":"revise","result":"pass","comments":"好"}',
                    '{"result":"pass","comments":{"result":"revise"}}',
                    '外部资料 {"result":"pass","comments":"好"}','{"answer": "x"} {}'):
            with self.assertRaises(ReceiptError):validate(raw,flows.Verdict,review=True)

    def test_redaction(self):
        bad="sk-"+"x"*29
        with self.assertRaises(ReceiptError) as ctx:
            validate('{"result":"pass","comments":"'+bad+'"}',flows.Verdict,review=True)
        self.assertFalse(ctx.exception.capture(bad,{},complete=True).text)
        exc=ReceiptError("stream_cut","断流").capture("prefix private-test-key",{},secret="private-test-key",complete=False)
        self.assertFalse(exc.text)
        self.assertTrue(exc.meta["withheld"])

    def test_old_sol_and_terra_and_dynamic_tier(self):
        run={"state":"blocked","nodes":[dict(index=0,tier="T3",model="fable",task="历史",state="blocked",history=[])],
             "mode":"hybrid","events":[]}
        for k in ("terra","sol","opus","fable"):
            for p in ("working","blocked"):
                run["events"].append({"seq":len(run["events"])+1,"node":0,"phase":p,"event":p,"at":100,"model":k})
        parsed=monitor.trace(run)
        self.assertEqual([a["tier"] for a in parsed["rows"]],["T1","T1","T2","T3"])
        self.assertTrue(parsed["all_tiers_failed"])
        self.router.models["luna"]=replace(self.router.models["luna"],enabled=True)
        raw,title=planner.local_outline("核对收支")
        chosen=planner.assign(self.router,raw,"tiered",flows.exact_reviewer,title)
        self.assertEqual(chosen[0]["model"],"sol")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.opts=config.Settings(execution_mode="mock",openai_api_key="placeholder-a",anthropic_api_key="placeholder-b",
            checkpoint_db_path=self.root/"db.sqlite",audit_log_path=self.root/"audit.jsonl")
        self.d=Desk(self.opts,self.root)
        self.addCleanup(lambda:self.d.close())
    def api(self,op,**data):
        return self.d.handle(FormData(dict({"op":op,"source":"mcp","project":"default"},**data)))
    def start(self,**args):
        return self.api("send",mode="hybrid",text="核对测试",model="sol",confirm_cost="确认真实调用",**args)
    def wait(self,ref):
        for _ in range(400):
            r=self.api("flow_get",**ref)
            if r["state"]!="running":return r
            time.sleep(.01)
        self.fail("did not settle")

    def test_each_revision_owns_its_summary_and_reviewer_reads_original(self):
        calls=[]
        def offline(prompt,model,*args):
            index=len(calls)
            calls.append(prompt)
            fields=dict(title="版本"+str(index),summary="阅读摘要"+str(index),
                        key_findings=["观察"+str(index)],open_questions=["问题"+str(index)])
            if index%2:
                fields.update(result="revise" if index==1 else "pass",comments="审查原文"+str(index))
            else:
                fields["answer"]="执行原文"+str(index)
            return json.dumps(fields),dict(input_tokens=40,output_tokens=30)
        with patch.object(direct,"stream_text",side_effect=offline):
            ref=self.start(collaboration="1")
            run=self.wait(ref)
            self.assertEqual(run["state"],"summary")
            self.assertEqual(len(calls),4)
            self.assertIn("执行原文0",calls[1])
            self.assertIn("执行原文2",calls[3])
            self.assertIn("审查原文1",calls[2])
            self.assertTrue(all("open_questions" in text and "阅读摘要" not in text for text in calls))
            self.assertEqual((run["incoming"],run["outgoing"]),(160,120))
            rows=run["monitor"]["rows"]
            self.assertEqual([r["recap"]["summary"] for r in rows],["阅读摘要"+str(i) for i in range(4)])
            self.assertEqual([r["revision"] for r in rows],[0,0,1,1])
            task=dict(title="总汇报",summary="核查完毕",key_findings=["已有修订"],open_questions=[])
            self.api("flow_summary",**ref,version=run["version"],text="交付全文",recap=json.dumps(task))
            view=self.api("detail",room=ref["room"],source="web",view="reading")["turns"][0]
            self.assertEqual(view["recap"],task)
            self.assertEqual(view["reply"],"交付全文")
            self.assertEqual(view["summary_by"],"Codex")
            self.assertEqual(len(calls),4)
            self.d.flows.cache.clear()
            restored=self.wait(ref)
            self.assertEqual(restored["monitor"]["rows"][3]["recap"]["title"],"版本3")
            self.assertEqual(restored["final_recap"],task)
            self.api("flow_control",**ref,version=restored["version"],action="rerun",node=0,confirm_cost="确认真实调用")
            rerun=self.wait(ref)
            self.assertFalse(rerun.get("final_recap"))
            self.assertEqual(rerun["summary"],"")
            self.assertEqual(rerun["monitor"]["rows"][-1]["recap"]["title"],"版本5")

    def test_bad_reading_fields_never_retry_or_change_verdict(self):
        records=[
            dict(answer="保留回答",title=8,summary=["不能用"],key_findings=34,open_questions=None),
            dict(result="pass",comments="验证完成",summary=None,title="不完整")]
        with patch.object(direct,"stream_text",side_effect=[(json.dumps(r),{}) for r in records]) as send:
            run=self.wait(self.start(collaboration="1"))
            self.assertEqual(send.call_count,2)
        self.assertEqual(run["state"],"summary")
        self.assertEqual([r["text"] for r in run["monitor"]["rows"]],["保留回答","验证完成"])
        self.assertTrue(all(not r.get("recap") for r in run["monitor"]["rows"]))
        with self.assertRaises(ReceiptError):
            validate('{"result":"pass","summary":"摘要不能代替意见"}',flows.Verdict,review=True)

    def test_stream_summary_is_optional_and_keeps_answer(self):
        for extra in ({},dict(summary=None,key_findings=9),dict(title="甲"*22,summary="乙"*230,
                key_findings=["一","二","一",2],open_questions="以后再核对")):
            body=dict(answer="完整回答"*120,confidence=.98,recommended_actions=["核对"],**extra)
            with patch.object(direct,"stream_text",return_value=(json.dumps(body),{})) as send:
                ref=self.start(engine="stream")
                for _ in range(500):
                    if ref["room"] not in self.d.running:break
                    time.sleep(.01)
                t=self.d.detail(ref["room"])[-1]
                self.assertEqual(send.call_count,1)
                self.assertEqual(t["reply"],body["answer"])
                self.assertIn("open_questions",send.call_args.args[0])
            if extra.get("summary"):
                recap=t["recap"]
                self.assertEqual((len(recap["title"]),len(recap["summary"])),(15,200))
                self.assertEqual(recap["key_findings"],["一","二"])
                self.assertEqual(recap["open_questions"],["以后再核对"])
            else:
                self.assertNotIn("recap",t)

    def test_standard_chat_asks_only_the_existing_output_stage_for_recap(self):
        jobs=[]
        def kickoff():
            return SimpleNamespace(raw=json.dumps(dict(title="原模型标题",answer="完整技术内容",summary="简述",
                      key_findings=["发现"],open_questions=["待查"],recommended_actions=["核对"],confidence=.95)),
                                   pydantic=None,token_usage={})
        def build(**fields):
            jobs.extend(fields["tasks"])
            return SimpleNamespace(kickoff=kickoff)
        crew=SimpleNamespace(Agent=SimpleNamespace,Task=SimpleNamespace,Crew=build,Process=SimpleNamespace(sequential="seq"))
        router=HybridRouter(self.opts)
        model=router.pick_model(profile="experiment",tier="T2",forced_model="opus")
        with patch.dict("sys.modules",{"crewai":crew}),patch.object(execution_crew,"build_llm",return_value=object()):
            outcome=execution_crew._run_real_crew("核对",model,"",router,False,True)
        self.assertEqual(len(jobs),2)
        self.assertIn("open_questions", jobs[-1].expected_output)
        self.assertEqual(outcome.artifact.answer,"完整技术内容")
        self.assertEqual(outcome.artifact.open_questions,["待查"])

    def test_paid_bad_verdict_reuses_execution_and_counts_once(self):
        old='{"result":"pass","comments":[null]}'
        values=[('{"answer":"已经完成"}',{"input_tokens":11,"output_tokens":20}),
                (old,{"input_tokens":47,"output_tokens":22}),
                ('{"result":"pass","comments":["甲","乙"]}',{"input_tokens":44,"output_tokens":7})]
        with patch.object(direct,"stream_text",side_effect=values) as mock:
            ref=self.start(collaboration="1")
            r=self.wait(ref)
            self.assertEqual(r["state"],"blocked")
            self.assertIn("T1 sol · 已交稿 · opus 审查受阻",flows.report(r))
            self.assertEqual((r["incoming"],r["outgoing"]),(58,42))
            self.assertEqual(len(r["nodes"][0]["history"]),1)
            self.assertNotIn("drafts",r)
            self.assertNotIn(old,json.dumps(r))
            last=r['monitor']['rows'][-1]
            self.assertEqual(last["failure"]["kind"],"invalid_fields")
            self.assertEqual(last["usage_source"],"平台上报")
            self.assertEqual(last["failure"]["fields"],["comments"])
            seq=last["failure"]["draft_ref"]
            self.d.flows.cache.clear()
            self.assertEqual(self.api("flow_draft",**ref,seq=seq,source="web")["text"],old)
            with self.assertRaises(FileInputError):self.api("flow_draft",**ref,seq=seq)
            with self.assertRaises(FileInputError):self.api("flow_draft",**dict(ref,room="wrong"),seq=seq,source="web")
            self.assertEqual(mock.call_count,2)
            self.api("flow_control",**ref,version=r["version"],action="resume",confirm_cost="确认真实调用")
            r=self.wait(ref)
            self.assertEqual([x.args[1].spec.key for x in mock.call_args_list],["sol","opus","opus"])
            self.assertEqual(r["state"],"summary")
            self.assertEqual((r["incoming"],r["outgoing"]),(102,49))
            self.assertTrue(r["monitor"]["rows"][-1]["normalized"])
            self.assertEqual(self.api("flow_draft",**ref,seq=seq,source="web")["text"],old)

    def test_failed_plan(self):
        with patch.object(direct,"stream_text",return_value=("不是 JSON",{"input_tokens":20,"output_tokens":3})):
            r=self.wait(self.start(auto_plan="1"))
        self.assertEqual((r["state"],len(r["nodes"]),r["incoming"],r["outgoing"]),("blocked",0,20,3))
        self.assertEqual(r["monitor"]["rows"][0]["failure"]["kind"],"invalid_json")

    def test_cut_stream_partial_receipt(self):
        exc=ReceiptError("stream_cut","断流").capture("部分正文",{"input_tokens":14,"output_tokens":4},complete=False)
        with patch.object(direct,"stream_text",side_effect=exc):
            ref=self.start(collaboration="1")
            r=self.wait(ref)
        self.assertEqual(r["nodes"][0]["history"],[])
        row=r["monitor"]["rows"][0]
        self.assertEqual((row["incoming"],row["outgoing"]),(14,4))
        self.assertEqual(self.api("flow_draft",**ref,seq=row["failure"]["draft_ref"],source="web")["text"],"部分正文")

    def test_single_stream_failed_receipt(self):
        with patch.object(direct,"stream_text",return_value=("保留这份正文",{"input_tokens":12,"output_tokens":9})) as transport:
            ref=self.start(engine="stream")
            for _ in range(500):
                if ref["room"] not in self.d.running:break
                time.sleep(.01)
            turn=self.d.detail(ref["room"])[-1]
        self.assertEqual((turn["status"],turn["tokens"],turn["unverified"]),("failed",21,"保留这份正文"))
        self.assertIn("JSON",turn["reply"])
        self.assertEqual(transport.call_count,1)
