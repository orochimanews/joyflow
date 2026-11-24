"""SQLite persistence: activity log and action usage statistics.

SQLModel is the ORM. The database is intentionally small and local; schema
creation happens automatically at startup (no migration framework yet).
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlmodel import Field, Session, SQLModel, select

LOGGER = logging.getLogger("joyflow.db")


def utc_now() -> datetime:
    return datetime.now(UTC)


class EventLog(SQLModel, table=True):
    __tablename__ = "event_log"

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)
    level: str = Field(default="info", index=True)
    category: str = Field(default="app", index=True)
    message: str
    detail: str | None = None


class ActionStat(SQLModel, table=True):
    __tablename__ = "action_stat"

    name: str = Field(primary_key=True)
    count: int = 0
    last_used_at: datetime | None = None


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Database:
    """Thin, thread-safe facade around a local SQLite file."""

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = db_path
        self._write_lock = threading.Lock()
        self._engine: Engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 5.0},
            pool_pre_ping=True,
        )
        SQLModel.metadata.create_all(self._engine)
        with self._engine.connect() as connection:
            connection.execute(text("PRAGMA journal_mode=WAL"))
            connection.commit()
        LOGGER.info("Database ready: %s", db_path)

    # -- writes -------------------------------------------------------
    def log_event(
        self,
        level: str,
        category: str,
        message: str,
        detail: str | None = None,
    ) -> None:
        try:
            with self._write_lock, Session(self._engine) as session:
                session.add(
                    EventLog(
                        level=level.lower(),
                        category=category,
                        message=message,
                        detail=detail,
                    )
                )
                session.commit()
        except Exception:  # noqa: BLE001 - logging must never crash the app
            LOGGER.exception("Unable to write event log entry: %s", message)

    def record_action(self, name: str) -> None:
        try:
            with self._write_lock, Session(self._engine) as session:
                stat = session.get(ActionStat, name)
                if stat is None:
                    stat = ActionStat(name=name, count=0)
                stat.count += 1
                stat.last_used_at = utc_now()
                session.add(stat)
                session.commit()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to update action statistics for %s", name)

    # -- reads --------------------------------------------------------
    def recent_events(self, limit: int = 100, level: str | None = None) -> list[dict]:
        limit = max(1, min(500, limit))
        with Session(self._engine) as session:
            statement = select(EventLog).order_by(EventLog.created_at.desc(), EventLog.id.desc())
            if level:
                statement = statement.where(EventLog.level == level.lower())
            statement = statement.limit(limit)
            rows = session.exec(statement).all()
        return [
            {
                "id": row.id,
                "created_at": _as_utc(row.created_at),
                "level": row.level,
                "category": row.category,
                "message": row.message,
                "detail": row.detail,
            }
            for row in rows
        ]

    def top_actions(self, limit: int = 6) -> list[dict]:
        with Session(self._engine) as session:
            statement = select(ActionStat).order_by(ActionStat.count.desc()).limit(limit)
            rows = session.exec(statement).all()
        return [
            {
                "name": row.name,
                "count": row.count,
                "last_used_at": _as_utc(row.last_used_at),
            }
            for row in rows
        ]

    def close(self) -> None:
        self._engine.dispose()
