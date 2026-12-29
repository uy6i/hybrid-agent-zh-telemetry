import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from hybrid_agent.config import Settings
from hybrid_agent.preferences import Preferences, probe
from hybrid_agent.file_input import FileInputError
from hybrid_agent.router import HybridRouter
from hybrid_agent.web import Desk
from starlette.datastructures import FormData


class APITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.settings = Settings(execution_mode="mock",checkpoint_db_path=root/"test.sqlite",
                                 audit_log_path=root/"audit.jsonl",require_human_approval=True)
        self.p = Preferences(self.settings)
        self.addCleanup(self.p.db.close)
        self.model = {"id":"team/alpha","tier":"T1","price_in":2,"price_out":10,"window":100000}
        self.form = dict(op="save_connection",name="离线验收",protocol="openai",url="https://example.invalid/v1",
                         models=json.dumps([self.model]), key="not-a-real-secret-123456")

    @unittest.skipUnless(os.name == "nt","Windows DPAPI")
    def test_protect_and_isolate(self):
        data=self.p.handle(self.form)
        saved=data["connections"][0]
        self.assertNotIn(self.form["key"],json.dumps(data))
        self.assertNotIn(self.form["key"].encode(),self.p.db.execute("SELECT secret FROM connections").fetchone()[0])
        with self.assertRaises(FileInputError):
            self.p.handle({**self.form,"id":saved["id"],"revision":saved["revision"],"key":"",
                           "url":"https://another.invalid/v1"})
        opts=self.p.options(self.settings,"hybrid",saved["revision"],True)
        router=HybridRouter(opts)
        resolved=router.pick_model(profile="creative",tier="T2")
        self.assertEqual(self.form["key"],resolved.api_key)
        self.assertEqual(set(router.models),{"team/alpha"})
        self.assertEqual(resolved.spec.model,"openai/team/alpha")
        self.assertAlmostEqual(router.estimate_cost("team/alpha",1000,1000),0.012)
        self.p.handle(dict(op="activate",id=""))
        with self.assertRaises(FileInputError):
            self.p.options(self.settings,"hybrid",saved["revision"],True)
        self.p.handle(dict(op="remove_connection",id=saved["id"]))
        self.assertFalse(self.p.state()["connections"])

    def test_invalid(self):
        for value in ["http://example.org","https://abc@example.org","https://example.org?key=x"]:
            with self.assertRaises(FileInputError):
                self.p.handle({**self.form,"url":value})
        with self.assertRaises(FileInputError):
            self.p.handle({**self.form,"models":"[]"})

    def test_settings(self):
        form=dict(op="save_prefs",allow_real="0",escalate="0",budget="1",readonly="1",
                  theme="dark",profile="creative",send="ctrl")
        self.p.handle(form)
        with self.assertRaises(FileInputError):
            self.p.options(self.settings,"hybrid","",True)
        opts=self.p.options(self.settings,"mock")
        self.assertEqual(opts.max_step_retries,0)
        self.assertIsNone(opts.max_cost_usd)
        self.assertNotIn("budget",self.p.prefs())
        desk=Desk(self.settings,preferences=self.p)
        self.addCleanup(desk.close)
        with self.assertRaises(FileInputError):
            desk.handle(FormData(dict(op="send",text="甲 => 乙",edit="sample.md")))

    def test_discovery_and_validation(self):
        with patch("hybrid_agent.preferences.httpx.Client") as client:
            c=client.return_value.__enter__.return_value
            c.get.return_value.status_code=200
            c.get.return_value.json.return_value={"data":[{"id":"demo"}]}
            self.assertEqual(self.p.handle({**self.form,"op":"discover"})["ids"],["demo"])
            c.post.return_value.status_code=401
            with self.assertRaisesRegex(FileInputError,"鉴权失败"):
                self.p.handle({**self.form,"op":"probe"})
            c.post.assert_called_once()

    @unittest.skipUnless(os.name == "nt","Windows DPAPI")
    def test_new_provider_no_old_history(self):
        desk=Desk(self.settings,preferences=self.p)
        room=desk.handle(FormData(dict(op="send",text="旧的消息")))["room"]
        desk.close()
        desk=Desk(self.settings,preferences=self.p)
        t=desk.detail(room)[0]
        desk.handle(FormData(dict(op="approve",tid=t["id"],version=t["version"],room=room)))
        desk.close()
        rev=self.p.handle(self.form)["connections"][0]["revision"]
        desk=Desk(self.settings,preferences=self.p)
        desk.handle(FormData(dict(op="send",text="新的消息",revision=rev,room=room)))
        desk.close()
        desk=Desk(self.settings,preferences=self.p)
        self.addCleanup(desk.close)
        turn=desk.detail(room)[-1]
        self.assertEqual(turn["model"],"team/alpha")
        self.assertNotIn("旧的消息",desk.snapshot(turn["id"]).values["file_context"])
