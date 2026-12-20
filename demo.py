"""离线演示一次审批修订前后的用量，无需 API 密钥。"""
from types import SimpleNamespace

from scripts.telemetry import usage_update


def main():
    spec = SimpleNamespace(tier="T1", key="demo", model="local/mock",
                           context_window=8192, context_cliff_tokens=4096)
    state = {}
    for label, incoming, outgoing in [("等待审批", 320, 240), ("修订完成", 3000, 600)]:
        result = SimpleNamespace(tokens_in=incoming, tokens_out=outgoing,
                                 est_cost_usd=0.0, usage_source="模拟用量")
        state.update(usage_update(state, spec, result))
        print(label, state["usage_panel"], sep="\n")
    assert state["total_tokens_in"] == 3320
    assert state["total_tokens_out"] == 840
    assert "已接近阈值" in state["usage_panel"]


if __name__ == "__main__":
    main()
