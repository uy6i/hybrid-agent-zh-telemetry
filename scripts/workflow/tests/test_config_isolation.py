"""All credentials and HTTP endpoints in these tests are synthetic."""
import os
import unittest
from dataclasses import replace
from unittest.mock import patch
import httpx

os.environ["PYTHON_DOTENV_DISABLED"]="1"
from hybrid_agent import config,direct
from hybrid_agent.router import HybridRouter

class ConfigIsolationTests(unittest.TestCase):
    def setUp(self):
        self.hosts={'ANTHROPIC_BASE_URL':'https://claude.example.invalid',
                    'ANTHROPIC_API_KEY':'project-a',
                    'OPENAI_BASE_URL':'https://text.example.invalid/v1',
                    'OPENAI_API_KEY':'project-b'}
        self.enterContext(patch.object(config,"_PROJECT",self.hosts))
        self.enterContext(patch.dict(os.environ,{
            "ANTHROPIC_BASE_URL":"https://other.example.invalid/anthropic",
            "ANTHROPIC_AUTH_TOKEN":"other-token",
            "OPENAI_BASE_URL":"https://other.example.invalid/v1",
            "OPENAI_API_KEY":"other-openai"},clear=True))
        self.cfg=config.Settings(execution_mode="hybrid")

    def test_project_pairs_win_for_real_wire_format_without_network(self):
        router=HybridRouter(self.cfg)
        for model in ("sol","opus","opus55","fable"):
            resolved=router.pick_model(profile="experiment",tier=router.models[model].tier,forced_model=model)
            def mock(req):
                if model=="sol":
                    self.assertEqual(str(req.url),"https://text.example.invalid/v1/chat/completions")
                    self.assertEqual(req.headers["authorization"],"Bearer project-b")
                    self.assertNotIn("x-api-key",req.headers)
                    return httpx.Response(200,json={"choices":[{"message":{"content":"OK"}}]})
                self.assertEqual(str(req.url),"https://claude.example.invalid/v1/messages")
                self.assertEqual(req.headers["x-api-key"],"project-a")
                self.assertNotIn("authorization",req.headers)
                return httpx.Response(200,json={"content":[{"text":"OK","type":"text"}]})
            self.assertEqual(direct.stream_text("OK",resolved,5,None,None,httpx.MockTransport(mock))[0],"OK")
            self.assertNotIn("project-",repr(resolved))
        self.assertEqual(os.environ["ANTHROPIC_AUTH_TOKEN"],"other-token")
        self.assertNotIn("ANTHROPIC_API_KEY",os.environ)

    def test_incomplete_project_never_borrows_address_or_secret(self):
        del self.hosts["ANTHROPIC_BASE_URL"]
        del self.hosts["OPENAI_API_KEY"]
        r=HybridRouter(self.cfg)
        for key in ("opus55","sol"):
            self.assertFalse(r.is_available(key)[0])
        self.assertEqual(self.cfg.get_env_value("OPENAI_API_KEY"),"")
        self.assertEqual(self.cfg.get_env_value("ANTHROPIC_API_KEY"),"")

    def test_environment_and_legacy_pair_when_no_project_setting(self):
        self.hosts.clear()
        self.assertEqual(self.cfg.connection_pair("OPENAI_BASE_URL","OPENAI_API_KEY"),
                         ("https://other.example.invalid/v1","other-openai"))
        with patch.dict(os.environ,{"CLOUD_LLM_BASE_URL":"https://old.example.invalid","CLOUD_LLM_API_KEY":"old-key"},clear=True):
            self.assertEqual(self.cfg.connection_pair("ANTHROPIC_BASE_URL","ANTHROPIC_API_KEY"),
                             ("https://old.example.invalid","old-key"))

    def test_explicit_web_connection_is_unchanged(self):
        opts=replace(self.cfg,web_key="separate",web_provider=dict(protocol="openai",
                     url="https://chosen.example.invalid/v1",models=[dict(id="my-model",tier="T1",
                     price_in=0,price_out=0,window=10000,cliff=10000)]))
        r=HybridRouter(opts).pick_model(profile="experiment",tier="T1")
        self.assertEqual((r.base_url,r.api_key),("https://chosen.example.invalid/v1","separate"))

    def test_custom_names_cannot_mix_sources(self):
        self.hosts["SVC_API_KEY"]="secret"
        with patch.dict(os.environ, {"SVC_BASE_URL":"https://wrong.example.invalid"}):
            self.assertEqual(self.cfg.connection_pair("SVC_BASE_URL","SVC_API_KEY"),("",""))
