"""Gamepad readers.

``PyGameGamepad`` is the real implementation (SDL2 through pygame). It maps
raw button/axis indices to canonical names from ``gamepad.toml``. A fake reader
is provided for tests.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Protocol

from joyflow.domain.gamepad_state import GamepadState
from joyflow.domain.profile import GamepadMapping

LOGGER = logging.getLogger("joyflow.gamepad")

# Hat values map to ALL directions they combine: a diagonal press must yield
# both arrows, otherwise a rocker-style d-pad that reports a slight diagonal
# makes "right" register as "up" or "down".
HAT_BUTTONS: dict[tuple[int, int], tuple[str, ...]] = {
    (0, 1): ("dpad_up",),
    (0, -1): ("dpad_down",),
    (-1, 0): ("dpad_left",),
    (1, 0): ("dpad_right",),
    (-1, 1): ("dpad_up", "dpad_left"),
    (1, 1): ("dpad_up", "dpad_right"),
    (-1, -1): ("dpad_down", "dpad_left"),
    (1, -1): ("dpad_down", "dpad_right"),
}

# Raw GUID byte 14 carries the SDL driver signature (SDL2 source, SDL_joystick.c).
SDL_BACKENDS = {
    "x": "XInput",
    "r": "RawInput",
    "w": "Windows.Gaming.Input",
    "h": "HIDAPI",
    "d": "DirectInput",
}


def joystick_backend(joystick) -> str:
    """Best-effort SDL backend name for a pygame joystick."""
    try:
        guid = joystick.get_guid()
    except Exception:  # noqa: BLE001
        return "unknown"
    if len(guid) != 32:
        return "unknown"
    try:
        signature = chr(int(guid[28:30], 16))
    except ValueError:
        return "unknown"
    return SDL_BACKENDS.get(signature, f"unknown ({signature!r})")


class GamepadReader(Protocol):
    @property
    def connected(self) -> bool: ...

    @property
    def name(self) -> str: ...

    def poll(self) -> GamepadState | None: ...

    def raw_snapshot(self) -> dict: ...


@dataclass
class GamepadInfo:
    connected: bool = False
    name: str = ""
    index: int = -1
    button_count: int = 0
    axis_count: int = 0
    last_error: str = ""


class NullGamepad:
    """No controller available: always returns an empty snapshot."""

    def __init__(self, reason: str = "Aucune manette détectée") -> None:
        self._reason = reason

    @property
    def connected(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return self._reason

    def poll(self) -> GamepadState | None:
        return None

    def raw_snapshot(self) -> dict:
        return {
            "connected": False,
            "name": self._reason,
            "buttons": [],
            "axes": [],
            "hat": [0, 0],
            "mapping": {
                "buttons": dict(GamepadMapping().buttons),
                "axes": dict(GamepadMapping().axes),
                "hat_index": 0,
            },
        }


@dataclass
class _RawState:
    buttons: list[int] = field(default_factory=list)
    axes: list[float] = field(default_factory=list)
    hat: tuple[int, int] = (0, 0)


class PyGameGamepad:
    """SDL2 gamepad reader driven by pygame.

    SDL only refreshes joystick values while events are pumped. The reader is
    polled from the controller thread, so it pumps events itself. Background
    events keep the pad usable when Joyflow has no focus.
    """

    RESCAN_INTERVAL = 2.0

    def __init__(self, mapping: GamepadMapping | None = None) -> None:
        self._mapping = mapping or GamepadMapping()
        self._lock = threading.RLock()
        self._pygame = None
        self._joystick = None
        self._connected = False
        self._name = ""
        self._index = -1
        self._button_count = 0
        self._axis_count = 0
        self._last_scan = 0.0
        self._last_count = -1
        self._last_error = ""
        self._raw = _RawState()
        self._init_error = ""

    # -- lifecycle ----------------------------------------------------
    def _ensure_pygame(self) -> bool:
        if self._pygame is not None:
            return True
        os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
        # RawInput gamepads deliver their state through WM_INPUT messages sent
        # to a message-only window. Without SDL's joystick thread, those
        # messages are only dispatched when the app pumps Win32 messages on
        # the thread that opened the device - the dummy video driver never
        # does, so the pad looked frozen unless its console had focus. The
        # dedicated thread pumps them continuously, focus or not.
        os.environ.setdefault("SDL_JOYSTICK_THREAD", "1")
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        # SDL refreshes joystick state only while events are pumped. Pumping
        # requires an initialised video subsystem; the dummy driver gives us
        # one without opening a window.
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        try:
            import pygame  # imported lazily: server/tests never need SDL

            pygame.display.init()
            pygame.joystick.init()
            self._pygame = pygame
            try:
                pygame.event.pump()
            except Exception:  # noqa: BLE001 - polling retries every tick
                LOGGER.debug("pygame.event.pump() failed during init", exc_info=True)
            return True
        except Exception as exc:  # noqa: BLE001
            self._init_error = f"Initialisation SDL impossible : {exc}"
            LOGGER.exception("Unable to initialise pygame joystick support")
            return False

    def close(self) -> None:
        with self._lock:
            self._joystick = None
            self._connected = False
            if self._pygame is not None:
                try:
                    self._pygame.joystick.quit()
                except Exception:  # noqa: BLE001
                    LOGGER.debug("Error while quitting pygame joystick", exc_info=True)

    def set_mapping(self, mapping: GamepadMapping) -> None:
        with self._lock:
            self._mapping = mapping

    # -- scanning -----------------------------------------------------
    def _select_device(self) -> None:
        pygame = self._pygame
        assert pygame is not None
        try:
            count = pygame.joystick.get_count()
        except Exception as exc:  # noqa: BLE001
            self._last_error = str(exc)
            LOGGER.warning("Unable to count gamepads: %s", exc)
            return

        if count == 0:
            if self._connected:
                LOGGER.info("Gamepad disconnected")
            self._connected = False
            self._joystick = None
            self._name = "Aucune manette détectée"
            self._index = -1
            self._last_count = count
            return

        candidates = list(range(count))
        wanted = self._mapping.device_index
        if 0 <= wanted < count:
            candidates.remove(wanted)
            candidates.insert(0, wanted)

        for index in candidates:
            try:
                joystick = pygame.joystick.Joystick(index)
                joystick.init()
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
                continue
            device_name = joystick.get_name() or f"Manette {index}"
            if self._mapping.device_name and self._mapping.device_name.lower() not in device_name.lower():
                continue
            self._joystick = joystick
            self._connected = True
            self._name = device_name
            self._index = index
            self._button_count = joystick.get_numbuttons()
            self._axis_count = joystick.get_numaxes()
            self._last_count = count
            LOGGER.info(
                "Gamepad connected: %s (index=%s, backend=%s)",
                device_name,
                index,
                joystick_backend(joystick),
            )
            return

        self._last_count = count
        self._connected = False
        self._joystick = None
        self._name = "Aucune manette correspondante"

    # -- polling ------------------------------------------------------
    def poll(self) -> GamepadState | None:
        if not self._ensure_pygame():
            return None
        with self._lock:
            now = time.monotonic()
            pygame = self._pygame
            assert pygame is not None

            # Hotplug detection is a cheap count check every 2 s. A connected
            # device is only re-selected when the device count actually changes,
            # otherwise SDL would be re-initialised every 2 s (log spam + state
            # resets).
            if now - self._last_scan >= self.RESCAN_INTERVAL:
                self._last_scan = now
                try:
                    count = pygame.joystick.get_count()
                except Exception as exc:  # noqa: BLE001
                    self._last_error = str(exc)
                    count = 0
                if count != self._last_count:
                    self._last_count = count
                    if self._connected:
                        LOGGER.info("Gamepad layout changed, reconnecting")
                    self._connected = False
                    self._joystick = None
                    self._raw = _RawState()
                if not self._connected:
                    self._select_device()
                if not self._connected or self._joystick is None:
                    return None

            if not self._connected or self._joystick is None:
                return None

            joystick = self._joystick
            mapping = self._mapping
            try:
                pygame.event.pump()
            except Exception:  # noqa: BLE001 - polling can still work without pump
                LOGGER.debug("pygame.event.pump() failed", exc_info=True)
            buttons: set[str] = set()
            pressed_raw: list[int] = []
            for name, raw_index in mapping.buttons.items():
                if raw_index < 0 or raw_index >= self._button_count:
                    continue
                try:
                    down = bool(joystick.get_button(raw_index))
                except Exception:  # noqa: BLE001
                    down = False
                if down:
                    buttons.add(name)
                    pressed_raw.append(raw_index)

            axes: dict[str, float] = {}
            raw_axes: list[float] = []
            for index in range(self._axis_count):
                try:
                    raw_axes.append(float(joystick.get_axis(index)))
                except Exception:  # noqa: BLE001
                    raw_axes.append(0.0)

            for name, raw_index in mapping.axes.items():
                if raw_index < 0 or raw_index >= len(raw_axes):
                    continue
                value = raw_axes[raw_index]
                if name in mapping.invert_axes:
                    value = -value
                if name in ("lt", "rt"):
                    span = 1.0 - mapping.trigger_raw_min
                    value = 0.0 if span <= 0 else (value - mapping.trigger_raw_min) / span
                    value = max(0.0, min(1.0, value))
                axes[name] = value

            hat = (0, 0)
            try:
                if joystick.get_numhats() > 0:
                    hat = joystick.get_hat(mapping.hat_index)
            except Exception:  # noqa: BLE001
                hat = (0, 0)
            hat_button_pair = HAT_BUTTONS.get((int(hat[0]), int(hat[1])), ())
            for hat_button in hat_button_pair:
                buttons.add(hat_button)

            self._raw = _RawState(buttons=pressed_raw, axes=raw_axes, hat=(int(hat[0]), int(hat[1])))
            return GamepadState(buttons=frozenset(buttons), axes=axes)

    # -- introspection -----------------------------------------------
    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    @property
    def name(self) -> str:
        with self._lock:
            return self._name or self._init_error or "Aucune manette détectée"

    @property
    def info(self) -> GamepadInfo:
        with self._lock:
            return GamepadInfo(
                connected=self._connected,
                name=self.name,
                index=self._index,
                button_count=self._button_count,
                axis_count=self._axis_count,
                last_error=self._last_error or self._init_error,
            )

    def raw_snapshot(self) -> dict:
        with self._lock:
            mapping = self._mapping
            raw = self._raw
            return {
                "connected": self._connected,
                "name": self.name,
                "index": self._index,
                "button_count": self._button_count,
                "axis_count": self._axis_count,
                "buttons": raw.buttons,
                "axes": [round(value, 3) for value in raw.axes],
                "hat": list(raw.hat),
                "mapping": {
                    "buttons": dict(mapping.buttons),
                    "axes": dict(mapping.axes),
                    "hat_index": mapping.hat_index,
                },
                "error": self._last_error or self._init_error,
            }


class FakeGamepad:
    """Scriptable reader for tests."""

    def __init__(self, state: GamepadState | None = None, name: str = "Fake Pad") -> None:
        self._state = state
        self._name = name
        self._mapping = GamepadMapping()
        self.connected = True

    @property
    def name(self) -> str:
        return self._name

    def feed(self, state: GamepadState | None) -> None:
        self._state = state

    def poll(self) -> GamepadState | None:
        return self._state if self.connected else None

    def raw_snapshot(self) -> dict:
        mapping = self._mapping
        connected = self.connected and self._state is not None
        return {
            "connected": connected,
            "name": self._name,
            "buttons": [],
            "axes": [],
            "hat": [0, 0],
            "mapping": {
                "buttons": dict(mapping.buttons),
                "axes": dict(mapping.axes),
                "hat_index": mapping.hat_index,
            },
        }

    def set_mapping(self, mapping: GamepadMapping) -> None:
        self._mapping = mapping

    def close(self) -> None:
        self.connected = False
