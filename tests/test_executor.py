from __future__ import annotations

import time

import pytest

from joyflow.domain.commands import parse_commands
from joyflow.domain.profile import ActionDef
from joyflow.inputs.desktop import FakeDesktop
from joyflow.services.executor import RoutineExecutor


class FakeControls:
    def __init__(self) -> None:
        self.modes: list[str] = []
        self.joy_calls: list[str] = []
        self.profiles: list[str] = []
        self.pickers: list[tuple[dict[str, str], int]] = []
        self.macros_run: list[str] = []
        self.picker_opens: int = 0
        self.picker_available = True
        self.enabled = True
        self.refreshed = 0
        self.refresh_ok = True
        self.exit_requests: list[bool] = []
        self.keyboard_calls: list[tuple[str, str, float, str]] = []
        self.words_calls: list[tuple[str, str | None]] = []
        self.window_calls: list[str] = []

    def set_mode(self, name: str) -> bool:
        self.modes.append(name)
        return name in {"normal", "nav"}

    def arm_mode_picker(self, mapping: dict[str, str], timeout_ms: int) -> None:
        self.pickers.append((dict(mapping), timeout_ms))

    def set_joy(self, enabled: bool) -> bool:
        self.enabled = enabled
        self.joy_calls.append("on" if enabled else "off")
        return enabled

    def toggle_joy(self) -> bool:
        self.joy_calls.append("toggle")
        return self.enabled

    def activate_profile(self, name: str) -> bool:
        self.profiles.append(name)
        return name == "afirst"

    def refresh_app(self) -> bool:
        self.refreshed += 1
        return self.refresh_ok

    def request_app_exit(self, restart: bool) -> None:
        self.exit_requests.append(restart)

    def show_macro_picker(self) -> bool:
        self.picker_opens += 1
        return self.picker_available

    def run_macro(self, name: str) -> bool:
        self.macros_run.append(name)
        return name == "capture"

    def show_keyboard(
        self, value: str, layout: str, scale: float, position: str | None
    ) -> bool:
        self.keyboard_calls.append((value, layout, scale, position))
        return True

    def show_words(self, value: str, position: str | None) -> bool:
        self.words_calls.append((value, position))
        return True

    def show_window(self, value: str) -> bool:
        self.window_calls.append(value)
        return True


def action(*commands: str, name: str = "test") -> ActionDef:
    calls, errors = parse_commands(list(commands))
    assert not errors
    return ActionDef(
        name=name,
        mode="normal",
        source="a",
        trigger="press",
        commands=tuple(calls),
        raw_commands=tuple(commands),
    )


def wait_idle(executor: RoutineExecutor, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if executor._queue.unfinished_tasks == 0:  # noqa: SLF001 - test helper
            return
        time.sleep(0.01)
    raise AssertionError("executor queue did not drain")


@pytest.fixture()
def setup():
    desktop = FakeDesktop()
    controls = FakeControls()
    events: list[tuple[str, str, str]] = []
    executor = RoutineExecutor(
        desktop,
        controls,
        on_event=lambda level, category, message: events.append((level, category, message)),
    )
    executor.start()
    yield executor, desktop, controls, events
    executor.stop()


def test_button_chain_executes_in_order(setup):
    executor, desktop, controls, _ = setup
    executor.submit(
        action(
            'click(button="right", count=2)',
            "sleep(ms=0)",
            "scroll_steps(amount=4)",
            'key(keys="ctrl+c")',
            'text(value="hello")',
            'mode(name="nav")',
            'profile(name="afirst")',
            'volume(action="up")',
            'media(action="next")',
            'open(target="https://example.com")',
            'open_console(shell="powershell")',
        )
    )
    wait_idle(executor)
    assert desktop.clicks == [("right", 2)]
    assert desktop.scrolls == [4]
    assert desktop.hotkeys == ["ctrl+c"]
    assert desktop.texts == ["hello"]
    assert controls.modes == ["nav"]
    assert controls.profiles == ["afirst"]
    assert desktop.media == ["media_volume_up", "media_next"]
    assert desktop.opened == ["https://example.com"]
    assert desktop.consoles == ["powershell"]


def test_open_root_navigates_current_tab_to_root(setup):
    executor, desktop, _, _ = setup
    desktop.foreground_url = "https://www.youtube.com/watch?v=abc&t=42"
    executor.submit(action("open_root()"))
    wait_idle(executor)
    assert desktop.opened_roots == ["https://www.youtube.com/"]
    # Navigation inside the current tab: select address bar, type root, enter.
    assert desktop.hotkeys == ["ctrl+l"]
    assert desktop.texts == ["https://www.youtube.com/"]
    assert desktop.media == ["enter"]


def test_unknown_mode_logs_error_and_stops_chain(setup):
    executor, desktop, controls, events = setup
    executor.submit(action('mode(name="nope")', 'click(button="left")'))
    wait_idle(executor)
    assert controls.modes == ["nope"]
    assert desktop.clicks == []
    assert any(level == "error" for level, _, _ in events)


def test_mode_pick_arms_picker_with_mapping(setup):
    executor, _, controls, _ = setup
    executor.submit(action('mode_pick(up="nav", down="normal", timeout=3000)'))
    wait_idle(executor)
    assert controls.pickers == [
        ({"up": "nav", "down": "normal", "left": "", "right": ""}, 3000)
    ]


def test_mode_pick_defaults_to_no_mapping(setup):
    executor, _, controls, _ = setup
    executor.submit(action("mode_pick()"))
    wait_idle(executor)
    assert controls.pickers == [({"up": "", "down": "", "left": "", "right": ""}, 2000)]


def test_drag_toggle_and_release_all(setup):
    executor, desktop, _, _ = setup
    executor.submit(action("drag()"))
    wait_idle(executor)
    assert desktop.pressed == ["left"]
    assert executor.drag_active is True

    executor.submit(action("drag()"))
    wait_idle(executor)
    assert desktop.released == ["left"]
    assert executor.drag_active is False

    executor.submit(action("drag()"))
    wait_idle(executor)
    executor.release_all()
    assert desktop.released == ["left", "left"]


def test_analog_move_math(setup):
    executor, desktop, _, _ = setup
    move_action = action(
        'move(speed=1000, curve=1.0, deadzone=0.0, accel=0.0)', name="cursor"
    )
    executor.analog(move_action, 0.5, 0.0, 0.1)
    assert desktop.moves == [(50, 0)]
    executor.analog(move_action, -1.0, 0.0, 0.1)
    assert desktop.moves == [(50, 0), (-100, 0)]
    executor.analog(move_action, 0.0, 0.0, 0.1)
    assert len(desktop.moves) == 2


def test_analog_deadzone_blocks_small_input(setup):
    executor, desktop, _, _ = setup
    move_action = action('move(speed=1000, deadzone=0.3)', name="cursor")
    executor.analog(move_action, 0.1, 0.1, 0.1)
    assert desktop.moves == []


def test_cursor_speed_multiplier_scales_move(setup):
    executor, desktop, _, _ = setup
    move_action = action('move(speed=1000, curve=1.0, deadzone=0.0, accel=0.0)', name="cursor")
    executor.set_cursor_speed(2.0)
    executor.analog(move_action, 0.5, 0.0, 0.1)
    assert desktop.moves == [(100, 0)]

    executor.set_cursor_speed(0.5)
    executor.analog(move_action, 0.5, 0.0, 0.1)
    assert desktop.moves == [(100, 0), (25, 0)]

    # Out-of-range values are clamped, not trusted.
    executor.set_cursor_speed(99.0)
    executor.analog(move_action, 0.5, 0.0, 0.1)
    assert desktop.moves == [(100, 0), (25, 0), (200, 0)]


def test_cursor_x_ratio_scales_horizontal_only(setup):
    executor, desktop, _, _ = setup
    move_action = action('move(speed=1000, curve=1.0, deadzone=0.0, accel=0.0)', name="cursor")

    executor.set_cursor_x_ratio(1.5)
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(75, 40)]

    # Vertical travel is untouched by the ratio.
    executor.set_cursor_x_ratio(0.5)
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(75, 40), (25, 40)]

    # The global speed multiplier and the ratio stack.
    executor.set_cursor_speed(2.0)
    executor.set_cursor_x_ratio(1.5)
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(75, 40), (25, 40), (150, 80)]

    # Out-of-range values are clamped, not trusted.
    executor.set_cursor_x_ratio(99.0)
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(75, 40), (25, 40), (150, 80), (400, 80)]

    # Releasing the stick still stops instantly with a non-neutral ratio.
    executor.analog(move_action, 0.0, 0.0, 0.1)
    assert len(desktop.moves) == 4


def test_cursor_x_ratio_stacks_with_command_vertical_scale(setup):
    executor, desktop, _, _ = setup
    move_action = action(
        'move(speed=1000, curve=1.0, deadzone=0.0, accel=0.0, vertical_scale=0.5)',
        name="cursor",
    )
    executor.set_cursor_x_ratio(1.5)
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(75, 20)]


def test_cursor_x_ratio_defaults_to_neutral(setup):
    executor, desktop, _, _ = setup
    move_action = action('move(speed=1000, curve=1.0, deadzone=0.0, accel=0.0)', name="cursor")
    executor.analog(move_action, 0.5, 0.4, 0.1)
    assert desktop.moves == [(50, 40)]


def test_analog_move_stops_on_release(setup):
    executor, desktop, _, _ = setup
    move_action = action('move(speed=1000, curve=1.0, deadzone=0.0, accel=0.1)', name="cursor")
    executor.analog(move_action, 1.0, 0.0, 0.05)
    assert desktop.moves, "the cursor should move while the stick is pushed"
    # Stick released: no glide, the cursor stops immediately.
    moves = len(desktop.moves)
    executor.analog(move_action, 0.0, 0.0, 0.05)
    assert len(desktop.moves) == moves


def test_analog_scroll_accumulates_notches(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="nav")
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1]

    executor.reset_analog()
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1, 1]


def test_analog_reset_clears_residuals(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="nav")
    executor.analog(scroll_action, 0.0, -0.25, 0.1)
    executor.reset_analog()
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1]


def test_stick_arrows_taps_immediately(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    assert desktop.keys_down == ["right"]
    assert desktop.keys_up == ["right"]


def test_stick_arrows_repeats_while_held(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    for _ in range(3):
        executor.analog(arrows_action, 1.0, 0.0, 0.1)
    assert desktop.keys_down == ["right", "right", "right"]
    assert desktop.keys_up == ["right", "right", "right"]


def test_stick_arrows_scales_rate_with_inclination(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    executor.analog(arrows_action, 0.5, 0.0, 0.1)  # rate * 0.5 * dt = 0.5 -> no tap yet
    assert len(desktop.keys_down) == 1


def test_stick_arrows_flips_direction(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    executor.analog(arrows_action, -1.0, 0.0, 0.1)
    assert desktop.keys_down == ["right", "left"]


def test_stick_arrows_inverts(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10, invert=true)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    assert desktop.keys_down == ["left"]


def test_stick_arrows_ignores_vertical(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 0.0, -1.0, 0.1)
    assert desktop.keys_down == []


def test_scroll_ignores_horizontal_axis(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="nav")
    executor.analog(scroll_action, 1.0, 0.0, 0.1)
    assert desktop.keys_down == []
    assert desktop.scrolls == []


def test_jump_moves_cursor_to_absolute_coordinates(setup):
    executor, desktop, _, _ = setup
    executor.submit(action("jump(x=123, y=456)", 'key(keys="ctrl+c")'))
    wait_idle(executor)
    assert desktop.moves_absolute == [(123, 456)]
    assert desktop.clicks == []
    assert desktop.pressed == []
    assert desktop.released == []


def test_jump_in_chain_runs_before_next_command(setup):
    executor, desktop, _, _ = setup
    executor.submit(action("jump(x=10, y=20)", "sleep(ms=0)", "jump(x=30, y=40)"))
    wait_idle(executor)
    assert desktop.moves_absolute == [(10, 20), (30, 40)]


def test_scroll_and_stick_arrows_share_the_stick(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="nav")
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav_arrows")
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
        executor.analog(arrows_action, 1.0, -0.25, 0.1)
    assert desktop.scrolls == [1]
    # Immediate tap + repeats while held, even with a diagonal vector.
    assert len(desktop.keys_down) >= 3
    assert set(desktop.keys_down) == {"right"}


def test_analog_reset_forgets_arrow_direction(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    executor.reset_analog()
    assert executor._analog == {}  # noqa: SLF001 - unit test of internals


def test_release_all_releases_stuck_arrow(setup):
    executor, desktop, _, _ = setup
    arrows_action = action('stick_arrows(deadzone=0.0, rate=10)', name="nav")
    executor.analog(arrows_action, 1.0, 0.0, 0.1)
    # Simulate a tap whose release failed: the safety net must let it go.
    executor._analog["nav"].arrows_down = "right"  # noqa: SLF001 - unit test
    executor.release_all()
    assert desktop.keys_up == ["right", "right"]  # noqa: SLF001


def test_stop_is_idempotent(setup):
    executor, _, _, _ = setup
    executor.stop()
    executor.stop()


def test_grid_entry_centers_cursor(setup):
    executor, desktop, _, events = setup
    desktop.screen = (1920, 1080)
    executor.on_mode_entered("grid", grid=True)
    assert desktop.moves_absolute == [(960, 540)]
    assert any("curseur au centre" in message for _, _, message in events)


def test_mode_entry_without_grid_does_nothing(setup):
    executor, desktop, _, _ = setup
    executor.on_mode_entered("nav", grid=False)
    assert desktop.moves_absolute == []


def test_grid_pick_moves_to_cell_center(setup):
    executor, desktop, _, events = setup
    desktop.screen = (1920, 1080)
    executor.on_grid_pick(0, 0)
    executor.on_grid_pick(2, 1)
    # Cellules de 640x720 : centres (320, 180) et (1600, 540).
    assert desktop.moves_absolute == [(320, 180), (1600, 540)]
    assert any("colonne 1, ligne 1" in message for _, _, message in events)


def test_grid_pick_does_not_click(setup):
    executor, desktop, _, _ = setup
    desktop.screen = (1920, 1080)
    executor.on_grid_pick(0, 0)
    assert desktop.moves_absolute == [(320, 180)]
    assert desktop.clicks == []
    assert desktop.pressed == []
    assert desktop.released == []


def test_grid_pick_ignores_unknown_screen(setup):
    executor, desktop, _, _ = setup
    desktop.screen = (0, 0)
    executor.on_grid_pick(1, 1)
    assert desktop.moves_absolute == []


def test_macro_without_name_opens_picker(setup):
    executor, _, controls, _ = setup
    executor.submit(action("macro()"))
    wait_idle(executor)
    assert controls.picker_opens == 1
    assert controls.macros_run == []


def test_macro_with_name_runs_stored_macro(setup):
    executor, _, controls, _ = setup
    executor.submit(action('macro(name="capture")'))
    wait_idle(executor)
    assert controls.macros_run == ["capture"]
    assert controls.picker_opens == 0


def test_macro_unknown_name_fails_chain(setup):
    executor, _, controls, events = setup
    executor.submit(action('macro(name="nope")', 'log(message="never")'))
    wait_idle(executor)
    assert controls.macros_run == ["nope"]
    assert any("macro inconnue" in message for _, _, message in events)


def test_keyboard_command_passes_options_to_controls(setup):
    executor, _, controls, _ = setup
    executor.submit(action("keyboard()"))
    executor.submit(
        action('keyboard(value="on", layout="qwerty", scale=1.5, position="bottom")')
    )
    executor.submit(action('keyboard(value="off")'))
    wait_idle(executor)
    assert controls.keyboard_calls == [
        # No position in the command: None (the [keyboard] settings apply).
        ("toggle", "azerty", 1.0, None),
        ("on", "qwerty", 1.5, "bottom"),
        ("off", "azerty", 1.0, None),
    ]


def test_words_command_passes_options_to_controls(setup):
    executor, _, controls, _ = setup
    executor.submit(action("words()"))
    executor.submit(action('words(value="on", position="bottom")'))
    executor.submit(action('words(value="off")'))
    wait_idle(executor)
    assert controls.words_calls == [
        # No position in the command: None (the [words] settings apply).
        ("toggle", None),
        ("on", "bottom"),
        ("off", None),
    ]


def test_window_command_delegates_to_controls(setup):
    executor, _, controls, _ = setup
    executor.submit(action("window()"))
    executor.submit(action('window(value="on")'))
    executor.submit(action('window(value="off")'))
    wait_idle(executor)
    assert controls.window_calls == ["toggle", "on", "off"]


def test_window_command_never_fails_the_chain(setup):
    executor, _, controls, events = setup
    controls.show_window = lambda value: False  # window unavailable (headless)
    executor.submit(action('window(value="on")', 'log(message="still runs")'))
    wait_idle(executor)
    assert not any(level == "error" for level, _, _ in events)


def test_refresh_quit_restart_delegate_to_controls(setup):
    executor, _, controls, _ = setup
    executor.submit(action("refresh()", "quit()", "restart()"))
    wait_idle(executor)
    assert controls.refreshed == 1
    assert controls.exit_requests == [False, True]


def test_failed_refresh_stops_chain(setup):
    executor, desktop, controls, events = setup
    controls.refresh_ok = False
    executor.submit(action("refresh()", 'key(keys="ctrl+c")'))
    wait_idle(executor)
    assert controls.refreshed == 1
    assert desktop.hotkeys == []
    assert any("rechargement" in message for level, _, message in events if level == "error")


# -- erase_word(): suppression du dernier mot ------------------------------

def test_erase_word_sends_ctrl_backspace(setup):
    executor, desktop, _, _ = setup
    executor.submit(action("erase_word()"))
    wait_idle(executor)
    assert desktop.hotkeys == ["ctrl+backspace"]


def test_erase_word_count_repeats_the_shortcut(setup):
    executor, desktop, _, _ = setup
    executor.submit(action("erase_word(count=3)"))
    wait_idle(executor)
    assert desktop.hotkeys == ["ctrl+backspace"] * 3


# -- write(): cycle de sélection ------------------------------------------


def test_write_first_press_types_first_item(setup):
    executor, desktop, _, _ = setup
    executor.submit(action('write(value="a b c d")', name="abcd"))
    wait_idle(executor)
    assert desktop.texts == ["a"]
    assert desktop.hotkeys == []


def test_write_repress_replaces_the_selected_item(setup):
    executor, desktop, _, _ = setup
    letters = action('write(value="a b c d")', name="abcd")
    for _ in range(4):
        executor.submit(letters)
        wait_idle(executor)
    assert desktop.texts == ["a", "b", "c", "d"]
    # Each replacement erases exactly the previously typed letter.
    assert desktop.hotkeys == ["backspace", "backspace", "backspace"]


def test_write_wraps_back_to_first_item(setup):
    executor, desktop, _, _ = setup
    letters = action('write(value="a b c")', name="abc")
    for _ in range(4):
        executor.submit(letters)
        wait_idle(executor)
    assert desktop.texts == ["a", "b", "c", "a"]


def test_write_other_action_commits_the_selection(setup):
    executor, desktop, _, _ = setup
    letters = action('write(value="a b c")', name="abc")
    executor.submit(letters)
    wait_idle(executor)
    # Another action commits: the next press restarts from the first item.
    executor.submit(action('key(keys="space")', name="space_bar"))
    wait_idle(executor)
    executor.submit(letters)
    wait_idle(executor)
    # key() types through the hotkey channel; the cycle restarted at "a".
    assert desktop.texts == ["a", "a"]
    assert desktop.hotkeys == ["space"]


def test_write_other_cycle_disarms_the_first(setup):
    executor, desktop, _, _ = setup
    executor.submit(action('write(value="a b c")', name="abc"))
    wait_idle(executor)
    executor.submit(action('write(value="x y")', name="xyz"))
    wait_idle(executor)
    # "abc" was disarmed by "xyz": pressing it again writes "a", not "b".
    executor.submit(action('write(value="a b c")', name="abc"))
    wait_idle(executor)
    assert desktop.texts == ["a", "x", "a"]


def test_write_words_are_erased_whole(setup):
    executor, desktop, _, _ = setup
    words = action('write(value="oui, non", sep=",")', name="words")
    executor.submit(words)
    wait_idle(executor)
    executor.submit(words)
    wait_idle(executor)
    assert desktop.texts == ["oui", "non"]
    # Three backspaces erase "oui" before "non" is typed.
    assert desktop.hotkeys == ["backspace", "backspace", "backspace"]


def test_write_state_cleared_by_reset_analog(setup):
    executor, desktop, _, _ = setup
    letters = action('write(value="a b c")', name="abc")
    executor.submit(letters)
    wait_idle(executor)
    executor.reset_analog()
    executor.submit(letters)
    wait_idle(executor)
    # A mode switch / disable resets the cycle like any other armed state.
    assert desktop.texts == ["a", "a"]


def test_write_empty_list_fails_the_chain(setup):
    executor, desktop, _, events = setup
    executor.submit(action('write(value="   ")', name="empty"))
    wait_idle(executor)
    assert desktop.texts == []
    assert any("liste vide" in message for level, _, message in events if level == "error")


class _StubGaze:
    def __init__(self, sample):
        self.sample = sample
        self.closed = False
        self.timeouts: list[int] = []

    def read_gaze(self, timeout_ms: int = 200):
        self.timeouts.append(timeout_ms)
        return self.sample

    def close(self) -> None:
        self.closed = True


def test_tobii_moves_cursor_and_applies_settings_offsets():
    from joyflow.domain.settings import Settings
    from joyflow.inputs.tobii import GazeSample

    desktop = FakeDesktop()
    controls = FakeControls()
    events: list[tuple[str, str, str]] = []
    gaze = _StubGaze(GazeSample(x=0.5, y=0.5, timestamp_us=100, valid=True))
    settings = Settings.model_validate({"tobii": {"timeout_ms": 350, "offset_x": 10, "offset_y": -20}})
    executor = RoutineExecutor(
        desktop,
        controls,
        on_event=lambda lvl, cat, msg: events.append((lvl, cat, msg)),
        gaze=gaze,
        settings_provider=lambda: settings,
    )
    executor.start()
    try:
        executor.submit(action("tobii()", name="gaze_move"))
        wait_idle(executor)
        assert gaze.timeouts == [350]
        assert desktop.moves_absolute[-1] == (970, 520)
        assert executor.last_gaze is not None
        assert (executor.last_gaze.px, executor.last_gaze.py) == (970, 520)
    finally:
        executor.stop()
    assert gaze.closed


def test_tobii_coords_stores_and_logs_without_moving_cursor():
    from joyflow.inputs.tobii import GazeSample

    desktop = FakeDesktop()
    controls = FakeControls()
    events: list[tuple[str, str, str]] = []
    gaze = _StubGaze(GazeSample(x=0.25, y=0.5, timestamp_us=200, valid=True))
    executor = RoutineExecutor(
        desktop,
        controls,
        on_event=lambda lvl, cat, msg: events.append((lvl, cat, msg)),
        gaze=gaze,
    )
    executor.start()
    try:
        executor.submit(action("tobii_coords(timeout=120)", name="gaze_read"))
        wait_idle(executor)
        assert gaze.timeouts == [120]
        assert desktop.moves_absolute == []
        assert executor.last_gaze is not None
        assert executor.last_gaze.px == 480
        assert executor.last_gaze.py == 540
        assert any(cat == "tobii" and "(480, 540)" in msg for _, cat, msg in events)
    finally:
        executor.stop()


def test_tobii_disabled_in_settings_reports_error():
    from joyflow.domain.settings import Settings
    from joyflow.inputs.tobii import GazeSample

    desktop = FakeDesktop()
    controls = FakeControls()
    events: list[tuple[str, str, str]] = []
    gaze = _StubGaze(GazeSample(x=0.5, y=0.5, timestamp_us=1, valid=True))
    settings = Settings.model_validate({"tobii": {"enabled": False}})
    executor = RoutineExecutor(
        desktop,
        controls,
        on_event=lambda lvl, cat, msg: events.append((lvl, cat, msg)),
        gaze=gaze,
        settings_provider=lambda: settings,
    )
    executor.start()
    try:
        executor.submit(action("tobii()", name="gaze_off"))
        wait_idle(executor)
        assert desktop.moves_absolute == []
        assert any(lvl == "error" and "désactivé" in msg for lvl, _, msg in events)
    finally:
        executor.stop()
