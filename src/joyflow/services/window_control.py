"""Show/hide control for the main window (``window()`` command).

Tk widgets must only be touched from the window's own thread, while the
``window()`` command runs on the executor worker thread. This object is the
thread-safe hand-off: ``request()`` queues an action and tracks visibility,
the window poll loop drains the queue and applies it on the Tk thread.
"""

from __future__ import annotations

import threading
from collections import deque

Actions = ("show", "hide")


class WindowControl:
    """Queue show/hide requests for the main control window."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # ``None`` = the window loop is not running yet (headless mode, or the
        # main window has not opened): ``on``/``toggle`` must be refused.
        self._visible: bool | None = None
        self._pending: deque[str] = deque()

    @property
    def visible(self) -> bool | None:
        with self._lock:
            return self._visible

    def set_visible(self, visible: bool) -> None:
        """Update the state (called from the window thread)."""
        with self._lock:
            self._visible = visible

    def request(self, value: str) -> str | None:
        """Queue ``show``/``hide`` for a ``toggle``/``on``/``off`` request.

        Returns the queued action, or ``None`` when the window is unavailable
        (``off`` always succeeds, like hiding the virtual keyboard)."""
        with self._lock:
            visible = self._visible
            if value == "off":
                self._pending.append("hide")
                return "hide"
            if visible is None:
                return None
            if value == "on":
                self._pending.append("show")
                return "show"
            action = "hide" if visible else "show"
            self._pending.append(action)
            return action

    def drain(self) -> list[str]:
        """Pop the queued actions for the window thread to apply."""
        with self._lock:
            actions = list(self._pending)
            self._pending.clear()
        return actions


__all__ = ["WindowControl"]
