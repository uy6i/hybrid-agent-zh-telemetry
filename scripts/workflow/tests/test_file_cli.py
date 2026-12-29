"""不同进程执行读取、审批、撤销。只对临时副本操作。"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class FileCliTests(unittest.TestCase):
    def test_file_lifecycle(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            target = work / "workspace/sample.md"
            target.parent.mkdir()
            original = "林舟走进图书馆。\r\n".encode()
            target.write_bytes(original)
            env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONUTF8="1",
                       PYTHON_DOTENV_DISABLED="1", EXECUTION_MODE="mock",
                       MODELS_CONFIG_PATH=str(root / "models.yaml"),
                       LANGGRAPH_CHECKPOINT_DB=str(work / "qa.sqlite"),
                       AUDIT_LOG_PATH=str(work / "qa.jsonl"))

            def cli(*args, data="", expect=0):
                result = subprocess.run(
                    [sys.executable, "-m", "hybrid_agent.cli", *args], cwd=work, env=env,
                    capture_output=True, input=data, text=True, encoding="utf8", timeout=30,
                )
                self.assertEqual(result.returncode, expect, result.stderr[-300:])
                return result.stdout + result.stderr

            output = cli("run", "--file", str(target), "--file", str(target),
                         "--task", "概括本章人物和地点")
            self.assertIn("已包含附件", output)
            self.assertEqual(original, target.read_bytes())
            cli("run", "--thread-id", "preserve", "--task", "保留这条演示记录")
            self.assertIn("线程已存在", cli("run", "--thread-id", "preserve", "--task", "第二条演示任务", expect=2))
            self.assertIn("没有待审批", cli("resume", "--thread-id", "missing", "--decision", "approve", expect=2))
            preview = cli("edit", data="1\n1\n林舟\n林川\n\n")
            tid = re.search(r"edit-[a-f0-9]{16}", preview)[0]
            blocked = cli("resume", "--thread-id", tid, "--decision", "approve", expect=2)
            self.assertIn("用于文件审批", blocked)
            self.assertEqual(original, target.read_bytes())
            self.assertIn("已保存", cli("review", tid, data="1\n"))
            self.assertIn("林川", target.read_text(encoding="utf8"))
            self.assertIn("已恢复", cli("undo", tid, data="1\n"))
            self.assertEqual(target.read_bytes(), original)
