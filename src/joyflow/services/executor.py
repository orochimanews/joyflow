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
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from joyflow.domain.commands import CommandCall
from joyflow.domain.pointer import accumulate, apply_curve, radial_deadzone, smooth_velocity
from joyflow.domain.profile import ActionDef
from joyflow.domain.settings import Settings
from joyflow.inputs.desktop import MEDIA_KEYS, VOLUME_KEYS, DesktopInput
from joyflow.inputs.tobii import (
    GazeCoordinates,
    GazeTracker,
    TobiiStreamEngine,
    read_gaze_coordinates,
)

LOGGER = logging.getLogger("joyflow.executor")

MAX_QUEUE_SIZE = 256

# Analog arrow thresholds (fraction of the stick range after the radial
# deadzone): hysteresis avoids flickering between the press and release states.
HAXIS_PRESS = 0.5
HAXIS_RELEASE = 0.35


class ControlApi(Protocol):
    def set_mode(self, name: str) -> bool: ...

    def arm_mode_picker(self, mapping: dict[str, str], timeout_ms: int) -> None: ...

    def arm_grid_pick(self, stick: str, threshold: float, timeout_ms: int) -> None: ...

    def set_joy(self, enabled: bool) -> bool: ...

    def toggle_joy(self) -> bool: ...

    def activate_profile(self, name: str) -> bool: ...

    def refresh_app(self) -> bool: ...

    def request_app_exit(self, restart: bool) -> None: ...

    def show_macro_picker(self) -> bool: ...

    def run_macro(self, name: str) -> bool: ...

    def show_keyboard(
        self, value: str, layout: str, scale: float, position: str | None
    ) -> bool: ...

    def show_words(self, value: str, position: str | None) -> bool: ...

    def show_window(self, value: str) -> bool: ...


@dataclass
class _AnalogState:
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    residual_x: float = 0.0
    residual_y: float = 0.0
    scroll_residual: float = 0.0
    arrows_dir: str = ""  # hysteresis direction: "", "left" or "right"
    arrows_residual: float = 0.0
    arrows_down: str = ""  # key currently down, for the release safety net


@dataclass
class _WriteCycle:
    """Armed ``write()`` cycle: which item was typed and what comes next.

    The first run types ``items[index]`` and arms the cycle. While armed,
    running the same action again erases the typed text and types the next
    item (wrapping back to the first). Running any other action disarms the
    cycle in :meth:`RoutineExecutor._run_chain`, committing the typed text.
    """

    action: str
    items: tuple[str, ...]
    index: int
    typed: str


class RoutineExecutor:
    def __init__(
        self,
        desktop: DesktopInput,
        controls: ControlApi,
        *,
        on_action=None,
        on_event=None,
        gaze: GazeTracker | None = None,
        settings_provider: Callable[[], Settings] | None = None,
    ) -> None:
        self._desktop = desktop
        self._controls = controls
        self._on_action = on_action
        self._on_event = on_event
        self._gaze = gaze
        self._settings_provider = settings_provider or Settings
        self._last_gaze: GazeCoordinates | None = None
        self._queue: queue.Queue[ActionDef | None] = queue.Queue(maxsize=MAX_QUEUE_SIZE)
        self._worker = threading.Thread(target=self._work, name="joyflow-actions", daemon=True)
        self._started = False
        self._stopping = False
        self._lock = threading.RLock()
        self._analog: dict[str, _AnalogState] = {}
        self._write_armed: _WriteCycle | None = None
        self._pressed_buttons: set[str] = set()
        self._drag_active = False
        self._cursor_speed = 1.0
        self._cursor_x_ratio = 1.0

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
            self._worker.join(timeout=1.0)
        if self._gaze is not None:
            self._gaze.close()
        self.release_all()

    @property
    def last_gaze(self) -> GazeCoordinates | None:
        """Most recent gaze coordinates captured by ``tobii()`` or ``tobii_coords()``."""
        with self._lock:
            return self._last_gaze

    @property
    def drag_active(self) -> bool:
        with self._lock:
            return self._drag_active

    def set_cursor_speed(self, multiplier: float) -> None:
        """Apply the settings multiplier on top of every ``move()`` speed."""
        clamped = max(0.25, min(4.0, float(multiplier)))
        with self._lock:
            self._cursor_speed = clamped

    def set_cursor_x_ratio(self, ratio: float) -> None:
        """Scale horizontal travel relative to vertical for ``move()`` actions."""
        clamped = max(0.25, min(4.0, float(ratio)))
        with self._lock:
            self._cursor_x_ratio = clamped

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
                    elif call.name == "stick_arrows":
                        self._apply_stick_arrows(call, state, x, y, dt)
                except Exception:  # noqa: BLE001
                    LOGGER.exception("Analog command failed for action %s", action.name)

    def reset_analog(self) -> None:
        with self._lock:
            self._release_hkeys()
            self._analog.clear()
            self._write_armed = None

    # -- engine mode hooks --------------------------------------------
    def on_mode_entered(self, mode: str, grid: bool) -> None:
        """Engine hook: a mode was just entered (grid modes center the cursor)."""
        if not grid:
            return
        try:
            width, height = self._desktop.screen_size()
            if width > 0 and height > 0:
                self._desktop.move_absolute(width // 2, height // 2)
                self._emit("info", "actions", f"Grille « {mode} » : curseur au centre")
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to center the cursor for grid mode")

    def on_grid_pick(self, col: int, row: int) -> None:
        """Engine hook: the stick selected cell (col, row) of the 3x3 grid."""
        try:
            width, height = self._desktop.screen_size()
            if width <= 0 or height <= 0:
                return
            x = width * (2 * int(col) + 1) // 6
            y = height * (2 * int(row) + 1) // 6
            self._desktop.move_absolute(x, y)
            self._emit("info", "actions", f"Grille : cellule colonne {col + 1}, ligne {row + 1}")
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to move the cursor to the grid cell")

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
            self._release_hkeys()
            self._analog.clear()
            self._write_armed = None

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
        # Running any other action commits the pending write cycle: what
        # write() typed stays, and the next write() starts from the first
        # item again.
        with self._lock:
            if self._write_armed is not None and self._write_armed.action != action.name:
                self._write_armed = None
        for call in action.commands:
            try:
                self._execute(call, action.name)
            except Exception as exc:  # noqa: BLE001
                message = f"Action '{action.name}' : {call.name} a échoué ({exc})"
                LOGGER.exception(message)
                self._emit("error", "actions", message)
                return

    def _execute(self, call: CommandCall, action_name: str = "") -> None:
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
        elif name == "erase_word":
            self._erase_words(int(call.get("count", 1)))
        elif name == "write":
            self._write_cycle(action_name, call)
        elif name == "sleep":
            milliseconds = max(0, int(call.get("ms", 100)))
            if milliseconds:
                time.sleep(milliseconds / 1000.0)
        elif name == "mode":
            mode = str(call.get("name", ""))
            if not self._controls.set_mode(mode):
                raise ValueError(f"mode inconnu '{mode}'")
        elif name == "mode_pick":
            mapping = {
                direction: str(call.get(direction, ""))
                for direction in ("up", "down", "left", "right")
            }
            self._controls.arm_mode_picker(mapping, int(call.get("timeout", 2000)))
        elif name == "grid":
            self._controls.arm_grid_pick(
                str(call.get("stick", "left")),
                float(call.get("threshold", 0.5)),
                int(call.get("timeout", 2000)),
            )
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
        elif name == "refresh":
            if not self._controls.refresh_app():
                raise ValueError("rechargement du profil impossible")
        elif name == "quit":
            self._controls.request_app_exit(restart=False)
        elif name == "restart":
            self._controls.request_app_exit(restart=True)
        elif name == "open":
            self._desktop.open_target(str(call.get("target", "")))
        elif name == "open_root":
            self._desktop.open_root_url()
        elif name == "open_console":
            self._desktop.open_console(str(call.get("shell", "cmd")))
        elif name == "volume":
            action = str(call.get("action", "up"))
            self._desktop.media_key(VOLUME_KEYS[action])
        elif name == "media":
            action = str(call.get("action", "play_pause"))
            self._desktop.media_key(MEDIA_KEYS[action])
        elif name == "scroll_steps":
            self._desktop.scroll(int(call.get("amount", 3)))
        elif name == "jump":
            self._desktop.move_absolute(int(call.get("x", 0)), int(call.get("y", 0)))
        elif name == "tobii":
            self._run_tobii(call, move_cursor=True)
        elif name == "tobii_coords":
            self._run_tobii(call, move_cursor=False)
        elif name == "log":
            self._emit("info", "profile", str(call.get("message", "")))
        elif name == "macro":
            self._run_macro(call)
        elif name == "keyboard":
            # Best effort like macro(): the service logs a warning in headless
            # mode instead of failing the chain. A ``position`` not given in
            # the command stays None: the [keyboard] settings apply.
            self._controls.show_keyboard(
                str(call.get("value", "toggle")),
                str(call.get("layout", "azerty")),
                float(call.get("scale", 1.0)),
                call.get("position"),
            )
        elif name == "words":
            # Best effort like keyboard(): the service logs a warning in
            # headless mode instead of failing the chain. A ``position`` not
            # given in the command stays None: the [words] settings apply.
            self._controls.show_words(
                str(call.get("value", "toggle")),
                call.get("position"),
            )
        elif name == "window":
            # Best effort like keyboard(): the service logs a warning in
            # headless mode instead of failing the chain.
            self._controls.show_window(str(call.get("value", "toggle")))
        elif name in {"move", "scroll"}:
            raise ValueError("commande analogique utilisée dans une action bouton")
        else:  # pragma: no cover - parser prevents this
            raise ValueError(f"commande inconnue '{name}'")

    def _get_gaze_tracker(self, dll_path: str) -> GazeTracker:
        with self._lock:
            if self._gaze is None:
                resolved = Path(dll_path) if dll_path else None
                self._gaze = TobiiStreamEngine(dll_path=resolved)
            return self._gaze

    def _capture_gaze(self, call: CommandCall) -> GazeCoordinates:
        tobii_cfg = self._settings_provider().tobii
        if not tobii_cfg.enabled:
            raise RuntimeError("Tobii est désactivé dans settings.toml")

        timeout_raw = call.get("timeout")
        timeout_ms = tobii_cfg.timeout_ms if timeout_raw is None else int(timeout_raw)
        clamp_raw = call.get("clamp")
        clamp = tobii_cfg.clamp if clamp_raw is None else bool(clamp_raw)

        tracker = self._get_gaze_tracker(tobii_cfg.dll_path)
        screen_w, screen_h = self._desktop.screen_size()
        coords = read_gaze_coordinates(
            tracker,
            (screen_w, screen_h),
            timeout_ms=timeout_ms,
            clamp=clamp,
        )
        px = coords.px + tobii_cfg.offset_x
        py = coords.py + tobii_cfg.offset_y
        if clamp and screen_w > 0 and screen_h > 0:
            px = max(0, min(screen_w - 1, px))
            py = max(0, min(screen_h - 1, py))

        adjusted = GazeCoordinates(
            px=px,
            py=py,
            norm_x=coords.norm_x,
            norm_y=coords.norm_y,
            timestamp_us=coords.timestamp_us,
        )
        with self._lock:
            self._last_gaze = adjusted
        return adjusted

    def _run_tobii(self, call: CommandCall, *, move_cursor: bool) -> None:
        coords = self._capture_gaze(call)
        if move_cursor:
            self._desktop.move_absolute(coords.px, coords.py)
            return
        if bool(call.get("log", True)):
            self._emit(
                "info",
                "tobii",
                f"Regard Tobii : ({coords.px}, {coords.py}) [{coords.norm_x:.3f}, {coords.norm_y:.3f}]",
            )

    def _run_macro(self, call: CommandCall) -> None:
        macro_name = call.get("name")
        if macro_name:
            macro = str(macro_name)
            if not self._controls.run_macro(macro):
                raise ValueError(f"macro inconnue '{macro}'")
            return
        self._controls.show_macro_picker()

    def _write_cycle(self, action_name: str, call: CommandCall) -> None:
        """Type one item of a cyclic list (the write toggle).

        The first call types the first item and arms the cycle. While the
        same action stays armed, each new call erases the typed text (one
        backspace per character) and types the next item, wrapping back to
        the first after the last. Any other action run disarms the cycle
        (see ``_run_chain``), so the typed item is committed as-is.
        """
        raw = str(call.get("value", ""))
        sep = str(call.get("sep", " ")) or " "
        items = tuple(item.strip() for item in raw.split(sep) if item.strip())
        if not items:
            raise ValueError("write : liste vide (aucun élément dans value)")

        with self._lock:
            armed = self._write_armed
        if armed is not None and armed.action == action_name and armed.items == items:
            index = (armed.index + 1) % len(items)
            self._erase_text(len(armed.typed))
        else:
            index = 0
        typed = items[index]
        self._desktop.type_text(typed)
        with self._lock:
            self._write_armed = _WriteCycle(
                action=action_name, items=items, index=index, typed=typed
            )

    def _erase_words(self, count: int) -> None:
        """Erase the previous words with Ctrl+Backspace (Windows semantics)."""
        for _ in range(max(1, count)):
            self._desktop.hotkey("ctrl+backspace")

    def _erase_text(self, count: int) -> None:
        """Erase the typed write-cycle item with backspaces."""
        for _ in range(count):
            self._desktop.hotkey("backspace")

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
        speed = float(call.get("speed", 1150)) * self._cursor_speed
        vertical_scale = float(call.get("vertical_scale", 1.0))
        target_x = x * speed * self._cursor_x_ratio * (-1.0 if call.get("invert_x", False) else 1.0)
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

    def _apply_stick_arrows(
        self,
        call: CommandCall,
        state: _AnalogState,
        raw_x: float,
        raw_y: float,
        dt: float,
    ) -> None:
        """Repeat arrow taps from the stick's horizontal axis.

        Windows never auto-repeats injected keys, so the repeat is done here:
        the arrow is tapped ``rate`` times per second at full deflection,
        scaled by the stick inclination. A first tap fires immediately for a
        snappy response, then hysteresis (press 0.5 / release 0.35) holds the
        direction without flickering.
        """
        deadzone = float(call.get("deadzone", 0.18))
        x, _ = radial_deadzone(raw_x, raw_y, deadzone)
        if call.get("invert", False):
            x = -x

        if state.arrows_dir:
            flipped = (state.arrows_dir == "left" and x > 0.0) or (state.arrows_dir == "right" and x < 0.0)
            if flipped or abs(x) < HAXIS_RELEASE:
                state.arrows_dir = ""
                state.arrows_residual = 0.0
        if not state.arrows_dir and abs(x) >= HAXIS_PRESS:
            state.arrows_dir = "left" if x < 0.0 else "right"
            state.arrows_residual = 0.0
            self._tap_arrow(state, state.arrows_dir)
            return
        if state.arrows_dir:
            rate = float(call.get("rate", 6.0))
            taps, state.arrows_residual = accumulate(state.arrows_residual, rate * abs(x) * dt)
            for _ in range(taps):
                self._tap_arrow(state, state.arrows_dir)

    def _tap_arrow(self, state: _AnalogState, key: str) -> None:
        """Press and release an arrow once (a distinct key event for apps)."""
        try:
            self._desktop.key_down(key)
            state.arrows_down = key
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to press arrow key %s", key)
            return
        try:
            self._desktop.key_up(key)
            state.arrows_down = ""
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to release arrow key %s", key)

    def _release_hkeys(self) -> None:
        """Safety net: release a stuck arrow key and forget arrow directions."""
        for state in self._analog.values():
            if state.arrows_down:
                try:
                    self._desktop.key_up(state.arrows_down)
                except Exception:  # noqa: BLE001
                    LOGGER.exception("Unable to release arrow key %s", state.arrows_down)
                state.arrows_down = ""
            state.arrows_dir = ""
            state.arrows_residual = 0.0

    # -- helpers ------------------------------------------------------
    def _emit(self, level: str, category: str, message: str) -> None:
        if self._on_event is not None:
            try:
                self._on_event(level, category, message)
            except Exception:  # noqa: BLE001
                LOGGER.debug("Event callback failed", exc_info=True)
        else:
            getattr(LOGGER, level, LOGGER.info)(message)
