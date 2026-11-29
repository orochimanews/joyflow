"""Controller service: owns the polling thread, profile and Joy state.

The service is the single mutation point used by the control window and by
commands (mode/profile switches). The engine itself is kept pure; this class
adds threading, persistence, logging and device lifecycle.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from joyflow.config import AppConfig
from joyflow.domain.commands import CommandError, parse_command
from joyflow.domain.engine import Engine
from joyflow.domain.gamepad_state import EMPTY_STATE
from joyflow.domain.profile import GLOBAL_MODE, ActionDef, GamepadMapping, MacroDef, ProfileDef
from joyflow.inputs.desktop import DesktopInput, PynputDesktop
from joyflow.inputs.gamepad import GamepadReader, PyGameGamepad
from joyflow.inputs.unavailable import UnavailableDesktop
from joyflow.services.app_exit import AppExitManager
from joyflow.services.executor import RoutineExecutor
from joyflow.services.hotkeys import GlobalHotkeyManager
from joyflow.services.journal import EventJournal
from joyflow.services.keyboard import KeyboardOptions, KeyboardOverlay
from joyflow.services.keyboard_keys import load_keys
from joyflow.services.overlay import MacroPicker
from joyflow.services.profile_store import ProfileError, ProfileStore
from joyflow.services.settings_store import SettingsStore
from joyflow.services.window_control import WindowControl
from joyflow.services.words import WordsOptions, WordsOverlay, set_clipboard_text
from joyflow.services.words_store import load_words, save_words
from joyflow.ui.keyboard_overlay import COMMAND_PREFIX, COMMAND_SEPARATOR, HOTKEY_PREFIX

LOGGER = logging.getLogger("joyflow.controller")


class ControllerService:
    def __init__(
        self,
        config: AppConfig,
        settings_store: SettingsStore,
        profile_store: ProfileStore,
        journal: EventJournal,
        *,
        gamepad_factory: Callable[[GamepadMapping], GamepadReader] | None = None,
        desktop_factory: Callable[[], DesktopInput] | None = None,
        enable_global_hotkeys: bool = True,
        app_exit: AppExitManager | None = None,
        keyboard_keys_path: Path | None = None,
        words_path: Path | None = None,
    ) -> None:
        self._config = config
        self._settings_store = settings_store
        self._profiles = profile_store
        self._journal = journal
        self._keyboard_keys_path = keyboard_keys_path
        self._words_path = words_path
        self._gamepad_factory = gamepad_factory or PyGameGamepad
        self._desktop_factory = desktop_factory or PynputDesktop
        self._enable_global_hotkeys = enable_global_hotkeys
        self._hotkeys_enabled = enable_global_hotkeys
        self._app_exit = app_exit
        self._lock = threading.RLock()
        self._engine: Engine | None = None
        self._profile: ProfileDef | None = None
        self._gamepad: GamepadReader | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._started_at = time.time()
        self._connected = False
        self._last_error = ""
        self._desktop_available = True

        try:
            desktop = self._desktop_factory()
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Desktop input backend unavailable")
            self._desktop_available = False
            desktop = UnavailableDesktop(str(exc))
            self._last_error = f"Contrôle du bureau indisponible : {exc}"
        self._desktop = desktop

        # The picker reads the [macro_picker] settings at each open, so
        # edits in data/settings.toml apply to the next macro() command.
        self._picker = MacroPicker(
            settings_provider=self._settings_store.get,
            # When the panel shows, the pointer is moved to its middle: the
            # picker is driven with the gamepad cursor. Goes through the
            # desktop backend like every mouse move (testable). The
            # ``center_cursor`` setting decides whether it actually runs.
            center_cursor=desktop.move_absolute,
        )
        # Show/hide requests for the main window: queued here, applied by the
        # window poll loop (Tk calls never happen on the executor thread).
        self._window_control = WindowControl()
        self._keyboard = KeyboardOverlay(
            on_closed=lambda: self._record("info", "keyboard", "Clavier virtuel masqué"),
            # When the panel shows, the pointer is moved to its middle: the
            # keyboard is driven with the gamepad cursor. Goes through the
            # desktop backend like every mouse move (testable).
            center_cursor=desktop.move_absolute,
        )
        # Words panel: copies on click, edits are written back to
        # data/words.toml (the file is re-read at every open).
        self._words = WordsOverlay(
            on_closed=lambda: self._record("info", "words", "Panneau de mots masqué"),
            center_cursor=desktop.move_absolute,
        )

        self._executor = RoutineExecutor(
            desktop=desktop,
            controls=self,
            on_action=journal.record_action,
            on_event=self._record,
            settings_provider=self._settings_store.get,
        )
        self._hotkeys = GlobalHotkeyManager(self.toggle_joy)

    # -- lifecycle ----------------------------------------------------
    def start(self) -> None:
        settings = self._settings_store.get()
        name = settings.app.profile
        if not self._profiles.exists(name):
            available = self._profiles.list_names()
            name = "afirst" if self._profiles.exists("afirst") else (available[0] if available else "afirst")
            LOGGER.warning("Configured profile '%s' not found, using '%s'", settings.app.profile, name)
        profile = self._profiles.load(name)
        if profile.fatal:
            LOGGER.error("Profile '%s' has fatal errors: %s", name, "; ".join(profile.errors))
        self._profile = profile
        self._gamepad = self._gamepad_factory(profile.mapping)
        self._engine = Engine(
            profile,
            self._executor,
            enabled=settings.app.joy_on_start,
            mode=profile.default_mode,
        )
        self._executor.start()
        self._executor.set_cursor_speed(settings.cursor.speed)
        self._executor.set_cursor_x_ratio(settings.cursor.x_ratio)
        self._thread = threading.Thread(target=self._loop, name="joyflow-controller", daemon=True)
        self._thread.start()
        if self._enable_global_hotkeys:
            self._hotkeys.start(settings.hotkeys.toggle_joy)
        else:
            self._hotkeys.start("")
        self._record("info", "app", f"Démarrage de Joyflow (profil '{name}')")
        LOGGER.info("Controller started (profile=%s, joy=%s)", name, settings.app.joy_on_start)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        self._hotkeys.stop()
        self._picker.close()
        self._keyboard.close()
        self._words.close()
        self._executor.stop()
        if self._gamepad is not None and hasattr(self._gamepad, "close"):
            self._gamepad.close()
        LOGGER.info("Controller stopped")

    # -- polling loop -------------------------------------------------
    def _loop(self) -> None:
        period = 1.0 / max(30, self._config.tick_hz)
        next_at = time.perf_counter()
        last_error_time = 0.0
        while not self._stop.is_set():
            try:
                state = self._gamepad.poll() if self._gamepad is not None else None
                now = time.perf_counter()
                connected = state is not None
                with self._lock:
                    was_connected = self._connected
                    self._connected = connected
                    engine = self._engine
                if connected != was_connected:
                    if connected:
                        name = getattr(self._gamepad, "name", "manette")
                        LOGGER.info("Gamepad connected: %s", name)
                    else:
                        LOGGER.warning("Gamepad not available")
                        self._executor.release_all()
                if engine is not None:
                    if state is None:
                        if was_connected:
                            engine.reset_inputs()
                        state = EMPTY_STATE
                    engine.update(state, now)
            except Exception as exc:  # noqa: BLE001 - the loop must survive
                now = time.perf_counter()
                if now - last_error_time > 2.0:
                    last_error_time = now
                    self._last_error = str(exc)
                    LOGGER.exception("Controller loop error")
                    self._record("error", "engine", f"Erreur du moteur : {exc}")
                    self._executor.release_all()

            next_at += period
            delay = next_at - time.perf_counter()
            if delay > 0:
                self._stop.wait(delay)
            elif delay < -0.5:
                next_at = time.perf_counter()

    # -- public operations --------------------------------------------
    def set_joy(self, enabled: bool) -> bool:
        with self._lock:
            engine = self._engine
            if engine is None:
                return False
            previous = engine.enabled
            current = engine.set_enabled(enabled)
        if previous != current:
            if not current:
                self._executor.release_all()
            self._record("info", "joy", "Contrôle Joy activé" if current else "Contrôle Joy désactivé")
        return current

    def toggle_joy(self) -> bool:
        with self._lock:
            engine = self._engine
            if engine is None:
                return False
            target = not engine.enabled
        return self.set_joy(target)

    def set_mode(self, mode: str) -> bool:
        with self._lock:
            engine = self._engine
            if engine is None:
                return False
            changed = engine.mode != mode
            success = engine.set_mode(mode)
            current = engine.mode
        if success and changed:
            LOGGER.info("Mode switched to %s", mode)
            self._record("info", "mode", f"Mode « {current} » activé")
        return success

    def arm_grid_pick(self, stick: str, threshold: float, timeout_ms: int = 2000) -> None:
        """Arm the one-shot 3x3 grid pick without leaving the current mode.

        The cursor is centered first (same starting point as the grid mode),
        so the flick direction maps to a screen cell from a known position.
        """
        with self._lock:
            engine = self._engine
            if engine is None:
                return
            armed = engine.arm_grid_pick(stick, threshold, timeout_ms)
        if armed:
            self._center_cursor()
            self._record("info", "mode", f"Grille 3x3 armée (stick {stick})")
        else:
            self._record("warning", "mode", "Grille 3x3 non armée (contrôle désactivé)")

    def arm_mode_picker(self, mapping: dict[str, str], timeout_ms: int = 2000) -> None:
        """Arm the one-shot mode picker: a d-pad direction picks a mode.

        Directions are ``up``/``down``/``left``/``right`` tied to mode names.
        Unknown modes are dropped with a journal warning; if no direction
        points at an existing mode, the chain fails like an unknown ``mode()``.
        """
        with self._lock:
            engine = self._engine
            modes = set(engine.modes) if engine else set()
        entries: dict[str, str] = {}
        for direction in ("up", "down", "left", "right"):
            mode = str(mapping.get(direction, "")).strip()
            if not mode:
                continue
            if mode in modes:
                entries[direction] = mode
            else:
                self._record(
                    "warning",
                    "mode",
                    f"Sélection de mode : flèche « {direction} » vers un mode inconnu (« {mode} »)",
                )
        if not entries:
            raise ValueError("aucune flèche ne pointe vers un mode existant")
        with self._lock:
            armed = engine.arm_mode_picker(entries, timeout_ms) if engine else False
        if not armed:
            return
        summary = ", ".join(f"{direction} → {mode}" for direction, mode in sorted(entries.items()))
        self._record("info", "mode", f"Sélection de mode armée ({summary})")

    def activate_profile(self, name: str) -> bool:
        if not self._profiles.exists(name):
            return False
        profile = self._profiles.load(name)
        if profile.fatal:
            self._record(
                "error",
                "profile",
                f"Profil '{name}' invalide, rechargement annulé",
                "; ".join(profile.errors),
            )
            return False
        with self._lock:
            engine = self._engine
            if engine is None:
                return False
            engine.set_profile(profile)
            self._profile = profile
            if self._gamepad is not None and hasattr(self._gamepad, "set_mapping"):
                self._gamepad.set_mapping(profile.mapping)
            mapping = profile.mapping
        self._executor.reset_analog()
        try:
            self._settings_store.update({"app": {"profile": name}})
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to persist active profile")
        self._record(
            "info",
            "profile",
            f"Profil « {name} » chargé ({len(profile.actions)} actions)",
            "; ".join(profile.errors) if profile.errors else f"mapping device={mapping.device_index}",
        )
        return True

    def reload_profile(self) -> bool:
        with self._lock:
            profile = self._profile
        if profile is None:
            return False
        return self.activate_profile(profile.name)

    def refresh_app(self) -> bool:
        """Reload the active profile and re-apply live settings (refresh())."""
        # Re-read data/settings.toml FIRST: hand edits (hotkey, cursor
        # multipliers, panel placement) apply without a restart. The file is
        # only parsed here and at startup, and the profile reload below
        # re-persists the freshly read state (not the stale in-memory one).
        try:
            settings = self._settings_store.load()
            if self._settings_store.last_error:
                self._record(
                    "warning",
                    "app",
                    "settings.toml invalide, réglages par défaut appliqués : "
                    f"{self._settings_store.last_error}",
                )
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to re-read settings before refresh")
            settings = self._settings_store.get()
        reloaded = self.reload_profile()
        try:
            self.on_settings_changed(settings)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to re-apply settings after refresh")
        self._record(
            "info",
            "app",
            "Rechargement du profil et des réglages effectué"
            if reloaded
            else "Rechargement impossible (aucun profil actif)",
        )
        return reloaded

    def request_app_exit(self, restart: bool) -> None:
        """Quit the application, optionally relaunching it (quit()/restart())."""
        self._record(
            "info",
            "app",
            "Redémarrage de Joyflow demandé" if restart else "Fermeture de Joyflow demandée",
        )
        if self._app_exit is None:
            self._record("error", "app", "Arrêt impossible : aucun gestionnaire d'arrêt enregistré")
            return
        if not self._app_exit.request(restart):
            self._record("error", "app", "Arrêt impossible : gestionnaire d'arrêt indisponible")

    def apply_hotkey(self, combo: str) -> None:
        self._hotkeys.start(combo)

    def disable_hotkeys(self) -> None:
        """Stop global shortcuts and keep them disabled across settings saves."""
        self._hotkeys_enabled = False
        self._hotkeys.start("")

    def on_settings_changed(self, settings) -> None:
        """Re-apply live settings after a settings save."""
        self._executor.set_cursor_speed(settings.cursor.speed)
        self._executor.set_cursor_x_ratio(settings.cursor.x_ratio)
        if self._hotkeys_enabled:
            self._hotkeys.start(settings.hotkeys.toggle_joy)

    # -- introspection ------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            engine = self._engine
            profile = self._profile
            connected = self._connected
            last_error = self._last_error
        info = {}
        if self._gamepad is not None:
            raw_info = getattr(self._gamepad, "info", None)
            if raw_info is not None:
                info = {
                    "connected": bool(raw_info.connected),
                    "name": raw_info.name,
                    "index": raw_info.index,
                    "button_count": raw_info.button_count,
                    "axis_count": raw_info.axis_count,
                    "error": raw_info.last_error,
                }
        if not info:
            info = {
                "connected": connected,
                "name": getattr(self._gamepad, "name", "Aucune manette détectée"),
                "index": -1,
                "button_count": 0,
                "axis_count": 0,
                "error": "",
            }
        return {
            "joy_enabled": engine.enabled if engine else False,
            "mode": engine.mode if engine else "",
            "modes": list(engine.modes) if engine else [],
            "profile": profile.name if profile else "",
            "profile_description": profile.description if profile else "",
            "config_errors": list(profile.errors) if profile else [],
            "config_warnings": list(profile.warnings) if profile else [],
            "gamepad": info,
            "drag_active": self._executor.drag_active,
            "desktop_available": self._desktop_available,
            "tick_hz": self._config.tick_hz,
            "uptime_s": round(time.time() - self._started_at, 1),
            "last_error": last_error,
            "hotkey": {
                "configured": self._hotkeys.current,
                "error": self._hotkeys.last_error,
            },
        }

    def current_profile(self) -> ProfileDef | None:
        with self._lock:
            return self._profile

    def mouse_position(self) -> tuple[int, int] | None:
        """Live mouse position in screen pixels, or None when unavailable."""
        if not self._desktop_available:
            return None
        try:
            return self._desktop.mouse_position()
        except Exception:  # noqa: BLE001 - a failed read must not break the UI
            LOGGER.debug("Unable to read the mouse position", exc_info=True)
            return None

    @property
    def macro_picker(self) -> MacroPicker:
        return self._picker

    @property
    def keyboard_overlay(self) -> KeyboardOverlay:
        return self._keyboard

    @property
    def words_overlay(self) -> WordsOverlay:
        return self._words

    @property
    def window_control(self) -> WindowControl:
        return self._window_control

    # -- main window ------------------------------------------------------
    def show_window(self, value: str = "toggle") -> bool:
        """Show, hide or toggle the control window (``window()`` command).

        ``off`` always succeeds, even in headless mode; ``on``/``toggle``
        return False when the window loop is not running (headless mode),
        like the virtual keyboard. The request is queued and applied by the
        window's own poll loop, so Tk stays on its thread.
        """
        action = self._window_control.request(value)
        if action is None:
            self._record("warning", "app", "Fenêtre de contrôle indisponible (mode sans fenêtre)")
            return False
        if action == "hide" and self._window_control.visible is None:
            # Nothing shown yet (headless): hiding silently succeeds.
            return True
        self._record(
            "info",
            "app",
            "Fenêtre de contrôle affichée" if action == "show" else "Fenêtre de contrôle masquée",
        )
        return True

    # -- virtual keyboard ------------------------------------------------
    def show_keyboard(
        self,
        value: str = "toggle",
        layout: str = "azerty",
        scale: float = 1.0,
        position: str | None = None,
    ) -> bool:
        """Show, hide or toggle the on-screen keyboard (``keyboard()`` command).

        ``off`` always succeeds, even when nothing was open; ``on``/``toggle``
        return False only when the panel cannot be shown (headless mode). The
        keyboard stays open until the user closes it: ✕ corner, or another
        ``keyboard()`` call — pressing keys never dismisses it. The shortcut
        keys (``data/keyboard.toml``) are re-read on every open.

        ``position=None`` (the command default) means "use the placement of
        the ``[keyboard]`` section of ``data/settings.toml``": preset, custom
        ``x``/``y`` offsets from the left/top screen edges, and whether the
        pointer is centered on the panel when it shows.
        """
        if value == "off" or (value == "toggle" and self._keyboard.is_open):
            return self._hide_keyboard()
        placement = self._settings_store.get().keyboard
        loaded = load_keys(self._keyboard_keys_path)
        if loaded.errors:
            self._record(
                "warning",
                "keyboard",
                "Clavier virtuel : " + "; ".join(loaded.errors),
            )
        return self._open_keyboard(
            KeyboardOptions(
                layout=layout,
                scale=float(scale),
                position=position if position is not None else placement.position,
                x=placement.x,
                y=placement.y,
                center_cursor=placement.center_cursor,
                utility_keys=loaded.keys,
                breaks=loaded.breaks,
            )
        )

    def _open_keyboard(self, options: KeyboardOptions) -> bool:
        opened = self._keyboard.open(options, on_char=self._type_text)
        if opened:
            self._record(
                "info",
                "keyboard",
                f"Clavier virtuel affiché ({options.layout}, taille ×{options.scale:g}, {options.position})",
            )
        else:
            self._record(
                "warning",
                "keyboard",
                "Clavier virtuel indisponible (mode sans fenêtre)",
            )
        return opened

    def _hide_keyboard(self) -> bool:
        if self._keyboard.hide():
            self._record("info", "keyboard", "Clavier virtuel masqué")
        return True

    def _type_text(self, text: str) -> None:
        """Run one keyboard-panel action (runs on the Tk thread).

        ``hotkey:``-prefixed actions are comma-separated pynput combos run in
        order ("hotkey:home,shift+end" selects the whole line);
        ``command:``-prefixed actions are DSL commands queued on the executor
        worker like a macro ("command:volume(action=\"mute\")"); anything else
        is typed as literal text into the focused window.
        """
        try:
            if text.startswith(HOTKEY_PREFIX):
                for combo in text[len(HOTKEY_PREFIX):].split(","):
                    combo = combo.strip()
                    if combo:
                        self._desktop.hotkey(combo)
            elif text.startswith(COMMAND_PREFIX):
                self._run_keyboard_commands(text)
            else:
                self._desktop.type_text(text)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to type from the virtual keyboard")

    def _run_keyboard_commands(self, action: str) -> None:
        """Queue the commands of one keyboard.toml key on the executor."""
        raws = [raw for raw in action[len(COMMAND_PREFIX):].split(COMMAND_SEPARATOR) if raw]
        if not raws:
            return
        try:
            commands = tuple(parse_command(raw) for raw in raws)
        except CommandError as exc:
            self._record("error", "keyboard", f"Touche du clavier : commande invalide ({exc})")
            return
        name = f"keyboard:{raws[0]}"
        self._executor.submit(
            ActionDef(
                name=name,
                mode=GLOBAL_MODE,
                source="keyboard",
                trigger="press",
                commands=commands,
                raw_commands=tuple(raws),
            )
        )
        self._record("info", "keyboard", f"Touche du clavier : {raws[0]}")

    # -- words panel ------------------------------------------------------
    def show_words(self, value: str = "toggle", position: str | None = None) -> bool:
        """Show, hide or toggle the words panel (``words()`` command).

        ``off`` always succeeds, even when nothing was open; ``on``/``toggle``
        return False only when the panel cannot be shown (headless mode,
        disabled setting or empty words.toml). The words (``data/words.toml``)
        are re-read on every open: the file is the source of truth, and edits
        made in the panel are written back to it.

        ``position=None`` (the command default) means "use the placement of
        the ``[words]`` section of ``data/settings.toml``".
        """
        if value == "off" or (value == "toggle" and self._words.is_open):
            return self._hide_words()
        settings = self._settings_store.get().words
        if not settings.enabled:
            self._record(
                "warning",
                "words",
                "Panneau de mots désactivé (enabled = false dans [words] de settings.toml)",
            )
            return False
        loaded = load_words(self._words_path)
        if loaded.errors:
            self._record(
                "warning",
                "words",
                "Panneau de mots : " + "; ".join(loaded.errors),
            )
        if not loaded.words:
            self._record(
                "warning",
                "words",
                "Aucun mot à afficher ([[words]] de data/words.toml est vide)",
            )
            return False
        opened = self._words.open(
            WordsOptions(
                layout=settings,
                words=loaded.words,
                breaks=loaded.breaks,
                position=position if position is not None else settings.position,
                x=settings.x,
                y=settings.y,
                center_cursor=settings.center_cursor,
            ),
            on_copy=self._copy_word,
            on_words_changed=self._persist_words,
        )
        if opened:
            self._record(
                "info",
                "words",
                f"Panneau de mots affiché ({len(loaded.words)} mots, {settings.position})",
            )
        else:
            self._record(
                "warning",
                "words",
                "Panneau de mots indisponible (mode sans fenêtre)",
            )
        return opened

    def _hide_words(self) -> bool:
        if self._words.hide():
            self._record("info", "words", "Panneau de mots masqué")
        return True

    def _copy_word(self, text: str) -> None:
        """Copy one word to the clipboard (runs on the Tk panel thread)."""
        try:
            set_clipboard_text(text)
            self._record("info", "words", f"Mot copié : {text}")
        except Exception:  # noqa: BLE001 - a busy clipboard must not break the panel
            LOGGER.exception("Unable to copy the word to the clipboard")
            self._record("error", "words", f"Copie impossible : {text}")

    def _persist_words(self, words: tuple[str, ...]) -> None:
        """Write the panel edits back to data/words.toml (Tk panel thread)."""
        try:
            save_words(self._words_path, words)
            self._record("info", "words", f"Mots enregistrés dans words.toml ({len(words)})")
        except Exception:  # noqa: BLE001 - a failed save must not break the panel
            LOGGER.exception("Unable to save data/words.toml")
            self._record("error", "words", "Écriture de words.toml impossible")

    # -- macros --------------------------------------------------------
    def show_macro_picker(self) -> bool:
        """Toggle the compact macro picker panel for the active profile."""
        if self._picker.is_open:
            # Second press on the macro button: close the panel instead of
            # opening a second one (the cancel callback logs the event).
            return self._picker.cancel()
        profile = self.current_profile()
        macros = tuple(
            macro
            for macro in (profile.macros if profile else ())
            if macro.enabled and macro.commands and not macro.errors
        )
        if not macros:
            self._record(
                "warning",
                "macro",
                "Aucune macro valide à afficher (macros.toml ou actions/*.toml du profil actif)",
            )
            return False
        # The cursor centering moved into the panel itself: it aims at the
        # middle of the *panel* (placement configurable), not of the screen,
        # and is skipped in headless mode where no panel opens.
        opened = self._picker.open(
            macros,
            profile.name if profile else "",
            on_pick=self._submit_macro,
            on_cancel=lambda: self._record("info", "macro", "Sélecteur de macros annulé"),
        )
        if opened:
            self._record("info", "macro", f"Sélecteur de macros ouvert ({len(macros)} macros)")
        else:
            self._record(
                "warning",
                "macro",
                "Sélecteur de macros indisponible (mode sans fenêtre)",
            )
        return opened

    def run_macro(self, name: str) -> bool:
        """Run a stored macro of the active profile by name."""
        macro = self._find_macro(name)
        if macro is None:
            return False
        self._submit_macro(macro)
        return True

    def _find_macro(self, name: str) -> MacroDef | None:
        profile = self.current_profile()
        for macro in profile.macros if profile else ():
            if macro.name == name and macro.enabled and macro.commands and not macro.errors:
                return macro
        return None

    def _submit_macro(self, macro: MacroDef) -> None:
        """Queue a macro as a regular action chain on the executor worker."""
        action = ActionDef(
            name=f"macro:{macro.name}",
            mode=GLOBAL_MODE,
            source="macro",
            trigger="press",
            commands=macro.commands,
            raw_commands=macro.raw_commands,
            label=macro.display_name,
        )
        self._executor.submit(action)
        self._record("info", "macro", f"Macro « {macro.display_name} » lancée")

    # -- internals ----------------------------------------------------
    def _record(self, level: str, category: str, message: str, detail: str | None = None) -> None:
        try:
            self._journal.log_event(level, category, message, detail)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Journal write failed")



__all__ = ["ControllerService", "ProfileError", "Path"]
