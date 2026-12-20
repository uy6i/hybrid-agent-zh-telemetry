from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AuditEvent:
    timestamp: str
    run_id: str
    thread_id: str
    node: str
    status: str
    tier: str = ""
    model: str = ""
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    est_cost_usd: float = 0.0
    error: str = ""
    details: dict[str, Any] | None = None


class AuditLogger:
    """追加写入式 JSONL 审计日志，确保每次状态跃迁、重试、人工介入与熔断都可追溯。"""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        *,
        run_id: str,
        thread_id: str,
        node: str,
        status: str,
        tier: str = "",
        model: str = "",
        latency_ms: int = 0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        est_cost_usd: float = 0.0,
        error: str = "",
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            timestamp=datetime.now(timezone.utc).isoformat(),
            run_id=run_id,
            thread_id=thread_id,
            node=node,
            status=status,
            tier=tier,
            model=model,
            latency_ms=latency_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            est_cost_usd=round(est_cost_usd, 6),
            error=error,
            details=details or {},
        )
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
        return event

    def read_thread(self, thread_id: str) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        events: list[dict[str, Any]] = []
        with self.log_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                if record.get("thread_id") == thread_id:
                    events.append(record)
        return events
