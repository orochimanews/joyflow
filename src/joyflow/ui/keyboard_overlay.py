"""On-screen virtual keyboard drawn on a Tk canvas.

A borderless, always-on-top panel with clickable keys: clicking a key types
its character through ``on_char`` (wired to the desktop backend of the app).
The window is styled with ``WS_EX_NOACTIVATE`` so clicking it never steals
the focus: the caret stays in the window being typed into and the synthesized
keystrokes land there.

Besides the letters, the shortcut block at the very bottom (Copier, Coller...)
is fully defined by ``data/keyboard.toml`` (loaded by
``services/keyboard_keys.py``) and passed as ``utility_keys``; it wraps onto
as many rows as needed, honors ``new_row`` breaks (like the macro picker)
and may even be emptied — Échap and Suppr stay ordinary entries of that
file. The special row between the letters and the shortcuts holds the
arrow keys (← → ↑ ↓, ``hotkey:`` combos through the desktop backend) and
the one-shot modifiers Maj and Sym — Sym turns every key above into a
digit or a special character (1 2 3 @ € < > { } ...), like a second shift
for symbols. There is no digit row anymore (user request): the digits
live in the first Sym row, above the first letter row.

Unlike the macro picker the keyboard stays open until the user closes it
(✕ corner) or hides it with another ``keyboard()`` command — pressing a key
never dismisses it. Options (layout, scale, placement via ``position`` and
the custom ``x``/``y`` offsets from the left/top screen edges) are chosen by
the ``keyboard()`` command and applied when the panel is built.

Same thread discipline as ``ui/overlay.py`` and ``ui/macro_overlay.py``: the
window lives on its own daemon thread and the Tcl interpreter is freed on that
very thread. Only the primary screen is supported. The window never takes
keyboard focus, so Escape cannot work: closing goes through the ✕ corner or
the ``keyboard()`` command.
"""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable

from joyflow.ui.panel_position import PANEL_POSITIONS, clean_offset
from joyflow.ui.panel_position import panel_origin as _placement
from joyflow.ui.winstyles import apply_overlay_styles, toplevel_hwnd

LOGGER = logging.getLogger("joyflow.ui.keyboard_overlay")

_OPACITY = 0.92  # readable over bright windows, still shows what is behind

# Layout, in logical units multiplied by ``scale``.
_KEY_W = 58
_KEY_H = 46
_GAP = 7
_PAD = 12
_TITLE_H = 32
_COLS = 10  # every regular row is exactly 10 keys wide
_CLOSE_SIZE = 30  # the quit button is deliberately bigger than a key
# Special row: fixed-width specials, the space bar fills what is left.
# Sym replaced the Windows key: like Maj, it arms a one-shot layer that
# turns every key above into a special character, so the space bar keeps a
# modest share of the row. Échap and Suppr left the row (user request):
# they are ordinary data/keyboard.toml entries now, and the arrows joined
# it just after the space (left, right, up, down — user order).
_SPECIAL_W = {
    "shift": 88,
    "sym": 58,
    "left": 40,
    "right": 40,
    "up": 40,
    "down": 40,
    "backspace": 74,
    "enter": 96,
}
_SPECIAL_ORDER = (
    "shift", "sym", "space", "left", "right", "up", "down", "backspace", "enter",
)

_MIN_SCALE = 0.5
_MAX_SCALE = 2.0
_DEFAULT_SCALE = 1.0

KEYBOARD_LAYOUTS = ("azerty", "qwerty")
KEYBOARD_POSITIONS = PANEL_POSITIONS

# Special keys emit control characters understood by pynput typing.
_SPECIAL_CHARS = {"space": " ", "backspace": "\b", "enter": "\n"}

# Prefix marking a hotkey action emitted by the panel and executed by the
# controller through ``DesktopInput.hotkey``: comma-separated pynput combos,
# run in order ("hotkey:home,shift+end").
HOTKEY_PREFIX = "hotkey:"

# Prefix marking a command action emitted by the panel and executed through
# the same executor as macros and profile actions ("command:volume(...)"").
# Several commands are serialized back to back (one ``COMMAND_SEPARATOR``
# between each raw string); the controller splits and parses them there.
COMMAND_PREFIX = "command:"
COMMAND_SEPARATOR = "\x1e"  # record separator: cannot appear in a TOML value

# Arrows are not characters: they go through the hotkey channel (pynput
# Key names resolved by the desktop backend).
_SPECIAL_HOTKEYS = {
    "left": HOTKEY_PREFIX + "left",
    "right": HOTKEY_PREFIX + "right",
    "up": HOTKEY_PREFIX + "up",
    "down": HOTKEY_PREFIX + "down",
}

# Symbol layer, armed one-shot by the Sym key (like Maj): every key above
# the special row then shows and types the character stored here. The digit
# row was removed from the panel (user request), so the first Sym row brings
# the numbers back over the first letter row; the two other rows hold the
# 20 most useful symbols, picked from the former four symbol rows and the
# old digit-row shifts (French accents é è ç à, apostrophe, parentheses...
# the rare ones — ² ³ ~ # ` ´ ^ ¨ £ ‹ › µ § ù × ÷ … * | \ " " – — are gone).
_SYM_ROWS: dict[str, tuple[tuple[str, ...], ...]] = {
    "azerty": (
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
        ("'", "é", "è", "ç", "à", "@", "€", "$", "%", "+"),
        ("-", "_", "«", "»", "<", ">", "(", ")", "{", "}"),
    ),
    "qwerty": (
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
        ("'", "é", "è", "ç", "à", "@", "$", "€", "%", "+"),
        ("-", "_", "«", "»", "#", "&", "(", ")", "{", "}"),
    ),
}

# Row index where the utility block starts: after the letters (rows 0-2) and
# the special keys (row 3) — at the very bottom of the panel. The whole block
# comes from data/keyboard.toml; sane caps keep the panel on screen: at most
# MAX_UTILITY_ROWS rows of short labels.
_UTILITY_ROW_INDEX = 4
MAX_UTILITY_ROWS = 4
MAX_UTILITY_KEYS = 30
MAX_KEY_LABEL = 12

_POLL_MS = 40

# Palette shared with the other overlays.
_BG = "#0b0e14"
_BORDER = "#2c3446"
_BLOCK = "#161b26"
_BLOCK_HOVER = "#1c2434"
_ACCENT = "#54d6b6"
_TEXT = "#e7ecf3"
_MUTED = "#8b94a7"


def _pair_row(chars: str, shifted: str | None = None) -> tuple[tuple[str, str], ...]:
    """Pair every character with its shifted version (uppercase by default)."""
    return tuple(
        (char, shifted[index] if shifted else char.upper())
        for index, char in enumerate(chars)
    )


# One regular key = (unshifted, shifted). Every layout has 3 regular rows of
# exactly _COLS keys: two letter rows, then letters + punctuation. The digit
# row is gone (user request): the digits live in the first Sym layer row.
_ROWS: dict[str, tuple[tuple[tuple[str, str], ...], ...]] = {
    "azerty": (
        _pair_row("azertyuiop"),
        _pair_row("qsdfghjklm"),
        _pair_row("wxcvbn") + ((",", "?"), (";", "."), (":", "/"), ("!", "§")),
    ),
    "qwerty": (
        _pair_row("qwertyuiop"),
        _pair_row("asdfghjkl;"),
        _pair_row("zxcvbnm") + ((",", "<"), (".", ">"), ("/", "?")),
    ),
}


def keyboard_rows(layout: str) -> tuple[tuple[tuple[str, str], ...], ...]:
    """Regular key rows as ``(unshifted, shifted)`` pairs (3 rows × 10 keys)."""
    rows = _ROWS.get(layout)
    if rows is None:
        raise ValueError(
            f"disposition inconnue '{layout}' (choix : {', '.join(KEYBOARD_LAYOUTS)})"
        )
    return rows


def sym_rows(layout: str) -> tuple[tuple[str, ...], ...]:
    """Symbol layer of a layout (3 rows × 10 characters), shown by Sym."""
    rows = _SYM_ROWS.get(layout)
    if rows is None:
        raise ValueError(
            f"disposition inconnue '{layout}' (choix : {', '.join(KEYBOARD_LAYOUTS)})"
        )
    return rows


def key_label(
    layout: str, row: int, col: int, *, shift: bool = False, sym: bool = False
) -> str:
    """Character shown by the key ``(row, col)`` for the armed modifiers.

    The Sym layer wins over Maj (arming one disarms the other in the panel,
    so the two never combine); without any, the unshifted character.
    """
    if sym:
        return sym_rows(layout)[row][col]
    pair = keyboard_rows(layout)[row][col]
    return pair[1] if shift else pair[0]


def utility_positions(
    utility_count: int, breaks: frozenset[int] = frozenset()
) -> tuple[tuple[int, int], ...]:
    """Grid ``(row, col)`` of each utility key, ``_COLS`` keys per row.

    An index listed in ``breaks`` starts a new row before that key — the
    keyboard.toml twin of the macro picker's ``new_row`` (a no-op before the
    first key or right after a natural wrap). Rows are capped to
    ``MAX_UTILITY_ROWS`` so the panel stays on screen: keys beyond the cap
    are simply absent from the result, callers drop them.
    """
    rows: list[list[tuple[int, int]]] = []
    current: list[tuple[int, int]] = []
    for index in range(max(0, int(utility_count))):
        if current and index in breaks:
            rows.append(current)
            current = []
        if len(rows) >= MAX_UTILITY_ROWS:
            break
        current.append((len(rows), len(current)))
        if len(current) == _COLS:
            rows.append(current)
            current = []
    if current:
        rows.append(current)
    return tuple(pos for row in rows for pos in row)


def utility_row_count(
    utility_count: int = 0, breaks: frozenset[int] = frozenset()
) -> int:
    """Rows taken by the utility block (_COLS keys per row, 0 when empty)."""
    positions = utility_positions(utility_count, breaks)
    return positions[-1][0] + 1 if positions else 0


def clamp_scale(scale: float) -> float:
    """Clamp the requested scale to the supported range."""
    try:
        value = float(scale)
    except (TypeError, ValueError):
        return _DEFAULT_SCALE
    if math.isnan(value) or math.isinf(value):
        return _DEFAULT_SCALE
    return max(_MIN_SCALE, min(_MAX_SCALE, value))


def panel_size(
    layout: str, scale: float = 1.0, utility_count: int = 0, breaks: frozenset[int] = frozenset()
) -> tuple[int, int]:
    """Window size ``(width, height)`` for a layout at the given scale.

    ``utility_count`` is the number of shortcut keys loaded from
    ``data/keyboard.toml`` and ``breaks`` the indices that force a new row
    (``new_row = true`` in the file): each used row adds one key-height.
    """
    keyboard_rows(layout)  # validate the layout early
    s = clamp_scale(scale)
    rows = 3 + utility_row_count(utility_count, breaks) + 1  # letters, specials, utility
    width = 2 * _PAD * s + _COLS * _KEY_W * s + (_COLS - 1) * _GAP * s
    height = _TITLE_H * s + rows * _KEY_H * s + (rows - 1) * _GAP * s + _PAD * s
    return round(width), round(height)


def key_rect(row: int, col: int, scale: float = 1.0) -> tuple[int, int, int, int]:
    """Canvas rectangle ``(x0, y0, x1, y1)`` of the regular key ``(row, col)``."""
    s = clamp_scale(scale)
    x0 = _PAD * s + col * (_KEY_W * s + _GAP * s)
    y0 = _TITLE_H * s + row * (_KEY_H * s + _GAP * s)
    return round(x0), round(y0), round(x0 + _KEY_W * s), round(y0 + _KEY_H * s)


def special_rects(
    width: int, scale: float = 1.0, utility_count: int = 0
) -> dict[str, tuple[int, int, int, int]]:
    """Rectangles of the bottom row: shift, sym, space (fills), the arrows
    (left, right, up, down), backspace, enter."""
    s = clamp_scale(scale)
    y0 = _TITLE_H * s + 3 * (_KEY_H * s + _GAP * s)  # row 3, below the letters
    inner = width - 2 * _PAD * s
    fixed = sum(w * s for w in _SPECIAL_W.values())
    space_w = max(20.0, inner - fixed - (len(_SPECIAL_ORDER) - 1) * _GAP * s)
    x = _PAD * s
    rects: dict[str, tuple[int, int, int, int]] = {}
    for name in _SPECIAL_ORDER:
        w = space_w if name == "space" else _SPECIAL_W[name] * s
        rects[name] = (round(x), round(y0), round(x + w), round(y0 + _KEY_H * s))
        x += w + _GAP * s
    return rects


def close_rect(width: int, scale: float = 1.0) -> tuple[int, int, int, int]:
    """Canvas rectangle of the ✕ close zone, inside the title row."""
    s = clamp_scale(scale)
    x1 = width - _PAD * s
    cy = _TITLE_H * s / 2
    size = _CLOSE_SIZE * s
    return round(x1 - size), round(cy - size / 2), round(x1), round(cy + size / 2)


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

    Delegates to ``ui/panel_position.py`` (shared with the macro picker):
    ``position`` is the named preset, ``x``/``y`` the optional pixel
    offsets from the left/top screen edges that override it axis by axis.
    """
    return _placement(width, height, screen_w, screen_h, position, x=x, y=y)


def _in_rect(px: float, py: float, rect: tuple[int, int, int, int]) -> bool:
    x0, y0, x1, y1 = rect
    return x0 <= px <= x1 and y0 <= py <= y1


def hit_target(
    px: float,
    py: float,
    layout: str,
    scale: float = 1.0,
    utility_count: int = 0,
    breaks: frozenset[int] = frozenset(),
) -> tuple[str, ...] | None:
    """Element under ``(px, py)``: ``("key", r, c)``, ``("utility", index)``,
    ``("special", name)``, ``("close",)`` or ``None``.

    The utility index is the position in the ``utility_keys`` tuple given to
    the panel, placed on the grid by ``utility_positions`` (``breaks`` are
    the ``new_row`` indices from data/keyboard.toml).
    """
    width, _ = panel_size(layout, scale, utility_count, breaks)
    if _in_rect(px, py, close_rect(width, scale)):
        return ("close",)
    for row in range(3):
        for col in range(_COLS):
            if _in_rect(px, py, key_rect(row, col, scale)):
                return ("key", row, col)
    for flat, (row, col) in enumerate(
        utility_positions(max(0, utility_count), breaks)
    ):
        if _in_rect(px, py, key_rect(_UTILITY_ROW_INDEX + row, col, scale)):
            return ("utility", flat)
    for name, rect in special_rects(width, scale, utility_count).items():
        if _in_rect(px, py, rect):
            return ("special", name)
    return None


class KeyboardPanel:
    """Semi-transparent virtual keyboard drawn on a Tk canvas.

    ``on_char`` receives each typed character (letters, digits, symbols,
    space, backspace as ``\\b``, enter as ``\\n``); ``on_close`` is called
    when the user presses the ✕ corner. ``center_cursor`` (optional) is
    called once, when the window shows, with the panel center: the keyboard
    is driven with the gamepad cursor, so it starts in the middle. All of
    them may be invoked from the overlay thread. ``close`` is safe from any
    thread and waits (briefly) for the window to disappear, unless it is
    called from the overlay thread itself.
    """

    def __init__(
        self,
        layout: str,
        *,
        scale: float = 1.0,
        position: str = "center",
        x: int | None = None,
        y: int | None = None,
        utility_keys: tuple[tuple[str, str], ...] = (),
        breaks: frozenset[int] = frozenset(),
        on_char: Callable[[str], None],
        on_close: Callable[[], None],
        center_cursor: Callable[[int, int], None] | None = None,
        opacity: float = _OPACITY,
    ) -> None:
        keyboard_rows(layout)  # raises on an unknown layout, before any Tk work
        self._layout = layout
        self._scale = clamp_scale(scale)
        self._position = position if position in KEYBOARD_POSITIONS else "center"
        # Custom offsets in px from the left/top screen edges (settings.toml);
        # None keeps the ``position`` preset for that axis.
        self._x = clean_offset(x)
        self._y = clean_offset(y)
        self._utility_keys = tuple(
            (str(label).strip()[:MAX_KEY_LABEL], str(action))
            for label, action in tuple(utility_keys)[:MAX_UTILITY_KEYS]
        )
        # Indices that start a new utility row (keyboard.toml ``new_row``,
        # like the macro picker); clamped to the keys actually present.
        self._breaks = frozenset(
            index
            for index in breaks
            if isinstance(index, int) and 0 < index < len(self._utility_keys)
        )
        # The row cap may drop trailing keys: keep both lists consistent.
        self._positions = utility_positions(len(self._utility_keys), self._breaks)
        self._utility_keys = self._utility_keys[: len(self._positions)]
        self._utility_count = len(self._utility_keys)
        self._on_char = on_char
        self._on_close = on_close
        self._center_cursor = center_cursor
        self._opacity = opacity
        self._closing = threading.Event()
        self._thread: threading.Thread | None = None
        # Touched by the overlay thread only, once the Tk window exists.
        self._root = None
        self._canvas = None
        self._hover: tuple[str, ...] | None = None
        self._shift = False
        self._sym = False
        self._finished = False
        self._fg_before = 0
        self._center: tuple[int, int] | None = None

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        """Show the panel on a daemon thread; failures report ``on_close``."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run, name="joyflow-keyboard", daemon=True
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
            LOGGER.exception("Unable to open the virtual keyboard panel")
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
            self._run_callback("close", self._on_close)

    def _enable_thread_dpi_awareness(self) -> None:
        """Sharp rendering on scaled displays, without touching other threads."""
        try:
            import ctypes

            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
        except Exception:  # noqa: BLE001 - older Windows keeps the default scaling
            LOGGER.debug("Thread DPI awareness unavailable for the keyboard", exc_info=True)

    def _pump(self) -> None:
        if self._closing.is_set():
            self._shutdown()
            return
        # Tk can recreate the wrapper window while the map settles, silently
        # dropping the anti-activation style: re-check it on every tick.
        self._ensure_no_activate()
        try:
            self._root.after(_POLL_MS, self._pump)
        except Exception:  # noqa: BLE001 - the window is already gone
            pass

    def _show(self) -> None:
        width, height = panel_size(self._layout, self._scale, self._utility_count, self._breaks)
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x, y = panel_origin(width, height, screen_w, screen_h, self._position, self._x, self._y)
        self._fg_before = self._foreground_hwnd()
        self._root.geometry(f"{width}x{height}+{x}+{y}")
        self._root.attributes("-alpha", self._opacity)
        self._canvas.config(width=width, height=height)
        self._draw(width)
        self._root.deiconify()
        # Re-assert topmost after mapping (same Windows quirk as the macro
        # panel); the no-activation style is (re)applied by the pump loop.
        self._root.attributes("-topmost", True)
        self._ensure_no_activate()
        self._center = (x + width // 2, y + height // 2)
        self._move_cursor_to_center()
        LOGGER.info(
            "Keyboard panel shown %dx%d+%d+%d (%s, ×%g, %s)",
            width, height, x, y, self._layout, self._scale, self._position,
        )

    def _move_cursor_to_center(self) -> None:
        """Put the pointer on the middle of the panel, once, on show.

        The keyboard is driven with the gamepad cursor: starting from the
        center gives an equal reach in every direction. The callback runs on
        this very (DPI aware) thread, so the coordinates stay physical pixels.
        """
        if self._center_cursor is None or self._center is None:
            return
        try:
            self._center_cursor(*self._center)
        except Exception:  # noqa: BLE001 - a dead backend must not kill the panel
            LOGGER.exception("Unable to move the cursor to the keyboard center")

    @staticmethod
    def _foreground_hwnd() -> int:
        try:
            import ctypes

            return int(ctypes.windll.user32.GetForegroundWindow())
        except Exception:  # noqa: BLE001 - no restore possible without ctypes
            return 0

    def _ensure_no_activate(self) -> None:
        """Keep ``WS_EX_TOOLWINDOW`` and ``WS_EX_NOACTIVATE`` on the wrapper
        window, and never hold the focus: clicking a key must not move the
        focus away from the window being typed into, or the typed characters
        would land in the panel."""
        root = self._root
        if root is None:
            return
        try:
            import ctypes

            hwnd = toplevel_hwnd(root)
            if not hwnd:
                return
            apply_overlay_styles(hwnd, no_activate=True)
            user32 = ctypes.windll.user32
            if self._fg_before and user32.GetForegroundWindow() == hwnd:
                self._restore_foreground(user32, hwnd)
        except Exception:  # noqa: BLE001 - purely cosmetic window styles
            LOGGER.debug("Keyboard window styles not applied", exc_info=True)

    def _restore_foreground(self, user32, own_hwnd: int) -> None:  # noqa: ANN001
        """Give the focus back to the window active before the panel opened."""
        try:
            if user32.IsWindow(self._fg_before):
                user32.SetForegroundWindow(self._fg_before)
            del own_hwnd
        except Exception:  # noqa: BLE001 - best effort, Windows may refuse
            LOGGER.debug("Keyboard could not restore the foreground window", exc_info=True)

    # -- drawing ---------------------------------------------------------
    def _draw(self, width: int) -> None:
        canvas = self._canvas
        canvas.delete("all")
        _, height = panel_size(self._layout, self._scale, self._utility_count, self._breaks)
        s = self._scale
        # Accent frame so the panel reads as an overlay even over dark windows.
        canvas.create_rectangle(0, 0, width, height, fill=_BG, outline=_ACCENT, width=2)
        canvas.create_text(
            _PAD * s,
            _TITLE_H * s / 2,
            text="Clavier virtuel",
            anchor="w",
            fill=_MUTED,
            font=("Segoe UI", max(8, round(10 * s)), "bold"),
        )
        self._paint_close(hover=False)
        self._paint_keys()

    def _paint_keys(self) -> None:
        for row in range(3):
            for col in range(_COLS):
                self._paint_key(row, col, hover=False)
        for flat in range(len(self._utility_keys)):
            self._paint_utility(flat, hover=False)
        width = panel_size(self._layout, self._scale, self._utility_count, self._breaks)[0]
        for name in special_rects(width, self._scale, self._utility_count):
            self._paint_special(name, hover=False)

    def _paint_close(self, *, hover: bool) -> None:
        """The quit button: a full key-sized block in the title row."""
        canvas = self._canvas
        tag = "close"
        canvas.delete(tag)
        width, _ = panel_size(self._layout, self._scale, self._utility_count, self._breaks)
        x0, y0, x1, y1 = close_rect(width, self._scale)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if hover else _BLOCK,
            outline=_ACCENT if hover else _BORDER,
            tags=(tag,),
        )
        canvas.create_text(
            (x0 + x1) / 2,
            (y0 + y1) / 2,
            text="✕",
            fill=_TEXT if hover else _MUTED,
            font=("Segoe UI", max(11, round(14 * self._scale)), "bold"),
            tags=(tag,),
        )

    def _paint_utility(self, flat: int, *, hover: bool) -> None:
        """A utility hotkey key (Copier, Coller, Sél. tout...), label centered."""
        canvas = self._canvas
        tag = f"utility{flat}"
        canvas.delete(tag)
        row, col = self._positions[flat]
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + row, col, self._scale)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if hover else _BLOCK,
            outline=_ACCENT if hover else _BORDER,
            tags=(tag,),
        )
        canvas.create_text(
            (x0 + x1) / 2,
            (y0 + y1) / 2,
            text=self._utility_keys[flat][0],
            fill=_TEXT,
            font=("Segoe UI", max(8, round(10 * self._scale))),
            tags=(tag,),
        )

    def _paint_key(self, row: int, col: int, *, hover: bool) -> None:
        canvas = self._canvas
        tag = f"key{row}-{col}"
        canvas.delete(tag)
        text = key_label(self._layout, row, col, shift=self._shift, sym=self._sym)
        x0, y0, x1, y1 = key_rect(row, col, self._scale)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if hover else _BLOCK,
            outline=_ACCENT if hover else _BORDER,
            tags=(tag,),
        )
        canvas.create_text(
            (x0 + x1) / 2,
            (y0 + y1) / 2,
            text=text,
            fill=_TEXT,
            font=("Segoe UI", max(9, round(13 * self._scale)), "bold"),
            tags=(tag,),
        )

    def _paint_special(self, name: str, *, hover: bool) -> None:
        canvas = self._canvas
        tag = f"special-{name}"
        canvas.delete(tag)
        x0, y0, x1, y1 = special_rects(
            panel_size(self._layout, self._scale, self._utility_count, self._breaks)[0],
            self._scale,
            self._utility_count,
        )[name]
        armed = (name == "shift" and self._shift) or (name == "sym" and self._sym)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if (hover or armed) else _BLOCK,
            outline=_ACCENT if (hover or armed) else _BORDER,
            tags=(tag,),
        )
        labels = {
            "shift": "⇧",
            "sym": "@",
            "left": "←",
            "right": "→",
            "up": "↑",
            "down": "↓",
            "backspace": "⌫",
            "enter": "↵",
        }
        label = labels.get(name, "")
        if label:
            canvas.create_text(
                (x0 + x1) / 2,
                (y0 + y1) / 2,
                text=label,
                fill=_ACCENT if armed else _TEXT,
                font=("Segoe UI", max(9, round(12 * self._scale)), "bold"),
                tags=(tag,),
            )

    # -- events ----------------------------------------------------------
    def _bind(self) -> None:
        canvas = self._canvas
        canvas.bind("<Button-1>", self._on_click)
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", lambda event: self._set_hover(None))

    def _on_click(self, event) -> None:  # noqa: ANN001 - Tk event
        target = hit_target(
            event.x, event.y, self._layout, self._scale, self._utility_count, self._breaks
        )
        if target is None:
            return
        if target[0] == "close":
            self._finish_close()
        elif target[0] == "key":
            _, row, col = target
            char = key_label(
                self._layout, row, col, shift=self._shift, sym=self._sym
            )
            self._consume_one_shot()
            self._emit(char)
        elif target[0] == "utility":
            self._consume_one_shot()
            self._emit(self._utility_keys[target[1]][1])
        else:
            name = target[1]
            if name == "shift":
                self._shift = not self._shift
                self._sym = False  # the layers are exclusive
                self._paint_keys()
            elif name == "sym":
                self._sym = not self._sym
                self._shift = False
                self._paint_keys()
            elif name in _SPECIAL_CHARS:
                self._emit(_SPECIAL_CHARS[name])
            elif name in _SPECIAL_HOTKEYS:
                self._emit(_SPECIAL_HOTKEYS[name])

    def _on_motion(self, event) -> None:  # noqa: ANN001 - Tk event
        target = hit_target(
            event.x, event.y, self._layout, self._scale, self._utility_count, self._breaks
        )
        self._set_hover(target)
        self._canvas.config(cursor="hand2" if target is not None else "")

    def _set_hover(self, target: tuple[str, ...] | None) -> None:
        if target == self._hover:
            return
        old, self._hover = self._hover, target
        if old is not None:
            self._repaint_target(old, hover=False)
        if target is not None:
            self._repaint_target(target, hover=True)

    def _repaint_target(self, target: tuple[str, ...], *, hover: bool) -> None:
        if target[0] == "key":
            self._paint_key(target[1], target[2], hover=hover)
        elif target[0] == "utility":
            self._paint_utility(target[1], hover=hover)
        elif target[0] == "special":
            self._paint_special(target[1], hover=hover)
        elif target[0] == "close":
            self._paint_close(hover=hover)

    def _consume_one_shot(self) -> None:
        """One-shot modifiers: the next typed character consumed them."""
        if self._shift or self._sym:
            self._shift = False
            self._sym = False
            self._paint_keys()

    def _emit(self, char: str) -> None:
        if self._finished or not char or self._on_char is None:
            return
        # pynput types into the foreground window: if the panel somehow holds
        # the focus, hand it back first or the character lands in the panel.
        try:
            import ctypes

            user32 = ctypes.windll.user32
            root = self._root
            if root is not None and self._fg_before:
                hwnd = int(user32.GetParent(root.winfo_id()) or root.winfo_id())
                if hwnd and user32.GetForegroundWindow() == hwnd:
                    self._restore_foreground(user32, hwnd)
        except Exception:  # noqa: BLE001 - best effort only
            LOGGER.debug("Keyboard could not restore the foreground window", exc_info=True)
        self._run_callback("char", self._on_char, char)

    # -- completion ------------------------------------------------------
    def _finish_close(self) -> None:
        if self._finished:
            return
        self._finished = True
        self._shutdown()
        self._run_callback("close", self._on_close)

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
            LOGGER.exception("Keyboard panel %s callback failed", kind)


__all__ = [
    "COMMAND_PREFIX",
    "COMMAND_SEPARATOR",
    "HOTKEY_PREFIX",
    "KEYBOARD_LAYOUTS",
    "KEYBOARD_POSITIONS",
    "MAX_KEY_LABEL",
    "MAX_UTILITY_KEYS",
    "MAX_UTILITY_ROWS",
    "KeyboardPanel",
    "clamp_scale",
    "close_rect",
    "hit_target",
    "key_label",
    "key_rect",
    "keyboard_rows",
    "panel_origin",
    "panel_size",
    "special_rects",
    "sym_rows",
    "utility_positions",
    "utility_row_count",
]
