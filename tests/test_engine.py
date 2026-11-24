from __future__ import annotations

import pytest

from joyflow.domain.commands import parse_commands
from joyflow.domain.engine import Engine
from joyflow.domain.gamepad_state import GamepadState
from joyflow.domain.profile import ActionDef, GamepadMapping, ProfileDef


class FakeRuntime:
    def __init__(self) -> None:
        self.submits: list[str] = []
        self.analogs: list[tuple[str, float, float, float]] = []
        self.resets = 0

    def submit(self, action: ActionDef) -> None:
        self.submits.append(action.name)

    def analog(self, action: ActionDef, x: float, y: float, dt: float) -> None:
        self.analogs.append((action.name, x, y, dt))

    def reset_analog(self) -> None:
        self.resets += 1


def action(
    name: str,
    *,
    source: str = "a",
    trigger: str = "press",
    mode: str = "desktop",
    commands: list[str] | None = None,
    repeat_ms: int = 130,
) -> ActionDef:
    calls, errors = parse_commands(commands or ['click(button="left")'])
    assert not errors
    return ActionDef(
        name=name,
        mode=mode,
        source=source,
        trigger=trigger,
        commands=tuple(calls),
        raw_commands=tuple(commands or ['click(button="left")']),
        repeat_ms=repeat_ms,
    )


def profile(*actions: ActionDef, modes: tuple[str, ...] = ("desktop", "scroll")) -> ProfileDef:
    return ProfileDef(
        name="test",
        directory="test",
        default_mode="desktop",
        modes=modes,
        actions=tuple(actions),
        mapping=GamepadMapping(),
    )


def state(buttons: set[str] | None = None, **axes: float) -> GamepadState:
    return GamepadState(buttons=frozenset(buttons or set()), axes=dict(axes))


def test_press_fires_once_until_release():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == ["click_left"]

    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["click_left", "click_left"]


def test_release_trigger():
    runtime = FakeRuntime()
    engine = Engine(profile(action("released", trigger="release")), runtime)
    engine.update(state({"a"}), 0.0)
    engine.update(state(), 0.1)
    assert runtime.submits == ["released"]


def test_trigger_axis_acts_as_thresholded_button():
    runtime = FakeRuntime()
    engine = Engine(profile(action("trigger_click", source="rt")), runtime)
    engine.update(state(rt=0.3), 0.0)
    assert runtime.submits == []
    engine.update(state(rt=0.8), 0.1)
    assert runtime.submits == ["trigger_click"]
    engine.update(state(rt=0.2), 0.2)
    engine.update(state(rt=0.9), 0.3)
    assert runtime.submits == ["trigger_click", "trigger_click"]


def test_analog_uses_dt_and_vector():
    runtime = FakeRuntime()
    engine = Engine(
        profile(action("cursor", source="left_stick", trigger="analog", commands=["move(speed=900)"])),
        runtime,
    )
    engine.update(state(left_x=0.5, left_y=-0.2), 0.0)
    assert runtime.analogs == []
    engine.update(state(left_x=0.5, left_y=-0.2), 0.1)
    assert len(runtime.analogs) == 1
    name, x, y, dt = runtime.analogs[0]
    assert name == "cursor"
    assert x == 0.5
    assert y == -0.2
    assert dt == pytest.approx(0.1)


def test_global_actions_apply_in_every_mode():
    runtime = FakeRuntime()
    engine = Engine(
        profile(
            action("click_left"),
            action("toggle_joy", source="guide", mode="*", commands=['joy(value="toggle")']),
        ),
        runtime,
    )
    engine.set_mode("scroll")
    engine.update(state({"guide"}), 0.0)
    assert runtime.submits == ["toggle_joy"]


def test_hold_repeats_while_pressed():
    runtime = FakeRuntime()
    engine = Engine(profile(action("repeat", trigger="hold", repeat_ms=100)), runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    assert runtime.submits == ["repeat"]
    engine.update(state({"a"}), 0.15)
    assert runtime.submits == ["repeat"]
    engine.update(state({"a"}), 0.25)
    assert runtime.submits == ["repeat", "repeat"]
    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["repeat", "repeat", "repeat"]


def test_disabled_engine_ignores_edges():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.set_enabled(False)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    assert runtime.submits == []
    engine.set_enabled(True)
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == []

    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["click_left"]


def test_set_mode_validates_and_resets_analog():
    runtime = FakeRuntime()
    engine = Engine(profile(action("cursor", source="left_stick", trigger="analog", commands=["move()"])), runtime)
    assert engine.set_mode("scroll") is True
    assert engine.mode == "scroll"
    assert runtime.resets >= 1
    assert engine.set_mode("missing") is False
    assert engine.mode == "scroll"


def test_action_with_errors_is_not_executed():
    bad = ActionDef(
        name="bad",
        mode="desktop",
        source="a",
        trigger="press",
        commands=(),
        raw_commands=(),
        errors=("broken",),
    )
    runtime = FakeRuntime()
    engine = Engine(profile(bad), runtime)
    engine.update(state({"a"}), 0.0)
    assert runtime.submits == []
