"""Load/save data/settings.toml with defaults and validation."""

from __future__ import annotations

import logging
import threading
import tomllib
from pathlib import Path
from typing import Any

import tomli_w
from pydantic import ValidationError

from joyflow.domain.settings import Settings
from joyflow.paths import resources_dir

LOGGER = logging.getLogger("joyflow.settings")

_FILE_HEADER = (
    "# Joyflow settings. Edit by hand, then run the refresh() command (or\n"
    "# restart) to apply. The app rewrites the file on a profile switch:\n"
    "# edits and comments made before a refresh() are lost when that happens.\n\n"
)


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``patch`` into ``base`` (returns ``base``)."""
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._settings = Settings()
        self.last_error: str | None = None

    # -- lifecycle ----------------------------------------------------
    def ensure_file(self) -> None:
        if self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        template = resources_dir() / "settings.toml"
        if template.exists():
            self.path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            self.save(Settings())

    def load(self) -> Settings:
        self.ensure_file()
        with self._lock:
            try:
                raw = tomllib.loads(self.path.read_text(encoding="utf-8"))
                self._settings = Settings.model_validate(raw)
                self.last_error = None
            except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
                self.last_error = str(exc)
                LOGGER.exception("Invalid settings file, using defaults: %s", self.path)
                self._settings = Settings()
            return self._settings

    def get(self) -> Settings:
        with self._lock:
            return self._settings.model_copy(deep=True)

    # -- updates ------------------------------------------------------
    def update(self, patch: dict[str, Any]) -> Settings:
        """Merge a partial settings payload, validate and persist it."""
        with self._lock:
            data = self._settings.model_dump()
            deep_merge(data, patch)
            validated = Settings.model_validate(data)
            self.save(validated)
            self._settings = validated
            return validated.model_copy(deep=True)

    def save(self, settings: Settings) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # ``exclude_none`` keeps optional settings (panel placement
            # x/y) out of the file when they are unset: the named preset
            # applies and the key can be added by hand when needed.
            payload = settings.model_dump(exclude_none=True)
            tmp_path = self.path.with_suffix(".toml.tmp")
            tmp_path.write_text(_FILE_HEADER + tomli_w.dumps(payload), encoding="utf-8")
            tmp_path.replace(self.path)
            LOGGER.info("Settings saved to %s", self.path)
