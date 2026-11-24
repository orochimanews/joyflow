"""Pure input engine: turns controller states into action executions.

The engine owns the Joy on/off state and the current mode. It does not touch
the OS directly; an injected runtime executes commands. This separation keeps
timing/edge logic easily testable with a fake gamepad and a fake desktop.
"""

from __future__ import annotations

import threading
import time
from typing import Protocol

from joyflow.domain.gamepad_state import GamepadState
from joyflow.domain.profile import GLOBAL_MODE, ActionDef, ProfileDef


class EngineRuntime(Protocol):
    def submit(self, action: ActionDef) -> None: ...

    def analog(self, action: ActionDef, x: float, y: float, dt: float) -> None: ...

    def reset_analog(self) -> None: ...


class Engine:
    """Controller state machine (not thread-safe by itself, guarded below)."""

    def __init__(
        self,
        profile: ProfileDef,
        runtime: EngineRuntime,
        *,
        enabled: bool = True,
        mode: str | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._runtime = runtime
        self._profile = profile
        self._enabled = enabled
        self._mode = mode or profile.default_mode
        self._index = self._build_index(profile)
        self._prev_buttons: frozenset[str] = frozenset()
        self._hold_active: set[str] = set()
        self._hold_next: dict[str, float] = {}
        self._last_tick: float | None = None
        if self._mode not in self._index:
            self._mode = self._fallback_mode(profile)

    # -- public state -------------------------------------------------
    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    @property
    def profile(self) -> ProfileDef:
        with self._lock:
            return self._profile

    @property
    def modes(self) -> tuple[str, ...]:
        with self._lock:
            return self._profile.modes

    def set_enabled(self, enabled: bool) -> bool:
        with self._lock:
            if self._enabled == enabled:
                return self._enabled
            self._enabled = enabled
            self._clear_holds()
            if not enabled:
                self._last_tick = None
                self._runtime.reset_analog()
            return self._enabled

    def toggle_enabled(self) -> bool:
        with self._lock:
            return self.set_enabled(not self._enabled)

    def set_mode(self, mode: str) -> bool:
        """Switch mode. Returns False (and keeps the current mode) if unknown."""
        with self._lock:
            if mode not in self._index:
                return False
            if mode != self._mode:
                self._mode = mode
                self._clear_holds()
                self._runtime.reset_analog()
            return True

    def set_profile(self, profile: ProfileDef) -> None:
        """Swap profile, keeping the current mode when it still exists."""
        with self._lock:
            previous_mode = self._mode
            self._profile = profile
            self._index = self._build_index(profile)
            if previous_mode in self._index:
                self._mode = previous_mode
            else:
                self._mode = self._fallback_mode(profile)
            self._clear_holds()
            self._last_tick = None
            self._runtime.reset_analog()

    def reset_inputs(self) -> None:
        """Forget pressed buttons (disconnect / disable safety)."""
        with self._lock:
            self._prev_buttons = frozenset()
            self._clear_holds()
            self._last_tick = None
            self._runtime.reset_analog()

    # -- main loop ----------------------------------------------------
    def update(self, state: GamepadState, now: float | None = None) -> None:
        """Process one controller snapshot."""
        now = time.perf_counter() if now is None else now
        with self._lock:
            if self._last_tick is None:
                dt = 0.0
            else:
                dt = min(0.25, max(0.0, now - self._last_tick))
            self._last_tick = now
            enabled = self._enabled
            mode = self._mode
            profile = self._profile
            actions = self._index.get(mode, ())
            threshold = profile.mapping.trigger_threshold

            buttons = set(state.buttons)
            for trigger in ("lt", "rt"):
                if state.axes.get(trigger, 0.0) >= threshold:
                    buttons.add(trigger)
            current = frozenset(buttons)
            pressed = current - self._prev_buttons
            released = self._prev_buttons - current
            self._prev_buttons = current

            if not enabled:
                self._clear_holds()
                return

            self._hold_active &= {action.name for action in actions}
            for action in actions:
                if action.trigger == "press" and action.source in pressed:
                    self._runtime.submit(action)
                elif action.trigger == "release" and action.source in released:
                    self._runtime.submit(action)
                elif action.trigger == "hold":
                    self._process_hold(action, current, pressed, now)

            # Release edges also stop a hold even when the action disappeared
            # from the active mode (mode switch while holding).
            for action in actions:
                if action.source in released and action.name in self._hold_active:
                    self._hold_active.discard(action.name)
                    self._hold_next.pop(action.name, None)

            if dt > 0.0:
                for action in actions:
                    if action.trigger != "analog":
                        continue
                    vx, vy = state.vector(action.source)
                    self._runtime.analog(action, vx, vy, dt)

    def _process_hold(
        self,
        action: ActionDef,
        current: frozenset[str],
        pressed: frozenset[str],
        now: float,
    ) -> None:
        if action.source not in current:
            self._hold_active.discard(action.name)
            self._hold_next.pop(action.name, None)
            return
        interval = max(0.03, action.repeat_ms / 1000.0)
        if action.source in pressed:
            self._runtime.submit(action)
            self._hold_active.add(action.name)
            self._hold_next[action.name] = now + interval
            return
        if action.name not in self._hold_active:
            return
        next_at = self._hold_next.get(action.name, now)
        if now >= next_at:
            self._runtime.submit(action)
            self._hold_next[action.name] = now + interval

    # -- helpers ------------------------------------------------------
    def _clear_holds(self) -> None:
        self._hold_active.clear()
        self._hold_next.clear()

    @staticmethod
    def _fallback_mode(profile: ProfileDef) -> str:
        if profile.default_mode in profile.modes:
            return profile.default_mode
        if profile.modes:
            return profile.modes[0]
        return "desktop"

    @staticmethod
    def _build_index(profile: ProfileDef) -> dict[str, tuple[ActionDef, ...]]:
        """Precompute active actions for each mode (global actions included)."""
        index: dict[str, tuple[ActionDef, ...]] = {}
        for mode in profile.modes:
            index[mode] = tuple(profile.actions_for_mode(mode))
        # Also accept mode "*" lookups for defensive code paths.
        index.setdefault(GLOBAL_MODE, tuple(profile.actions_for_mode(GLOBAL_MODE)))
        return index
