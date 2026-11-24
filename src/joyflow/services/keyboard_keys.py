"""Utility keys of the virtual keyboard, loaded from ``data/keyboard.toml``.

Every hotkey shortcut of the panel (Copier, Coller, Sél. tout...) lives in
this user-owned file: the app only reads it (never rewrites it), so hand
edits keep their comments. Each ``[[keys]]`` entry is one key, shown in file
order at the bottom of the panel:

    [[keys]]
    label = "Tout sel."
    hotkey = "ctrl+a"         # pynput combo, "+"-separated ("," = sequence)

    [[keys]]
    label = "Mail"
    text = "moi@exemple.fr"   # typed literally instead of a hotkey

Keys can be reordered, removed or added freely (up to ``MAX_UTILITY_KEYS``).
Resilience rule (same as the profiles): an unreadable file must never break
the app — the bundled ``DEFAULT_KEYS`` take over and the problem is reported
for the journal; a merely faulty entry is skipped while the valid ones still
load. The file is re-read on every keyboard open, so edits apply without
restarting Joyflow.
"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from joyflow.paths import data_dir, resources_dir
from joyflow.ui.keyboard_overlay import (
    HOTKEY_PREFIX,
    MAX_KEY_LABEL,
    MAX_UTILITY_KEYS,
)

LOGGER = logging.getLogger("joyflow.keyboard_keys")

_FILENAME = "keyboard.toml"

# Shipped shortcuts, used only when data/keyboard.toml cannot be read at all
# (keep in sync with resources/keyboard.toml).
DEFAULT_KEYS: tuple[tuple[str, str], ...] = (
    ("Copier", HOTKEY_PREFIX + "ctrl+c"),
    ("Couper", HOTKEY_PREFIX + "ctrl+x"),
    ("Coller", HOTKEY_PREFIX + "ctrl+v"),
    ("Sél. tout", HOTKEY_PREFIX + "ctrl+a"),
    ("Ligne", HOTKEY_PREFIX + "home,shift+end"),
    ("Annuler", HOTKEY_PREFIX + "ctrl+z"),
    ("Tab", HOTKEY_PREFIX + "tab"),
    ("Début", HOTKEY_PREFIX + "home"),
    ("Fin", HOTKEY_PREFIX + "end"),
    ("Échap", HOTKEY_PREFIX + "esc"),
    ("Alt+Tab", HOTKEY_PREFIX + "alt+tab"),
)


@dataclass(frozen=True)
class KeyboardKeys:
    """Parsed utility keys plus the problems found while reading the file.

    ``keys`` holds only valid ``(label, action)`` pairs — the action is either
    a ``hotkey:``-prefixed combo sequence or the literal text to type.
    """

    keys: tuple[tuple[str, str], ...] = ()
    errors: tuple[str, ...] = field(default_factory=tuple)


def default_path() -> Path:
    """User file location (next to settings.toml, override-aware)."""
    return data_dir() / _FILENAME


def ensure_file(path: Path) -> None:
    """Create the user file from the bundled template on first use."""
    if path.exists():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        template = resources_dir() / _FILENAME
        if template.exists():
            path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
            LOGGER.info("Keyboard keys template copied to %s", path)
    except OSError:
        # Discoverability nicety only: a read-only data dir must not break
        # the keyboard, hand-created files work just as well.
        LOGGER.warning("Unable to create the keyboard keys file %s", path, exc_info=True)


def load_keys(path: Path | None = None) -> KeyboardKeys:
    """Read and validate ``data/keyboard.toml``; never raises.

    A missing or wholly unreadable file falls back to ``DEFAULT_KEYS``; a
    valid file with faulty entries keeps the valid ones and collects the
    problems in ``KeyboardKeys.errors`` (French, for the user journal).
    """
    target = Path(path) if path is not None else default_path()
    ensure_file(target)
    if not target.exists():
        return KeyboardKeys(keys=DEFAULT_KEYS)
    try:
        raw = tomllib.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        LOGGER.exception("Invalid keyboard keys file, defaults used: %s", target)
        return KeyboardKeys(
            keys=DEFAULT_KEYS,
            errors=(
                f"fichier illisible ou TOML invalide ({target.name}), "
                "raccourcis par défaut utilisés",
            ),
        )
    entries = raw.get("keys")
    if entries is None:
        # A valid file without any [[keys]] block: the user emptied the
        # shortcut block on purpose, respect that choice.
        return KeyboardKeys()
    if not isinstance(entries, list):
        message = "'keys' doit être une liste de blocs [[keys]], raccourcis par défaut utilisés"
        LOGGER.error("Invalid keyboard keys file %s: %s", target, message)
        return KeyboardKeys(keys=DEFAULT_KEYS, errors=(message,))
    keys: list[tuple[str, str]] = []
    errors: list[str] = []
    for index, entry in enumerate(entries):
        parsed = _parse_entry(index, entry)
        if isinstance(parsed, str):
            errors.append(parsed)
        elif parsed is not None:
            keys.append(parsed)
    if len(keys) > MAX_UTILITY_KEYS:
        skipped = len(keys) - MAX_UTILITY_KEYS
        errors.append(f"plus de {MAX_UTILITY_KEYS} touches, {skipped} ignorée(s)")
        keys = keys[:MAX_UTILITY_KEYS]
    for error in errors:
        LOGGER.warning("Keyboard key ignored (%s): %s", target.name, error)
    return KeyboardKeys(keys=tuple(keys), errors=tuple(errors))


def _parse_entry(index: int, entry: object) -> tuple[str, str] | str | None:
    """Validate one ``[[keys]]`` entry.

    Returns the ``(label, action)`` pair, a French error message for the
    journal, or ``None`` for an empty block.
    """
    if not isinstance(entry, dict):
        return f"touche #{index + 1} : bloc [[keys]] attendu"
    if not entry:
        return None
    label = str(entry.get("label", "")).strip()
    if not label:
        return f"touche #{index + 1} : 'label' requis"
    if len(label) > MAX_KEY_LABEL:
        label = label[:MAX_KEY_LABEL]
    hotkey = entry.get("hotkey")
    if hotkey is not None:
        combo = str(hotkey).strip()
        if not _valid_hotkey(combo):
            return f"touche '{label}' : 'hotkey' invalide ({combo!r})"
        return (label, HOTKEY_PREFIX + combo)
    text = entry.get("text")
    if text is not None:
        value = str(text)
        if not value.strip():
            return f"touche '{label}' : 'text' vide"
        return (label, value)
    return f"touche '{label}' : 'hotkey' ou 'text' requis"


def _valid_hotkey(combo: str) -> bool:
    """Syntax check: comma-separated combos of '+'-joined non-empty tokens.

    Key names are resolved (and may fail) at execution time; here only the
    shape is checked, so a typo stays a skippable key instead of a crash.
    """
    return all(
        part.strip() != "" and all(token.strip() for token in part.split("+"))
        for part in combo.split(",")
    )


__all__ = [
    "DEFAULT_KEYS",
    "KeyboardKeys",
    "default_path",
    "ensure_file",
    "load_keys",
]
