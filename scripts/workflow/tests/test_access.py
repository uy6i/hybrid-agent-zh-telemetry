import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
from starlette.datastructures import FormData
from hybrid_agent.config import Settings
from hybrid_agent.web import Desk
from hybrid_agent.file_input import FileInputError
from hybrid_agent.crews.execution_crew import run_execution_crew


class AccessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work = self.root / "项目"
        self.work.mkdir()
        self.story = self.work / "第一章.md"
        self.story.write_text("清晨的山林", encoding="utf8")
        self.desk = self.make(self.work)

    def make(self, directory):
        data = self.root / "data" / directory.name
        settings = Settings(execution_mode="mock",checkpoint_db_path=data/"qa.sqlite",
                            audit_log_path=data/"audit.jsonl")
        settings.ensure_dirs()
        desk = Desk(settings,directory)
        self.addCleanup(desk.close)
        return desk

    def call(self,op,**fields):
        return self.desk.handle(FormData(dict(op=op, **fields)))

    def wait(self,room):
        for _ in range(250):
            turn = self.call("detail",room=room)["turns"][-1]
            if turn["status"] != "running":
                return turn
            time.sleep(0.02)
        self.fail("工作流超时")

    def full(self):
        return self.call("set_access",access="full",confirm_root=str(self.work))["grant"]

    def test_auto_and_undo(self):
        grant = self.full()
        room=self.call("send",text="清晨 => 傍晚",edit=self.story.name,grant=grant)["room"]
        t=self.wait(room)
        self.assertEqual(t["saved"],"saved")
        self.assertTrue(t["automatic"])
        self.assertEqual(self.story.read_text(encoding="utf8"),"傍晚的山林")
        self.call("restore",room=room,tid=t["id"],version=t["version"])
        self.assertEqual(self.story.read_text(encoding="utf8"),"清晨的山林")

    def test_approval_create_exclusive(self):
        path=self.work/"新章.md"
        room=self.call("send",text="这是新章",edit=path.name,create="1")["room"]
        t=self.wait(room)
        self.assertEqual(t["status"],"pending")
        self.assertFalse(path.exists())
        path.write_text("另一个人写的内容",encoding="utf8")
        with self.assertRaises(FileInputError):
            self.call("approve",room=room,tid=t["id"],version=t["version"])
        self.assertEqual(path.read_text(encoding="utf8"),"另一个人写的内容")

    def test_new_and_trash(self):
        grant=self.full()
        path=self.work/"新稿.md"
        room=self.call("send",text="  原文\n",edit=path.name,create="1",grant=grant)["room"]
        t=self.wait(room)
        self.assertEqual(t["saved"],"created")
        self.assertEqual(path.read_bytes(),b"  \xe5\x8e\x9f\xe6\x96\x87\n")
        with self.assertRaises(FileInputError):
            self.call("delete_file",name=path.name,grant=grant)
        preview=self.call("preview_delete",name=path.name,tid=t["id"])
        self.assertTrue(path.exists())
        self.call("delete_file",name=path.name,ticket=preview["ticket"])
        self.assertFalse(path.exists())
        item=self.call("bin")["items"][0]
        self.call("recover_file",item=item["id"])
        self.assertTrue(path.exists())
        with self.assertRaises(FileInputError):
            self.call("delete_file",name=path.name,ticket=preview["ticket"])

    def test_revoked_while_generating(self):
        entered=threading.Event()
        proceed=threading.Event()
        def delayed(**kwargs):
            entered.set()
            proceed.wait(4)
            return run_execution_crew(**kwargs)
        with patch("hybrid_agent.graph.run_execution_crew",side_effect=delayed):
            room=self.call("send",edit=self.story.name,grant=self.full(),text="清晨 => 傍晚")["room"]
            self.assertTrue(entered.wait(3))
            self.call("set_access",access="review")
            proceed.set()
            self.assertEqual(self.wait(room)["status"],"pending")
        self.assertEqual(self.story.read_text(encoding="utf8"),"清晨的山林")

    def test_protection(self):
        with self.assertRaises(FileInputError):
            self.call("set_access",access="full",confirm_root="wrong")
        token=self.full()
        for name in ("../偷跑.md",".env","password.txt","bad.exe","第一章.md"):
            with self.assertRaises(FileInputError):
                self.call("send",text="测试内容",edit=name,create="1",grant=token)
        other=self.root/"其他"
        other.mkdir()
        desk=self.make(other)
        with self.assertRaises(FileInputError):
            desk.handle(FormData(dict(op="send",text="测试内容",edit="新章.md",create="1",grant=token)))
        self.call("set_access",access="read")
        with self.assertRaises(FileInputError):
            self.call("send",text="测试内容",edit="新章.md",create="1")
        self.assertFalse(self.call("list",grant=token)["full"])

    def test_global_readonly(self):
        token=self.full()
        prefs=self.desk.preferences
        for flag in ("1","0"):
            prefs.handle(dict(op="save_prefs",allow_real="1",escalate="1",budget="1",readonly=flag,
                              theme="light",profile="creative",send="enter"))
            self.assertFalse(self.call("list",grant=token)["full"])
