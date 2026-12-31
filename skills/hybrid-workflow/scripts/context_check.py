"""Read one Codex window's latest usage estimate or assess supplied counts. No writes."""
import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID


def current_log():
    raw = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if not raw:
        return None
    ident = UUID(raw)
    if ident.version != 7:
        return None
    # Limit lookup to the current thread and its creation date across time zones.
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    day = datetime.fromtimestamp((ident.int >> 80) / 1000).date()
    candidates = []
    for offset in (0, -1, 1):
        folder = base / (day + timedelta(days=offset)).strftime("%Y/%m/%d")
        candidates.extend(folder.glob(f"rollout-*-{ident}.jsonl"))
    return candidates[0] if len(candidates) == 1 else None


def latest_usage(log):
    """Use the last request only. Do not carry readings across a reset or turn."""
    if log is None:
        return None
    with log.open("rb") as f:
        size = f.seek(0, os.SEEK_END)
        start = max(0, size - 8 * 1024 * 1024)
        if start:
            # If the boundary lands on a line break, keep the entire next event.
            f.seek(start - 1)
            f.readline()
        else:
            f.seek(0)
        tail = f.read().splitlines()
    for line in reversed(tail):
        if not line.strip():
            continue
        # Field order and payload length vary across Codex log versions.
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            return None
        if not isinstance(event, dict) or event.get("type") == "compacted":
            return None
        if event.get("type") != "event_msg":
            continue
        payload = event.get("payload")
        if not isinstance(payload, dict):
            return None
        kind = payload.get("type")
        if kind in ("task_started", "task_complete", "turn_aborted",
                    "context_compacted", "thread_rolled_back"):
            return None
        if kind != "token_count":
            continue
        info = payload.get("info")
        if not isinstance(info, dict):
            return None
        usage = info.get("last_token_usage")
        if not isinstance(usage, dict):
            return None
        used = usage.get("total_tokens")
        window = info.get("model_context_window")
        timestamp = event.get("timestamp")
        if (type(used) is int and type(window) is int and used > 0 and window > 0
                and isinstance(timestamp, str) and timestamp.strip()):
            return used, window, timestamp
        return None
    return None


def assess(used, window, extra=None):
    projected = used + (extra or 0)
    if projected * 100 >= 80 * window:
        action = "handoff_first"
    elif projected * 100 >= 75 * window:
        action = "prioritize_handoff"
    elif projected * 100 >= 65 * window:
        action = "prepare"
    else:
        action = "normal"
    return dict(used_tokens=used, window_tokens=window, percent=round(100 * used / window, 3),
                projected_percent=None if extra is None else round(100 * projected / window, 3),
                action=action)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--used-tokens", type=int)
    parser.add_argument("--window-tokens", type=int)
    parser.add_argument("--next-tokens", type=int, help="Expected additional tokens in this window")
    args = parser.parse_args()
    if args.next_tokens is not None and args.next_tokens < 0:
        parser.error("--next-tokens must be nonnegative")
    if args.used_tokens is not None or args.window_tokens is not None:
        if args.used_tokens is None or args.used_tokens < 0 or not args.window_tokens or args.window_tokens < 1:
            parser.error("Supply both a nonnegative used count and a positive window size")
        return dict(source="provided", **assess(args.used_tokens, args.window_tokens, args.next_tokens))
    try:
        reading = latest_usage(current_log())
    except (ValueError, TypeError, OSError, OverflowError, KeyError, AttributeError):
        reading = None
    if not reading:
        return dict(source="unavailable", action="unknown", percent=None, projected_percent=None)
    used, window, at = reading
    return dict(source="codex_last_request_estimate", sampled_at=at,
                **assess(used, window, args.next_tokens))


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=True))
