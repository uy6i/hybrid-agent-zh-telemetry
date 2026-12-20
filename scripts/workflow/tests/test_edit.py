import io
import os
import re
import unittest
from argparse import Namespace
from contextlib import chdir, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from hybrid_agent.audit import AuditLogger
from hybrid_agent.config import Settings
from hybrid_agent.crews.execution_crew import CrewRunResult
from hybrid_agent.edit_cli import wizard
from hybrid_agent.edits import original, proposal
from hybrid_agent.file_input import FileInputError
from hybrid_agent.state import EditArtifact

MODELS = Path(__file__).resolve().parents[1] / "models.yaml"


class EditTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        Path("workspace").mkdir()
        self.path = Path("workspace/story.md")
        self.before = b"\xef\xbb\xbf" + "林舟出发。\r\n路过公园。\n".encode()
        self.path.write_bytes(self.before)
        self.settings = Settings(execution_mode="mock", require_human_approval=False,
                                 checkpoint_db_path=Path("data/test.sqlite"),
                                 audit_log_path=Path("data/log.jsonl"), models_config_path=MODELS)
        self.settings.ensure_dirs()

    def menu(self, *keys):
        out = io.StringIO()
        with patch("builtins.input", side_effect=keys), redirect_stdout(out):
            wizard(Namespace(command="edit", file=None, task=None), self.settings)
        return out.getvalue()

    def test_later_revise_save_undo(self):
        out = self.menu("1", "1", "林舟 => 林川", "")
        self.assertIn("+林川出发。", out)
        self.assertNotIn("-路过公园", out)
        self.assertEqual(self.before, self.path.read_bytes())
        thread = re.search(r"edit-[0-9a-f]{16}", out)[0]
        self.menu("2", "1", "2", "林舟 => 林海", "1")
        self.assertEqual(self.path.read_bytes(), self.before.replace("林舟".encode(), "林海".encode()))
        self.assertEqual(Path("data/edit-backups", thread + ".bak").read_bytes(), self.before)
        self.menu("3", "1", "1")
        self.assertEqual(self.path.read_bytes(), self.before)
        events = AuditLogger(self.settings.audit_log_path).read_thread(thread)
        self.assertEqual([e["status"] for e in events if e["node"].startswith("file_")],
                         ["saved", "restored"])
        self.assertEqual(sum(e["tokens_in"] for e in events), 0)

    def test_reject(self):
        self.menu("1", "1", "林舟 => 林川", "3")
        self.assertEqual(self.path.read_bytes(), self.before)
        self.assertFalse(Path("data/edit-backups").exists())

    def test_stale_preview(self):
        self.menu("1", "1", "林舟 => 林川", "")
        self.path.write_text("其他编辑", encoding="utf8")
        with self.assertRaises(FileInputError):
            self.menu("2", "1", "1")
        self.assertEqual(self.path.read_text(encoding="utf8"), "其他编辑")

    def test_stale_undo(self):
        self.menu("1", "1", "林舟 => 林川", "1")
        self.path.write_text("保留", encoding="utf8")
        with self.assertRaises(FileInputError):
            self.menu("3", "1", "1")
        self.assertEqual(self.path.read_text(encoding="utf8"), "保留")

    def test_boundaries(self):
        for name in ("../outside.md", "workspace/.env", "credentials.json", "book.pdf"):
            with self.assertRaises(FileInputError):
                original(name, 2048)
        for name, content in (("a.py", "def ?"), ("a.json", "{"), ("a.md", "password=example")):
            with self.assertRaises(FileInputError):
                proposal(Path(name), b"test", content, 2048)

    def test_hybrid_stub_must_approve(self):
        from dataclasses import replace
        self.settings = replace(self.settings, execution_mode="hybrid")
        result = CrewRunResult(EditArtifact(summary="润色", revised_text="修改后的内容",
                                           recommended_actions=["检查"], confidence=0.94),
                               100, 20, 10, 0.01)
        with patch.object(Settings, "get_env_value", return_value="stub"), \
             patch("hybrid_agent.graph.run_execution_crew", return_value=result) as crew:
            out = self.menu("1", "1", "2", "润色", "")
            self.assertTrue(crew.call_args.kwargs["editing"])
            self.assertIn("+修改后的内容", out)
            self.assertEqual(self.before, self.path.read_bytes())
            self.menu("2", "1", "1")
            self.assertEqual(self.path.read_text(encoding="utf-8-sig"), "修改后的内容\n")
            crew.assert_called_once()
