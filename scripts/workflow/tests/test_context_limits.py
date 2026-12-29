import os
import tempfile
import unittest
from pathlib import Path

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from hybrid_agent.audit import AuditLogger
from hybrid_agent.config import Settings
from hybrid_agent.context_limits import (
    DEFAULT_FILE_BYTES, estimate_tokens, feedback_block, guard_input, input_budget,
)
from hybrid_agent.file_input import FileInputError, read_files
from hybrid_agent.graph import build_graph


class ContextLimits(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings = Settings(execution_mode="mock", require_human_approval=False,
                                 checkpoint_db_path=self.root / "run.sqlite",
                                 audit_log_path=self.root / "audit.jsonl")

    def invoke(self, **extras):
        graph = build_graph(self.settings)
        self.addCleanup(graph.checkpointer.conn.close)
        return graph.invoke(dict(thread_id="test", task="检查文本", forced_tier="T1", **extras),
                            {"configurable": {"thread_id": "test"}})

    def test_model_budgets_and_boundary(self):
        self.assertEqual(input_budget(1050000), 1050000)
        self.assertEqual(input_budget(1000000), 1000000)
        self.assertEqual(input_budget(50004), 50004)
        for budget in (200000, 210000):
            text = "x" * ((budget * 100 - 1) // 30)
            self.assertEqual(estimate_tokens(text), budget)
            self.assertEqual(guard_input(text, "", budget).action, "pass")
            self.assertEqual(guard_input(text + "x", "", budget).action, "warn")

    def test_shared_budget(self):
        task = "首" + "中" * 30000 + "尾"
        feedback = "修订" * 2000
        self.assertEqual(guard_input(task, "", 35000).action, "pass")
        result = guard_input(task, feedback, 35000)
        self.assertEqual(result.action, "warn")
        self.assertEqual(result.used, estimate_tokens(result.text + feedback_block(feedback)))
        self.assertEqual(result.text,task)
        self.assertGreater(result.used,35000)
        self.assertEqual(result.text[0] + result.text[-1], "首尾")
        self.assertEqual(guard_input(task, feedback, 35000, editing=True).action, "warn")
        self.assertEqual(guard_input(task, task, 100).action, "warn")

    def test_recalculate_after_escalation(self):
        state = self.invoke(file_context="雨" * 180000, simulate_fail_tiers=["T1"])
        events = AuditLogger(self.settings.audit_log_path).read_thread("test")
        guards = [e for e in events if e["node"] == "context_guard"]
        self.assertEqual([(e["model"], e["status"], e["details"]["input_token_budget"])
                          for e in guards], [("luna", "pass", 1050000), ("opus", "pass", 1000000)])
        self.assertGreater(state["effective_tokens_est"], 200000)
        self.assertEqual(state["status"], "completed")

    def test_edit_keeps_text_for_smaller_model(self):
        state = self.invoke(file_context="雨" * 180000, simulate_fail_tiers=["T1"],
                            edit={"mode": "hybrid","path":"example.md"})
        events = AuditLogger(self.settings.audit_log_path).read_thread("test")
        self.assertEqual([e["model"] for e in events if e["node"] == "execute_crew"], ["luna","opus"])
        self.assertEqual(state["context_guard_action"], "pass")
        self.assertIn("雨" * 180000,state["effective_task"])

    def test_file_limits(self):
        self.assertEqual(DEFAULT_FILE_BYTES, 18350080)
        path = self.root / "chapter.md"
        path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
        self.assertIn("chapter.md", read_files([str(path)]))
        with path.open("ab") as file:
            file.truncate(DEFAULT_FILE_BYTES + 1)
        with self.assertRaisesRegex(FileInputError, "上限"):
            read_files([str(path)])
