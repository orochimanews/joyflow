"""Unit tests for the SDL gamepad reader using a fake pygame module.

No real controller is needed: the fake exposes the same API subset as pygame.
"""

from __future__ import annotations

import os
import sys
import types

from joyflow.domain.profile import GamepadMapping
from joyflow.inputs.gamepad import PyGameGamepad


class FakeJoystick:
    def __init__(self, index: int, owner: FakeJoystickModule) -> None:
        self.index = index
        self.owner = owner

    def init(self) -> None:
        self.owner.init_calls += 1

    def get_name(self) -> str:
        return "Stub Pad"

    def get_numbuttons(self) -> int:
        return 16

    def get_numaxes(self) -> int:
        return 6

    def get_numhats(self) -> int:
        return 1

    def get_button(self, index: int) -> int:
        return 1 if index in self.owner.pressed else 0

    def get_axis(self, index: int) -> float:
        return self.owner.axes[index]

    def get_hat(self, index: int) -> tuple[int, int]:
        return self.owner.hat


class FakeJoystickModule:
    def __init__(self) -> None:
        self.count = 0
        self.init_calls = 0
        self.pressed: set[int] = set()
        self.axes = [0.0, 0.0, 0.0, 0.0, -1.0, -1.0]
        self.hat = (0, 0)

    def init(self) -> None:
        return None

    def quit(self) -> None:
        return None

    def get_count(self) -> int:
        return self.count

    def Joystick(self, index: int) -> FakeJoystick:  # noqa: N802 - pygame API
        return FakeJoystick(index, self)


def install_fake_pygame(monkeypatch) -> types.SimpleNamespace:
    joystick = FakeJoystickModule()
    fake = types.SimpleNamespace(
        joystick=joystick,
        display=types.SimpleNamespace(init=lambda: None),
        event=types.SimpleNamespace(pump=lambda: None),
    )
    monkeypatch.setitem(sys.modules, "pygame", fake)
    return fake


def test_background_input_hints_are_set(monkeypatch):
    """The pad must keep being read when another window is focused."""
    names = ("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "SDL_JOYSTICK_THREAD")
    original = {name: os.environ.pop(name, None) for name in names}
    try:
        install_fake_pygame(monkeypatch)
        reader = PyGameGamepad(GamepadMapping())
        assert reader._ensure_pygame() is True
        assert os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] == "1"
        assert os.environ["SDL_JOYSTICK_THREAD"] == "1"
    finally:
        for name, value in original.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def test_reader_connect_read_disconnect(monkeypatch):
    fake = install_fake_pygame(monkeypatch)
    reader = PyGameGamepad(GamepadMapping())

    assert reader.poll() is None
    assert reader.connected is False
    assert fake.joystick.init_calls == 0

    fake.joystick.count = 1
    reader._last_scan = -1e9  # force an immediate rescan
    state = reader.poll()
    assert state is not None
    assert reader.connected is True
    assert fake.joystick.init_calls == 1
    assert state.buttons == frozenset()
    assert state.axes["lt"] == 0.0
    assert state.axes["rt"] == 0.0

    # A second poll must not re-initialise SDL (this used to happen every 2 s).
    reader.poll()
    assert fake.joystick.init_calls == 1

    fake.joystick.pressed = {0, 4}
    fake.joystick.axes[0] = 0.5
    state = reader.poll()
    assert state is not None
    assert "a" in state.buttons
    assert "lb" in state.buttons
    assert state.axes["left_x"] == 0.5

    fake.joystick.hat = (0, 1)
    state = reader.poll()
    assert state is not None
    assert "dpad_up" in state.buttons


def test_hat_diagonal_reports_both_directions(monkeypatch):
    """A diagonal d-pad press must not lose one of its two arrows.

    Rocker-style d-pads report a slight diagonal on some cardinal presses;
    dropping one direction made 'right' register as 'up' or 'down'.
    """
    fake = install_fake_pygame(monkeypatch)
    fake.joystick.count = 1
    reader = PyGameGamepad(GamepadMapping())
    reader._last_scan = -1e9  # force an immediate rescan
    reader.poll()

    fake.joystick.hat = (1, -1)  # down-right
    state = reader.poll()
    assert state is not None
    assert state.buttons == frozenset({"dpad_down", "dpad_right"})

    fake.joystick.hat = (-1, 1)  # up-left
    state = reader.poll()
    assert state is not None
    assert state.buttons == frozenset({"dpad_up", "dpad_left"})

    fake.joystick.count = 0
    reader._last_scan = -1e9
    assert reader.poll() is None
    assert reader.connected is False
    # While no device is present, subsequent polls stay disconnected.
    assert reader.poll() is None

    fake.joystick.count = 1
    reader._last_scan = -1e9
    assert reader.poll() is not None
    assert reader.connected is True


def test_trigger_normalisation_uses_configured_min(monkeypatch):
    fake = install_fake_pygame(monkeypatch)
    fake.joystick.count = 1
    fake.joystick.axes = [0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    reader = PyGameGamepad(GamepadMapping(trigger_raw_min=0.0))
    state = reader.poll()
    assert state is not None
    assert state.axes["lt"] == 0.0
    assert state.axes["rt"] == 1.0


def test_raw_snapshot_reports_mapping_and_indices(monkeypatch):
    fake = install_fake_pygame(monkeypatch)
    fake.joystick.count = 1
    fake.joystick.pressed = {7}
    reader = PyGameGamepad(GamepadMapping(buttons={"a": 0, "b": 1, "start": 7}))
    reader.poll()
    snapshot = reader.raw_snapshot()
    assert snapshot["connected"] is True
    assert snapshot["buttons"] == [7]
    assert snapshot["mapping"]["buttons"]["start"] == 7
    assert snapshot["name"] == "Stub Pad"
