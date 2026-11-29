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
from joyflow.services.keyboard_keys import DEFAULT_BREAKS, DEFAULT_KEYS
from joyflow.ui.keyboard_overlay import (
    _UTILITY_ROW_INDEX,
    HOTKEY_PREFIX,
    KEYBOARD_LAYOUTS,
    MAX_KEY_LABEL,
    MAX_UTILITY_KEYS,
    MAX_UTILITY_ROWS,
    KeyboardPanel,
    clamp_scale,
    close_rect,
    hit_target,
    key_label,
    key_rect,
    keyboard_rows,
    panel_origin,
    panel_size,
    special_rects,
    sym_rows,
    utility_positions,
    utility_row_count,
)

# -- layout data -------------------------------------------------------


def test_every_layout_has_three_rows_of_ten_keys():
    for layout in KEYBOARD_LAYOUTS:
        rows = keyboard_rows(layout)
        assert len(rows) == 3
        for row in rows:
            assert len(row) == 10
            for unshifted, shifted in row:
                assert unshifted and shifted


def test_layout_letter_rows_match_the_requested_disposition():
    azerty = [row[0][0] for row in keyboard_rows("azerty")]
    assert azerty == ["a", "q", "w"]
    qwerty = [row[0][0] for row in keyboard_rows("qwerty")]
    assert qwerty == ["q", "a", "z"]
    # La rangée de chiffres a disparu : les accents é è ç à de l'ancienne
    # rangée Maj+chiffre (AZERTY) sont passés dans la couche Sym.
    assert set(sym_rows("azerty")[1]) >= {"é", "è", "ç", "à"}


def test_unknown_layout_is_rejected():
    with pytest.raises(ValueError):
        keyboard_rows("dvorak")
    with pytest.raises(ValueError):
        panel_size("bepo")


# -- utility row -------------------------------------------------------


def test_default_keys_have_the_requested_hotkeys():
    keys = DEFAULT_KEYS
    assert len(keys) == 27
    labels = [label for label, _ in keys]
    actions = [action for _, action in keys]
    assert {"Copier", "Couper", "Coller", "Ligne", "Annuler"} <= set(labels)
    assert HOTKEY_PREFIX + "ctrl+c" in actions
    assert HOTKEY_PREFIX + "ctrl+x" in actions
    assert HOTKEY_PREFIX + "ctrl+v" in actions
    assert HOTKEY_PREFIX + "ctrl+z" in actions
    # Sélectionner la ligne entière : Début puis Maj+Fin.
    assert HOTKEY_PREFIX + "home,shift+end" in actions
    # Échap et Suppr restent de simples touches utilitaires : les flèches
    # ont quitté ce bloc pour la rangée spéciale (testée plus bas).
    assert {"Échap", "Suppr"} <= set(labels)
    assert HOTKEY_PREFIX + "esc" in actions
    assert HOTKEY_PREFIX + "delete" in actions


def test_default_keys_have_media_zoom_and_search_hotkeys():
    actions = [action for _, action in DEFAULT_KEYS]
    # Pause/lecture, muet, volumes + et -.
    assert HOTKEY_PREFIX + "play_pause" in actions
    assert HOTKEY_PREFIX + "volume_mute" in actions
    assert HOTKEY_PREFIX + "volume_up" in actions
    assert HOTKEY_PREFIX + "volume_down" in actions
    # Zoomer, dézoomer, remettre le zoom normal, chercher.
    assert HOTKEY_PREFIX + "ctrl+=" in actions
    assert HOTKEY_PREFIX + "ctrl+-" in actions
    assert HOTKEY_PREFIX + "ctrl+0" in actions
    assert HOTKEY_PREFIX + "win+s" in actions


def test_default_keys_have_a_select_all_key():
    labels = [label for label, _ in DEFAULT_KEYS]
    actions = [action for _, action in DEFAULT_KEYS]
    assert "Sél. tout" in labels
    assert HOTKEY_PREFIX + "ctrl+a" in actions
    # Copier/Couper/Coller/Sél. tout restent regroupés.
    index = labels.index("Coller")
    assert labels[index + 1] == "Sél. tout"
    assert actions[index + 1] == HOTKEY_PREFIX + "ctrl+a"


def test_default_breaks_match_the_shipped_groups():
    # Fenêtres et média/zoom commencent chacun sur une rangée (new_row).
    assert DEFAULT_BREAKS == frozenset({10, 17})
    assert utility_row_count(len(DEFAULT_KEYS), DEFAULT_BREAKS) == 3


def test_utility_block_wraps_every_ten_keys():
    # The 27 shipped defaults fill three rows (the breaks land on the
    # natural wraps); a 28th key would start a fourth and an empty block
    # collapses to no row at all.
    assert utility_row_count(len(DEFAULT_KEYS)) == 3
    assert utility_row_count(len(DEFAULT_KEYS) + 10) == 4
    assert utility_row_count(0) == 0
    base = panel_size("azerty")
    grown = panel_size("azerty", 1.0, len(DEFAULT_KEYS) + 10)
    assert grown[0] == base[0] and grown[1] > base[1]


def test_utility_positions_honor_breaks_like_the_macros():
    # A break starts a new row before that key; a break before the first
    # key is a no-op.
    assert utility_positions(4) == ((0, 0), (0, 1), (0, 2), (0, 3))
    assert utility_positions(4, frozenset({2})) == ((0, 0), (0, 1), (1, 0), (1, 1))
    assert utility_positions(4, frozenset({0})) == ((0, 0), (0, 1), (0, 2), (0, 3))
    assert utility_positions(12, frozenset({5, 10})) == (
        (0, 0), (0, 1), (0, 2), (0, 3), (0, 4),
        (1, 0), (1, 1), (1, 2), (1, 3), (1, 4),
        (2, 0), (2, 1),
    )


def test_utility_positions_cap_the_rows():
    # One row per key at most MAX_UTILITY_ROWS rows: the extra keys are
    # simply absent so the panel never grows off screen.
    crowded = utility_positions(12, frozenset(range(1, 12)))
    assert len(crowded) == MAX_UTILITY_ROWS
    assert crowded == tuple((row, 0) for row in range(MAX_UTILITY_ROWS))


def test_hit_target_round_trip_on_utility_rows():
    positions = utility_positions(len(DEFAULT_KEYS), DEFAULT_BREAKS)
    for flat, (row, col) in enumerate(positions):
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + row, col)
        assert hit_target(
            (x0 + x1) / 2, (y0 + y1) / 2, "azerty", 1.0, len(DEFAULT_KEYS), DEFAULT_BREAKS
        ) == ("utility", flat)
        assert hit_target(
            x0, y0, "azerty", 1.0, len(DEFAULT_KEYS), DEFAULT_BREAKS
        ) == ("utility", flat)


def test_hit_target_reaches_wrapped_custom_keys():
    breaks = frozenset({5})  # force a second row from the 6th key
    total = 12
    positions = utility_positions(total, breaks)
    for flat in range(5, total):
        row, col = positions[flat]
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + row, col)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        assert hit_target(cx, cy, "azerty", 1.0, total, breaks) == ("utility", flat)
    # Sans le compte de touches, ces cases sont hors bloc.
    assert hit_target(cx, cy, "azerty") is None


def test_utility_block_sits_below_the_specials():
    width, height = panel_size("azerty", 1.0, len(DEFAULT_KEYS), DEFAULT_BREAKS)
    specials = special_rects(width, 1.0, len(DEFAULT_KEYS))
    positions = utility_positions(len(DEFAULT_KEYS), DEFAULT_BREAKS)
    for _flat, (row, col) in enumerate(positions):
        x0, y0, x1, y1 = key_rect(_UTILITY_ROW_INDEX + row, col)
        assert y0 >= max(r[3] for r in specials.values()), (
            "the utility block overlaps the special row"
        )
        assert y1 < height, "the utility block fits inside the panel"


def test_extra_keys_grow_the_panel_below_the_specials():
    # The utility block is at the bottom: more keys only grow the panel
    # downward, the special row stays where it is — and the row cap bounds
    # the growth (MAX_UTILITY_ROWS rows at most, the extra keys are dropped
    # by the loader).
    assert utility_row_count(len(DEFAULT_KEYS) + 1) == 3
    assert utility_row_count(len(DEFAULT_KEYS) + 10) == 4
    assert utility_row_count(len(DEFAULT_KEYS) + 100) == MAX_UTILITY_ROWS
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
    assert width >= 600 and height >= 240
    half = panel_size("azerty", 0.5)
    double = panel_size("azerty", 2.0)
    assert half[0] < width < double[0]
    assert half[1] < height < double[1]
    # Fits comfortably on a small screen at the default scale.
    assert width < 900 and height < 620


def test_key_rect_tiles_the_grid_without_overlap():
    rects = [key_rect(row, col) for row in range(3) for col in range(10)]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        assert x1 > x0 and y1 > y0
        for j, (a0, b0, a1, b1) in enumerate(rects):
            if i != j:
                separated = x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0
                assert separated, f"keys {i} and {j} overlap"


def test_special_row_sits_below_the_regular_rows():
    _, height = panel_size("azerty")
    specials = special_rects(panel_size("azerty")[0])
    assert set(specials) == {
        "shift", "sym", "space", "left", "right", "up", "down", "backspace", "enter",
    }
    for name, (x0, y0, x1, y1) in specials.items():
        assert x1 > x0 and y1 > y0, name
        assert y0 >= key_rect(2, 0)[3], f"{name} overlaps the letter rows"
    last = key_rect(2, 9)
    assert specials["enter"][1] >= last[3]
    # Maj puis Sym à gauche (demande utilisateur), flèches gauche/droite/
    # haut/bas juste après l'espace (demande utilisateur), retour et
    # entrée ferment la rangée.
    assert specials["shift"][2] <= specials["sym"][0]
    for first, second in (
        ("space", "left"),
        ("left", "right"),
        ("right", "up"),
        ("up", "down"),
        ("down", "backspace"),
        ("backspace", "enter"),
    ):
        assert specials[first][2] <= specials[second][0]
    # The space bar fills what is left: wider than any fixed special key,
    # but much narrower now that Sym and the arrows share the row.
    space_w = specials["space"][2] - specials["space"][0]
    enter_w = specials["enter"][2] - specials["enter"][0]
    assert space_w > enter_w
    assert space_w < 2 * enter_w
    assert height > specials["enter"][3]


def test_special_hotkeys_go_through_the_hotkey_channel():
    from joyflow.ui.keyboard_overlay import _SPECIAL_HOTKEYS

    # Les flèches ne sont pas des caractères : passes combos (ordre gauche,
    # droite, haut, bas — demande utilisateur).
    assert _SPECIAL_HOTKEYS["left"] == "hotkey:left"
    assert _SPECIAL_HOTKEYS["right"] == "hotkey:right"
    assert _SPECIAL_HOTKEYS["up"] == "hotkey:up"
    assert _SPECIAL_HOTKEYS["down"] == "hotkey:down"


# -- symbol layer (touche Sym) -----------------------------------------


def test_every_layout_has_a_symbol_layer_of_ten_by_three():
    for layout in KEYBOARD_LAYOUTS:
        rows = sym_rows(layout)
        assert len(rows) == 3
        for row in rows:
            assert len(row) == 10
            for char in row:
                assert isinstance(char, str) and len(char) == 1


def test_symbol_layer_first_row_has_the_digits():
    # La rangée de chiffres du panneau a disparu (demande utilisateur) :
    # les nombres remontent sur a b c d... quand la touche Sym est armée.
    for layout in KEYBOARD_LAYOUTS:
        assert sym_rows(layout)[0] == tuple("1234567890")


def test_symbol_layer_has_no_duplicate_within_a_layout():
    for layout in KEYBOARD_LAYOUTS:
        chars = [char for row in sym_rows(layout) for char in row]
        assert len(set(chars)) == len(chars), f"duplicate in {layout}"


def test_symbol_layer_shows_the_requested_missing_glyphs():
    azerty = [char for row in sym_rows("azerty") for char in row]
    # < > @ { } etc. doivent être accessibles.
    assert {"<", ">", "@", "{", "}"} <= set(azerty)


def test_key_label_applies_the_armed_layer():
    # Base : la touche (0, 0) tape « a » ; Maj : « A » ; Sym : « 1 ».
    assert key_label("azerty", 0, 0) == "a"
    assert key_label("azerty", 0, 0, shift=True) == "A"
    assert key_label("azerty", 0, 0, sym=True) == "1"
    # La couche Sym gagne (les deux ne s'arment jamais ensemble).
    assert key_label("azerty", 0, 0, shift=True, sym=True) == "1"
    # w et x passent à < et > en couche Sym (rangée du bas).
    assert key_label("azerty", 2, 4, sym=True) == "<"
    assert key_label("azerty", 2, 5, sym=True) == ">"
    # Les lettres du milieu aussi : e → é, t → 4.
    assert key_label("azerty", 0, 1, sym=True) == "2"
    assert key_label("azerty", 0, 4, sym=True) == "5"


class _Click:
    """Minimal stand-in for a Tk event (only x/y are read)."""

    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = x, y


class _FakeCanvas:
    """No-op canvas: click handlers may repaint, tests have no Tk window."""

    def __getattr__(self, name: str):  # noqa: ANN204 - any Tk method
        return lambda *args, **kwargs: None


def make_panel(on_char) -> KeyboardPanel:
    panel = KeyboardPanel("azerty", on_char=on_char, on_close=lambda: None)
    panel._canvas = _FakeCanvas()  # noqa: SLF001 - no Tk window in tests
    return panel


def test_sym_key_arms_the_layer_one_shot_like_shift():
    typed: list[str] = []
    panel = make_panel(typed.append)
    width = panel_size("azerty")[0]

    def click(x: float, y: float) -> None:
        panel._on_click(_Click(x, y))  # noqa: SLF001 - white-box test

    # Armer Sym par un clic sur la touche.
    x0, y0, x1, y1 = special_rects(width)["sym"]
    click((x0 + x1) / 2, (y0 + y1) / 2)
    assert panel._sym is True and panel._shift is False  # noqa: SLF001
    # La touche « r » tape alors le chiffre « 4 », puis la couche se désarme.
    x0, y0, x1, y1 = key_rect(0, 3)
    click((x0 + x1) / 2, (y0 + y1) / 2)
    assert typed[-1] == "4"
    assert panel._sym is False  # noqa: SLF001
    # Sans Sym, la même touche retape « r ».
    click((x0 + x1) / 2, (y0 + y1) / 2)
    assert typed[-1] == "r"


def test_shift_and_sym_layers_are_exclusive():
    panel = make_panel(lambda c: None)
    width = panel_size("azerty")[0]

    def click(name: str) -> None:
        x0, y0, x1, y1 = special_rects(width)[name]
        panel._on_click(_Click((x0 + x1) / 2, (y0 + y1) / 2))  # noqa: SLF001

    click("shift")
    assert panel._shift and not panel._sym  # noqa: SLF001
    click("sym")
    assert panel._sym and not panel._shift  # noqa: SLF001
    click("sym")  # re-cliquer désarme (bascule, comme Maj)
    assert not panel._sym and not panel._shift  # noqa: SLF001


def test_hit_target_round_trip():
    for layout in KEYBOARD_LAYOUTS:
        for row in range(3):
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


def test_panel_origin_custom_offsets_override_the_preset_axis_by_axis():
    """x/y are pixels from the LEFT and TOP screen edges (settings.toml)."""
    width, height = panel_size("azerty")
    # Both axes set: the preset is ignored entirely.
    assert panel_origin(width, height, 1920, 1080, "bottom", 100, 50) == (100, 50)
    # Only one axis: the other one keeps the preset placement.
    x, y = panel_origin(width, height, 1920, 1080, "bottom", 100)
    assert x == 100 and y > (1080 - height) // 2
    x, y = panel_origin(width, height, 1920, 1080, "center", y=200)
    assert x == (1920 - width) // 2 and y == 200
    # Unset axes (None) keep the preset, x = 0 hugs the left edge.
    assert panel_origin(width, height, 1920, 1080, "center") == (
        (1920 - width) // 2,
        (1080 - height) // 2,
    )
    assert panel_origin(width, height, 1920, 1080, "center", 0, 0) == (0, 0)
    # A custom position is clamped so the panel never leaves the screen.
    assert panel_origin(width, height, 1920, 1080, "center", 9999, 9999) == (
        1920 - width,
        1080 - height,
    )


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


def test_options_coerce_custom_offsets():
    """x/y come from [keyboard] in settings.toml: invalid values mean "auto"."""
    options = KeyboardOptions(x=100, y=250)
    assert options.x == 100 and options.y == 250
    assert KeyboardOptions(x=None).x is None  # explicit auto
    assert KeyboardOptions(x="bad").x is None  # type: ignore[arg-type]
    assert KeyboardOptions(x=-5).x is None  # negatives are not pixels
    assert KeyboardOptions(x=99.0).x == 99  # floats are accepted
    # Offsets take part in the equality check: an edit rebuilds the panel.
    assert KeyboardOptions(x=100) != KeyboardOptions()
    # And they reach the panel factory through the request.
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(x=100, y=50), on_char=lambda c: None) is True
    assert panels[0].request.options.x == 100
    assert panels[0].request.options.y == 50


def test_options_disable_cursor_centering():
    """center_cursor=false leaves the pointer where it is (request callback)."""
    overlay, panels = make_overlay(center_cursor=lambda x, y: None)
    assert overlay.open(KeyboardOptions(center_cursor=False), on_char=lambda c: None) is True
    assert panels[0].request.center_cursor is None
    assert overlay.open(KeyboardOptions(center_cursor=True), on_char=lambda c: None) is True
    assert panels[1].request.center_cursor is not None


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
    # Labels are truncated to the key width, count is capped to the panel.
    crowded = KeyboardOptions(
        utility_keys=tuple(("L" * 40, "t") for _ in range(MAX_UTILITY_KEYS + 5))
    )
    assert len(crowded.utility_keys) == MAX_UTILITY_KEYS
    assert all(len(label) == MAX_KEY_LABEL for label, _ in crowded.utility_keys)


def test_options_coerce_breaks():
    keys = tuple(("T", "x") for _ in range(8))
    options = KeyboardOptions(utility_keys=keys, breaks=frozenset({1, 4}))
    assert options.breaks == frozenset({1, 4})
    # A break before the first key is a no-op, past the keys it is dropped.
    assert KeyboardOptions(utility_keys=keys, breaks=frozenset({0, 7, 99})).breaks == frozenset({7})
    assert KeyboardOptions(utility_keys=(), breaks=frozenset({1})).breaks == frozenset()
    assert KeyboardOptions(utility_keys=keys, breaks=frozenset({"x"})).breaks == frozenset()  # type: ignore[arg-type]
    # Breaks take part in the equality check: an edit rebuilds the panel.
    assert KeyboardOptions(utility_keys=keys, breaks=frozenset({1})) != KeyboardOptions(
        utility_keys=keys
    )


def test_options_with_new_keys_rebuild_the_panel():
    overlay, panels = make_overlay()
    assert overlay.open(KeyboardOptions(), on_char=lambda c: None) is True
    options = KeyboardOptions(
        utility_keys=DEFAULT_KEYS, breaks=DEFAULT_BREAKS
    )
    assert overlay.open(options, on_char=lambda c: None) is True
    assert len(panels) == 2
    assert panels[1].request.options.utility_keys == options.utility_keys
    assert panels[1].request.options.breaks == options.breaks


# -- command parsing ---------------------------------------------------


def test_keyboard_command_defaults():
    call = parse_command("keyboard()")
    assert call.params == {
        "value": "toggle",
        "layout": "azerty",
        "scale": 1.0,
        # No position given: the [keyboard] settings of settings.toml apply.
        "position": None,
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
