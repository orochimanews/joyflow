"""Tests for the words panel: pure geometry and the overlay service."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from joyflow.domain.settings import WordsSettings
from joyflow.services.words import (
    WordsOptions,
    WordsOverlay,
    WordsRequest,
)
from joyflow.ui.words_overlay import (
    MAX_WORDS,
    WordsPanel,
    block_rect,
    copy_rect,
    entry_rect,
    hit_block,
    hit_copy,
    layout_rows,
    panel_size,
)

# -- settings -------------------------------------------------------------

def test_default_layout_is_wide_for_phrases() -> None:
    layout = WordsSettings()
    assert layout.enabled is True
    assert layout.block_width == 260
    assert layout.block_height == 36
    assert layout.gap == 12
    assert layout.columns == 4


def test_layout_rejects_out_of_range_values() -> None:
    with pytest.raises(ValidationError):
        WordsSettings(block_width=20)
    with pytest.raises(ValidationError):
        WordsSettings(columns=0)
    with pytest.raises(ValidationError):
        WordsSettings(font_size=30)


# -- geometry (pure functions, no Tk) --------------------------------------

def test_layout_rows_wraps_at_columns() -> None:
    assert layout_rows(5, columns=4) == ((0, 1, 2, 3), (4,))


def test_layout_rows_honors_new_row_breaks() -> None:
    assert layout_rows(3, frozenset({1}), columns=4) == ((0,), (1, 2))


def test_layout_rows_empty() -> None:
    assert layout_rows(0) == ((),)


def test_panel_size_grows_with_rows() -> None:
    layout = WordsSettings(columns=2, block_width=100, block_height=30, gap=10)
    one_row = panel_size(2, frozenset(), layout)
    two_rows = panel_size(3, frozenset(), layout)
    assert one_row[0] == two_rows[0]
    assert two_rows[1] > one_row[1]


def test_copy_icon_lives_inside_the_block() -> None:
    layout = WordsSettings(block_width=260, block_height=36)
    bx0, by0, bx1, by1 = block_rect(0, 1, frozenset(), layout)
    ex0, ey0, ex1, ey1 = entry_rect(0, 1, frozenset(), layout)
    cx0, cy0, cx1, cy1 = copy_rect(0, 1, frozenset(), layout)
    assert bx0 <= ex0 < ex1 <= cx0 < cx1 <= bx1
    assert by0 <= ey0 < ey1 <= by1
    assert (cy0, cy1) == (by0, by1)


def test_hit_block_and_copy() -> None:
    count = 2
    x, y = block_rect(1, count)[0] + 5, block_rect(1, count)[1] + 5
    assert hit_block(x, y, count) == 1
    assert hit_block(0, 0, count) is None
    cx, cy = copy_rect(0, count)[0] + 2, copy_rect(0, count)[1] + 2
    assert hit_copy(cx, cy, count) == 0
    assert hit_copy(x, y, count) is None


# -- overlay service -------------------------------------------------------

class FakeWordsPanel:
    """Stand-in for the Tk words panel: no real window during tests."""

    def __init__(self, request: WordsRequest) -> None:
        self.request = request
        self.started = False
        self.closed = False

    def start(self) -> None:
        self.started = True

    def close(self) -> None:
        self.closed = True


def make_overlay(*, ready: bool = True, **kwargs) -> tuple[WordsOverlay, list[FakeWordsPanel]]:
    panels: list[FakeWordsPanel] = []

    def factory(request: WordsRequest) -> FakeWordsPanel:
        panel = FakeWordsPanel(request)
        panels.append(panel)
        return panel

    overlay = WordsOverlay(window_factory=factory, **kwargs)
    if ready:
        overlay.mark_loop_running()
    return overlay, panels


def options(**kwargs) -> WordsOptions:
    words = kwargs.pop("words", ("Bonjour", "Ça va ?"))
    return WordsOptions(words=words, breaks=frozenset({1}), **kwargs)


def callbacks() -> dict[str, list]:
    return {"copy": [], "words": [], "close": []}


def test_open_without_runtime_is_refused() -> None:
    overlay, panels = make_overlay(ready=False)
    cbs = callbacks()
    assert overlay.open(
        options(),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
    ) is False
    assert panels == []
    assert overlay.is_open is False


def test_open_builds_panel_and_wires_callbacks() -> None:
    overlay, panels = make_overlay()
    cbs = callbacks()
    assert overlay.open(
        options(),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
    ) is True
    assert len(panels) == 1
    assert panels[0].started is True
    request = panels[0].request
    assert request.options.words == ("Bonjour", "Ça va ?")
    assert request.options.breaks == frozenset({1})
    assert request.on_close is not None
    overlay.hide()
    assert panels[0].closed is True
    assert overlay.is_open is False


def test_reopen_with_same_options_reuses_the_panel() -> None:
    overlay, panels = make_overlay()
    cbs = callbacks()
    for _ in range(2):
        assert overlay.open(
            options(),
            on_copy=cbs["copy"].append,
            on_words_changed=cbs["words"].append,
        ) is True
    assert len(panels) == 1
    # Different words: the panel is rebuilt so the edit applies.
    assert overlay.open(
        options(words=("Autre",)),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
    ) is True
    assert len(panels) == 2
    assert panels[0].closed is True
    assert panels[1].closed is False


def test_panel_close_drops_the_session() -> None:
    overlay, panels = make_overlay()
    cbs = callbacks()
    assert overlay.open(
        options(),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
    ) is True
    panels[0].request.on_close()
    assert overlay.is_open is False
    # Reopening works after a panel-side close.
    assert overlay.open(
        options(),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
    ) is True
    assert len(panels) == 2


def test_options_normalize_unknown_values() -> None:
    opts = options(position="nulle-part", x=-5, y=None)
    assert opts.position == "center"
    assert opts.x is None
    assert opts.words == ("Bonjour", "Ça va ?")


# -- panel logic (no window: the in-memory behaviours) ----------------------

def test_panel_adopts_words_and_caps_the_count() -> None:
    cbs = callbacks()
    panel = WordsPanel(
        ("Bonjour", "Ça va ?"),
        breaks=frozenset({1}),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
        on_close=cbs["close"].append,
    )
    assert panel.words == ("Bonjour", "Ça va ?")
    full = WordsPanel(
        tuple(f"mot{i}" for i in range(MAX_WORDS + 3)),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
        on_close=cbs["close"].append,
    )
    assert len(full.words) == MAX_WORDS


def test_panel_close_before_start_still_reports() -> None:
    cbs = callbacks()
    panel = WordsPanel(
        ("Bonjour",),
        on_copy=cbs["copy"].append,
        on_words_changed=cbs["words"].append,
        on_close=cbs["close"].append,
    )
    panel.close()
    # close() from the main thread joins the (never started) thread and
    # returns; no close callback without a window thread failure.
    assert cbs["close"] == []
