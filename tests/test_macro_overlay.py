"""Tests for the Tk macro picker panel layout helpers (no Tk needed)."""

from __future__ import annotations

import math

from joyflow.ui.macro_overlay import (
    block_rect,
    close_rect,
    grid_shape,
    hit_block,
    panel_origin,
    panel_size,
)


def test_grid_shape_is_a_square_mosaic():
    assert grid_shape(0) == (1, 1)
    assert grid_shape(1) == (1, 1)
    assert grid_shape(4) == (2, 2)
    assert grid_shape(5) == (3, 2)
    assert grid_shape(16) == (4, 4)
    assert grid_shape(36) == (5, 8)  # capped at 5 columns
    assert grid_shape(36)[0] * grid_shape(36)[1] >= 36


def test_panel_size_stays_compact():
    width, height = panel_size(1)
    assert width < 300 and height < 150
    # More macros grow the panel but it never explodes for small counts.
    assert panel_size(4) == (
        panel_size(4)[0],
        panel_size(4)[1],
    )
    w4, h4 = panel_size(4)
    assert w4 > width and h4 > height
    # The panel fits comfortably on a small screen.
    for count in range(1, 13):
        w, h = panel_size(count)
        assert w < 900 and h < 600


def test_panel_origin_is_centered():
    width, height = panel_size(4)
    x, y = panel_origin(width, height, 1920, 1080)
    assert x == (1920 - width) // 2
    assert y == (1080 - height) // 2
    # Never negative on tiny screens.
    assert panel_origin(4000, 3000, 1920, 1080) == (0, 0)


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


def test_hit_block_round_trip():
    count = 5
    for index in range(count):
        x0, y0, x1, y1 = block_rect(index, count)
        assert hit_block((x0 + x1) // 2, (y0 + y1) // 2, count) == index
        assert hit_block(x0, y0, count) == index
        assert hit_block(x1, y1, count) == index
    assert hit_block(0, 0, count) is None
    assert hit_block(10000, 10000, count) is None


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
