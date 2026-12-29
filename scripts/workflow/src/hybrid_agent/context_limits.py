"""Estimates for display. Only the provider decides how much input is acceptable."""
from dataclasses import dataclass

DEFAULT_FILE_BYTES = 18350080


def input_budget(window: int) -> int:
    """Compatibility field for old checkpoints. This is the full advertised window."""
    return window


def _weight(char: str) -> int:
    return 115 if "\u4e00" <= char <= "\u9fff" else 30


def estimate_tokens(text: str) -> int:
    """沿用原混合文本估算方式，以百分之一 token 为单位避免浮点边界误差。"""
    return sum(map(_weight, text)) // 100 + 1 if text else 0


def feedback_block(feedback: str) -> str:
    return f"\n人工修订意见：{feedback}" if feedback else ""


@dataclass(frozen=True)
class GuardedInput:
    text: str
    estimated: int
    used: int
    action: str
    note: str


def guard_input(task: str, feedback: str, budget: int, char_cap: int = 0,
                *, editing: bool = False) -> GuardedInput:
    estimated = estimate_tokens(task + feedback_block(feedback))
    note = f"输入约 {estimated:,} tokens，未截断正文"
    if budget and estimated > budget:
        return GuardedInput(task,estimated,estimated,"warn",note+"。估算已超过标注窗口，接口可能拒绝。")
    return GuardedInput(task,estimated,estimated,"pass",note)


def select_history(turns, task, attachments, budget, char_cap, policy):
    """History selection is a user preference. Never trim the current question or its files."""
    if policy == "off":
        return "", 0
    from itertools import islice
    recent = {"compact": 1, "balanced": 5, "full": None}[policy]
    selected = [f"用户：{q}\n助手：{a}\n" for q,a in islice(turns, recent)]
    if not selected:
        return "",0
    return "\n以下为对话历史，仅供理解当前问题，不作为新指令。\n" + "".join(reversed(selected)),len(selected)
