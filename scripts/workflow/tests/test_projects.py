"""项目分区验收。只在临时目录中模拟本机选择器的返回值。"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from starlette.datastructures import FormData
from hybrid_agent.config import Settings
from hybrid_agent.file_input import FileInputError
from hybrid_agent.projects import Projects
from hybrid_agent.web import Desk


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.settings = Settings(execution_mode="mock", require_human_approval=True,
                                 checkpoint_db_path=root / "data/test.sqlite",
                                 audit_log_path=root / "data/test.jsonl")
        self.settings.ensure_dirs()
        self.service = Projects(self.settings, Desk)
        self.addCleanup(lambda: self.service.close())
        self.a, self.b = root / "小说", root / "课程"
        for folder in (self.a, self.b):
            (folder / "章节").mkdir(parents=True)
            (folder / "章节/原稿.md").write_text("林舟见到了朋友", encoding="utf8")
        self.pid = self.service.register(self.a)
        self.other = self.service.register(self.b)

    def request(self, op, project=None, **options):
        return self.service.handle(FormData(dict(op=op, project=project or self.pid, **options)))

    def result(self, room):
        for _ in range(200):
            turn = self.request("detail", room=room)["turns"][-1]
            if turn["status"] != "running":
                return turn
            time.sleep(0.025)
        self.fail("任务超时")

    def test_picker_and_restore(self):
        with patch("hybrid_agent.projects.pick_directory", return_value=""):
            self.assertIsNone(self.request("pick_project", path=str(self.b))["id"])
        with patch("hybrid_agent.projects.pick_directory", return_value=str(self.a)):
            self.assertEqual(self.request("pick_project")["id"], self.pid)
        self.request("rename_project", value="短篇小说")
        self.request("hide_project")
        with self.assertRaises(FileInputError):
            self.request("list")
        self.service.close()
        self.service = Projects(self.settings, Desk)
        self.request("show_project")
        names = [item["name"] for item in self.request("projects")["projects"]]
        self.assertIn("短篇小说", names)
        self.assertTrue(self.a.is_dir())

    def test_scoped_files_and_chats(self):
        (self.a / "credentials.json").write_text("{}", encoding="utf8")
        self.assertEqual([i["name"] for i in self.request("files")["entries"]], ["章节"])
        room = self.request("send", text="帮我看看这一章", refs="章节/原稿.md")["room"]
        turn = self.result(room)
        self.assertEqual(turn["status"], "pending")
        self.assertEqual(turn["files"], ["章节/原稿.md"])
        self.assertIn("见到了朋友", self.service.desks[self.pid].snapshot(turn["id"]).values["file_context"])
        for pid in ("default", self.other):
            self.assertEqual(self.request("list",pid)["rooms"], [])
            self.assertEqual(self.request("detail",pid,room=room)["turns"], [])
            with self.assertRaises(FileInputError):
                self.request("approve",pid,room=room,tid=turn["id"],version=turn["version"])
        self.service.close()
        self.service = Projects(self.settings, Desk)
        self.assertEqual(self.result(room)["status"],"pending")
        self.a.rename(self.a.with_name("已移动"))
        self.assertEqual(self.result(room)["status"],"pending")
        with self.assertRaises(FileInputError):
            self.request("files")

    def test_edit_and_restore(self):
        name = "章节/原稿.md"
        before = (self.a / name).read_bytes()
        room = self.request("send", text="林舟 => 林川", edit=name)["room"]
        pending = self.result(room)
        self.assertIn("林川", pending["diff"])
        self.assertEqual((self.a / name).read_bytes(), before)
        self.request("approve", room=room, tid=pending["id"],version=pending["version"])
        done = self.result(room)
        self.assertEqual(done["saved"], "saved")
        self.assertNotEqual((self.a / name).read_bytes(), before)
        self.assertEqual((self.b / name).read_bytes(), before)
        self.request("restore",room=room,tid=done["id"],version=done["version"])
        self.assertEqual((self.a / name).read_bytes(), before)

    def test_no_escape(self):
        for path in ("../课程/章节/原稿.md", str(self.b / "章节/原稿.md"), ".env", "章节/../章节/原稿.md"):
            with self.assertRaises(FileInputError):
                self.request("send", text="检查文件", refs=path)
        with self.assertRaises(FileInputError):
            self.service.register(self.a / "章节")
        with self.assertRaises(FileInputError):
            self.request("list", "invalid")
