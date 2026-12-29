"""工作台使用临时检查点，不调用付费模型。"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from starlette.datastructures import FormData
from starlette.testclient import TestClient

from hybrid_agent.config import Settings
from hybrid_agent.file_input import FileInputError
from hybrid_agent.graph import build_graph
from hybrid_agent.web import Desk, create_app, config


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.settings = Settings(execution_mode="mock", checkpoint_db_path=root / "db.sqlite",
                                 audit_log_path=root / "audit.jsonl", require_human_approval=True)

    def test_history_and_resume(self):
        g = build_graph(self.settings)
        g.invoke(dict(task="历史命令行任务", thread_id="old"), config("old"))
        g.checkpointer.conn.close()
        desk = Desk(self.settings)
        self.assertEqual(desk.rooms()[0]["name"], "历史命令行任务")
        thread = desk.handle(FormData(dict(op="send", mode="mock", text="第一轮", model="opus")))["room"]
        desk.close()
        desk = Desk(self.settings)
        view = desk.detail(thread)[0]
        self.assertEqual(view["status"], "pending")
        self.assertEqual(view["model"], "opus")
        with self.assertRaises(FileInputError):
            desk.handle(FormData(dict(op="send", room=thread, text="重复")))
        cmd = FormData(dict(op="approve", room=thread, tid=view["id"], version=view["version"]))
        desk.handle(cmd)
        desk.close()
        desk = Desk(self.settings)
        with self.assertRaises(FileInputError):
            desk.handle(cmd)
        desk.handle(FormData(dict(op="send", room=thread, text="追问")))
        desk.close()
        desk = Desk(self.settings)
        self.addCleanup(desk.close)
        turns = desk.detail(thread)
        self.assertEqual([t["status"] for t in turns], ["done", "pending"])
        self.assertIn("第一轮", desk.snapshot(turns[-1]["id"]).values["file_context"])
        desk.handle(FormData(dict(op="name", room=thread, value="新标题")))
        self.assertEqual(desk.rooms()[0]["name"], "新标题")

    def test_local_only(self):
        url = "http://127.0.0.1:8765"
        with TestClient(create_app(self.settings, 8765), base_url=url) as client:
            page = client.get("/")
            self.assertEqual(page.status_code, 200)
            self.assertEqual(client.get("/", headers={"host": "other.test"}).status_code, 403)
            token = page.text.split('name="session" content="')[1].split('"')[0]
            headers = {"x-desk": token, "origin": url}
            data = {"op": "list"}
            self.assertEqual(client.post("/api", data=data).status_code, 403)
            self.assertEqual(client.post("/api", data=data, headers=headers).status_code, 200)
            headers["origin"] = "https://example.org"
            self.assertEqual(client.post("/api", data=data, headers=headers).status_code, 403)

    def test_dashboard_and_private_turn(self):
        desk = Desk(self.settings)
        room = desk.handle(FormData(dict(op="send", mode="mock", text="第一轮测试")))["room"]
        desk.close()
        desk = Desk(self.settings)
        turn = desk.detail(room)[0]
        self.assertGreater(turn["meter"]["window"], 0)
        self.assertEqual(turn["tokens"],turn["incoming"]+turn["outgoing"])
        group = desk.handle(FormData(dict(op="usage")))["mock"]
        self.assertEqual(sum(group["daily"].values()),turn["tokens"])
        desk.handle(FormData(dict(op="approve", room=room, tid=turn["id"], version=turn["version"])))
        desk.close()
        desk = Desk(self.settings)
        desk.handle(FormData(dict(op="send",room=room,text="新的任务",history_mode="off")))
        desk.close()
        desk = Desk(self.settings)
        latest = desk.detail(room)[-1]
        self.assertEqual(latest["history_count"],0)
        self.assertNotIn("第一轮测试",desk.snapshot(latest["id"]).values["file_context"])
        desk.close()


    def test_send_confirms_only_current_chat(self):
        desk = Desk(self.settings)
        room = desk.handle(FormData(dict(op="send",text="需要确认的回答")))["room"]
        desk.close()
        desk = Desk(self.settings)
        view = desk.detail(room)[-1]
        self.assertTrue(view["followup"])
        data = dict(op="send",room=room,text="请继续说明",confirm_tid=view["id"],confirm_version=view["version"])
        for invalid in (dict(confirm_tid="wrong"),dict(confirm_version="stale"),dict(text=" "),dict(refs="../bad.txt"),dict(model="bad")):
            with self.assertRaises(FileInputError):
                desk.handle(FormData({**data,**invalid}))
            self.assertEqual(desk.detail(room)[-1]["status"],"pending")
        desk.handle(FormData(data))
        desk.close()
        desk = Desk(self.settings)
        self.addCleanup(desk.close)
        turns=desk.detail(room)
        self.assertEqual([t["status"] for t in turns],["done","pending"])
        self.assertIn("需要确认的回答",desk.snapshot(turns[1]["id"]).values["file_context"])
        with self.assertRaises(FileInputError):
            desk.handle(FormData(data))
        self.assertEqual(len(desk.detail(room)),2)

    def test_send_never_approves_write(self):
        root=self.settings.checkpoint_db_path.parent
        target=root/"sample.txt"
        target.write_text("旧内容",encoding="utf8")
        desk=Desk(self.settings,root)
        room=desk.handle(FormData(dict(op="send",edit=target.name,text="旧内容 => 新内容")))["room"]
        desk.close()
        desk=Desk(self.settings,root)
        self.addCleanup(desk.close)
        view=desk.detail(room)[0]
        self.assertFalse(view["followup"])
        with self.assertRaises(FileInputError):
            desk.handle(FormData(dict(op="send",text="下一条消息",room=room,confirm_tid=view["id"],confirm_version=view["version"])))
        self.assertEqual(desk.detail(room)[0]["status"],"pending")
        self.assertEqual(target.read_text(encoding="utf8"),"旧内容")
