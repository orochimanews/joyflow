"""Logging setup: readable console output plus a rotating UTF-8 log file."""

from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

from joyflow.paths import ensure_directory

LOGGER_NAME = "joyflow"
_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def ensure_standard_streams() -> None:
    """Give windowed PyInstaller builds usable stdout/stderr.

    With ``console=False`` Windows provides no console handles, so
    ``sys.stdout``/``sys.stderr`` are ``None``. Uvicorn and logging expect
    writable streams and crash otherwise. Redirect them to ``os.devnull`` and
    keep the real logs in the rotating file handler.
    """
    import os

    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


class _SafeConsoleHandler(logging.StreamHandler):
    """Console handler that never crashes on a legacy Windows code page."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            super().emit(record)
        except UnicodeEncodeError:
            message = self.format(record).encode("ascii", errors="replace").decode("ascii")
            stream = self.stream
            stream.write(message + self.terminator)
            stream.flush()


def setup_logging(data_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure the ``joyflow`` logger once and return it."""
    logger = logging.getLogger(LOGGER_NAME)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if getattr(logger, "_joyflow_configured", False):
        for handler in logger.handlers:
            handler.setLevel(numeric_level)
        return logger

    log_dir = ensure_directory(data_dir / "logs")
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "joyflow.log",
        maxBytes=1_500_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(_FORMAT))

    console_handler = _SafeConsoleHandler(stream=sys.stdout)
    console_handler.setFormatter(logging.Formatter(_FORMAT))

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False
    logger._joyflow_configured = True  # type: ignore[attr-defined]
    logger.debug("Logging initialised (level=%s, data_dir=%s)", level, data_dir)
    return logger
