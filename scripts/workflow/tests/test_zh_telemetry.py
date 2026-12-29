import os
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from langgraph.types import Command

from hybrid_agent.audit import AuditLogger
from hybrid_agent.cli import _parse_overrides, _print_result
from hybrid_agent.config import Settings
from hybrid_agent.graph import build_graph
from hybrid_agent.router import HybridRouter
from hybrid_agent.telemetry import read_usage, usage_update


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = Settings(
            execution_mode="mock", require_human_approval=True,
            checkpoint_db_path=Path(tmp.name) / "check.sqlite",
            audit_log_path=Path(tmp.name) / "audit.jsonl",
        )
        self.config = {"configurable": {"thread_id": "test"}}
        self.task = {"thread_id": "test", "task": "整理成本要点"}

    def graph(self, **options):
        graph = build_graph(replace(self.settings, **options))
        self.addCleanup(graph.checkpointer.conn.close)
        return graph

    def test_resume(self):
        graph = self.graph()
        graph.invoke(dict(self.task, simulate_fail_tiers=["T1", "T2"],
                          tier_overrides=_parse_overrides(["T2=neon"])), self.config)
        snap = graph.get_state(self.config)
        panel = snap.values["usage_panel"]
        self.assertEqual(snap.tasks[0].interrupts[0].value["usage_panel"], panel)
        self.assertIn("T3:fable", panel)
        self.assertIn("T2=neon", snap.values["escalation_history"][0])
        for decision in [None, "approve"]:
            if decision:
                graph = self.graph()
                graph.invoke(Command(resume={"decision": decision}), self.config)
            buf = StringIO()
            with redirect_stdout(buf):
                _print_result(graph, self.config)
            self.assertTrue(buf.getvalue().rstrip().endswith(panel))
            self.assertEqual(buf.getvalue().count("【用量仪表盘】"), 1)
        events = AuditLogger(self.settings.audit_log_path).read_thread("test")
        self.assertEqual(len(events), 16)
        self.assertEqual(len({(e["node"], e["status"], e["tier"]) for e in events}), 16)
        self.assertEqual(sum(e["tokens_in"] for e in events), 320)

    def test_revision_and_rejection(self):
        graph = self.graph()
        graph.invoke(dict(self.task, profile="creative"), self.config)
        graph.invoke(Command(resume={"decision": "revise", "feedback": "精简"}), self.config)
        state = graph.invoke(Command(resume={"decision": "reject"}), self.config)
        self.assertEqual(state["status"], "rejected")
        self.assertEqual((state["last_tokens_in"], state["total_tokens_in"]), (320, 640))
        self.assertEqual((state["last_tokens_out"], state["total_tokens_out"]), (240, 480))
        self.assertTrue(state["final_output"].endswith(state["usage_panel"]))

    def test_no_available_model(self):
        with patch.object(Settings, "get_env_value", return_value=""):
            state = self.graph(execution_mode="hybrid").invoke(self.task, self.config)
        self.assertEqual(state["status"], "degraded")
        self.assertIn("没有任何可用模型", state["final_output"])

    def test_auth_stops_without_escalation(self):
        with patch("hybrid_agent.graph.run_execution_crew",
                   side_effect=RuntimeError("HTTP 401: Invalid token")) as crew:
            state = self.graph().invoke(dict(self.task, forced_tier="T2"), self.config)
        crew.assert_called_once()
        self.assertEqual(state["status"], "degraded")
        self.assertFalse(state["escalation_history"])
        self.assertIn("身份验证失败", state["final_output"])

    def test_hybrid_missing_gemini(self):
        router = HybridRouter(replace(self.settings, execution_mode="hybrid"))
        router.models["neon"] = replace(router.models["neon"], enabled=True)
        with patch.object(Settings, "get_env_value",
                          lambda _, name: "stub" if name == "ANTHROPIC_API_KEY" else ""):
            choice = router.pick_model(profile="experiment", tier="T2",
                                       tier_overrides={"T2": "neon"})
        self.assertEqual((choice.spec.tier, choice.spec.key), ("T2", "opus"))
        self.assertIn("GEMINI_API_KEY", choice.fallback_note)

    def test_quality_failure_obeys_retry_limit(self):
        state = self.graph(max_step_retries=0, confidence_threshold=0.99).invoke(
            self.task, self.config
        )
        self.assertEqual(state["status"], "degraded")
        self.assertEqual(state["escalation_history"], [])
        self.assertEqual(state["total_tokens_in"], 320)
        self.assertEqual(state["retry_count"], 1)

    def test_breaker(self):
        for amount in (0.30,10.0,100.0):
            task=dict(self.task, total_cost_usd=amount,thread_id="test"+str(amount))
            state=self.graph(max_cost_usd=0.30,require_human_approval=False).invoke(task,{"configurable":{"thread_id":task["thread_id"]}})
            self.assertFalse(state["circuit_breaker_tripped"])
            self.assertEqual(state["status"],"completed")
            self.assertEqual(state["total_cost_usd"],amount)
        state = self.graph(max_graph_steps=1).invoke(self.task, self.config)
        self.assertTrue(state["circuit_breaker_tripped"])
        self.assertEqual(state["status"], "degraded")
        self.assertIn("无可统计用量", state["final_output"])

    def test_usage(self):
        for usage in (None, {}, {"prompt_tokens": "bad"}, SimpleNamespace(prompt_tokens=0)):
            self.assertEqual(read_usage(usage, "输入", "答", len), (2, 1, "含文本估算"))
        self.assertEqual(read_usage({"input_tokens": 9, "output_tokens": 7}, "", "", len),
                         (9, 7, "平台上报"))
        spec = HybridRouter(self.settings).models["luna"]
        for delta, label in [(-1, "已接近"), (0, "已达到"), (1, "已超过")]:
            result = SimpleNamespace(tokens_in=spec.context_cliff_tokens - 10 + delta,
                                     tokens_out=10, est_cost_usd=0.012345)
            panel = usage_update({"total_cost_usd": 0.01}, spec, result)["usage_panel"]
            self.assertIn(label, panel)
            self.assertIn("0.022345 USD", panel)
            self.assertIn(f"{spec.context_window:,}", panel)

    def test_portable_copy(self):
        self.assertEqual(Path("src/hybrid_agent/telemetry.py").read_bytes(),
                         (Path(__file__).resolve().parents[2] / "telemetry.py").read_bytes())
