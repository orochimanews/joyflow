"""Pure input engine: turns controller states into action executions.

The engine owns the Joy on/off state and the current mode. It does not touch
the OS directly; an injected runtime executes commands. This separation keeps
timing/edge logic easily testable with a fake gamepad and a fake desktop.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Protocol

from joyflow.domain.gamepad_state import GamepadState
from joyflow.domain.profile import GLOBAL_MODE, ActionDef, ModeDef, ProfileDef


class EngineRuntime(Protocol):
    def submit(self, action: ActionDef) -> None: ...

    def analog(self, action: ActionDef, x: float, y: float, dt: float) -> None: ...

    def reset_analog(self) -> None: ...

    def on_mode_entered(self, mode: str, grid: bool) -> None: ...

    def on_grid_pick(self, col: int, row: int) -> None: ...


def _grid_cell(x: float, y: float, threshold: float) -> tuple[int, int]:
    """Map a deflection past ``threshold`` to a 3x3 cell ``(col, row)``.

    Direction sectors are read per axis at half the pick threshold: every
    deflection past the threshold maps to one of the 8 outer cells.
    """
    half = threshold * 0.5
    col = 0 if x < -half else (2 if x > half else 1)
    row = 0 if y < -half else (2 if y > half else 1)
    return col, row


class Engine:
    """Controller state machine (not thread-safe by itself, guarded below)."""

    # A re-press of the same button within this window is treated as contact
    # chatter (one physical press reported as a quick release/re-press burst).
    CHATTER_MS = 80.0

    # D-pad directions usable by the one-shot mode picker.
    PICK_BUTTONS: dict[str, str] = {
        "up": "dpad_up",
        "down": "dpad_down",
        "left": "dpad_left",
        "right": "dpad_right",
    }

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
        self._mode_defs = {definition.name: definition for definition in profile.mode_defs}
        self._return_mode: str | None = None
        self._grid_armed = False
        self._grid_cmd: dict[str, Any] | None = None
        self._grid_cmd_armed = False
        self._grid_cmd_ready = False
        self._grid_cmd_deadline: float | None = None
        self._pick_armed = False
        self._pick_mapping: dict[str, str] = {}
        self._pick_deadline: float | None = None
        self._prev_buttons: frozenset[str] = frozenset()
        self._last_press: dict[str, float] = {}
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
                self._disarm_picker()
                self._disarm_grid_command()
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
                self._enter_mode(mode)
            return True

    def arm_mode_picker(self, mapping: dict[str, str], timeout_ms: int = 2000) -> bool:
        """Arm the one-shot mode picker: the next d-pad press selects a mode.

        ``mapping`` ties a direction (``up``/``down``/``left``/``right``) to a
        mode name. Called from the executor thread; the armed state consumes
        the next fresh press (see ``update``). Returns False when the engine is
        disabled or the mapping is empty.
        """
        with self._lock:
            if not self._enabled or not mapping:
                return False
            self._pick_mapping = dict(mapping)
            self._pick_armed = True
            base = self._last_tick if self._last_tick is not None else time.perf_counter()
            self._pick_deadline = None if timeout_ms <= 0 else base + timeout_ms / 1000.0
            return True

    def arm_grid_pick(self, stick: str, threshold: float, timeout_ms: int = 2000) -> bool:
        """Arm the one-shot 3x3 grid pick without leaving the current mode.

        While armed, the next clear flick of ``stick`` moves the cursor to the
        center of the aimed cell; any fresh button press (consumed) or the
        timeout cancels. Disabling Joy, a profile change or a mode switch also
        disarm it. Returns False when the engine is disabled.
        """
        with self._lock:
            if not self._enabled:
                return False
            self._grid_cmd = {
                "stick": "right_stick" if stick == "right" else "left_stick",
                "threshold": min(1.0, max(0.05, float(threshold))),
            }
            self._grid_cmd_armed = True
            self._grid_cmd_ready = False
            base = self._last_tick if self._last_tick is not None else time.perf_counter()
            self._grid_cmd_deadline = None if timeout_ms <= 0 else base + timeout_ms / 1000.0
            return True

    def set_profile(self, profile: ProfileDef) -> None:
        """Swap profile, keeping the current mode when it still exists."""
        with self._lock:
            previous_mode = self._mode
            self._profile = profile
            self._index = self._build_index(profile)
            self._mode_defs = {definition.name: definition for definition in profile.mode_defs}
            if previous_mode in self._index:
                self._mode = previous_mode
            else:
                self._mode = self._fallback_mode(profile)
            self._clear_holds()
            self._disarm_picker()
            self._disarm_grid_command()
            self._return_mode = None
            self._grid_armed = False
            self._last_tick = None
            self._runtime.reset_analog()

    def reset_inputs(self) -> None:
        """Forget pressed buttons (disconnect / disable safety)."""
        with self._lock:
            self._prev_buttons = frozenset()
            self._last_press.clear()
            self._clear_holds()
            self._disarm_picker()
            self._disarm_grid_command()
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
            pressed = self._filter_chatter(pressed, now)

            if not enabled:
                self._clear_holds()
                return

            # One-shot mode picker: while armed, the next fresh press is
            # consumed — a mapped d-pad direction switches mode, any other
            # press cancels. Holds and analog stay frozen until the choice.
            if self._pick_armed:
                if pressed:
                    self._process_mode_picker(pressed)
                    return
                if self._pick_deadline is not None and now >= self._pick_deadline:
                    self._disarm_picker()
                else:
                    return

            # One-shot grid pick (grid() command): a fresh press cancels and is
            # consumed, the timeout cancels silently, and the stick flick picks
            # a cell — that tick is consumed too (no action runs on it).
            if self._grid_cmd_armed:
                if pressed:
                    self._disarm_grid_command()
                    return
                if self._grid_cmd_deadline is not None and now >= self._grid_cmd_deadline:
                    self._disarm_grid_command()
                elif self._pick_grid_cell(state):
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

            definition = self._mode_defs.get(mode) or ModeDef(name=mode)
            switched = False

            # Grid mode: a stick flick selects a 3x3 cell and leaves the mode.
            if definition.grid:
                switched = self._process_grid(state, definition)

            # Oneshot modes leave on the next fresh button press.
            if not switched and definition.oneshot and pressed:
                switched = self._leave_oneshot()

            if dt > 0.0 and not switched:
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
    def _filter_chatter(self, pressed: frozenset[str], now: float) -> frozenset[str]:
        """Drop re-presses inside the chatter window.

        Some pads report one physical press as a quick release/re-press burst;
        without a filter the engine queued two clicks and the OS saw a double
        click. The accepted press timestamp is kept, so the whole burst is
        swallowed instead of only its first echo.
        """
        kept: list[str] = []
        for name in pressed:
            last = self._last_press.get(name)
            if last is not None and (now - last) * 1000.0 < self.CHATTER_MS:
                continue
            self._last_press[name] = now
            kept.append(name)
        return frozenset(kept)

    def _clear_holds(self) -> None:
        self._hold_active.clear()
        self._hold_next.clear()

    def _disarm_picker(self) -> None:
        self._pick_armed = False
        self._pick_mapping = {}
        self._pick_deadline = None

    def _disarm_grid_command(self) -> None:
        self._grid_cmd_armed = False
        self._grid_cmd = None
        self._grid_cmd_ready = False
        self._grid_cmd_deadline = None

    def _enter_mode(self, mode: str) -> None:
        """Switch mode and keep oneshot bookkeeping (call under the lock)."""
        previous = self._mode
        self._mode = mode
        self._clear_holds()
        self._runtime.reset_analog()
        self._grid_armed = False
        self._disarm_picker()
        self._disarm_grid_command()
        definition = self._mode_defs.get(mode) or ModeDef(name=mode)
        if definition.oneshot and previous != mode:
            # A oneshot mode returns to the mode it was entered from.
            self._return_mode = previous
        else:
            self._return_mode = None
        if self._enabled:
            self._runtime.on_mode_entered(mode, definition.grid)

    def _leave_oneshot(self) -> bool:
        """Return to the mode active before the oneshot mode was entered."""
        target = self._return_mode
        if target is None or target not in self._index:
            target = self._fallback_mode(self._profile)
        if target == self._mode:
            return False
        self._enter_mode(target)
        return True

    def _process_mode_picker(self, pressed: frozenset[str]) -> None:
        """Consume the armed picker press: select a mode or cancel.

        A pressed d-pad direction with a mapped mode switches to it (checked
        in a fixed up/down/left/right order); any other fresh press
        (unmapped direction or other button) cancels the selection. In both
        cases the press is swallowed by the picker.
        """
        mapping = self._pick_mapping
        self._disarm_picker()
        for direction in ("up", "down", "left", "right"):
            if direction not in mapping:
                continue
            if self.PICK_BUTTONS[direction] not in pressed:
                continue
            target = mapping[direction]
            if target in self._index and target != self._mode:
                self._enter_mode(target)
            return
        # No mapped direction in this press: it cancels the selection.

    def _process_grid(self, state: GamepadState, definition: ModeDef) -> bool:
        """Watch the configured stick and pick a 3x3 cell on a clear flick."""
        source = "left_stick" if definition.stick == "left" else "right_stick"
        x, y = state.vector(source)
        threshold = definition.threshold
        magnitude = (x * x + y * y) ** 0.5
        if not self._grid_armed:
            # Arm only once the stick is back near center, so the deflection
            # held while entering the mode never picks a cell instantly.
            if magnitude < threshold * 0.5:
                self._grid_armed = True
            return False
        if magnitude < threshold:
            return False
        col, row = _grid_cell(x, y, threshold)
        self._grid_armed = False
        self._runtime.on_grid_pick(col, row)
        return self._leave_oneshot()

    def _pick_grid_cell(self, state: GamepadState) -> bool:
        """Watch the armed grid stick (``grid()`` command); True = tick consumed."""
        cfg = self._grid_cmd
        if cfg is None:
            return False
        x, y = state.vector(cfg["stick"])
        threshold = cfg["threshold"]
        magnitude = (x * x + y * y) ** 0.5
        if not self._grid_cmd_ready:
            # Same recenter guard as the grid mode: a deflection held while
            # arming must never pick a cell instantly.
            if magnitude < threshold * 0.5:
                self._grid_cmd_ready = True
            return False
        if magnitude < threshold:
            return False
        col, row = _grid_cell(x, y, threshold)
        self._disarm_grid_command()
        self._runtime.on_grid_pick(col, row)
        return True

    @staticmethod
    def _fallback_mode(profile: ProfileDef) -> str:
        if profile.default_mode in profile.modes:
            return profile.default_mode
        if profile.modes:
            return profile.modes[0]
        return "normal"

    @staticmethod
    def _build_index(profile: ProfileDef) -> dict[str, tuple[ActionDef, ...]]:
        """Precompute active actions for each mode (global actions included)."""
        index: dict[str, tuple[ActionDef, ...]] = {}
        for mode in profile.modes:
            index[mode] = tuple(profile.actions_for_mode(mode))
        # Also accept mode "*" lookups for defensive code paths.
        index.setdefault(GLOBAL_MODE, tuple(profile.actions_for_mode(GLOBAL_MODE)))
        return index
