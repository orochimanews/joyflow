"""Utility keys of the virtual keyboard, loaded from ``data/keyboard.toml``.

Every shortcut of the panel (Copier, Coller, ←, ⏯, Zoom +...) lives in this
user-owned file: the app only reads it (never rewrites it), so hand edits
keep their comments. Each ``[[keys]]`` entry is one key, shown in file order
at the bottom of the panel:

    [[keys]]
    label = "Tout sel."
    hotkey = "ctrl+a"         # pynput combo, "+"-separated ("," = sequence)

    [[keys]]
    label = "Mail"
    text = "moi@exemple.fr"   # typed literally instead of a hotkey

    [[keys]]
    label = "⏯"
    hotkey = "play_pause"
    new_row = true            # start a new row of keys before this one

    [[keys]]
    label = "Grille"
    commands = ['mode(name="grid")']  # full DSL command, like macros.toml

Keys can be reordered, removed or added freely (up to ``MAX_UTILITY_KEYS``,
at most ``MAX_UTILITY_ROWS`` rows on screen). Resilience rule (same as the
profiles): an unreadable file must never break the app — the bundled
``DEFAULT_KEYS`` take over and the problem is reported for the journal; a
merely faulty entry is skipped while the valid ones still load. The file is
re-read on every keyboard open, so edits apply without restarting Joyflow.
"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from joyflow.domain.commands import ANALOG_COMMANDS, parse_commands
from joyflow.paths import data_dir, resources_dir
from joyflow.ui.keyboard_overlay import (
    COMMAND_PREFIX,
    COMMAND_SEPARATOR,
    HOTKEY_PREFIX,
    MAX_KEY_LABEL,
    MAX_UTILITY_KEYS,
    MAX_UTILITY_ROWS,
    utility_positions,
)

LOGGER = logging.getLogger("joyflow.keyboard_keys")

_FILENAME = "keyboard.toml"

# Shipped shortcuts, used only when data/keyboard.toml cannot be read at all
# (keep in sync with resources/keyboard.toml).
DEFAULT_KEYS: tuple[tuple[str, str], ...] = (
    # Édition.
    ("Copier", HOTKEY_PREFIX + "ctrl+c"),
    ("Couper", HOTKEY_PREFIX + "ctrl+x"),
    ("Coller", HOTKEY_PREFIX + "ctrl+v"),
    ("Sél. tout", HOTKEY_PREFIX + "ctrl+a"),
    ("Annuler", HOTKEY_PREFIX + "ctrl+z"),
    ("Rétablir", HOTKEY_PREFIX + "ctrl+y"),
    ("Ligne", HOTKEY_PREFIX + "home,shift+end"),
    ("Tab", HOTKEY_PREFIX + "tab"),
    ("Début", HOTKEY_PREFIX + "home"),
    ("Fin", HOTKEY_PREFIX + "end"),
    # Flèches et fenêtres.
    ("←", HOTKEY_PREFIX + "left"),
    ("↑", HOTKEY_PREFIX + "up"),
    ("↓", HOTKEY_PREFIX + "down"),
    ("→", HOTKEY_PREFIX + "right"),
    ("Échap", HOTKEY_PREFIX + "esc"),
    ("Alt+Tab", HOTKEY_PREFIX + "alt+tab"),
    ("Alt+F4", HOTKEY_PREFIX + "alt+f4"),
    ("Bureau", HOTKEY_PREFIX + "win+d"),
    ("F5", HOTKEY_PREFIX + "f5"),
    ("Chercher", HOTKEY_PREFIX + "win+s"),
    # Média et zoom.
    ("⏯", HOTKEY_PREFIX + "play_pause"),
    ("⏮", HOTKEY_PREFIX + "media_previous"),
    ("⏭", HOTKEY_PREFIX + "media_next"),
    ("Muet", HOTKEY_PREFIX + "volume_mute"),
    ("Vol +", HOTKEY_PREFIX + "volume_up"),
    ("Vol -", HOTKEY_PREFIX + "volume_down"),
    ("Zoom +", HOTKEY_PREFIX + "ctrl+="),
    ("Zoom -", HOTKEY_PREFIX + "ctrl+-"),
    ("Zoom 100", HOTKEY_PREFIX + "ctrl+0"),
    ("Verrou", HOTKEY_PREFIX + "win+l"),
)

# Indices in DEFAULT_KEYS that start a new shortcut row (keep in sync with
# the [[keys]] blocks marked ``new_row = true`` in resources/keyboard.toml).
DEFAULT_BREAKS: frozenset[int] = frozenset({10, 20})


@dataclass(frozen=True)
class KeyboardKeys:
    """Parsed utility keys plus the problems found while reading the file.

    ``keys`` holds only valid ``(label, action)`` pairs — the action is a
    ``hotkey:``-prefixed combo sequence, a ``command:``-prefixed DSL command
    (several serialized back to back) or the literal text to type — and
    ``breaks`` the indices that start a new row (``new_row = true``).
    """

    keys: tuple[tuple[str, str], ...] = ()
    breaks: frozenset[int] = frozenset()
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
        return KeyboardKeys(keys=DEFAULT_KEYS, breaks=DEFAULT_BREAKS)
    try:
        raw = tomllib.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        LOGGER.exception("Invalid keyboard keys file, defaults used: %s", target)
        return KeyboardKeys(
            keys=DEFAULT_KEYS,
            breaks=DEFAULT_BREAKS,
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
        return KeyboardKeys(keys=DEFAULT_KEYS, breaks=DEFAULT_BREAKS, errors=(message,))
    keys: list[tuple[str, str]] = []
    breaks: set[int] = set()
    errors: list[str] = []
    for index, entry in enumerate(entries):
        parsed = _parse_entry(index, entry)
        if isinstance(parsed, str):
            errors.append(parsed)
        elif parsed is not None:
            (label, action), new_row = parsed
            if new_row and keys:
                breaks.add(len(keys))
            keys.append((label, action))
    if len(keys) > MAX_UTILITY_KEYS:
        skipped = len(keys) - MAX_UTILITY_KEYS
        errors.append(f"plus de {MAX_UTILITY_KEYS} touches, {skipped} ignorée(s)")
        keys = keys[:MAX_UTILITY_KEYS]
    # The panel holds at most MAX_UTILITY_ROWS rows: drop what would not fit
    # (break indices past the kept keys are normalized away below).
    fits = len(utility_positions(len(keys), frozenset(breaks)))
    if fits < len(keys):
        errors.append(
            f"panneau limité à {MAX_UTILITY_ROWS} rangées de raccourcis, "
            f"{len(keys) - fits} touche(s) ignorée(s)"
        )
        keys = keys[:fits]
    breaks = {index for index in breaks if 0 < index < len(keys)}
    for error in errors:
        LOGGER.warning("Keyboard key ignored (%s): %s", target.name, error)
    return KeyboardKeys(keys=tuple(keys), breaks=frozenset(breaks), errors=tuple(errors))


def _parse_entry(index: int, entry: object) -> tuple[tuple[str, str], bool] | str | None:
    """Validate one ``[[keys]]`` entry.

    Returns the ``((label, action), new_row)`` pair, a French error message
    for the journal, or ``None`` for an empty block. ``hotkey`` wins over
    ``commands``, which wins over ``text``.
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
    new_row = entry.get("new_row", False)
    if not isinstance(new_row, bool):
        return f"touche '{label}' : 'new_row' doit être true ou false"
    hotkey = entry.get("hotkey")
    if hotkey is not None:
        combo = str(hotkey).strip()
        if not _valid_hotkey(combo):
            return f"touche '{label}' : 'hotkey' invalide ({combo!r})"
        return ((label, HOTKEY_PREFIX + combo), new_row)
    raw_commands = entry.get("commands")
    if raw_commands is not None:
        if isinstance(raw_commands, str):
            raw_commands = [raw_commands]
        if not isinstance(raw_commands, list) or not raw_commands or not all(
            isinstance(item, str) and item.strip() for item in raw_commands
        ):
            return (
                f"touche '{label}' : 'commands' doit être une commande ou une "
                "liste de commandes non vides"
            )
        raws = tuple(item.strip() for item in raw_commands)
        calls, errors = parse_commands(list(raws))
        if not errors:
            errors = [
                f"'{call.raw}' : commande analogique (stick), "
                "impossible depuis une touche du clavier"
                for call in calls
                if call.name in ANALOG_COMMANDS
            ]
        if errors:
            return f"touche '{label}' : {errors[0]}"
        action = COMMAND_PREFIX + COMMAND_SEPARATOR.join(raws)
        return ((label, action), new_row)
    text = entry.get("text")
    if text is not None:
        value = str(text)
        if not value.strip():
            return f"touche '{label}' : 'text' vide"
        return ((label, value), new_row)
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
    "DEFAULT_BREAKS",
    "DEFAULT_KEYS",
    "KeyboardKeys",
    "default_path",
    "ensure_file",
    "load_keys",
]
