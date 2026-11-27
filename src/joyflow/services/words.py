"""Words overlay service.

The words panel is a Tk canvas panel (``ui/words_overlay.py``) shown by the
``words()`` command: blocks of words and phrases that are copied to the
clipboard on click. It stays open until the user closes it (✕ corner,
Escape, or a second ``words()`` call — the command toggles). The edit mode
(✎) reports each confirmed change through ``on_words_changed``; the app
persists it to ``data/words.toml`` (see ``services/words_store.py``), which
is re-read at every open — the file is the source of truth.

The controller is thread-safe: ``open``/``hide`` come from the executor
worker thread, ``on_copy``/``on_words_changed``/``on_close`` come from the Tk
panel thread, and every session transition goes through the same lock. The
panel is only created when the app runtime is ready (desktop mode, flagged
by ``ui.window``); headless runs report "unavailable" instead.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from joyflow.domain.settings import WordsSettings
from joyflow.ui.panel_position import clean_offset

LOGGER = logging.getLogger("joyflow.words")

OverlayFactory = Callable[["WordsRequest"], Any]


def set_clipboard_text(text: str) -> None:
    """Put ``text`` on the Windows clipboard (CF_UNICODETEXT, UTF-16).

    Own implementation through user32 instead of the Tk clipboard: the data
    must survive after panel windows are destroyed, and it must work from
    any thread. Every function gets an explicit prototype: without them
    ctypes truncates the 64-bit ``HGLOBAL`` handles to 32-bit ``int`` and
    ``GlobalLock`` fails. Raises OSError when the clipboard cannot be opened
    (rare, another application holding it): the caller logs and keeps the
    panel.
    """
    import ctypes
    from ctypes import wintypes

    if not text:
        return
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    if not user32.OpenClipboard(wintypes.HWND(0)):
        raise OSError("Unable to open the clipboard")
    try:
        user32.EmptyClipboard()
        characters = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(characters)
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not handle:
            raise OSError("GlobalAlloc failed for the clipboard")
        target = kernel32.GlobalLock(handle)
        if not target:
            kernel32.GlobalFree(handle)
            raise OSError("GlobalLock failed for the clipboard")
        try:
            ctypes.memmove(target, characters, size)
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise OSError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()


@dataclass(frozen=True)
class WordsOptions:
    """Look, placement and content of the words panel.

    ``layout`` carries the ``[words]`` settings (enabled flag excluded, the
    caller refuses to open when it is false); ``words`` are the stored texts
    and ``breaks`` the ``new_row`` indices of data/words.toml. They all take
    part in the equality check, so editing the file rebuilds an open panel
    on the next command.
    """

    layout: WordsSettings = field(default_factory=WordsSettings)
    words: tuple[str, ...] = ()
    breaks: frozenset[int] = frozenset()
    position: str = "center"
    # Custom offsets in px from the left/top screen edges (None = use the
    # ``position`` preset for that axis), from [words] in settings.toml.
    x: int | None = None
    y: int | None = None
    # Move the pointer to the middle of the panel when it shows.
    center_cursor: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.layout, WordsSettings):
            object.__setattr__(self, "layout", WordsSettings())
        object.__setattr__(self, "position", (
            self.position if self.position in {
                "center", "bottom", "top", "left", "right"
            } else "center"
        ))
        object.__setattr__(self, "x", clean_offset(self.x))
        object.__setattr__(self, "y", clean_offset(self.y))
        object.__setattr__(self, "center_cursor", bool(self.center_cursor))
        object.__setattr__(self, "words", tuple(str(text) for text in self.words))
        object.__setattr__(self, "breaks", frozenset(self.breaks))


@dataclass(frozen=True)
class WordsRequest:
    """Everything the panel needs to draw and report the user's actions.

    ``on_copy`` receives the copied text, ``on_words_changed`` the new word
    list after each confirmed edit, ``on_close`` nothing; all are already
    wired back into the session.
    """

    options: WordsOptions
    on_copy: Callable[[str], None]
    on_words_changed: Callable[[tuple[str, ...]], None]
    on_close: Callable[[], None]
    center_cursor: Callable[[int, int], None] | None = None


class WordsWindow(Protocol):
    """Anything the controller can dismiss: today the Tk panel, thread-safe."""

    def close(self) -> None: ...


class WordsOverlay:
    """Thread-safe controller of the words overlay panel."""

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
        self._options: WordsOptions | None = None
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
    def options(self) -> WordsOptions | None:
        with self._lock:
            return self._options

    # -- lifecycle -----------------------------------------------------
    def open(
        self,
        options: WordsOptions,
        *,
        on_copy: Callable[[str], None],
        on_words_changed: Callable[[tuple[str, ...]], None],
    ) -> bool:
        """Show the words panel; returns False when unavailable (headless...).

        Called while open with the same options: no-op success. With
        different options: the panel is rebuilt so the new words actually
        apply.
        """
        with self._lock:
            if not self._runtime_ready.is_set():
                return False
            if self._window is not None:
                if self._options == options:
                    return True
                self._dismiss_locked()
            self._options = options
            request = WordsRequest(
                options=options,
                on_copy=on_copy,
                on_words_changed=on_words_changed,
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
                LOGGER.exception("Unable to open the words panel")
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
        """The user pressed ✕ or Escape: drop the session."""
        with self._lock:
            self._window = None
            self._options = None
        if self._on_closed is not None:
            try:
                self._on_closed()
            except Exception:  # noqa: BLE001 - callbacks only log
                LOGGER.exception("Words on_closed callback failed")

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
            LOGGER.exception("Unable to dismiss the words panel")

    def _tk_overlay_factory(self, request: WordsRequest) -> Any:
        """Default panel: the Tk canvas words panel (imported lazily)."""
        from joyflow.ui.words_overlay import WordsPanel

        return WordsPanel(
            request.options.words,
            breaks=request.options.breaks,
            layout=request.options.layout,
            position=request.options.position,
            x=request.options.x,
            y=request.options.y,
            on_copy=request.on_copy,
            on_words_changed=request.on_words_changed,
            on_close=request.on_close,
            center_cursor=request.center_cursor,
        )


__all__ = [
    "WordsOptions",
    "WordsOverlay",
    "WordsRequest",
    "WordsWindow",
    "OverlayFactory",
    "set_clipboard_text",
]
