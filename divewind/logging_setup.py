"""Structured run logging (JSONL, local only).

Every run writes one JSONL file: one line per event, each with a
monotonic timestamp, a wall-clock timestamp, and the six timing clocks
Freefall's design uses (observation, transport, inference, dispatch,
app response, feedback). Nothing leaves the machine; the log is for the
user to inspect, replay, and benchmark with.

File: <log_dir>/run-<YYYYMMDD-HHMMSS>.jsonl
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class RunLogger:
    """Append-only JSONL logger for one agent run."""

    log_dir: str = "runs"
    path: Path | None = field(default=None, init=False)
    _start: float = field(default_factory=time.monotonic, init=False)
    _events: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        directory = Path(self.log_dir)
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"run-{stamp}.jsonl"

    def log(self, event: str, **fields) -> None:
        """Write one JSON event line."""
        record = {
            "t_monotonic": round(time.monotonic() - self._start, 3),
            "t_utc": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **fields,
        }
        assert self.path is not None
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._events += 1

    def log_step(self, step: int, clocks: dict[str, float], **fields) -> None:
        """Log one loop step with its timing clocks (seconds)."""
        self.log("step", step=step, clocks={k: round(v, 3) for k, v in clocks.items()}, **fields)

    @property
    def events(self) -> int:
        return self._events
