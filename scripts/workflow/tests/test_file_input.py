import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from hybrid_agent.config import Settings
from hybrid_agent.file_input import FileInputError, read_files
from hybrid_agent.graph import build_graph
from hybrid_agent.router import HybridRouter


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def file(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return str(path)

    def test_formats_order_and_read_only(self):
        paths = [self.file("sample." + ext, f"示例{i}".encode("utf-8-sig"))
                 for i, ext in enumerate(["txt", "md", "py", "json", "csv"])]
        before = [Path(p).read_bytes() for p in paths]
        result = read_files(paths)
        self.assertEqual([result.index(f"示例{i}") for i in range(5)],
                         sorted(result.index(f"示例{i}") for i in range(5)))
        self.assertEqual(before, [Path(p).read_bytes() for p in paths])
        self.assertEqual(read_files([]), "")

    def test_refuse_before_open(self):
        with patch.object(Path, "open", side_effect=AssertionError) as mock_open:
            for name in (".env", ".ENV.backup.md", "credentials.json", "api-key.txt",
                         "id_rsa.txt", "service_account.json", "私钥.md", "test.exe",
                         "file.txt:stream.md", r"\\host\share\report.md"):
                with self.subTest(name=name), self.assertRaises(FileInputError):
                    read_files([name])
            mock_open.assert_not_called()

    def test_reject_content_and_hard_link(self):
        path = self.file("ordinary.json", b'{"api_key": "fictional-test-value"}')
        with self.assertRaisesRegex(FileInputError, "疑似凭据"):
            read_files([path])
        alias = self.root / "alias.md"
        os.link(path, alias)
        with self.assertRaisesRegex(FileInputError, "硬链接"):
            read_files([str(alias)])

    def test_size_and_encoding(self):
        with self.assertRaisesRegex(FileInputError, "上限"):
            read_files([self.file("large.txt", b"x" * (2097152 + 1))], limit=2097152)
        path = self.file("note.md", b"123")
        self.assertIn("123", read_files([path], 3))
        with self.assertRaisesRegex(FileInputError, "上限"):
            read_files([path], 2)
        with self.assertRaisesRegex(FileInputError, "UTF-8"):
            read_files([self.file("invalid.txt", b"\xff")])

    def test_optional_imports(self):
        with patch.dict("sys.modules", {"pypdf": None, "docx": None}):
            for ext, package in (("pdf", "pypdf"), ("docx", "python-docx")):
                with self.assertRaisesRegex(FileInputError, package):
                    read_files([self.file("note." + ext, b"sample")])

    def test_guard_before_crew(self):
        from hybrid_agent.crews.execution_crew import run_execution_crew

        settings = Settings(execution_mode="mock", require_human_approval=False,
                            checkpoint_db_path=self.root / "check.sqlite",
                            audit_log_path=self.root / "log.jsonl",
                            max_context_chars_in_node=512)
        graph = build_graph(settings)
        self.addCleanup(graph.checkpointer.conn.close)
        task = "总结这一章"
        content = read_files([self.file("chapter.md", ("开头" + "雨" * 250000 + "结尾").encode())])
        with patch("hybrid_agent.graph.run_execution_crew", wraps=run_execution_crew) as crew:
            state = graph.invoke(dict(thread_id="test", task=task, file_context=content),
                                 {"configurable": {"thread_id": "test"}})
        self.assertEqual(state["context_tokens_est"], HybridRouter.estimate_tokens(task + "\n\n" + content))
        self.assertEqual(state["context_guard_action"], "warn")
        self.assertIn("加价阈值", state["context_guard_note"])
        effective = crew.call_args.kwargs["task"]
        self.assertEqual(effective, state["effective_task"])
        self.assertEqual(effective,task+"\n\n"+content)
        self.assertIn("开头", effective)
        self.assertIn("结尾", effective)
        self.assertNotIn("雨" * 50, settings.audit_log_path.read_text(encoding="utf8"))
