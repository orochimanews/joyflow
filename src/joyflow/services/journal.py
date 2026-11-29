"""In-memory event journal and action usage statistics.

No database: events live in a bounded deque and action counters in a dict,
both wiped on exit. This is enough for the integration tests and for a quick
diagnostic during a session. When a persistent trace is useful (debugging,
tests), set ``JOYFLOW_JOURNAL_FILE`` to a path: every event is appended there
as a plain-text line.
"""

from __future__ import annotations

import logging
import os
import threading
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

LOGGER = logging.getLogger("joyflow.journal")

MAX_EVENTS = 2000


def _env_file_path() -> Path | None:
    raw = os.getenv("JOYFLOW_JOURNAL_FILE", "").strip()
    return Path(raw) if raw else None


class EventJournal:
    """Thread-safe, in-memory event log and action counters.

    ``log_event`` and ``record_action`` never raise: a journaling problem
    must never crash the engine.
    """

    def __init__(self, file_path: Path | None = None) -> None:
        self._events: deque[dict] = deque(maxlen=MAX_EVENTS)
        self._action_stats: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._next_id = 1
        self._file_path = file_path if file_path is not None else _env_file_path()

    # -- writes -------------------------------------------------------
    def log_event(
        self,
        level: str,
        category: str,
        message: str,
        detail: str | None = None,
    ) -> None:
        try:
            with self._lock:
                event = {
                    "id": self._next_id,
                    "created_at": datetime.now(UTC),
                    "level": level.lower(),
                    "category": category,
                    "message": message,
                    "detail": detail,
                }
                self._next_id += 1
                self._events.append(event)
            self._append_line(event)
        except Exception:  # noqa: BLE001 - logging must never crash the app
            LOGGER.exception("Unable to record event: %s", message)

    def record_action(self, name: str) -> None:
        try:
            with self._lock:
                stat = self._action_stats.setdefault(
                    name, {"count": 0, "last_used_at": None}
                )
                stat["count"] += 1
                stat["last_used_at"] = datetime.now(UTC)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to record action %s", name)

    # -- reads --------------------------------------------------------
    def recent_events(self, limit: int = 100, level: str | None = None) -> list[dict]:
        limit = max(1, min(500, limit))
        with self._lock:
            events = list(self._events)
        events.reverse()  # newest first, like the former SQL ORDER BY
        if level:
            events = [event for event in events if event["level"] == level.lower()]
        return [dict(event) for event in events[:limit]]

    def top_actions(self, limit: int = 6) -> list[dict]:
        with self._lock:
            stats = [dict(stat, name=name) for name, stat in self._action_stats.items()]
        stats.sort(key=lambda stat: (-stat["count"], stat["name"]))
        return stats[:max(1, limit)]

    # -- optional plain-text sink --------------------------------------
    def _append_line(self, event: dict) -> None:
        if self._file_path is None:
            return
        stamp = event["created_at"].strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        line = f"{stamp} [{event['level']:<7}] [{event['category']}] {event['message']}"
        if event["detail"]:
            line += f" — {event['detail']}"
        self._file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._file_path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
