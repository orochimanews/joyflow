"""Application exit and restart handling.

``quit()`` and ``restart()`` run on the executor worker thread, so the actual
shutdown must happen elsewhere: the main entry point registers a handler, and
``AppExitManager`` runs it on a detached thread. That thread can then call
``executor.stop()`` safely because it is never the calling worker itself.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable

LOGGER = logging.getLogger("joyflow.app_exit")

# The relaunched instance sleeps this long before probing the port, so the old
# process has time to release it (shutdown joins take up to ~2 s on Windows).
RESTART_DELAY_S = 3.0

ExitHandler = Callable[[bool], None]


class AppExitManager:
    """Bridge between the executor commands and the main entry point."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._handler: ExitHandler | None = None

    def set_handler(self, handler: ExitHandler | None) -> None:
        with self._lock:
            self._handler = handler

    def request(self, restart: bool) -> bool:
        """Schedule the registered exit handler; False when none is available."""
        with self._lock:
            handler = self._handler
        if handler is None:
            LOGGER.error("Exit requested but no handler is registered")
            return False
        threading.Thread(
            target=handler,
            args=(restart,),
            name="joyflow-exit",
            daemon=True,
        ).start()
        return True


def relaunch_command() -> list[str]:
    """Command line that starts a fresh Joyflow instance."""
    if getattr(sys, "frozen", False):  # PyInstaller executable
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, "-m", "joyflow", *sys.argv[1:]]


def spawn_relauncher(delay_s: float = RESTART_DELAY_S) -> None:
    """Start a detached copy that boots after the current process exits."""
    command = relaunch_command() + ["--delay-start", str(delay_s)]
    env = os.environ.copy()
    if getattr(sys, "frozen", False):  # PyInstaller executable
        # PyInstaller >= 6.10 treats a process spawned from a frozen onefile
        # app as a worker sub-process that reuses the parent's extraction
        # directory (_MEIxxxx). That directory is deleted when the current
        # instance exits, so the relaunched instance crashes with
        # ModuleNotFoundError (e.g. "_sqlite3"). PYINSTALLER_RESET_ENVIRONMENT
        # tells the bootloader to start as a fresh top-level process instead.
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    LOGGER.info("Restarting Joyflow: %s", subprocess.list2cmdline(command))
    try:
        subprocess.Popen(  # noqa: S603 - fixed, self-built command line
            command,
            env=env,
            creationflags=creationflags,
            close_fds=True,
        )
    except OSError:
        LOGGER.exception("Unable to spawn the new Joyflow instance")
        raise


__all__ = ["AppExitManager", "RESTART_DELAY_S", "relaunch_command", "spawn_relauncher"]
