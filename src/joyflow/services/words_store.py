"""Words and phrases of the words panel, loaded from ``data/words.toml``.

The ``words()`` command opens a compact panel of editable blocks: clicking a
block selects it, its text can be typed right in the input, and the Copier /
Coller buttons of the title row copy it to the clipboard or paste it into
the focused window. Every entry lives in this user-owned file, shown in file
order:

    [[words]]
    text = "Bonjour !"      # the stored word or phrase (required)
    new_row = false         # start a new row of blocks before this one

Both edit paths converge on the same document: the file is re-read at every
open (it is the source of truth — hand edits apply to the next open), and
each change confirmed in the panel is written back to this file. The file is
rewritten by the app only on a panel edit (the bundled header comment is
regenerated, hand comments are not preserved).

Resilience rule (same as the profiles): an unreadable file must never break
the app — the bundled ``DEFAULT_WORDS`` take over and the problem is reported
for the journal; a merely faulty entry is skipped while the valid ones load.
"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

from joyflow.paths import data_dir, resources_dir

LOGGER = logging.getLogger("joyflow.words_store")

_FILENAME = "words.toml"

# Sane caps so the panel stays on screen and entries stay readable.
MAX_WORDS = 24
MAX_TEXT = 200

# Bundled words, used only when data/words.toml cannot be read at all
# (keep in sync with resources/words.toml).
DEFAULT_WORDS: tuple[str, ...] = (
    "Bonjour !",
    "Merci beaucoup",
    "S'il vous plaît",
    "Au revoir, à bientôt !",
    "Oui",
    "Non",
    "Bonjour, ça va ?",
    "Pardon, excusez-moi",
)

# Indices in DEFAULT_WORDS that start a new row of blocks (keep in sync with
# the [[words]] blocks marked ``new_row = true`` in resources/words.toml).
DEFAULT_BREAKS: frozenset[int] = frozenset({6})

_FILE_HEADER = (
    "# Mots et phrases du panneau « Mots » (commande words()).\n"
    "#\n"
    "# Chaque bloc [[words]] est un mot ou une phrase : le panneau permet de\n"
    "# le copier, de le coller dans la fenêtre active et de l'éditer en\n"
    "# écrivant dans son input. Le fichier est relu à chaque ouverture :\n"
    "# édite-le à la main puis rouvre le panneau (pas besoin de redémarrer).\n"
    "# Les mots modifiés ou ajoutés depuis le panneau sont écrits ici.\n"
    "#\n"
    "# Clés : text (requis, 200 caractères au plus) et new_row (true pour\n"
    "# commencer une nouvelle rangée de blocs). 24 mots au plus.\n\n"
)


@dataclass(frozen=True)
class WordsFile:
    """Parsed words plus the problems found while reading the file.

    ``words`` holds the valid texts, in file order, and ``breaks`` the
    indices that start a new row (``new_row = true``).
    """

    words: tuple[str, ...] = ()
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
            LOGGER.info("Words template copied to %s", path)
    except OSError:
        # Discoverability nicety only: a read-only data dir must not break
        # the panel, hand-created files work just as well.
        LOGGER.warning("Unable to create the words file %s", path, exc_info=True)


def load_words(path: Path | None = None) -> WordsFile:
    """Read and validate ``data/words.toml``; never raises.

    A missing or wholly unreadable file falls back to ``DEFAULT_WORDS``; a
    valid file with faulty entries keeps the valid ones and collects the
    problems in ``WordsFile.errors`` (French, for the user journal). A valid
    file without any [[words]] block keeps the panel empty on purpose.
    """
    target = Path(path) if path is not None else default_path()
    ensure_file(target)
    if not target.exists():
        return WordsFile(words=DEFAULT_WORDS, breaks=DEFAULT_BREAKS)
    try:
        raw = tomllib.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        LOGGER.exception("Invalid words file, defaults used: %s", target)
        return WordsFile(
            words=DEFAULT_WORDS,
            breaks=DEFAULT_BREAKS,
            errors=(
                f"fichier illisible ou TOML invalide ({target.name}), "
                "mots par défaut utilisés",
            ),
        )
    entries = raw.get("words")
    if entries is None:
        # A valid file without any [[words]] block: the user emptied the
        # panel on purpose, respect that choice.
        return WordsFile()
    if not isinstance(entries, list):
        message = "'words' doit être une liste de blocs [[words]], mots par défaut utilisés"
        LOGGER.error("Invalid words file %s: %s", target, message)
        return WordsFile(words=DEFAULT_WORDS, breaks=DEFAULT_BREAKS, errors=(message,))
    words: list[str] = []
    breaks: set[int] = set()
    errors: list[str] = []
    for index, entry in enumerate(entries):
        parsed = _parse_entry(index, entry)
        if isinstance(parsed, str):
            errors.append(parsed)
        elif parsed is not None:
            text, new_row = parsed
            if new_row and words:
                breaks.add(len(words))
            words.append(text)
    if len(words) > MAX_WORDS:
        skipped = len(words) - MAX_WORDS
        errors.append(f"plus de {MAX_WORDS} mots, {skipped} ignoré(s)")
        words = words[:MAX_WORDS]
    breaks = {index for index in breaks if 0 < index < len(words)}
    for error in errors:
        LOGGER.warning("Word ignored (%s): %s", target.name, error)
    return WordsFile(words=tuple(words), breaks=frozenset(breaks), errors=tuple(errors))


def _parse_entry(index: int, entry: object) -> tuple[str, bool] | str | None:
    """Validate one ``[[words]]`` entry.

    Returns the ``(text, new_row)`` pair, a French error message for the
    journal, or ``None`` for an empty block.
    """
    if not isinstance(entry, dict):
        return f"mot #{index + 1} : bloc [[words]] attendu"
    if not entry:
        return None
    text = str(entry.get("text", "")).strip()
    if not text:
        return f"mot #{index + 1} : 'text' requis"
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT]
    new_row = entry.get("new_row", False)
    if not isinstance(new_row, bool):
        return f"mot '{text[:24]}...' : 'new_row' doit être true ou false"
    return (text, new_row)


def save_words(path: Path | None, words: tuple[str, ...]) -> None:
    """Write the words back to ``data/words.toml`` (panel edit).

    Raises OSError on failure: the caller decides how to report it.
    """
    target = Path(path) if path is not None else default_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    blocks: list[dict[str, object]] = []
    for text in tuple(words)[:MAX_WORDS]:
        clean = str(text).strip()[:MAX_TEXT]
        if not clean:
            continue  # an emptied input deletes the word
        blocks.append({"text": clean})
    payload = {"words": blocks}
    tmp_path = target.with_suffix(".toml.tmp")
    tmp_path.write_text(_FILE_HEADER + tomli_w.dumps(payload), encoding="utf-8")
    tmp_path.replace(target)
    LOGGER.info("Words saved to %s (%d entries)", target, len(blocks))


__all__ = [
    "DEFAULT_BREAKS",
    "DEFAULT_WORDS",
    "MAX_TEXT",
    "MAX_WORDS",
    "WordsFile",
    "default_path",
    "ensure_file",
    "load_words",
    "save_words",
]
