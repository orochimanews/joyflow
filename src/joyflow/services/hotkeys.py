"""Global keyboard shortcut listener (pynput).

Used for the 'toggle Joy' shortcut so the controller can be disabled without
using the controller itself. Errors are logged and never crash the app.
"""

from __future__ import annotations

import logging
import threading

LOGGER = logging.getLogger("joyflow.hotkeys")

_MODIFIERS = {"ctrl", "alt", "shift", "cmd"}
_KEY_ALIASES = {
    "control": "ctrl",
    "windows": "cmd",
    "win": "cmd",
    "super": "cmd",
    "meta": "cmd",
    "escape": "esc",
    "return": "enter",
}


def normalize_hotkey(combo: str) -> str:
    """Normalise 'ctrl+alt+j' to pynput's '<ctrl>+<alt>+j' form."""
    tokens = [token.strip() for token in combo.split("+") if token.strip()]
    normalized: list[str] = []
    for token in tokens:
        # Accept both "ctrl" and "<ctrl>" so pasted pynput syntax works.
        lowered = token.lower().strip("<>")
        lowered = _KEY_ALIASES.get(lowered, lowered)
        if lowered in _MODIFIERS:
            normalized.append(f"<{lowered}>")
        elif len(lowered) == 1:
            normalized.append(lowered)
        else:
            normalized.append(f"<{lowered}>")
    return "+".join(normalized)


class GlobalHotkeyManager:
    def __init__(self, on_toggle_joy) -> None:
        self._on_toggle = on_toggle_joy
        self._listener = None
        self._lock = threading.Lock()
        self.current: str = ""
        self.last_error: str = ""

    def start(self, combo: str) -> bool:
        self.stop()
        combo = combo.strip()
        self.current = combo
        if not combo:
            LOGGER.info("Global hotkey disabled (empty combination)")
            return True
        try:
            from pynput import keyboard

            normalized = normalize_hotkey(combo)
            mapping = {normalized: self._handle}
            listener = keyboard.GlobalHotKeys(mapping)
            listener.daemon = True
            listener.start()
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"Raccourci global invalide : {exc}"
            LOGGER.exception("Unable to register global hotkey %r", combo)
            self._listener = None
            return False

        self._listener = listener
        self.last_error = ""
        LOGGER.info("Global hotkey registered: %s", combo)
        return True

    def _handle(self) -> None:
        try:
            self._on_toggle()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Error while handling global hotkey")

    def stop(self) -> None:
        with self._lock:
            listener = self._listener
            self._listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:  # noqa: BLE001
                LOGGER.debug("Error while stopping hotkey listener", exc_info=True)
