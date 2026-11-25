"""Environment-driven runtime configuration.

Secrets and deployment-specific values belong in ``.env``. Defaults are safe
for a local desktop install.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from joyflow import paths


def _as_int(value: str | None, default: int, *, minimum: int = 1, maximum: int = 65535) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AppConfig:
    """Immutable application configuration loaded from ``.env``."""

    env: str
    log_level: str
    data_dir: Path
    open_window: bool
    tick_hz: int
    project_root: Path

    @property
    def is_development(self) -> bool:
        return self.env.lower() in {"dev", "development", "local"}

    @classmethod
    def load(cls, env_file: Path | None = None) -> AppConfig:
        root = paths.project_root()
        candidate = env_file or (root / ".env")
        if candidate.exists():
            load_dotenv(candidate, override=False)

        return cls(
            env=os.getenv("JOYFLOW_ENV", "development").strip() or "development",
            log_level=os.getenv("JOYFLOW_LOG_LEVEL", "INFO").strip().upper() or "INFO",
            data_dir=paths.data_dir(),
            open_window=_as_bool(os.getenv("JOYFLOW_OPEN_WINDOW"), True),
            tick_hz=_as_int(os.getenv("JOYFLOW_TICK_HZ"), 125, minimum=30, maximum=250),
            project_root=root,
        )
