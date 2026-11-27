"""Compact macro picker panel drawn on a Tk Canvas.

Replaces the former fullscreen pywebview picker: a small borderless,
always-on-top Tk window shows the macros of the active profile as clickable
blocks drawn on a canvas. The panel is slightly transparent and placed on
the screen by the ``[macro_picker]`` settings (``position`` preset, or
custom ``x``/``y`` offsets from the left/top screen edges), so it only
appears when the ``macro()`` command opens it (Tk is far cheaper than a
WebView2 window).

Clicking a block reports the macro name through ``on_pick``; the ✕ corner,
Escape or a click outside the panel (focus loss) reports ``on_cancel``.
When ``center_cursor`` is enabled in the settings, the pointer is moved to
the middle of the panel on show (gamepad aiming), like the keyboard panel.

Only the primary screen is supported. Same thread discipline as the mode
square (``ui/overlay.py``): the window lives on its own daemon thread, and
the Tcl interpreter is freed on that very thread.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from joyflow.domain.profile import MacroDef
from joyflow.domain.settings import MacroPickerSettings
from joyflow.ui.panel_position import PANEL_POSITIONS, clean_offset
from joyflow.ui.panel_position import panel_origin as _placement
from joyflow.ui.winstyles import apply_overlay_styles, toplevel_hwnd

LOGGER = logging.getLogger("joyflow.ui.macro_overlay")

_OPACITY = 0.88  # "un petit peu transparent": readable, barely hides the screen

# Default layout (canvas coordinates), mirroring ``MacroPickerSettings``:
# one block = a single name line, centered. Blocks flow on visual rows capped
# at ``columns``; a macro marked ``new_row`` in the TOML profile forces a wrap
# before its block. Everything is overridable from ``data/settings.toml``
# (``[macro_picker]``) — the panel takes a ``layout`` argument.
_DEFAULT_LAYOUT = MacroPickerSettings()
_TITLE_H = 34
_PAD = 14
_CLOSE_SIZE = 22

_POLL_MS = 40

# Palette of the Joyflow overlays.
_BG = "#0b0e14"
_BORDER = "#2c3446"
_BLOCK = "#161b26"
_BLOCK_HOVER = "#1c2434"
_ACCENT = "#54d6b6"
_TEXT = "#e7ecf3"
_MUTED = "#8b94a7"


def layout_rows(
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: MacroPickerSettings = _DEFAULT_LAYOUT,
) -> tuple[tuple[int, ...], ...]:
    """Group block indices ``0..count-1`` into visual rows.

    A row fills up to ``layout.columns`` blocks then wraps; an index listed in
    ``breaks`` also starts a new row (macros marked ``new_row`` in the TOML).
    """
    rows: list[tuple[int, ...]] = []
    current: list[int] = []
    for index in range(count):
        if current and index in breaks:
            rows.append(tuple(current))
            current = []
        current.append(index)
        if len(current) == layout.columns:
            rows.append(tuple(current))
            current = []
    if current:
        rows.append(tuple(current))
    return tuple(rows) or ((),)


def grid_shape(
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: MacroPickerSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int]:
    """Return ``(cols, rows)`` for ``count`` blocks: wide rows, capped columns."""
    rows = layout_rows(count, breaks, layout)
    return max(1, max(len(row) for row in rows)), max(1, len(rows))


def panel_size(
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: MacroPickerSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int]:
    """Window size ``(width, height)`` for ``count`` blocks."""
    cols, rows = grid_shape(count, breaks, layout)
    width = 2 * _PAD + cols * layout.block_width + (cols - 1) * layout.gap
    height = _TITLE_H + rows * layout.block_height + (rows - 1) * layout.gap + _PAD
    return width, height


def panel_origin(
    width: int,
    height: int,
    screen_w: int,
    screen_h: int,
    position: str = "center",
    x: int | None = None,
    y: int | None = None,
) -> tuple[int, int]:
    """Top-left corner of the panel for the requested screen placement.

    Delegates to ``ui/panel_position.py`` (shared with the keyboard panel):
    ``position`` is the named preset, ``x``/``y`` the optional pixel
    offsets from the left/top screen edges that override it axis by axis.
    """
    return _placement(width, height, screen_w, screen_h, position, x=x, y=y)


def block_rect(
    index: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: MacroPickerSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int, int, int]:
    """Canvas rectangle ``(x0, y0, x1, y1)`` of block ``index``."""
    for number, blocks in enumerate(layout_rows(count, breaks, layout)):
        if index in blocks:
            col, row = blocks.index(index), number
            x0 = _PAD + col * (layout.block_width + layout.gap)
            y0 = _TITLE_H + row * (layout.block_height + layout.gap)
            return x0, y0, x0 + layout.block_width, y0 + layout.block_height
    raise ValueError(f"block index {index} out of range for {count} blocks")


def close_rect(width: int) -> tuple[int, int, int, int]:
    """Canvas rectangle of the ✕ cancel zone, inside the title row."""
    x1 = width - _PAD
    cy = _TITLE_H // 2
    return x1 - _CLOSE_SIZE, cy - _CLOSE_SIZE // 2, x1, cy + _CLOSE_SIZE // 2


def hit_block(
    px: int,
    py: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: MacroPickerSettings = _DEFAULT_LAYOUT,
) -> int | None:
    """Index of the block containing ``(px, py)``, or ``None``."""
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count, breaks, layout)
        if x0 <= px <= x1 and y0 <= py <= y1:
            return index
    return None


def _in_rect(px: int, py: int, rect: tuple[int, int, int, int]) -> bool:
    x0, y0, x1, y1 = rect
    return x0 <= px <= x1 and y0 <= py <= y1


class MacroOverlayPanel:
    """Semi-transparent macro picker drawn on a Tk canvas.

    ``on_pick`` receives the macro *name*, ``on_cancel`` is called with no
    argument; both may be invoked from the overlay thread. ``close`` is safe
    from any thread and waits (briefly) for the window to disappear, unless it
    is called from the overlay thread itself — in that case the pump dismisses
    the window and the caller must not block on its own thread.
    """

    def __init__(
        self,
        macros: tuple[MacroDef, ...],
        profile: str,
        *,
        on_pick: Callable[[str], None],
        on_cancel: Callable[[], None],
        opacity: float = _OPACITY,
        layout: MacroPickerSettings | None = None,
        position: str = "center",
        x: int | None = None,
        y: int | None = None,
        center_cursor: Callable[[int, int], None] | None = None,
    ) -> None:
        self._macros = tuple(macros)
        self._layout = layout or MacroPickerSettings()
        # Screen placement (settings.toml ``[macro_picker]``): the custom
        # x/y pixel offsets from the left/top edges override the
        # ``position`` preset axis by axis (None = keep the preset).
        self._position = position if position in PANEL_POSITIONS else "center"
        self._x = clean_offset(x)
        self._y = clean_offset(y)
        self._center_cursor = center_cursor
        # Indices that start a new visual row: macros marked ``new_row`` in
        # the TOML profile (a break before the first block is a no-op).
        self._breaks = frozenset(
            index for index, macro in enumerate(self._macros) if macro.new_row
        ) - {0}
        self._profile = profile
        self._on_pick = on_pick
        self._on_cancel = on_cancel
        self._opacity = opacity
        self._closing = threading.Event()
        self._thread: threading.Thread | None = None
        # Touched by the overlay thread only, once the Tk window exists.
        self._root = None
        self._canvas = None
        self._hover = -1
        self._finished = False
        self._focus_armed = False
        self._fg_before = 0
        self._center: tuple[int, int] | None = None

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        """Show the panel on a daemon thread; failures report ``on_cancel``."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run, name="joyflow-macro-overlay", daemon=True
        )
        self._thread.start()

    def close(self) -> None:
        """Dismiss the panel; safe from any thread."""
        self._closing.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    # -- window thread ---------------------------------------------------
    def _run(self) -> None:
        root = None
        cancelled = False
        try:
            import tkinter as tk

            # No module-level default root: it would keep a cross-thread
            # reference to this window alive at process exit.
            tk.NoDefaultRoot()
            self._enable_thread_dpi_awareness()
            root = tk.Tk()
            self._root = root
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.withdraw()
            self._canvas = tk.Canvas(root, highlightthickness=0, bd=0, bg=_BG)
            self._canvas.pack(fill="both", expand=True)
            self._bind()
            self._show()
            self._pump()
            root.mainloop()
        except Exception:  # noqa: BLE001 - a missing display must not hang the session
            LOGGER.exception("Unable to open the macro picker panel")
            cancelled = not self._finished
        finally:
            # Free the Tcl interpreter on this very thread (see ui/overlay.py):
            # letting another thread garbage-collect it crashes the process
            # with "Tcl_AsyncDelete: async handler deleted by the wrong thread".
            self._canvas = None
            self._root = None
            if root is not None:
                try:
                    root.destroy()
                except Exception:  # noqa: BLE001 - already destroyed by the pump
                    pass
                del root
        if cancelled:
            self._run_callback("cancel", self._on_cancel)

    def _enable_thread_dpi_awareness(self) -> None:
        """Sharp rendering on scaled displays, without touching other threads."""
        try:
            import ctypes

            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
        except Exception:  # noqa: BLE001 - older Windows keeps the default scaling
            LOGGER.debug("Thread DPI awareness unavailable for the macro panel", exc_info=True)

    def _pump(self) -> None:
        if self._closing.is_set():
            self._shutdown()
            return
        # Tk can recreate the wrapper window while the map settles, silently
        # dropping the toolwindow style: re-check it on every tick (cheap).
        self._ensure_toolwindow()
        try:
            self._root.after(_POLL_MS, self._pump)
        except Exception:  # noqa: BLE001 - the window is already gone
            pass

    def _ensure_toolwindow(self) -> None:
        """Keep the panel out of the taskbar, Alt-Tab and Win+Tab.

        No ``WS_EX_NOACTIVATE`` here: unlike the other overlays the picker
        deliberately takes the focus to receive Escape and clicks.
        """
        root = self._root
        if root is None:
            return
        try:
            apply_overlay_styles(toplevel_hwnd(root), no_activate=False)
        except Exception:  # noqa: BLE001 - purely cosmetic window styles
            LOGGER.debug("Macro panel window styles not applied", exc_info=True)

    def _show(self) -> None:
        count = len(self._macros)
        width, height = panel_size(count, self._breaks, self._layout)
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x, y = panel_origin(width, height, screen_w, screen_h, self._position, self._x, self._y)
        self._root.geometry(f"{width}x{height}+{x}+{y}")
        self._root.attributes("-alpha", self._opacity)
        self._canvas.config(width=width, height=height)
        self._draw(width)
        self._root.after(250, lambda: setattr(self, "_focus_armed", True))
        self._fg_before = self._foreground_hwnd()
        self._root.deiconify()
        # Re-assert topmost after mapping: on Windows the flag set before
        # withdraw() can be lost when the borderless window is remapped.
        self._root.attributes("-topmost", True)
        self._root.after(300, self._diagnose)
        try:
            self._root.focus_force()
        except Exception:  # noqa: BLE001 - Windows may refuse the foreground
            LOGGER.debug("Macro panel could not take keyboard focus", exc_info=True)
        # ``center_cursor`` moves the pointer to the middle of the *panel*
        # (not the screen: the placement is configurable now). Runs on this
        # very (DPI aware) thread, so the coordinates stay physical pixels.
        self._center = (x + width // 2, y + height // 2)
        self._move_cursor_to_center()

    def _move_cursor_to_center(self) -> None:
        """Put the pointer on the middle of the panel, once, on show.

        Enabled by ``center_cursor = true`` in ``[macro_picker]``: the picker
        is driven with the gamepad cursor, starting from the center gives an
        equal reach in every direction. The callback runs on this very (DPI
        aware) thread, so the coordinates stay physical pixels.
        """
        if self._center_cursor is None or self._center is None:
            return
        try:
            self._center_cursor(*self._center)
        except Exception:  # noqa: BLE001 - a dead backend must not kill the panel
            LOGGER.exception("Unable to move the cursor to the macro panel center")

    def _diagnose(self) -> None:
        """Log where the panel ended up and what sits above it (visibility bugs)."""
        root = self._root
        if root is None:
            return
        try:
            import ctypes
            import ctypes.wintypes

            root.update_idletasks()
            user32 = ctypes.windll.user32
            hwnd = int(user32.GetParent(root.winfo_id()) or root.winfo_id())
            x, y = root.winfo_rootx(), root.winfo_rooty()
            w, h = root.winfo_width(), root.winfo_height()
            point = ctypes.wintypes.POINT(x + w // 2, y + h // 2)
            top = user32.WindowFromPoint(point)
            top_root = user32.GetAncestor(top, 2) if top else 0  # GA_ROOT
            buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(top_root, buf, 64)
            style = user32.GetWindowLongPtrW(hwnd, -20)
            LOGGER.info(
                "Macro panel shown %dx%d+%d+%d viewable=%s topmost=%s above=%s(%s)",
                w, h, x, y,
                root.winfo_viewable(),
                bool(style & 0x00000008),
                top_root == hwnd,
                buf.value,
            )
        except Exception:  # noqa: BLE001 - diagnostics must never break the panel
            LOGGER.debug("Macro panel diagnosis failed", exc_info=True)

    # -- drawing ---------------------------------------------------------
    def _draw(self, width: int) -> None:
        canvas = self._canvas
        canvas.delete("all")
        count = len(self._macros)
        _, height = panel_size(count, self._breaks, self._layout)
        # Accent frame so the panel reads as an overlay even over dark windows.
        canvas.create_rectangle(0, 0, width, height, fill=_BG, outline=_ACCENT, width=2)
        title = "Macros" + (f" · {self._profile}" if self._profile else "")
        canvas.create_text(
            _PAD,
            _TITLE_H // 2,
            text=title,
            anchor="w",
            fill=_MUTED,
            font=("Segoe UI", 10, "bold"),
        )
        cx0, cy0, cx1, cy1 = close_rect(width)
        canvas.create_text(
            (cx0 + cx1) / 2,
            (cy0 + cy1) / 2,
            text="✕",
            fill=_MUTED,
            font=("Segoe UI", 10),
            tags=("close",),
        )
        for index in range(len(self._macros)):
            self._paint_block(index, hover=False)

    def _paint_block(self, index: int, *, hover: bool) -> None:
        canvas = self._canvas
        tag = f"block{index}"
        canvas.delete(tag)
        macro = self._macros[index]
        x0, y0, x1, y1 = block_rect(index, len(self._macros), self._breaks, self._layout)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if hover else _BLOCK,
            outline=_ACCENT if hover else _BORDER,
            tags=(tag,),
        )
        canvas.create_text(
            (x0 + x1) / 2,
            y0 + self._layout.block_height * 0.5,
            text=macro.display_name or macro.name,
            fill=_TEXT,
            font=("Segoe UI", self._layout.font_size, "bold"),
            tags=(tag,),
        )

    # -- events ----------------------------------------------------------
    def _bind(self) -> None:
        canvas = self._canvas
        canvas.bind("<Button-1>", self._on_click)
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", lambda event: self._set_hover(-1))
        self._root.bind("<Escape>", lambda event: self._cancel())
        self._root.bind("<FocusOut>", self._on_focus_out)

    def _on_click(self, event) -> None:  # noqa: ANN001 - Tk event
        width, _ = panel_size(len(self._macros), self._breaks, self._layout)
        if _in_rect(event.x, event.y, close_rect(width)):
            self._cancel()
            return
        index = hit_block(event.x, event.y, len(self._macros), self._breaks, self._layout)
        if index is not None:
            self._pick(index)

    def _on_motion(self, event) -> None:  # noqa: ANN001 - Tk event
        width, _ = panel_size(len(self._macros), self._breaks, self._layout)
        over_close = _in_rect(event.x, event.y, close_rect(width))
        index = hit_block(event.x, event.y, len(self._macros), self._breaks, self._layout)
        self._set_hover(-1 if (index is None or over_close) else index)
        self._canvas.config(cursor="hand2" if (index is not None or over_close) else "")

    def _set_hover(self, index: int) -> None:
        if index == self._hover:
            return
        if 0 <= self._hover < len(self._macros):
            self._paint_block(self._hover, hover=False)
        self._hover = index
        if 0 <= index < len(self._macros):
            self._paint_block(index, hover=True)

    def _on_focus_out(self, event) -> None:  # noqa: ANN001 - Tk event
        # Clicking another window dismisses the panel, like the former
        # "clic à côté pour annuler" of the fullscreen page. The delay at
        # startup skips the focus settling of the window creation itself.
        # The focus is NOT restored in that case: the user deliberately chose
        # another window.
        if self._focus_armed:
            self._cancel(restore=False)

    # -- completion ------------------------------------------------------
    def _pick(self, index: int) -> None:
        if self._finished or not 0 <= index < len(self._macros):
            return
        self._finished = True
        name = self._macros[index].name
        self._shutdown()
        self._restore_foreground()
        self._run_callback("pick", self._on_pick, name)

    def _cancel(self, *, restore: bool = True) -> None:
        if self._finished:
            return
        self._finished = True
        self._shutdown()
        if restore:
            self._restore_foreground()
        self._run_callback("cancel", self._on_cancel)

    @staticmethod
    def _foreground_hwnd() -> int:
        try:
            import ctypes

            return int(ctypes.windll.user32.GetForegroundWindow())
        except Exception:  # noqa: BLE001 - no restore possible without ctypes
            return 0

    def _restore_foreground(self) -> None:
        """Give the focus back to the window active before the picker opened.

        The picker takes the focus to receive Escape and clicks; without this,
        picking a command like ``keyboard()`` would leave the focus on Joyflow
        and the virtual keyboard would type into its own window.
        """
        hwnd = self._fg_before
        if not hwnd:
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            if user32.IsWindow(hwnd) and user32.GetForegroundWindow() != hwnd:
                user32.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001 - Windows may refuse the switch
            LOGGER.debug("Macro panel could not restore the foreground window", exc_info=True)

    def _shutdown(self) -> None:
        """Destroy the window now (called from the overlay thread only)."""
        self._closing.set()
        root = self._root
        self._root = None
        self._canvas = None
        if root is not None:
            try:
                root.destroy()
            except Exception:  # noqa: BLE001 - already destroyed
                pass

    @staticmethod
    def _run_callback(kind: str, callback: Callable[..., object], *args: object) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:  # noqa: BLE001 - callbacks must never break the panel
            LOGGER.exception("Macro panel %s callback failed", kind)


__all__ = [
    "MacroOverlayPanel",
    "block_rect",
    "close_rect",
    "grid_shape",
    "hit_block",
    "layout_rows",
    "panel_origin",
    "panel_size",
]
