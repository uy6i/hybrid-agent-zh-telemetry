"""Provider boundaries tested without external networks or credentials."""
from dataclasses import replace
import json
import os
import threading
import unittest
from unittest.mock import patch
import httpx

os.environ["PYTHON_DOTENV_DISABLED"]="1"
from hybrid_agent.config import Settings
from hybrid_agent.capabilities import (request_options,parameters,ProviderParameterError,
                                       output_capacity,PROFILES)
from hybrid_agent.router import HybridRouter
from hybrid_agent.direct import stream_text
from hybrid_agent.preferences import models_for
from hybrid_agent.file_input import FileInputError


class EffortTests(unittest.TestCase):
    def setUp(self):
        self.opts=Settings(execution_mode="mock")

    def test_native_payload_each_effort(self):
        tested=0
        for key in ["sol","terra","luna","opus","opus55","fable"]:
            native=key not in ("sol","luna","terra")
            expected=["low","medium","high","xhigh","max"]
            if key in ("luna","terra"):expected.insert(0,"none")
            base=HybridRouter(self.opts).models[key]
            self.assertEqual(list(base.efforts),expected)
            for level in expected:
                r=HybridRouter(request_options(self.opts,level,None,key))
                # Keep previous T1 models covered with a test-only injection.
                r.models[key]=replace(r.models[key],enabled=True)
                resolved=r.pick_model(profile="experiment",tier=base.tier,forced_model=key)
                resolved=replace(resolved,api_key="offline",base_url="https://mock.invalid/v1")
                def transport(req):
                    data=json.loads(req.content)
                    self.assertEqual(data["model"],base.model.split("/",1)[1])
                    self.assertNotIn("temperature",data)
                    if native:
                        self.assertEqual(req.url.path,"/v1/messages")
                        self.assertEqual(data["max_tokens"],128000)
                        self.assertEqual(data["output_config"],{"effort":level})
                        self.assertNotIn("reasoning_effort",data)
                        body={"content":[{"type":"thinking","thinking":"ignore"},{"type":"text","text":"OK"}]}
                    else:
                        self.assertEqual(req.url.path,"/v1/chat/completions")
                        self.assertEqual(data["reasoning_effort"],level)
                        self.assertEqual(data["max_completion_tokens"],128000)
                        self.assertNotIn("max_tokens",data)
                        body={"choices":[{"message":{"content":"OK"}}]}
                    return httpx.Response(200,json=body)
                with patch("hybrid_agent.capabilities.httpx.get",side_effect=AssertionError("not needed")):
                    text,_=stream_text("hello",resolved,5,None,threading.Event(),transport=httpx.MockTransport(transport))
                self.assertEqual(text,"OK")
                self.assertEqual(base.effort_outputs[level],128000)
                tested+=1
        self.assertEqual(tested,32)

    def test_each_configured_level_has_output(self):
        rows=HybridRouter(self.opts).summary_table()
        self.assertEqual(len(rows),9)
        for row in rows:
            self.assertTrue(row["efforts"])
            self.assertEqual(row["effort_outputs"],dict.fromkeys(row["efforts"],65536 if row["provider"]=="gemini" else 128000))
            self.assertEqual(row["enabled"],row["key"] in ("sol","opus","opus55","fable"))

    def test_manual_limits_and_no_silent_clamping(self):
        r=HybridRouter(request_options(self.opts,"high","12288","opus"))
        self.assertEqual(parameters(r.pick_model(profile="experiment",tier="T2",forced_model="opus")),
                         {"max_tokens":12288,"output_config":{"effort":"high"}})
        self.assertEqual(parameters(r.pick_model(profile="experiment",tier="T3"))["max_tokens"],128000)
        for effort,out,key in [("none",None,"opus"),("ultra",None,"fable"),("low",128001,"luna"),
                               ("low",-1,"opus55"),("high","0","luna"),("high","2.4","fable")]:
            with self.assertRaises(ProviderParameterError):
                HybridRouter(request_options(self.opts,effort,out,key))

    def test_saved_connection_and_per_level_outputs(self):
        model=dict(id="claude-opus-5-6",tier="T2",window=1000000,price_in=0,price_out=0,
                   effort="high",effort_outputs={"high":64000})
        def read():
            return models_for({"models":json.dumps([model]),"protocol":"anthropic"})
        settings=replace(self.opts,web_provider=dict(protocol="anthropic",url="https://mock.invalid",models=read()))
        r=HybridRouter(settings).pick_model(profile="experiment",tier="T2")
        self.assertEqual(parameters(r),dict(output_config={"effort":"high"},max_tokens=64000))
        r=HybridRouter(request_options(settings,"max")).pick_model(profile="experiment",tier="T2")
        self.assertEqual(output_capacity(r),128000)
        model["effort_outputs"]={"high":128001}
        with self.assertRaises(FileInputError):read()

    def test_unknown_compatible_model_preserves_protocol(self):
        m=dict(id="custom/alpha",tier="T1",window=8192,price_in=1,price_out=1,cliff=0)
        r=HybridRouter(replace(self.opts,web_provider=dict(url="",models=[m],protocol="openai")))
        self.assertEqual(parameters(r.pick_model(profile="experiment",tier="T1")),{})
