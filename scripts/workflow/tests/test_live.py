"""Local-only realtime integration tests. No credentials or paid calls."""
import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from hybrid_agent.config import Settings
from hybrid_agent.web import create_app


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        settings = Settings(execution_mode="mock", checkpoint_db_path=self.temp/"db.sqlite",
                            audit_log_path=self.temp/"audit.jsonl", require_human_approval=True)
        self.origin = "http://127.0.0.1:8765"
        self.client = self.stack.enter_context(TestClient(create_app(settings, 8765), base_url=self.origin))
        self.token = self.client.get("/").text.split('name="session" content="')[1].split('"')[0]

    def subscribe(self):
        ws = self.stack.enter_context(self.client.websocket_connect(
            "ws://127.0.0.1:8765/ws", headers={"origin": self.origin}))
        ws.send_text(self.token)
        ready = ws.receive_json()
        self.assertEqual(ready["event"], "ready")
        return ws, ready["latest"]

    def post(self, op, **data):
        response = self.client.post("/api", data={"op": op, **data},
                                    headers={"origin": self.origin, "x-desk": self.token})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_handshake(self):
        url = "ws://127.0.0.1:8765/ws"
        for headers in ({}, {"origin": "https://example.org"}, {"host": "example.org", "origin": self.origin}):
            with self.assertRaises(WebSocketDisconnect):
                with self.client.websocket_connect(url, headers=headers):
                    self.fail("invalid handshake accepted")
        with self.client.websocket_connect(url, headers={"origin": self.origin}) as ws:
            ws.send_text("expired")
            with self.assertRaises(WebSocketDisconnect) as refused:
                ws.receive_json()
            self.assertEqual(refused.exception.code, 4403)

    def test_broadcast_and_reconnect(self):
        ws, latest = self.subscribe()
        self.assertIsNone(latest)
        second, _ = self.subscribe()
        room = self.post("send", text="测试推送不包含正文", source="mcp", mode="mock")["room"]
        events = [ws.receive_json() for _ in range(3)]
        self.assertEqual(events, [second.receive_json() for _ in range(3)])
        self.assertEqual([e["event"] for e in events], ["start", "progress", "finish"])
        self.assertTrue(events[0]["follow"])
        for e in events:
            self.assertEqual((e["project"], e["room"]), ("default", room))
            self.assertTrue(set(e) <= {"event","project","room","follow"})
        _, latest = self.subscribe()
        self.assertEqual(latest, events[0])
        row = self.post("detail", room=room)["turns"][-1]
        self.assertEqual(row["status"], "pending")
        self.post("approve", room=room, tid=row["id"], version=row["version"])
        self.assertEqual(ws.receive_json()["event"], "start")
        self.assertEqual(ws.receive_json()["event"], "finish")
        self.assertEqual(self.post("detail", room=room)["turns"][-1]["status"], "done")

    def test_project_routing_and_web_source(self):
        ws, _ = self.subscribe()
        other = self.stack.enter_context(tempfile.TemporaryDirectory())
        with patch("hybrid_agent.projects.pick_directory", return_value=other):
            project = self.post("pick_project")["id"]
        self.assertEqual(ws.receive_json()["event"], "projects")
        room = self.post("send", project=project, source="web", mode="mock", text="来自网页的任务")["room"]
        for phase in ("start", "progress", "finish"):
            self.assertEqual(ws.receive_json(), {"event": phase, "project": project, "room": room})
        self.post("name", project=project, room=room, value="分区内的标题")
        self.assertEqual(ws.receive_json(), {"event": "changed", "project": project, "room": room})
        _, latest = self.subscribe()
        self.assertIsNone(latest)
        self.assertEqual(self.post("list")["rooms"], [])

    def test_follow_cursor_survives_another_web_turn(self):
        # An API client can omit source. A later message from the web is not its task.
        sent = self.post("send", text="由接口提交", mode="mock", model="fable")
        room = sent["room"]
        first = self.post("inbox")["latest"]
        self.assertEqual(first["tid"], sent["tid"])
        self.assertEqual(set(first), {"seq","stamp","room","tid"})
        self.assertEqual(self.post("inbox", after=first["seq"]), {"items":[], "latest":first})
        self.wait_turn(room)
        turn = self.post("detail",room=room)["turns"][-1]
        self.post("approve", room=room, tid=turn["id"], version=turn["version"])
        self.wait_turn(room)
        self.post("send", room=room, text="网页续问", source="web", mode="mock")
        self.wait_turn(room)
        self.assertEqual(self.post("inbox")["latest"], first)
        self.post("archived", room=room, value="1")
        self.assertIsNone(self.post("inbox")["latest"])

    def wait_turn(self, room):
        import time
        for _ in range(150):
            turn = self.post("detail", room=room)["turns"][-1]
            if turn["status"] != "running":
                return turn
            time.sleep(.05)
        self.fail("Mock turn did not settle")

    def test_follow_round_and_review_without_polling_side_effects(self):
        first = self.post("send", text="第一轮", source="mcp", mode="mock", model="fable", collaboration="1")
        self.wait_turn(first["room"])
        initial = self.post("inbox")["latest"]
        record = self.post("flow_get", **first, source="mcp")
        self.assertEqual(initial["tid"], first["tid"])
        self.assertEqual(self.post("inbox")["latest"], initial)
        review = self.post("flow_review", **first, version=record["version"], node=0, result="pass",
                           reviewer="Codex", comments="模拟核对", source="mcp")
        self.assertGreater(self.post("inbox")["latest"]["seq"], initial["seq"])
        self.post("flow_summary", **first, version=review["version"], text="已整理", source="mcp")
        second = self.post("send", text="第二轮", source="api", mode="mock", model="sol",
                           room=first["room"], collaboration="1")
        self.wait_turn(first["room"])
        result = self.post("inbox", after=initial["seq"])
        self.assertEqual([x["tid"] for x in result["items"]], [first["tid"],first["tid"],second["tid"]])
        self.assertEqual(result["latest"]["tid"], second["tid"])
