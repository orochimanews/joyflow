"""Command execution runtime.

Button chains run on a single worker queue so a ``sleep`` never blocks input
polling. Analog movement runs inline from the controller tick because it needs
the latest stick vector every frame.

The runtime only depends on a ``DesktopInput`` implementation and a ``ControlApi``
callbacks object, which keeps it testable and replaceable.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Protocol

from joyflow.domain.commands import CommandCall
from joyflow.domain.pointer import accumulate, apply_curve, radial_deadzone, smooth_velocity
from joyflow.domain.profile import ActionDef
from joyflow.inputs.desktop import MEDIA_KEYS, VOLUME_KEYS, DesktopInput

LOGGER = logging.getLogger("joyflow.executor")

MAX_QUEUE_SIZE = 256


class ControlApi(Protocol):
    def set_mode(self, name: str) -> bool: ...

    def set_joy(self, enabled: bool) -> bool: ...

    def toggle_joy(self) -> bool: ...

    def activate_profile(self, name: str) -> bool: ...


@dataclass
class _AnalogState:
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    residual_x: float = 0.0
    residual_y: float = 0.0
    scroll_residual: float = 0.0


class RoutineExecutor:
    def __init__(
        self,
        desktop: DesktopInput,
        controls: ControlApi,
        *,
        on_action=None,
        on_event=None,
    ) -> None:
        self._desktop = desktop
        self._controls = controls
        self._on_action = on_action
        self._on_event = on_event
        self._queue: queue.Queue[ActionDef | None] = queue.Queue(maxsize=MAX_QUEUE_SIZE)
        self._worker = threading.Thread(target=self._work, name="joyflow-actions", daemon=True)
        self._started = False
        self._stopping = False
        self._lock = threading.RLock()
        self._analog: dict[str, _AnalogState] = {}
        self._pressed_buttons: set[str] = set()
        self._drag_active = False

    # -- lifecycle ----------------------------------------------------
    def start(self) -> None:
        if not self._started:
            self._started = True
            self._worker.start()

    def stop(self) -> None:
        self._stopping = True
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if self._started:
            self._worker.join(timeout=2.0)
        self.release_all()

    @property
    def drag_active(self) -> bool:
        with self._lock:
            return self._drag_active

    # -- engine callbacks ---------------------------------------------
    def submit(self, action: ActionDef) -> None:
        if self._stopping:
            return
        if self._on_action is not None:
            try:
                self._on_action(action.name)
            except Exception:  # noqa: BLE001
                LOGGER.debug("Stats callback failed", exc_info=True)
        try:
            self._queue.put_nowait(action)
        except queue.Full:
            self._emit("warning", "actions", f"File d'actions saturée, '{action.name}' ignorée")

    def analog(self, action: ActionDef, x: float, y: float, dt: float) -> None:
        """Apply analog commands for one tick (called by the controller thread)."""
        if self._stopping:
            return
        with self._lock:
            state = self._analog.setdefault(action.name, _AnalogState())
            for call in action.commands:
                try:
                    if call.name == "move":
                        self._apply_move(call, state, x, y, dt)
                    elif call.name == "scroll":
                        self._apply_scroll(call, state, x, y, dt)
                except Exception:  # noqa: BLE001
                    LOGGER.exception("Analog command failed for action %s", action.name)

    def reset_analog(self) -> None:
        with self._lock:
            self._analog.clear()

    def release_all(self) -> None:
        """Safety net: release drag and any held mouse button."""
        with self._lock:
            if self._drag_active:
                try:
                    self._desktop.release("left")
                except Exception:  # noqa: BLE001
                    LOGGER.exception("Unable to release drag")
                self._drag_active = False
            for button in sorted(self._pressed_buttons):
                try:
                    self._desktop.release(button)
                except Exception:  # noqa: BLE001
                    LOGGER.exception("Unable to release mouse button %s", button)
            self._pressed_buttons.clear()
            self._analog.clear()

    # -- worker -------------------------------------------------------
    def _work(self) -> None:
        while True:
            action = self._queue.get()
            if action is None:
                return
            try:
                self._run_chain(action)
            except Exception:  # noqa: BLE001 - keep the worker alive
                LOGGER.exception("Unhandled error while running action %s", action.name)
            finally:
                self._queue.task_done()

    def _run_chain(self, action: ActionDef) -> None:
        for call in action.commands:
            try:
                self._execute(call)
            except Exception as exc:  # noqa: BLE001
                message = f"Action '{action.name}' : {call.name} a échoué ({exc})"
                LOGGER.exception(message)
                self._emit("error", "actions", message)
                return

    def _execute(self, call: CommandCall) -> None:
        name = call.name
        if name == "click":
            self._desktop.click(
                call.get("button", "left"),
                int(call.get("count", 1)),
                int(call.get("interval", 60)),
            )
        elif name == "down":
            button = call.get("button", "left")
            self._desktop.press(button)
            with self._lock:
                self._pressed_buttons.add(button)
        elif name == "up":
            button = call.get("button", "left")
            self._desktop.release(button)
            with self._lock:
                self._pressed_buttons.discard(button)
        elif name == "drag":
            self._toggle_drag()
        elif name == "key":
            self._desktop.hotkey(call.get("keys", ""))
        elif name == "text":
            self._desktop.type_text(call.get("value", ""))
        elif name == "sleep":
            milliseconds = max(0, int(call.get("ms", 100)))
            if milliseconds:
                time.sleep(milliseconds / 1000.0)
        elif name == "mode":
            mode = str(call.get("name", ""))
            if not self._controls.set_mode(mode):
                raise ValueError(f"mode inconnu '{mode}'")
        elif name == "joy":
            value = str(call.get("value", "toggle"))
            if value == "on":
                self._controls.set_joy(True)
            elif value == "off":
                self._controls.set_joy(False)
            else:
                self._controls.toggle_joy()
        elif name == "profile":
            profile = str(call.get("name", ""))
            if not self._controls.activate_profile(profile):
                raise ValueError(f"profil introuvable ou invalide '{profile}'")
        elif name == "open":
            self._desktop.open_target(str(call.get("target", "")))
        elif name == "volume":
            action = str(call.get("action", "up"))
            self._desktop.media_key(VOLUME_KEYS[action])
        elif name == "media":
            action = str(call.get("action", "play_pause"))
            self._desktop.media_key(MEDIA_KEYS[action])
        elif name == "scroll_steps":
            self._desktop.scroll(int(call.get("amount", 3)))
        elif name == "log":
            self._emit("info", "profile", str(call.get("message", "")))
        elif name in {"move", "scroll"}:
            raise ValueError("commande analogique utilisée dans une action bouton")
        else:  # pragma: no cover - parser prevents this
            raise ValueError(f"commande inconnue '{name}'")

    def _toggle_drag(self) -> None:
        with self._lock:
            if self._drag_active:
                self._desktop.release("left")
                self._drag_active = False
                self._emit("info", "actions", "Glisser-déposer relâché")
            else:
                self._desktop.press("left")
                self._drag_active = True
                self._emit("info", "actions", "Glisser-déposer activé")

    # -- analog maths -------------------------------------------------
    def _apply_move(
        self,
        call: CommandCall,
        state: _AnalogState,
        raw_x: float,
        raw_y: float,
        dt: float,
    ) -> None:
        deadzone = float(call.get("deadzone", 0.16))
        x, y = radial_deadzone(raw_x, raw_y, deadzone)
        curve = float(call.get("curve", 1.7))
        x = apply_curve(x, curve)
        y = apply_curve(y, curve)
        speed = float(call.get("speed", 1150))
        vertical_scale = float(call.get("vertical_scale", 1.0))
        target_x = x * speed * (-1.0 if call.get("invert_x", False) else 1.0)
        target_y = y * speed * vertical_scale * (-1.0 if call.get("invert_y", False) else 1.0)
        accel = float(call.get("accel", 0.08))

        state.velocity_x = smooth_velocity(state.velocity_x, target_x, dt, accel)
        state.velocity_y = smooth_velocity(state.velocity_y, target_y, dt, accel)

        step_x, state.residual_x = accumulate(state.residual_x, state.velocity_x * dt)
        step_y, state.residual_y = accumulate(state.residual_y, state.velocity_y * dt)
        if step_x or step_y:
            self._desktop.move_relative(step_x, step_y)

    def _apply_scroll(
        self,
        call: CommandCall,
        state: _AnalogState,
        raw_x: float,
        raw_y: float,
        dt: float,
    ) -> None:
        deadzone = float(call.get("deadzone", 0.18))
        _, y = radial_deadzone(raw_x, raw_y, deadzone)
        y = apply_curve(y, float(call.get("curve", 1.8)))
        amount = float(call.get("amount", 9.0))
        # Push up (negative SDL Y) scrolls up (positive wheel notches).
        rate = -y * amount * (-1.0 if call.get("invert", False) else 1.0)
        steps, state.scroll_residual = accumulate(state.scroll_residual, rate * dt)
        if steps:
            self._desktop.scroll(steps)

    # -- helpers ------------------------------------------------------
    def _emit(self, level: str, category: str, message: str) -> None:
        if self._on_event is not None:
            try:
                self._on_event(level, category, message)
            except Exception:  # noqa: BLE001
                LOGGER.debug("Event callback failed", exc_info=True)
        else:
            getattr(LOGGER, level, LOGGER.info)(message)
