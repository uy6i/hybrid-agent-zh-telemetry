"""Multi-branch acceptance tests for the portable distribution, using only mock responses."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from starlette.testclient import TestClient
from hybrid_agent.config import Settings
from hybrid_agent.web import create_app


class PortableWorkflowTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        root = Path(base.name)
        self.enterContext(patch.dict(os.environ, HYBRID_MOCK_ONLY="1"))
        settings = Settings(execution_mode="mock", checkpoint_db_path=root/"db.sqlite",
                            audit_log_path=root/"log.jsonl", require_human_approval=True)
        origin = "http://127.0.0.1:18765"
        self.client = self.enterContext(TestClient(create_app(settings,18765), base_url=origin))
        page = self.client.get("/").text
        token = page.split('name="session" content="')[1].split('"')[0]
        self.headers = {"origin":origin, "x-desk":token}

    def post(self, op, **values):
        return self.client.post("/api", headers=self.headers, data={"op":op,"source":"web",**values})

    def test_mock_launcher_blocks_real_calls(self):
        self.assertFalse(self.post("list").json()["prefs"]["allow_real"])
        with patch("hybrid_agent.direct.stream_text") as remote:
            for option in ({}, {"auto_plan":"1"}, {"engine":"codex","allow_cli":"1","effort":"high"}):
                r = self.post("send",text="此请求应在本机被拒绝",mode="hybrid",confirm_cost="确认真实调用",**option)
                self.assertEqual(r.status_code,400)
            remote.assert_not_called()
        self.assertEqual(self.post("discover").status_code,400)

    def test_five_branches_revision_and_join(self):
        task = ("整理签到表；设计参观路线；列举所需物资；安排志愿者轮班；"
                "制定雨天备用方案；最后核对时间和人手冲突")
        job = self.post("send",mode="mock",text=task,auto_plan="1",simulate_return="1").json()
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            run = self.post("flow_get",**job).json()
            if run["state"]!="running":
                break
            time.sleep(.12)
        self.assertEqual(run["state"],"delivered")
        self.assertEqual(run["cost"],0)
        nodes = run["nodes"]
        self.assertEqual(len(nodes),7)
        self.assertTrue(all(not n["after"] for n in nodes[:5]))
        self.assertEqual(nodes[5]["after"],list(range(5)))
        self.assertEqual(nodes[6]["after"],list(range(6)))
        self.assertEqual([x.get("result") for x in nodes[0]["history"] if x["role"]=="review"],["revise","pass"])
        for n in nodes:
            self.assertEqual(n["state"],"passed")
            self.assertNotEqual(n["reviewer"],n["model"])
            dispatched = next(e["seq"] for e in run["events"]
                              if e["node"]==n["index"] and e["phase"]=="working")
            for parent in n["after"]:
                accepted = next(e["seq"] for e in run["events"]
                                if e["node"]==parent and e["phase"]=="passed")
                self.assertLess(accepted, dispatched)
        self.assertTrue(run["summary"])
        view = self.post("detail", view="reading", **job).json()["turns"][-1]
        self.assertEqual(view["status"], "done")
        first = [row for row in view["workflow"]["monitor"]["rows"] if row["node"] == 0]
        self.assertEqual([(row["role"],row["revision"]) for row in first],
                         [("execute",0),("review",0),("execute",1),("review",1)])
        self.assertTrue(all(row["recap"]["summary"] for row in first))
