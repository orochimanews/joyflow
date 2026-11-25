"""Tests for the virtual keyboard: layout data, geometry, session, parsing."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from joyflow.domain.commands import CommandError, parse_command
from joyflow.services.keyboard import (
    KeyboardOptions,
    KeyboardOverlay,
    KeyboardRequest,
)
from joyflow.services.keyboard_keys import DEFAULT_KEYS
from joyflow.ui.keyboard_overlay import (
    _UTILITY_ROW_INDEX,
    HOTKEY_PREFIX,
    KEYBOARD_LAYOUTS,
    MAX_KEY_LABEL,
    MAX_UTILITY_KEYS,
    KeyboardPanel,
    arrow_rects,
    clamp_scale,
    close_rect,
    hit_target,
    key_rect,
    keyboard_rows,
    panel_origin,
    panel_size,
    special_rects,
    utility_row_count,
)

# -- layout data -------------------------------------------------------


def test_every_layout_has_four_rows_of_ten_keys():
    for layout in KEYBOARD_LAYOUTS:
        rows = keyboard_rows(layout)
        assert len(rows) == 4
        for row in rows:
            assert len(row) == 10
            for unshifted, shifted in row:
                assert unshifted and shifted


def test_layout_letter_rows_match_the_requested_disposition():
    azerty = [row[0][0] for row in keyboard_rows("azerty")]
    assert azerty == ["1", "a", "q", "w"]
    qwerty = [row[0][0] for row in keyboard_rows("qwerty")]
    assert qwerty == ["1", "q", "a", "z"]
    # French accents are reachable through Shift on the digit row (AZERTY).
    assert ("2", "é") in keyboard_rows("azerty")[0]


def test_unknown_layout_is_rejected():
    with pytest.raises(ValueError):
        keyboard_rows("dvorak")
    with pytest.raises(ValueError):
        panel_size("bepo")


# -- utility row -------------------------------------------------------


def test_default_keys_have_the_requested_hotkeys():
    keys = DEFAULT_KEYS
    assert len(keys) == 11
    labels = [label for label, _ in keys]
    actions = [action for _, action in keys]
    assert {"Copier", "Couper", "Coller", "Ligne", "Annuler"} <= set(labels)
    assert HOTKEY_PREFIX + "ctrl+c" in actions
    assert HOTKEY_PREFIX + "ctrl+x" in actions
    assert HOTKEY_PREFIX + "ctrl+v" in actions
    assert HOTKEY_PREFIX + "ctrl+z" in actions
    # Sélectionner la ligne entière : Début puis Maj+Fin.
    assert HOTKEY_PREFIX + "home,shift+end" in actions


def test_default_keys_have_a_select_all_key():
    labels = [label for label, _ in DEFAULT_KEYS]
    actions = [action for _, action in DEFAULT_KEYS]
    assert "Sél. tout" in labels
    assert HOTKEY_PREFIX + "ctrl+a" in actions
    # Copier/Couper/Coller/Sél. tout restent regroupés.
    index = labels.index("Coller")
    assert labels[index + 1] == "Sél. tout"
    assert actions[index + 1] == HOTKEY_PREFIX + "ctrl+a"


def test_utility_block_wraps_every_ten_keys():
    # The 11 shipped defaults already wrap onto a second row; a 21st key
    # starts a third one and an empty block collapses to no row at all.
    assert utility_row_count(len(DEFAULT_KEYS)) == 2
    assert utility_row_count(len(DEFAULT_KEYS) + 10) == 3
    assert utility_row_count(0) == 0
    base = panel_size("azerty")
    grown = panel_size("azerty", 1.0, len(DEFAULT_KEYS) + 10)
    assert grown[0] == base[0] and grown[1] > base[1]


def test_hit_target_round_trip_on_utility_rows():
    for flat in range(len(DEFAULT_KEYS)):
        row = _UTILITY_ROW_INDEX + flat // 10
        col = flat % 10
        x0, y0, x1, y1 = key_rect(row, col)
        assert hit_target((x0 + x1) / 2, (y0 + y1) / 2, "azerty", 1.0, len(DEFAULT_KEYS)) == (
            "utility",
            flat,
        )
        assert hit_target(x0, y0, "azerty", 1.0, len(DEFAULT_KEYS)) == ("utility", flat)


def test_hit_target_reaches_wrapped_custom_keys():
    total = len(DEFAULT_KEYS) + 2
    for flat in range(len(DEFAULT_KEYS), total):
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + 1, flat % 10)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        assert hit_target(cx, cy, "azerty", 1.0, total) == ("utility", flat)
    # Sans le compte de touches, ces cases sont hors bloc.
    assert hit_target(cx, cy, "azerty") is None


def test_utility_block_sits_below_the_arrow_row():
    width, height = panel_size("azerty", 1.0, len(DEFAULT_KEYS))
    arrows = arrow_rects(width, 1.0, len(DEFAULT_KEYS))
    for flat in range(len(DEFAULT_KEYS)):
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + flat // 10, flat % 10)
        assert y0 >= max(r[3] for r in arrows.values()), (
            "the utility block overlaps the arrow row"
        )
        assert y1 < height, "the utility block fits inside the panel"


def test_extra_keys_grow_the_panel_below_the_specials():
    # The utility block is at the bottom: more keys only grow the panel
    # downward, the special and arrow rows stay where they are.
    assert utility_row_count(len(DEFAULT_KEYS) + 9) == 2
    assert utility_row_count(len(DEFAULT_KEYS) + 10) == 3
    base_width, base_height = panel_size("azerty", 1.0, len(DEFAULT_KEYS))
    grown_width, grown_height = panel_size("azerty", 1.0, len(DEFAULT_KEYS) + 10)
    assert grown_width == base_width
    assert grown_height > base_height
    base_specials = special_rects(base_width, 1.0, len(DEFAULT_KEYS))
    grown_specials = special_rects(grown_width, 1.0, len(DEFAULT_KEYS) + 10)
    assert grown_specials["enter"] == base_specials["enter"]


# -- geometry ----------------------------------------------------------


def test_clamp_scale_bounds_and_fallbacks():
    assert clamp_scale(1.0) == 1.0
    assert clamp_scale(0.3) == 0.5
    assert clamp_scale(9.0) == 2.0
    assert clamp_scale("x") == 1.0
    assert clamp_scale(float("nan")) == 1.0


def test_panel_size_is_big_and_grows_with_scale():
    width, height = panel_size("azerty", 1.0)
    # "Grand normalement pour pouvoir appuyer sur les touches".
    assert width >= 600 and height >= 260
    half = panel_size("azerty", 0.5)
    double = panel_size("azerty", 2.0)
    assert half[0] < width < double[0]
    assert half[1] < height < double[1]
    # Fits comfortably on a small screen at the default scale.
    assert width < 900 and height < 620


def test_key_rect_tiles_the_grid_without_overlap():
    rects = [key_rect(row, col) for row in range(4) for col in range(10)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        assert x1 > x0 and y1 > y0
        for j, (a0, b0, a1, b1) in enumerate(rects):
            if i != j:
                separated = x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0
                assert separated, f"keys {i} and {j} overlap"


def test_special_row_sits_below_the_regular_rows():
    _, height = panel_size("azerty")
    specials = special_rects(panel_size("azerty")[0])
    assert set(specials) == {"esc", "shift", "space", "backspace", "enter"}
    for name, (x0, y0, x1, y1) in specials.items():
        assert x1 > x0 and y1 > y0, name
        assert y0 >= key_rect(3, 0)[3], f"{name} overlaps the letter rows"
    last = key_rect(3, 9)
    assert specials["enter"][1] >= last[3]
    # Échap est à gauche de Maj (demande utilisateur).
    assert specials["esc"][2] <= specials["shift"][0]
    # The space bar fills what is left: wider than any fixed special key,
    # but narrower than before Échap joined the row.
    assert specials["space"][1] - specials["space"][0] > specials["enter"][1] - specials["enter"][0]
    assert height > specials["enter"][3]


def test_arrow_row_sits_below_the_specials_and_is_centered():
    width, height = panel_size("azerty", 1.0, len(DEFAULT_KEYS))
    arrows = arrow_rects(width, 1.0, len(DEFAULT_KEYS))
    assert set(arrows) == {"left", "up", "down", "right"}
    specials = special_rects(width, 1.0, len(DEFAULT_KEYS))
    for rect in arrows.values():
        assert rect[1] >= max(r[3] for r in specials.values()), "arrows overlap the specials"
        assert rect[3] < height, "arrows fit inside the panel"
    # The four keys are centered: same margins on both sides.
    xs = [rect[0] for rect in arrows.values()]
    assert width - max(rect[2] for rect in arrows.values()) == min(xs)
    # Regular size: each arrow is as wide as a letter key.
    for rect in arrows.values():
        assert rect[2] - rect[0] == key_rect(0, 0)[2] - key_rect(0, 0)[0]


def test_hit_target_round_trip_on_arrows():
    width = panel_size("azerty", 1.0, len(DEFAULT_KEYS))[0]
    for name, rect in arrow_rects(width, 1.0, len(DEFAULT_KEYS)).items():
        cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        assert hit_target(cx, cy, "azerty", 1.0, len(DEFAULT_KEYS)) == ("arrow", name)
    # Between the arrows (gaps) and above the row: nothing.
    gap = arrow_rects(width)["left"][2]
    assert hit_target(gap + 2, arrow_rects(width)["left"][3] - 2, "azerty") is None


def test_arrow_and_escape_actions_go_through_the_hotkey_channel():
    from joyflow.ui.keyboard_overlay import _ARROW_ACTIONS, _SPECIAL_HOTKEYS

    assert _ARROW_ACTIONS == {
        "left": "hotkey:left",
        "up": "hotkey:up",
        "down": "hotkey:down",
        "right": "hotkey:right",
    }
    assert _SPECIAL_HOTKEYS["esc"] == "hotkey:esc"


def test_hit_target_round_trip():
    for layout in KEYBOARD_LAYOUTS:
        for row in range(4):
            for col in range(10):
                x0, y0, x1, y1 = key_rect(row, col)
                assert hit_target((x0 + x1) / 2, (y0 + y1) / 2, layout) == ("key", row, col)
        for name, rect in special_rects(panel_size(layout)[0]).items():
            cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            assert hit_target(cx, cy, layout) == ("special", name)
        rect = close_rect(panel_size(layout)[0])
        cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        assert hit_target(cx, cy, layout) == ("close",)
    assert hit_target(0, 0, "azerty") is None  # padding / border
    assert hit_target(99999, 99999, "azerty") is None


def test_panel_origin_positions():
    width, height = panel_size("azerty")
    assert panel_origin(width, height, 1920, 1080, "center") == (
        (1920 - width) // 2,
        (1080 - height) // 2,
    )
    bx, by = panel_origin(width, height, 1920, 1080, "bottom")
    assert bx == (1920 - width) // 2 and by > (1080 - height) // 2
    tx, ty = panel_origin(width, height, 1920, 1080, "top")
    assert ty < (1080 - height) // 2
    lx, ly = panel_origin(width, height, 1920, 1080, "left")
    assert lx == 12 and ly == (1080 - height) // 2
    rx, ry = panel_origin(width, height, 1920, 1080, "right")
    assert rx > (1920 - width) // 2 and ry == ly
    # Unknown values fall back to the center, tiny screens never go negative.
    assert panel_origin(width, height, 1920, 1080, "nope") == panel_origin(width, height, 1920, 1080)
    assert panel_origin(4000, 3000, 1920, 1080) == (0, 0)


# -- session logic (panel factory is faked) ----------------------------


@dataclass
class FakePanel:
    request: KeyboardRequest
    started: int = 0
    closed: bool = False

    def start(self) -> None:
        self.started += 1

    def close(self) -> None:
        self.closed = True


def make_overlay(*, ready: bool = True, **kwargs) -> tuple[KeyboardOverlay, list[FakePanel]]:
    panels: list[FakePanel] = []

    def factory(request: KeyboardRequest) -> FakePanel:
        panel = FakePanel(request)
        panels.append(panel)
        return panel

    overlay = KeyboardOverlay(window_factory=factory, **kwargs)
    if ready:
        overlay.mark_loop_running()
    return overlay, panels


def test_open_without_ready_runtime_is_rejected():
    overlay, panels = make_overlay(ready=False)
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is False
    assert overlay.is_open is False
    assert panels == []


def test_open_plumbs_the_cursor_centering_callback():
    # The controller wires ``DesktopInput.move_absolute`` so the pointer
    # starts in the middle of the panel (gamepad-friendly).
    centered: list[tuple[int, int]] = []
    overlay, panels = make_overlay(center_cursor=lambda x, y: centered.append((x, y)))
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    assert panels[0].request.center_cursor is not None
    panels[0].request.center_cursor(960, 540)
    assert centered == [(960, 540)]
    # Without a callback the request simply leaves it unset.
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    assert panels[0].request.center_cursor is None


def test_panel_centering_callback_only_runs_when_wired():
    seen: list[tuple[int, int]] = []
    panel = KeyboardPanel(
        "azerty",
        on_char=lambda c: None,
        on_close=lambda: None,
        center_cursor=lambda x, y: seen.append((x, y)),
    )
    panel._center = (400, 300)  # noqa: SLF001 - set by _show in production
    panel._move_cursor_to_center()
    assert seen == [(400, 300)]
    # No callback (test fakes): no effect and no error.
    bare = KeyboardPanel("azerty", on_char=lambda c: None, on_close=lambda: None)
    bare._center = (10, 10)  # noqa: SLF001
    bare._move_cursor_to_center()
    assert seen == [(400, 300)]


def test_open_builds_the_request_with_wired_callbacks():
    typed: list[str] = []
    overlay, panels = make_overlay()
    options = KeyboardOptions(layout="qwerty", scale=1.5, position="bottom")
    assert overlay.open(options, on_char=typed.append) is True
    request = panels[0].request
    assert request.options.layout == "qwerty"
    assert request.options.scale == 1.5
    assert request.options.position == "bottom"
    assert panels[0].started == 1
    request.on_char("a")
    assert typed == ["a"]
    assert overlay.is_open is True
    assert overlay.options == options


def test_open_twice_with_same_options_is_a_noop_success():
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    assert len(panels) == 1
    assert panels[0].closed is False


def test_open_with_new_options_rebuilds_the_panel():
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(scale=1.0), on_char=lambda c: None) is True
    assert overlay.open(KeyboardOptions(scale=1.5), on_char=lambda c: None) is True
    assert len(panels) == 2
    assert panels[0].closed is True
    assert overlay.options == KeyboardOptions(scale=1.5)


def test_hide_dismisses_the_panel_and_reports_it():
    overlay, panels = make_overlay()
    assert overlay.hide() is False  # nothing open yet
    overlay.open(KeyboardOptions(), on_char=lambda c: None)
    assert overlay.hide() is True
    assert panels[0].closed is True
    assert overlay.is_open is False
    assert overlay.hide() is False


def test_panel_close_callback_drops_the_session():
    overlay, panels = make_overlay()
    overlay.open(KeyboardOptions(), on_char=lambda c: None)
    panels[0].request.on_close()  # ✕ corner of the panel
    assert overlay.is_open is False


def test_panel_close_callback_runs_the_on_closed_hook():
    closed: list[int] = []
    overlay, panels = make_overlay()
    overlay._on_closed = lambda: closed.append(1)  # noqa: SLF001 - wired by the controller
    overlay.open(KeyboardOptions(), on_char=lambda c: None)
    panels[0].request.on_close()
    assert closed == [1]


def test_window_factory_failure_is_contained():
    def broken(request: KeyboardRequest) -> FakePanel:
        raise RuntimeError("no display")

    overlay = KeyboardOverlay(window_factory=broken)
    overlay.mark_loop_running()
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is False
    assert overlay.is_open is False


def test_unknown_options_fall_back_to_defaults():
    options = KeyboardOptions(layout="dvorak", scale=42.0, position="diagonal")
    assert options == KeyboardOptions(layout="azerty", scale=2.0, position="center")


def test_options_coerce_utility_keys():
    options = KeyboardOptions(
        utility_keys=(
            ("Perso", HOTKEY_PREFIX + "ctrl+a"),
            ("bad",),  # not a (label, action) pair
            ("x", "y", "z"),  # wrong arity
            42,  # not a pair at all
        )
    )
    assert options.utility_keys == (("Perso", HOTKEY_PREFIX + "ctrl+a"),)
    # Labels are truncated to the key width, count is capped to two rows.
    crowded = KeyboardOptions(
        utility_keys=tuple(("L" * 40, "t") for _ in range(MAX_UTILITY_KEYS + 5))
    )
    assert len(crowded.utility_keys) == MAX_UTILITY_KEYS
    assert all(len(label) == MAX_KEY_LABEL for label, _ in crowded.utility_keys)


def test_options_with_new_keys_rebuild_the_panel():
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    options = KeyboardOptions(utility_keys=DEFAULT_KEYS)
    assert overlay.open(options, on_char=lambda c: None) is True
    assert len(panels) == 2
    assert panels[1].request.options.utility_keys == options.utility_keys


# -- command parsing ---------------------------------------------------


def test_keyboard_command_defaults():
    call = parse_command("keyboard()")
    assert call.params == {
        "value": "toggle",
        "layout": "azerty",
        "scale": 1.0,
        "position": "center",
    }


def test_keyboard_command_accepts_every_option():
    call = parse_command('keyboard(value="on", layout="qwerty", scale=1.4, position="bottom")')
    assert call.params == {
        "value": "on",
        "layout": "qwerty",
        "scale": 1.4,
        "position": "bottom",
    }


def test_keyboard_command_rejects_bad_values():
    with pytest.raises(CommandError):
        parse_command('keyboard(value="nope")')
    with pytest.raises(CommandError):
        parse_command('keyboard(position="diagonal")')
    with pytest.raises(CommandError):
        parse_command('keyboard(layout="dvorak")')
    with pytest.raises(CommandError):
        parse_command("keyboard(scale=9)")
