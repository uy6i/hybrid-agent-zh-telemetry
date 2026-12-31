"""中文用量面板。仅依赖标准库，不执行 I/O，也不改写传入状态。"""
from collections.abc import Mapping
from typing import Any

ZH_RULE = (
    "所有文字字段（包括摘要、发现、建议、风险及各列表项）必须使用自然、清晰的简体中文。"
    "保留 JSON 字段名、枚举值、模型标识和必要的专有名词。"
)


def read_usage(usage, input_text, output_text, estimate):
    """兼容对象和字典，按方向补估缺失值。部分代理会将未报告的用量填成零。"""
    def count(*names):
        for name in names:
            raw = usage.get(name) if isinstance(usage, Mapping) else getattr(usage, name, None)
            try:
                value = int(raw)
            except (TypeError, ValueError, OverflowError):
                continue
            if value > 0:
                return value
        return None

    # Native Messages splits input across three disjoint counters. OpenAI and
    # CrewAI already include cache in prompt_tokens (and expose cache as a detail).
    incoming = count("prompt_tokens")
    if incoming is None:
        incoming = sum(count(name) or 0 for name in
                       ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")) or None
    outgoing = count("completion_tokens", "output_tokens")
    return (
        incoming or estimate(input_text),
        outgoing or estimate(output_text),
        "含文本估算" if incoming is None or outgoing is None else "平台上报",
    )


def usage_update(state: Mapping, spec, result=None, warn_ratio=0.8) -> dict[str, Any]:
    """每次 Crew 成功时调用一次。spec 为路由实际选中的 ModelSpec。"""
    incoming = result.tokens_in if result else 0
    outgoing = result.tokens_out if result else 0
    cost = result.est_cost_usd if result else 0.0
    total_in = state.get("total_tokens_in", 0) + incoming
    total_out = state.get("total_tokens_out", 0) + outgoing
    total_cost = state.get("total_cost_usd", 0.0) + cost
    source = getattr(result, "usage_source", "平台上报") if result else "本次无可统计用量"
    model = f"{spec.tier}:{spec.key} ({spec.model})" if spec else "未选择模型"
    used = incoming + outgoing
    windows = getattr(result, "windows", ())
    peak = max((x["input_tokens"] + x["output_tokens"] for x in windows), default=used)
    lines = [
        "【用量仪表盘】",
        "输出语言：简体中文",
        f"当前模型：{model}",
        f"本次消耗：输入 {incoming:,} / 输出 {outgoing:,} / 合计 {used:,} tokens"
        f"，估算费用 {cost:.6f} USD（{source}）",
        f"累计消耗：输入 {total_in:,} / 输出 {total_out:,} / 合计 {total_in + total_out:,} tokens"
        f"，估算费用 {total_cost:.6f} USD",
    ]
    window = spec.context_window if spec else 0
    cliff = spec.context_cliff_tokens if spec else 0
    if window > 0 and result:
        lines.append(
            f"上下文窗口：总容量 {window:,} / 单次最高占用约 {peak:,}（{peak / window:.2%}）"
            f" / 剩余可用约 {max(0, window - peak):,} tokens"
        )
    else:
        lines.append("上下文窗口：暂无可用估算")
    if cliff > 0 and result:
        remaining = cliff - peak
        if remaining <= 0:
            note = "已达到阈值" if not remaining else f"已超过阈值约 {-remaining:,} tokens"
        else:
            note = "已接近阈值" if peak >= cliff * warn_ratio else ""
        lines.append(
            f"距加价悬崖（{cliff:,}）：还剩约 {max(0, remaining):,} tokens"
            + (f"，{note}" if note else "")
        )
    else:
        lines.append("距加价悬崖：暂无可用估算")
    return {
        "last_tokens_in": incoming, "last_tokens_out": outgoing, "last_cost_usd": cost,
        "total_tokens_in": total_in, "total_tokens_out": total_out, "total_cost_usd": total_cost,
        "usage_snapshot": {
            "source": source, "window": window if result else 0,
            "cliff": cliff if result else 0, "used": peak,
            "warning": bool(result and cliff and peak >= cliff * warn_ratio),
        },
        "usage_panel": "\n".join(lines),
    }
