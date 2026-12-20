"""一键演示：三档自动升级 (T1 → T2 → T3) + 跨线指定 (T2=neon 未启用时自动回退 opus) + 长上下文守卫 + 审计日志。"""

from __future__ import annotations

import os
import uuid

# 演示始终离线，真实调用通过 CLI 发起。
os.environ["EXECUTION_MODE"] = "mock"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"

from langgraph.types import Command

from hybrid_agent.audit import AuditLogger
from hybrid_agent.config import get_settings
from hybrid_agent.cli import _print_result
from hybrid_agent.graph import build_graph
from hybrid_agent.router import HybridRouter


def main() -> None:
    settings = get_settings()
    router = HybridRouter(settings)
    print(f"=== 当前模型池 (EXECUTION_MODE={settings.execution_mode}) ===")
    for row in router.summary_table():
        print(
            f"{row['tier']} | {row['key']:9s} | {row['model']:28s} | "
            f"${row['price_in_1m']:4.2f}/${row['price_out_1m']:5.2f} | {row['status_note']}"
        )

    graph = build_graph(settings)
    thread_id = f"cascade-{uuid.uuid4().hex[:6]}"
    config = {"configurable": {"thread_id": thread_id}}

    print(f"\n=== 演示：实验线 + 跨线覆盖 T2=neon + 模拟 T1/T2 失败自动升 T3 (thread_id={thread_id}) ===")
    graph.invoke(
        {
            "thread_id": thread_id,
            "profile": "experiment",
            "task": "整理 3 条工程化 Agent 成本控制要点",
            "tier_overrides": {"T2": "neon"},
            "simulate_fail_tiers": ["T1", "T2"],
        },
        config=config,
    )
    if not graph.get_state(config).next:
        _print_result(graph, config)
        return
    _print_result(graph, config)

    graph.invoke(
        Command(resume={"decision": "approve", "feedback": "确认通过"}),
        config=config,
    )

    print("\n=== 审计轨迹 ===")
    audit = AuditLogger(settings.audit_log_path)
    for e in audit.read_thread(thread_id):
        print(
            f"{e['node']:16s} | {e['status']:14s} | 档位={e.get('tier','-'):3s} | "
            f"模型={e.get('model','-'):8s} | 错误={e.get('error','')}"
        )
    _print_result(graph, config)


if __name__ == "__main__":
    main()
