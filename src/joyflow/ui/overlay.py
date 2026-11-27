"""Always-on-top mode indicator square near the bottom-right corner.

A tiny borderless Tk window runs on its own daemon thread and shows the
letter of the active mode. Geometry, gradient colors and per-mode labels come
from ``data/settings.toml`` (``[overlay]``); edit the file by hand then run
the ``refresh()`` command (or restart). Only the primary screen is supported.

While the control window is minimized the square is detached from it (the
shell hides owned windows in that case) so the HUD stays on screen.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from collections.abc import Callable

from joyflow.domain.settings import OverlaySettings, Settings
from joyflow.ui.winstyles import apply_overlay_styles, is_minimized, toplevel_hwnd

LOGGER = logging.getLogger("joyflow.ui.overlay")

_POLL_MS = 300


def label_for_mode(overlay: OverlaySettings, mode: str) -> str:
    """Text displayed for ``mode``: custom label, else the first letter."""
    custom = (overlay.labels.get(mode, "") or "").strip()
    if custom:
        return custom[:8]
    return (mode[:1] or "?").upper()


def blend_colors(top: str, bottom: str, ratio: float) -> str:
    """Linear interpolation between two ``#rrggbb`` colors (ratio 0 -> top)."""
    def channels(color: str) -> tuple[int, int, int]:
        return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]

    start, end = channels(top), channels(bottom)
    return "#" + "".join(f"{round(a + (b - a) * ratio):02x}" for a, b in zip(start, end, strict=True))


def compute_geometry(overlay: OverlaySettings, screen_w: int, screen_h: int) -> tuple[int, int, int]:
    """Return ``(x, y, size)`` so the square sits ``margin_x/y`` px from the
    bottom-right corner, clamped inside the screen."""
    x = max(0, screen_w - overlay.size - overlay.margin_x)
    y = max(0, screen_h - overlay.size - overlay.margin_y)
    return x, y, overlay.size


class ModeOverlay:
    """Small always-on-top mode indicator; safe to start even without Tk."""

    def __init__(
        self,
        settings_provider: Callable[[], Settings],
        status_provider: Callable[[], dict],
    ) -> None:
        self._settings_provider = settings_provider
        self._status_provider = status_provider
        self._lock = threading.Lock()
        self._settings: OverlaySettings = settings_provider().overlay
        self._thread: threading.Thread | None = None
        self._closing = threading.Event()
        # HWND of the control window owning the square (set by the window
        # thread, read by the overlay thread): owned, the square never shows
        # up as its own program in the taskbar, Alt-Tab or Win+Tab.
        self._owner_hwnd = 0
        # Touched by the overlay thread only, once the Tk window exists.
        self._root = None
        self._canvas = None
        self._shown = False
        self._rendered: tuple | None = None

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        """Show the overlay on a daemon thread; failures are logged, never fatal."""
        if self._closing.is_set() or (self._thread is not None and self._thread.is_alive()):
            return
        self._thread = threading.Thread(target=self._run, name="joyflow-overlay", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the overlay thread to close its window within one poll interval."""
        self._closing.set()
        # Give the Tk thread time to destroy its window and free the Tcl
        # interpreter itself; otherwise the main thread crashes at exit with
        # "Tcl_AsyncDelete: async handler deleted by the wrong thread".
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def apply_settings(self, settings: Settings) -> None:
        """Live-update the square; callable from any thread (window, tests)."""
        with self._lock:
            self._settings = settings.overlay.model_copy(deep=True)

    def attach_owner(self, hwnd: int) -> None:
        """Attach the square to the Joyflow control window (any thread).

        Once owned, the square is grouped with the main window: Win+Tab and
        Alt-Tab no longer list it as a separate program. Without a control
        window (``--headless``) the square stays unowned but still hidden
        from the shell by its toolwindow style.
        """
        with self._lock:
            self._owner_hwnd = int(hwnd or 0)

    # -- window thread ---------------------------------------------------
    def _run(self) -> None:
        try:
            import tkinter as tk
        except Exception:  # noqa: BLE001 - tkinter is optional at runtime
            LOGGER.exception("tkinter is unavailable, mode overlay disabled")
            return
        try:
            self._enable_thread_dpi_awareness()
            root = tk.Tk()
        except Exception:  # noqa: BLE001 - a missing display must not kill the app
            LOGGER.exception("Unable to open the mode overlay window")
            return

        self._root = root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.withdraw()
        self._canvas = tk.Canvas(root, highlightthickness=0, bd=0, bg="#11151c")
        self._canvas.pack(fill="both", expand=True)
        self._pump()
        root.mainloop()
        # Free the Tcl interpreter on this very thread: letting the main
        # thread garbage-collect it later crashes with "Tcl_AsyncDelete:
        # async handler deleted by the wrong thread".
        self._canvas = None
        self._root = None
        try:
            root.destroy()
        except Exception:  # noqa: BLE001 - already destroyed by the pump
            pass
        del root

    def _enable_thread_dpi_awareness(self) -> None:
        """Sharp rendering on scaled displays, without touching other threads."""
        try:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
        except Exception:  # noqa: BLE001 - older Windows keeps the default scaling
            LOGGER.debug("Thread DPI awareness unavailable for the overlay", exc_info=True)

    def _pump(self) -> None:
        if self._closing.is_set():
            try:
                self._root.destroy()
            except Exception:  # noqa: BLE001 - the window may already be gone
                pass
            return
        try:
            self._tick()
        except Exception:  # noqa: BLE001 - keep the pump alive on transient errors
            LOGGER.exception("Overlay update failed")
        self._root.after(_POLL_MS, self._pump)

    def _tick(self) -> None:
        with self._lock:
            overlay = self._settings
        status = self._status_provider() or {}
        mode = str(status.get("mode") or "")
        alpha = overlay.opacity / 100.0
        if status.get("joy_enabled") is False:
            alpha = min(alpha, 0.4)
        if not overlay.enabled or not mode:
            if self._shown:
                self._root.withdraw()
                self._shown = False
                self._rendered = None
            return

        text = label_for_mode(overlay, mode)
        key = (
            overlay.size,
            overlay.margin_x,
            overlay.margin_y,
            overlay.background,
            overlay.background_to,
            overlay.text_color,
            round(alpha, 2),
            text,
        )
        if key == self._rendered and self._shown:
            # Nothing to repaint: still keep the shell styles alive, Tk can
            # silently recreate the wrapper window and drop them.
            self._configure_window()
            self._ensure_visible()
            return
        self._rendered = key

        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x, y, size = compute_geometry(overlay, screen_w, screen_h)
        self._root.geometry(f"{size}x{size}+{x}+{y}")
        self._root.attributes("-alpha", alpha)
        self._draw(text, overlay, size)
        self._configure_window()
        if not self._shown:
            self._root.deiconify()
            self._shown = True

    def _draw(self, text: str, overlay: OverlaySettings, size: int) -> None:
        canvas = self._canvas
        canvas.config(width=size, height=size, bg=overlay.background)
        canvas.delete("all")
        # Vertical gradient: one thin rectangle per pixel row (<= 160 items).
        for row in range(size):
            ratio = row / max(1, size - 1)
            color = blend_colors(overlay.background, overlay.background_to, ratio)
            canvas.create_rectangle(0, row, size, row + 1, fill=color, outline="")
        canvas.create_text(
            size / 2,
            size / 2,
            text=text,
            fill=overlay.text_color,
            font=("Segoe UI", max(7, size * 2 // 5), "bold"),
            justify="center",
        )

    def _configure_window(self) -> None:
        """Keep the square out of the taskbar, Alt-Tab and Win+Tab, owned by
        the control window when there is one."""
        try:
            with self._lock:
                owner = self._owner_hwnd
            # Windows hides owned windows while their owner is minimized:
            # detach for that time so the HUD keeps showing the active mode
            # even when the control window sits in the taskbar. The owner is
            # re-attached by a later tick once the window is restored.
            if owner and is_minimized(owner):
                owner = 0
            apply_overlay_styles(
                toplevel_hwnd(self._root), owner_hwnd=owner, no_activate=True
            )
        except Exception:  # noqa: BLE001 - purely cosmetic window styles
            LOGGER.debug("Overlay window styles not applied", exc_info=True)

    def _ensure_visible(self) -> None:
        """Map the square back when the shell hid it (minimized owner)."""
        try:
            if self._root.winfo_viewable():
                return
            # withdraw()+deiconify() forces a remap even when Tk still
            # believes the window is mapped; the styles are re-asserted
            # right after because the remap can drop them.
            self._root.withdraw()
            self._root.deiconify()
            self._configure_window()
        except Exception:  # noqa: BLE001 - keep the pump alive
            LOGGER.debug("Overlay remap failed", exc_info=True)
