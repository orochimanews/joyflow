"""Compact words panel drawn on a Tk Canvas.

A small borderless, always-on-top Tk window shows the words and phrases of
``data/words.toml`` as editable blocks: each block is a real input (Tk
``Entry``) where the text can be typed directly, and the title row carries
the Copier and Coller buttons. The panel is slightly transparent and placed
on the screen by the ``[words]`` settings (``position`` preset, or custom
``x``/``y`` offsets from the left/top screen edges). When ``center_cursor``
is enabled the pointer is moved to the middle of the panel on show (gamepad
aiming).

- Clicking a block selects it (accent outline) and focuses its input.
- The **⧉** icon of each block copies its word to the clipboard; the block
  flashes and the title shows "Copié ✓". A word is deleted by emptying its
  input (the next save drops it), and the dashed **+ Ajouter** block appends
  a new one.
- Typing in an input edits the word: the change is reported through
  ``on_words_changed`` on Enter, focus-out or closing (the app writes
  ``data/words.toml`` back). The file is re-read at every open — it is the
  source of truth: hand edits apply to the next open.
- Words marked ``new_row = true`` in the file start a new row of blocks.

The panel stays open until the ✕ corner or Escape — copying and pasting are
meant to be repeated. Only the primary screen is supported. Same thread
discipline as the mode square (``ui/overlay.py``): the window lives on its
own daemon thread, and the Tcl interpreter is freed on that very thread. The
panel takes the focus so its inputs can be typed into.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from joyflow.domain.settings import WordsSettings
from joyflow.ui.panel_position import PANEL_POSITIONS, clean_offset
from joyflow.ui.panel_position import panel_origin as _placement
from joyflow.ui.winstyles import apply_overlay_styles, toplevel_hwnd

LOGGER = logging.getLogger("joyflow.ui.words_overlay")

_OPACITY = 0.88  # "un petit peu transparent": readable, barely hides the screen

_TITLE_H = 34
_PAD = 14
_CLOSE_SIZE = 30  # deliberately bigger than a key (same as the keyboard)
_COPY_SIZE = 22  # per-block ⧉ copy icon, next to the input

_POLL_MS = 40
_FLASH_MS = 450

# Sane cap so the panel stays on screen (same value as services/words_store).
MAX_WORDS = 24

# Default layout (canvas coordinates), mirroring ``WordsSettings``: word
# blocks are wide by default because they hold whole phrases.
_DEFAULT_LAYOUT = WordsSettings()

# Palette of the Joyflow overlays.
_BG = "#0b0e14"
_BORDER = "#2c3446"
_BLOCK = "#161b26"
_BLOCK_HOVER = "#1c2434"
_ENTRY_BG = "#10141d"
_ACCENT = "#54d6b6"
_TEXT = "#e7ecf3"
_MUTED = "#8b94a7"


# -- pure geometry (unit-tested without any Tk window) -------------------


def layout_rows(
    count: int,
    breaks: frozenset[int] = frozenset(),
    columns: int = _DEFAULT_LAYOUT.columns,
) -> tuple[tuple[int, ...], ...]:
    """Group block indices ``0..count-1`` into visual rows.

    A row fills up to ``columns`` blocks then wraps; an index listed in
    ``breaks`` also starts a new row (words marked ``new_row`` in the TOML).
    """
    rows: list[tuple[int, ...]] = []
    current: list[int] = []
    for index in range(max(0, int(count))):
        if current and index in breaks:
            rows.append(tuple(current))
            current = []
        current.append(index)
        if len(current) == max(1, int(columns)):
            rows.append(tuple(current))
            current = []
    if current:
        rows.append(tuple(current))
    return tuple(rows) or ((),)


def grid_shape(
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int]:
    """Return ``(cols, rows)`` for ``count`` blocks: wide rows, capped columns."""
    rows = layout_rows(count, breaks, layout.columns)
    return max(1, max(len(row) for row in rows)), max(1, len(rows))


def panel_size(
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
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

    Delegates to ``ui/panel_position.py`` (shared with the macro picker and
    the keyboard): ``position`` is the named preset, ``x``/``y`` the optional
    pixel offsets from the left/top screen edges that override it axis by axis.
    """
    return _placement(width, height, screen_w, screen_h, position, x=x, y=y)


def block_rect(
    index: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int, int, int]:
    """Canvas rectangle ``(x0, y0, x1, y1)`` of block ``index``."""
    for number, blocks in enumerate(layout_rows(count, breaks, layout.columns)):
        if index in blocks:
            col, row = blocks.index(index), number
            x0 = _PAD + col * (layout.block_width + layout.gap)
            y0 = _TITLE_H + row * (layout.block_height + layout.gap)
            return x0, y0, x0 + layout.block_width, y0 + layout.block_height
    raise ValueError(f"block index {index} out of range for {count} blocks")


def close_rect(width: int) -> tuple[int, int, int, int]:
    """Canvas rectangle of the ✕ close zone, inside the title row (right)."""
    x1 = width - _PAD
    cy = _TITLE_H // 2
    return x1 - _CLOSE_SIZE, cy - _CLOSE_SIZE // 2, x1, cy + _CLOSE_SIZE // 2


def copy_rect(
    index: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int, int, int]:
    """Rect of the ⧉ copy icon of block ``index`` (full height, right side)."""
    x0, y0, x1, y1 = block_rect(index, count, breaks, layout)
    return x1 - _COPY_SIZE, y0, x1, y1


def entry_rect(
    index: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> tuple[int, int, int, int]:
    """Rect of the editable input inside block ``index`` (leaves the icon out)."""
    x0, y0, x1, y1 = block_rect(index, count, breaks, layout)
    return x0 + 6, y0 + 5, x1 - _COPY_SIZE - 4, y1 - 5


def _in_rect(px: int, py: int, rect: tuple[int, int, int, int]) -> bool:
    x0, y0, x1, y1 = rect
    return x0 <= px <= x1 and y0 <= py <= y1


def hit_block(
    px: int,
    py: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> int | None:
    """Index of the block containing ``(px, py)``, or ``None``."""
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count, breaks, layout)
        if x0 <= px <= x1 and y0 <= py <= y1:
            return index
    return None


def hit_copy(
    px: int,
    py: int,
    count: int,
    breaks: frozenset[int] = frozenset(),
    layout: WordsSettings = _DEFAULT_LAYOUT,
) -> int | None:
    """Index of the block whose ⧉ copy icon contains ``(px, py)``, or None."""
    for index in range(count):
        if _in_rect(px, py, copy_rect(index, count, breaks, layout)):
            return index
    return None


class WordsPanel:
    """Semi-transparent words panel drawn on a Tk canvas.

    ``on_copy`` receives the copied *text* (the clipboard write itself is the
    app's job), ``on_words_changed`` receives the new word list after each
    confirmed edit and ``on_close`` with no argument when the panel closes.
    All may be invoked from the overlay thread. ``close`` is safe from any
    thread and waits (briefly) for the window to disappear, unless it is
    called from the overlay thread itself.
    """

    def __init__(
        self,
        words: tuple[str, ...],
        *,
        breaks: frozenset[int] = frozenset(),
        layout: WordsSettings | None = None,
        on_copy: Callable[[str], None],
        on_words_changed: Callable[[tuple[str, ...]], None],
        on_close: Callable[[], None],
        position: str = "center",
        x: int | None = None,
        y: int | None = None,
        center_cursor: Callable[[int, int], None] | None = None,
        opacity: float = _OPACITY,
    ) -> None:
        self._words = tuple(str(text) for text in tuple(words)[:MAX_WORDS])
        # Indices that start a new visual row: words marked ``new_row`` in
        # the TOML (a break before the first block is a no-op).
        self._breaks = frozenset(
            index for index in breaks if isinstance(index, int)
        ) - {0}
        self._layout = layout or WordsSettings()
        # Screen placement (settings.toml ``[words]``): the custom x/y pixel
        # offsets from the left/top edges override the ``position`` preset
        # axis by axis (None = keep the preset).
        self._position = position if position in PANEL_POSITIONS else "center"
        self._x = clean_offset(x)
        self._y = clean_offset(y)
        self._center_cursor = center_cursor
        self._on_copy = on_copy
        self._on_words_changed = on_words_changed
        self._on_close = on_close
        self._opacity = opacity
        self._closing = threading.Event()
        self._thread: threading.Thread | None = None
        # Touched by the overlay thread only, once the Tk window exists.
        self._root = None
        self._canvas = None
        self._entries: dict[int, object] = {}
        self._selected = -1
        self._finished = False
        self._flash_after: str | None = None
        self._flash_index = -1
        self._title_id = None
        self._center: tuple[int, int] | None = None

    # -- visible list ----------------------------------------------------
    @property
    def words(self) -> tuple[str, ...]:
        return self._words

    @property
    def selected(self) -> int:
        return self._selected

    # -- block count actually drawn (the "+ Ajouter" block is extra) ------
    def _block_count(self) -> int:
        return len(self._words) + (0 if len(self._words) >= MAX_WORDS else 1)

    def _is_add_block(self, index: int) -> bool:
        return index == len(self._words)

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        """Show the panel on a daemon thread; failures report ``on_close``."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run, name="joyflow-words-overlay", daemon=True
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
            LOGGER.exception("Unable to open the words panel")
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
            # The Entry wrappers of the word blocks hold Tcl objects too:
            # drop them here, on this very thread, or the main thread's GC
            # would free them later and crash the process the same way.
            self._entries = {}
        if cancelled:
            self._run_callback("close", self._on_close)

    def _enable_thread_dpi_awareness(self) -> None:
        """Sharp rendering on scaled displays, without touching other threads."""
        try:
            import ctypes

            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
        except Exception:  # noqa: BLE001 - older Windows keeps the default scaling
            LOGGER.debug("Thread DPI awareness unavailable for the words panel", exc_info=True)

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

        The panel takes the focus so its inputs can be typed into (like the
        macro picker, unlike the virtual keyboard).
        """
        root = self._root
        if root is None:
            return
        try:
            apply_overlay_styles(toplevel_hwnd(root), no_activate=False)
        except Exception:  # noqa: BLE001 - purely cosmetic window styles
            LOGGER.debug("Words panel window styles not applied", exc_info=True)

    def _show(self) -> None:
        count = self._block_count()
        width, height = panel_size(count, self._breaks, self._layout)
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x, y = panel_origin(width, height, screen_w, screen_h, self._position, self._x, self._y)
        self._root.geometry(f"{width}x{height}+{x}+{y}")
        self._root.attributes("-alpha", self._opacity)
        self._canvas.config(width=width, height=height)
        self._draw(width)
        self._root.deiconify()
        # Re-assert topmost after mapping: on Windows the flag set before
        # withdraw() can be lost when the borderless window is remapped.
        self._root.attributes("-topmost", True)
        self._root.focus_force()
        # ``center_cursor`` moves the pointer to the middle of the *panel*
        # (not the screen: the placement is configurable now). Runs on this
        # very (DPI aware) thread, so the coordinates stay physical pixels.
        self._center = (x + width // 2, y + height // 2)
        self._move_cursor_to_center()

    def _move_cursor_to_center(self) -> None:
        """Put the pointer on the middle of the panel, once, on show."""
        if self._center_cursor is None or self._center is None:
            return
        try:
            self._center_cursor(*self._center)
        except Exception:  # noqa: BLE001 - a dead backend must not kill the panel
            LOGGER.exception("Unable to move the cursor to the words panel center")

    # -- drawing ---------------------------------------------------------
    def _draw(self, width: int) -> None:
        canvas = self._canvas
        canvas.delete("all")
        for entry in list(self._entries.values()):
            try:
                entry.destroy()
            except Exception:  # noqa: BLE001 - already destroyed
                pass
        self._entries.clear()
        count = self._block_count()
        _, height = panel_size(count, self._breaks, self._layout)
        # Accent frame so the panel reads as an overlay even over dark windows.
        canvas.create_rectangle(0, 0, width, height, fill=_BG, outline=_ACCENT, width=2)
        self._title_id = canvas.create_text(
            _PAD,
            _TITLE_H // 2,
            text="Mots",
            anchor="w",
            fill=_MUTED,
            font=("Segoe UI", 10, "bold"),
            tags=("title",),
        )
        self._paint_close(width, hover=False)
        for index in range(count):
            self._paint_block(index, selected=index == self._selected, flash=False)

    def _paint_close(self, width: int, *, hover: bool) -> None:
        canvas = self._canvas
        x0, y0, x1, y1 = close_rect(width)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_BLOCK_HOVER if hover else _BLOCK,
            outline=_ACCENT if hover else _BORDER,
            tags=("close",),
        )
        canvas.create_text(
            (x0 + x1) / 2,
            (y0 + y1) / 2,
            text="✕",
            fill=_TEXT if hover else _MUTED,
            font=("Segoe UI", 10),
            tags=("close",),
        )

    def _paint_block(
        self, index: int, *, selected: bool = False, flash: bool = False
    ) -> None:
        """One word block: canvas frame + editable input + copy icon."""
        canvas = self._canvas
        tag = f"block{index}"
        canvas.delete(tag)
        count = self._block_count()
        x0, y0, x1, y1 = block_rect(index, count, self._breaks, self._layout)
        is_add = self._is_add_block(index)
        canvas.create_rectangle(
            x0, y0, x1, y1,
            fill=_ACCENT if flash else _BLOCK,
            outline=_ACCENT if (selected or flash) else (_MUTED if is_add else _BORDER),
            width=2 if (selected or flash) else 1,
            dash=("4", "3") if is_add else None,
            tags=(tag,),
        )
        if is_add:
            canvas.create_text(
                (x0 + x1) / 2,
                y0 + self._layout.block_height * 0.5,
                text="+ Ajouter",
                fill=_MUTED,
                font=("Segoe UI", self._layout.font_size),
                tags=(tag,),
            )
            return
        # The editable input itself: a real Entry embedded in the canvas, so
        # the word can be typed directly (Enter or focus-out saves it).
        ex0, ey0, ex1, ey1 = entry_rect(index, count, self._breaks, self._layout)
        if index in self._entries:
            # Repaint path (selection, flash): the widget survives, but the
            # canvas.delete(tag) above removed its window item — re-add it
            # or the input silently disappears and cannot be edited.
            entry = self._entries[index]
        else:
            import tkinter as tk

            entry = tk.Entry(
                canvas,
                bg=_ENTRY_BG,
                fg=_TEXT,
                insertbackground=_TEXT,
                relief="flat",
                highlightthickness=0,
                font=("Segoe UI", self._layout.font_size),
            )
            entry.insert(0, self._words[index])
            entry.bind("<Return>", lambda event, i=index: self._on_entry_return(i))
            entry.bind("<FocusIn>", lambda event, i=index: self._select(i))
            entry.bind("<FocusOut>", lambda event: self._commit_entries())
            self._entries[index] = entry
        canvas.create_window(
            ex0, ey0, window=entry, anchor="nw", width=ex1 - ex0, height=ey1 - ey0,
            tags=(tag,),
        )
        # Copy (⧉) icon at the right edge, full block height (a word is
        # deleted by emptying its input, the commit drops it).
        cx0, cy0, cx1, cy1 = copy_rect(index, count, self._breaks, self._layout)
        canvas.create_rectangle(
            cx0, cy0, cx1, cy1,
            fill=_BLOCK,
            outline="",
            tags=(tag, f"copy{index}"),
        )
        canvas.create_text(
            (cx0 + cx1) / 2,
            (cy0 + cy1) / 2,
            text="⧉",
            fill=_MUTED,
            font=("Segoe UI", 10),
            tags=(tag, f"copy{index}"),
        )

    # -- events ----------------------------------------------------------
    def _bind(self) -> None:
        canvas = self._canvas
        canvas.bind("<Button-1>", self._on_click)
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", lambda event: self._paint_close_hover(False))
        self._root.bind("<Escape>", lambda event: self._cancel())

    def _on_click(self, event) -> None:  # noqa: ANN001 - Tk event
        width, _ = panel_size(self._block_count(), self._breaks, self._layout)
        if _in_rect(event.x, event.y, close_rect(width)):
            self._commit_entries()
            self._cancel()
            return
        count = self._block_count()
        copied = hit_copy(event.x, event.y, count, self._breaks, self._layout)
        if copied is not None:
            self._copy_block(copied)
            return
        index = hit_block(event.x, event.y, count, self._breaks, self._layout)
        if index is None:
            return
        if self._is_add_block(index):
            self._add_word()
            return
        self._select(index, focus=True)

    def _on_motion(self, event) -> None:  # noqa: ANN001 - Tk event
        width, _ = panel_size(self._block_count(), self._breaks, self._layout)
        over_close = _in_rect(event.x, event.y, close_rect(width))
        self._paint_close_hover(over_close)
        self._canvas.config(cursor="hand2" if over_close else "")

    def _paint_close_hover(self, hover: bool) -> None:
        width, _ = panel_size(self._block_count(), self._breaks, self._layout)
        self._paint_close(width, hover=hover)

    # -- selection and editing ------------------------------------------
    def _select(self, index: int, *, focus: bool = False) -> None:
        if not 0 <= index < len(self._words):
            return
        changed = index != self._selected
        previous = self._selected
        self._selected = index
        entry = self._entries.get(index)
        if focus and entry is not None:
            try:
                entry.focus_set()
            except Exception:  # noqa: BLE001 - the widget may be gone
                pass
        if changed:
            if 0 <= previous < len(self._words):
                self._paint_block(previous, selected=False, flash=self._flash_index == previous)
            self._paint_block(index, selected=True, flash=self._flash_index == index)

    def _on_entry_return(self, index: int) -> None:
        """Enter in an input saves the words and keeps the focus there."""
        self._commit_entries()
        self._say("Enregistré ✓")
        entry = self._entries.get(self._selected)
        if entry is not None:
            try:
                entry.focus_set()
            except Exception:  # noqa: BLE001 - the widget may be gone
                pass

    def _commit_entries(self) -> None:
        """Collect the input texts and report any change (file write).

        Empty inputs are dropped: clearing a block deletes the word. A
        structural change (add/delete) rebuilds the blocks; a pure text
        edit keeps them as they are.
        """
        if self._canvas is None or self._finished:
            return
        # Only commit when every word has its input: a partial widget list
        # (show time, mid-redraw) must never be read as "user emptied
        # everything" — that would wipe the whole file.
        if len(self._entries) != len(self._words):
            return
        texts = []
        for index in sorted(self._entries):
            entry = self._entries[index]
            try:
                texts.append(str(entry.get()).strip()[:200])
            except Exception:  # noqa: BLE001 - the widget is already gone
                texts.append(self._words[index] if index < len(self._words) else "")
        selected_before = self._selected
        selected_text = self._entry_text(selected_before)
        new_words = tuple(text for text in texts if text)
        if new_words == self._words:
            return
        self._words = new_words
        # Keep the selection when the selected word is still there (same
        # position, same text): a copy right after an edit must not report
        # "Aucun mot sélectionné".
        self._selected = (
            selected_before
            if 0 <= selected_before < len(new_words)
            and new_words[selected_before] == selected_text.strip()
            else -1
        )
        self._run_callback("words_changed", self._on_words_changed, self._words)
        width, _ = panel_size(self._block_count(), self._breaks, self._layout)
        self._draw(width)

    def _add_word(self) -> None:
        if len(self._words) >= MAX_WORDS:
            self._say("Plein (24 mots max)")
            return
        self._commit_entries()
        self._words = self._words + ("",)
        width, _ = panel_size(self._block_count(), self._breaks, self._layout)
        self._draw(width)
        index = len(self._words) - 1
        self._select(index)
        entry = self._entries.get(index)
        if entry is not None:
            try:
                entry.focus_set()
            except Exception:  # noqa: BLE001 - the widget may be gone
                pass

    # -- copy -------------------------------------------------------------
    def _entry_text(self, index: int) -> str:
        """Live text of block ``index`` (input content, file state otherwise)."""
        entry = self._entries.get(index)
        if entry is not None:
            try:
                return str(entry.get()).strip()
            except Exception:  # noqa: BLE001 - the widget is already gone
                pass
        if 0 <= index < len(self._words):
            return self._words[index].strip()
        return ""

    def _copy_block(self, index: int) -> None:
        """Copy the text of block ``index`` (its live input content)."""
        text = self._entry_text(index)
        if not text:
            self._say("Bloc vide")
            return
        self._run_callback("copy", self._on_copy, text)
        self._flash(index)

    def _flash(self, index: int) -> None:
        """Brief accent flash on the copied block + "Copié ✓" in the title."""
        canvas = self._canvas
        if canvas is None:
            return
        if self._flash_after is not None:
            try:
                canvas.after_cancel(self._flash_after)
            except Exception:  # noqa: BLE001 - the timer is already gone
                pass
            old = self._flash_index
            self._flash_index = -1
            self._flash_after = None
            if 0 <= old < len(self._words):
                self._paint_block(old, selected=self._selected == old)
        if self._title_id is not None:
            canvas.itemconfig(self._title_id, text="Copié ✓", fill=_ACCENT)
        self._flash_index = index
        self._paint_block(index, selected=self._selected == index, flash=True)
        self._flash_after = canvas.after(
            _FLASH_MS, lambda: self._unflash(index)
        )

    def _unflash(self, index: int) -> None:
        canvas = self._canvas
        if canvas is None:
            return
        self._flash_after = None
        if self._flash_index == index:
            self._flash_index = -1
        if 0 <= index < len(self._words):
            self._paint_block(index, selected=self._selected == index)
        if self._title_id is not None:
            canvas.itemconfig(self._title_id, text="Mots", fill=_MUTED)

    def _say(self, message: str) -> None:
        """Temporary title feedback (redrawn to "Mots" after a moment)."""
        canvas = self._canvas
        if canvas is None or self._title_id is None:
            return
        try:
            canvas.itemconfig(self._title_id, text=message, fill=_ACCENT)
            canvas.after(1200, lambda: self._reset_title(message))
        except Exception:  # noqa: BLE001 - purely cosmetic feedback
            LOGGER.debug("Words panel title update failed", exc_info=True)

    def _reset_title(self, expected: str) -> None:
        canvas = self._canvas
        if canvas is None or self._title_id is None:
            return
        try:
            if canvas.itemcget(self._title_id, "text") == expected:
                canvas.itemconfig(self._title_id, text="Mots", fill=_MUTED)
        except Exception:  # noqa: BLE001 - purely cosmetic feedback
            pass

    # -- completion ------------------------------------------------------
    def _cancel(self) -> None:
        if self._finished:
            return
        # Save the pending edits first: closing must never lose what the
        # user just typed (the commit guard refuses after _finished).
        self._commit_entries()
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
            LOGGER.exception("Words panel %s callback failed", kind)


__all__ = [
    "MAX_WORDS",
    "WordsPanel",
    "block_rect",
    "close_rect",
    "copy_rect",
    "entry_rect",
    "grid_shape",
    "hit_block",
    "hit_copy",
    "layout_rows",
    "panel_origin",
    "panel_size",
]
