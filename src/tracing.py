"""Structured JSON tracing for model calls, tool calls, and guardrail events."""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TraceEvent:
    """A single structured trace entry."""

    event_id: str
    timestamp: str
    event_type: str  # "model_call" | "tool_call" | "guardrail" | "agent_step" | "result"
    name: str
    status: str  # "ok" | "error" | "blocked" | "retried" | "quarantined" | "truncated"
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


class TraceRecorder:
    """Collects structured trace events for a task run and saves them as JSON."""

    def __init__(self, task_name: str, backend: str = "local") -> None:
        self.trace_id: str = str(uuid.uuid4())
        self.task_name: str = task_name
        self.backend: str = backend
        self.started_at: str = utc_now_iso()
        self._start_perf: float = time.perf_counter()
        self.events: list[TraceEvent] = []

    def record(
        self,
        event_type: str,
        name: str,
        status: str,
        *,
        latency_ms: float = 0.0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> TraceEvent:
        """Append a new trace event and return it."""
        event = TraceEvent(
            event_id=str(uuid.uuid4())[:8],
            timestamp=utc_now_iso(),
            event_type=event_type,
            name=name,
            status=status,
            latency_ms=round(latency_ms, 3),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            metadata=metadata or {},
        )
        self.events.append(event)
        return event

    def summary(self) -> dict[str, Any]:
        """Compute aggregate counts, latency, and token usage for the trace."""
        total_in = sum(e.input_tokens for e in self.events)
        total_out = sum(e.output_tokens for e in self.events)
        total_latency = round((time.perf_counter() - self._start_perf) * 1000, 3)
        status_counts: dict[str, int] = {}
        for e in self.events:
            status_counts[e.status] = status_counts.get(e.status, 0) + 1
        return {
            "total_events": len(self.events),
            "model_calls": sum(1 for e in self.events if e.event_type == "model_call"),
            "tool_calls": sum(1 for e in self.events if e.event_type == "tool_call"),
            "guardrail_events": sum(1 for e in self.events if e.event_type == "guardrail"),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_tokens": total_in + total_out,
            "duration_ms": total_latency,
            "status_counts": status_counts,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize full trace to a JSON-compatible dict."""
        return {
            "trace_id": self.trace_id,
            "task_name": self.task_name,
            "backend": self.backend,
            "started_at": self.started_at,
            "ended_at": utc_now_iso(),
            "summary": self.summary(),
            "events": [asdict(e) for e in self.events],
        }

    def save(self, path: str | Path) -> Path:
        """Write trace JSON to disk, creating parent directories if needed."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return out_path


def configure_logger(name: str, log_file: str | Path | None = None) -> logging.Logger:
    """Create a structured logger writing to stdout and optionally a log file."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_file is not None:
        lp = Path(log_file)
        lp.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(lp, mode="w", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger
