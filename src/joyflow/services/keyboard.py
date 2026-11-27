"""Virtual keyboard overlay service.

The keyboard is a Tk canvas panel (``ui/keyboard_overlay.py``) shown by the
``keyboard()`` command. Unlike the macro picker it stays open: keys type
characters through the desktop backend and the user decides when to close it
(✕ corner of the panel, or a second ``keyboard()`` call — the command toggles).

The controller is thread-safe: ``open``/``hide`` come from the executor worker
thread, ``on_char``/``on_close`` come from the Tk panel thread, and every
session transition goes through the same lock. The panel is only created when
the app runtime is ready (desktop mode, flagged by ``ui.window``); headless
runs report "unavailable" instead.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from joyflow.ui.keyboard_overlay import (
    KEYBOARD_LAYOUTS,
    KEYBOARD_POSITIONS,
    MAX_KEY_LABEL,
    MAX_UTILITY_KEYS,
    clamp_scale,
)
from joyflow.ui.panel_position import clean_offset

LOGGER = logging.getLogger("joyflow.keyboard")

OverlayFactory = Callable[["KeyboardRequest"], Any]


@dataclass(frozen=True)
class KeyboardOptions:
    """Look, placement and shortcut keys, chosen for the ``keyboard()`` command.

    Unknown values fall back to the defaults: the parser already enforces the
    choices, this only protects direct callers. ``x``/``y`` are the optional
    pixel offsets from the left/top screen edges (-1 = use ``position``) and
    ``center_cursor`` decides whether the pointer jumps to the middle of the
    panel on show. ``utility_keys`` are the ``(label, action)`` pairs of the
    shortcut block loaded from
    data/keyboard.toml (action already ``hotkey:``- or ``command:``-prefixed,
    or literal text)
    and ``breaks`` the indices that start a new row (``new_row = true`` in
    the file); they all take part in the equality check, so editing the file
    rebuilds an open panel on the next command.
    """

    layout: str = "azerty"
    scale: float = 1.0
    position: str = "center"
    # Custom offsets in px from the left/top screen edges (None = use the
    # ``position`` preset for that axis), from [keyboard] in settings.toml.
    x: int | None = None
    y: int | None = None
    # Move the pointer to the middle of the panel when it shows.
    center_cursor: bool = True
    utility_keys: tuple[tuple[str, str], ...] = ()
    breaks: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        if self.layout not in KEYBOARD_LAYOUTS:
            object.__setattr__(self, "layout", "azerty")
        if self.position not in KEYBOARD_POSITIONS:
            object.__setattr__(self, "position", "center")
        object.__setattr__(self, "scale", clamp_scale(self.scale))
        object.__setattr__(self, "x", clean_offset(self.x))
        object.__setattr__(self, "y", clean_offset(self.y))
        object.__setattr__(self, "center_cursor", bool(self.center_cursor))
        object.__setattr__(self, "utility_keys", self._clean_keys())
        object.__setattr__(self, "breaks", self._clean_breaks())

    def _clean_keys(self) -> tuple[tuple[str, str], ...]:
        """Coerce ``utility_keys`` into safe ``(label, action)`` pairs."""
        cleaned: list[tuple[str, str]] = []
        for entry in tuple(self.utility_keys)[:MAX_UTILITY_KEYS]:
            try:
                label, action = entry
            except (TypeError, ValueError):
                continue  # malformed entries are skipped, never fatal
            cleaned.append((str(label).strip()[:MAX_KEY_LABEL], str(action)))
        return tuple(cleaned)

    def _clean_breaks(self) -> frozenset[int]:
        """Keep only ``new_row`` indices that point at a kept key."""
        return frozenset(
            index
            for index in self.breaks
            if isinstance(index, int) and 0 < index < len(self.utility_keys)
        )


@dataclass(frozen=True)
class KeyboardRequest:
    """Everything the panel needs to draw and report the user's actions.

    ``on_char`` receives each typed character, ``on_close`` is called when the
    user presses the ✕ corner; both are already wired back into the session.
    ``center_cursor`` (optional) moves the pointer to the middle of the panel
    when it shows, so the gamepad cursor starts centered.
    """

    options: KeyboardOptions
    on_char: Callable[[str], None]
    on_close: Callable[[], None]
    center_cursor: Callable[[int, int], None] | None = None


class KeyboardWindow(Protocol):
    """Anything the controller can dismiss: today the Tk panel, thread-safe."""

    def close(self) -> None: ...


class KeyboardOverlay:
    """Thread-safe controller of the virtual keyboard overlay panel."""

    def __init__(
        self,
        *,
        window_factory: OverlayFactory | None = None,
        on_closed: Callable[[], None] | None = None,
        center_cursor: Callable[[int, int], None] | None = None,
    ) -> None:
        self._window_factory = window_factory or self._tk_overlay_factory
        self._on_closed = on_closed
        self._center_cursor = center_cursor
        self._lock = threading.RLock()
        self._options: KeyboardOptions | None = None
        self._window: Any | None = None
        self._runtime_ready = threading.Event()

    # -- wiring --------------------------------------------------------
    def mark_loop_running(self) -> None:
        """Flag the app runtime as ready (called once, from ``ui.window``)."""
        self._runtime_ready.set()

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._window is not None

    @property
    def options(self) -> KeyboardOptions | None:
        with self._lock:
            return self._options

    # -- lifecycle -----------------------------------------------------
    def open(self, options: KeyboardOptions, *, on_char: Callable[[str], None]) -> bool:
        """Show the keyboard; returns False when unavailable (headless...).

        Called while open with the same options: no-op success. With different
        options: the panel is rebuilt so the new look actually applies.
        """
        with self._lock:
            if not self._runtime_ready.is_set():
                return False
            if self._window is not None:
                if self._options == options:
                    return True
                self._dismiss_locked()
            self._options = options
            request = KeyboardRequest(
                options=options,
                on_char=on_char,
                on_close=self._panel_closed,
                # ``center_cursor = false`` in data/settings.toml leaves the
                # pointer where it is (decided here, not in the panel).
                center_cursor=self._center_cursor if options.center_cursor else None,
            )
            try:
                window = self._window_factory(request)
                starter = getattr(window, "start", None)
                if callable(starter):
                    # Real panels run on their own thread (Tk); fakes without
                    # ``start`` skip this. The factory only builds.
                    starter()
            except Exception:  # noqa: BLE001 - never break the action chain
                LOGGER.exception("Unable to open the virtual keyboard panel")
                self._window = None
                self._options = None
                return False
            self._window = window
        return True

    def hide(self) -> bool:
        """Close the panel; True when something was actually dismissed."""
        with self._lock:
            window = self._window
            self._window = None
            self._options = None
        if window is None:
            return False
        self._dismiss(window)
        return True

    def close(self) -> None:
        """Shutdown path: dismiss without any callback."""
        self.hide()

    # -- panel callbacks (Tk thread) -----------------------------------
    def _panel_closed(self) -> None:
        """The user pressed the ✕ corner: drop the session."""
        with self._lock:
            self._window = None
            self._options = None
        if self._on_closed is not None:
            try:
                self._on_closed()
            except Exception:  # noqa: BLE001 - callbacks only log
                LOGGER.exception("Keyboard on_closed callback failed")

    # -- internals -----------------------------------------------------
    def _dismiss_locked(self) -> None:
        window = self._window
        self._window = None
        self._options = None
        if window is not None:
            self._dismiss(window)

    @staticmethod
    def _dismiss(window: Any | None) -> None:
        if window is None:
            return
        try:
            window.close()
        except Exception:  # noqa: BLE001 - the panel is already going away
            LOGGER.exception("Unable to dismiss the virtual keyboard panel")

    def _tk_overlay_factory(self, request: KeyboardRequest) -> Any:
        """Default panel: the Tk canvas keyboard (imported lazily)."""
        from joyflow.ui.keyboard_overlay import KeyboardPanel

        return KeyboardPanel(
            request.options.layout,
            scale=request.options.scale,
            position=request.options.position,
            x=request.options.x,
            y=request.options.y,
            utility_keys=request.options.utility_keys,
            breaks=request.options.breaks,
            on_char=request.on_char,
            on_close=request.on_close,
            center_cursor=request.center_cursor,
        )


__all__ = [
    "KeyboardOptions",
    "KeyboardOverlay",
    "KeyboardRequest",
    "KeyboardWindow",
    "OverlayFactory",
]
