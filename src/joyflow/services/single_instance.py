"""Single-instance guard via an exclusive lock file in the data directory.

The OS releases the byte-range lock when the process exits (even after a
crash), so a stale ``data/joyflow.lock`` never blocks the next start. The
relaunched instance from ``restart()`` retries for a few seconds while the
old process shuts down.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

LOGGER = logging.getLogger("joyflow.single_instance")

if sys.platform == "win32":
    import msvcrt
else:  # pragma: no cover - Windows-only project, kept for portability
    import fcntl


class SingleInstanceLock:
    """Exclusive lock on ``<data_dir>/joyflow.lock`` for the process lifetime."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "joyflow.lock"
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self, timeout_s: float = 0.0) -> bool:
        """Hold the lock, retrying up to ``timeout_s`` (restart() overlap)."""
        deadline = time.monotonic() + max(0.0, timeout_s)
        while True:
            if self._try_lock():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.2)

    def release(self) -> None:
        """Drop the lock early; the OS also releases it at process exit."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if sys.platform == "win32":
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:  # pragma: no cover
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            LOGGER.debug("Unable to unlock %s", self.path, exc_info=True)
        try:
            os.close(fd)
        except OSError:
            LOGGER.debug("Unable to close %s", self.path, exc_info=True)

    # -- internals -----------------------------------------------------
    def _try_lock(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
        except OSError:
            LOGGER.exception("Unable to open the lock file %s", self.path)
            return False
        try:
            if sys.platform == "win32":
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:  # pragma: no cover
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        try:
            os.truncate(fd, 0)
            os.write(fd, f"{os.getpid()}\n".encode())
        except OSError:
            LOGGER.debug("Unable to write the lock file content", exc_info=True)
        return True


__all__ = ["SingleInstanceLock"]
