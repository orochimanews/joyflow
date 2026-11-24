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
        self.enabled = True

    def set_mode(self, name: str) -> bool:
        self.modes.append(name)
        return name in {"desktop", "scroll"}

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


def action(*commands: str, name: str = "test") -> ActionDef:
    calls, errors = parse_commands(list(commands))
    assert not errors
    return ActionDef(
        name=name,
        mode="desktop",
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
            'mode(name="scroll")',
            'profile(name="afirst")',
            'volume(action="up")',
            'media(action="next")',
            'open(target="https://example.com")',
        )
    )
    wait_idle(executor)
    assert desktop.clicks == [("right", 2)]
    assert desktop.scrolls == [4]
    assert desktop.hotkeys == ["ctrl+c"]
    assert desktop.texts == ["hello"]
    assert controls.modes == ["scroll"]
    assert controls.profiles == ["afirst"]
    assert desktop.media == ["media_volume_up", "media_next"]
    assert desktop.opened == ["https://example.com"]


def test_unknown_mode_logs_error_and_stops_chain(setup):
    executor, desktop, controls, events = setup
    executor.submit(action('mode(name="nope")', 'click(button="left")'))
    wait_idle(executor)
    assert controls.modes == ["nope"]
    assert desktop.clicks == []
    assert any(level == "error" for level, _, _ in events)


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


def test_analog_scroll_accumulates_notches(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="scroll")
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1]

    executor.reset_analog()
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1, 1]


def test_analog_reset_clears_residuals(setup):
    executor, desktop, _, _ = setup
    scroll_action = action('scroll(amount=10, curve=1.0, deadzone=0.0)', name="scroll")
    executor.analog(scroll_action, 0.0, -0.25, 0.1)
    executor.reset_analog()
    for _ in range(4):
        executor.analog(scroll_action, 0.0, -0.25, 0.1)
    assert desktop.scrolls == [1]


def test_stop_is_idempotent(setup):
    executor, _, _, _ = setup
    executor.stop()
    executor.stop()
