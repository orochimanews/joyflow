"""Tests for the Tk macro picker panel layout helpers (no Tk needed)."""

from __future__ import annotations

import math

from joyflow.ui.macro_overlay import (
    block_rect,
    close_rect,
    grid_shape,
    hit_block,
    layout_rows,
    panel_origin,
    panel_size,
)


def test_grid_shape_fills_wide_rows_capped_at_ten_columns():
    assert grid_shape(0) == (1, 1)
    assert grid_shape(1) == (1, 1)
    assert grid_shape(4) == (4, 1)
    assert grid_shape(10) == (10, 1)
    assert grid_shape(11) == (10, 2)
    assert grid_shape(36) == (10, 4)  # rows cap at 10 columns


def test_layout_rows_wraps_every_ten_blocks():
    assert layout_rows(12) == (tuple(range(10)), (10, 11))
    assert layout_rows(3) == ((0, 1, 2),)


def test_layout_rows_breaks_start_a_new_row():
    # A break before index 6 splits 12 blocks into 6 + 6.
    assert layout_rows(12, frozenset({6})) == (tuple(range(6)), tuple(range(6, 12)))
    # A break inside a full row still wraps, the rest fills the next rows.
    assert layout_rows(23, frozenset({15})) == (
        tuple(range(10)),
        tuple(range(10, 15)),
        tuple(range(15, 23)),
    )
    # A break before the first block is a no-op.
    assert layout_rows(3, frozenset({0})) == ((0, 1, 2),)


def test_grid_shape_and_panel_size_follow_the_breaks():
    cols, rows = grid_shape(12, frozenset({6}))
    assert (cols, rows) == (6, 2)
    width, height = panel_size(12, frozenset({6}))
    assert width < panel_size(12)[0]  # narrower than the full 10-column panel
    assert height == panel_size(12)[1]  # same two rows


def test_panel_size_stays_compact():
    width, height = panel_size(1)
    assert width < 300 and height < 150
    w4, h4 = panel_size(4)
    # Four blocks share one row: wider but the same height as one block.
    assert w4 > width and h4 == height
    # A full row of ten blocks still fits a common 1920 px screen.
    full_w, full_h = panel_size(10)
    assert full_w < 1920 and full_h < 600
    for count in range(1, 13):
        w, h = panel_size(count)
        assert w < 1920 and h < 600


def test_panel_origin_is_centered():
    width, height = panel_size(4)
    x, y = panel_origin(width, height, 1920, 1080)
    assert x == (1920 - width) // 2
    assert y == (1080 - height) // 2
    # Never negative on tiny screens.
    assert panel_origin(4000, 3000, 1920, 1080) == (0, 0)


def test_panel_origin_follows_the_placement_settings():
    """Presets and custom x/y offsets, shared with the keyboard panel."""
    width, height = panel_size(4)
    # Named presets other than the historical default.
    bx, by = panel_origin(width, height, 1920, 1080, "bottom")
    assert bx == (1920 - width) // 2 and by > (1080 - height) // 2
    tx, ty = panel_origin(width, height, 1920, 1080, "top")
    assert tx == bx and ty < (1080 - height) // 2
    # x/y are pixels from the LEFT and TOP screen edges, per axis.
    assert panel_origin(width, height, 1920, 1080, "center", 100, 50) == (100, 50)
    x, y = panel_origin(width, height, 1920, 1080, "bottom", x=100)
    assert x == 100 and y == by
    x, y = panel_origin(width, height, 1920, 1080, "center", y=50)
    assert x == (1920 - width) // 2 and y == 50
    # Unset offsets keep the preset, big ones are clamped on screen.
    assert panel_origin(width, height, 1920, 1080, "center") == (
        (1920 - width) // 2,
        (1080 - height) // 2,
    )
    assert panel_origin(width, height, 1920, 1080, "center", 9999, 9999) == (
        1920 - width,
        1080 - height,
    )


def test_block_rect_tiles_without_overlap():
    count = 7
    cols, rows = grid_shape(count)
    assert cols * rows >= count
    rects = [block_rect(i, count) for i in range(count)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        assert x1 - x0 > 0 and y1 - y0 > 0
        for j, (a0, b0, a1, b1) in enumerate(rects):
            if i != j:
                separated = x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0
                assert separated, f"blocks {i} and {j} overlap"


def test_block_rect_follows_the_breaks():
    breaks = frozenset({6})
    count = 12
    # Block 6 starts the second row: same column as block 0, lower band.
    assert block_rect(6, count, breaks)[0] == block_rect(0, count)[0]
    assert block_rect(6, count, breaks)[1] > block_rect(5, count, breaks)[1]
    rects = [block_rect(i, count, breaks) for i in range(count)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        for j, (a0, b0, a1, b1) in enumerate(rects):
            if i != j:
                separated = x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0
                assert separated, f"blocks {i} and {j} overlap"


def test_hit_block_round_trip():
    count = 5
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count)
        assert hit_block((x0 + x1) // 2, (y0 + y1) // 2, count) == index
        assert hit_block(x0, y0, count) == index
        assert hit_block(x1, y1, count) == index
    assert hit_block(0, 0, count) is None
    assert hit_block(10000, 10000, count) is None


def test_hit_block_round_trip_with_breaks():
    count, breaks = 12, frozenset({6})
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count, breaks)
        assert hit_block((x0 + x1) // 2, (y0 + y1) // 2, count, breaks) == index
    assert hit_block(0, 0, count, breaks) is None


def test_close_rect_is_inside_the_title_row():
    width, height = panel_size(4)
    x0, y0, x1, y1 = close_rect(width)
    assert 0 <= x0 < x1 <= width
    assert y1 < panel_size(4)[1]  # stays in the title band
    assert y0 >= 0


def test_panel_sanity_with_odd_counts():
    for count in (1, 2, 3, 7, 11, 23):
        width, height = panel_size(count)
        assert width > 0 and height > 0
        assert not math.isnan(width) and not math.isnan(height)


def _custom_layout(**overrides):
    from joyflow.domain.settings import MacroPickerSettings

    return MacroPickerSettings(**overrides)


def test_layout_rows_follows_custom_columns():
    layout = _custom_layout(columns=3)
    assert layout_rows(7, frozenset(), layout) == ((0, 1, 2), (3, 4, 5), (6,))


def test_panel_size_follows_custom_block_dimensions():
    layout = _custom_layout(block_width=200, block_height=60, gap=4)
    width, height = panel_size(4, frozenset(), layout)
    assert width == 2 * 14 + 4 * 200 + 3 * 4
    assert height == 34 + 60 + 14
    # The default layout keeps the historical compact panel.
    assert panel_size(4) == (2 * 14 + 4 * 110 + 3 * 10, 34 + 32 + 14)


def test_hit_block_round_trip_with_custom_layout():
    layout = _custom_layout(block_width=180, block_height=48, gap=6, columns=4)
    count = 9
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count, frozenset(), layout)
        assert hit_block((x0 + x1) // 2, (y0 + y1) // 2, count, frozenset(), layout) == index
        assert hit_block(x1 + 1, y1 + 1, count, frozenset(), layout) is None
    # Blocks still tile without overlapping.
    rects = [block_rect(i, count, frozenset(), layout) for i in range(count)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        for j, (a0, b0, a1, b1) in enumerate(rects):
            if i != j:
                assert x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0
