"""Tests for the words store: data/words.toml load/save, resilient parsing."""

from __future__ import annotations

import tomllib
from pathlib import Path

from joyflow.services.words_store import (
    DEFAULT_BREAKS,
    DEFAULT_WORDS,
    MAX_WORDS,
    WordsFile,
    default_path,
    load_words,
    save_words,
)


def test_default_path_lives_in_the_data_dir(data_dir: Path) -> None:
    assert default_path() == data_dir / "words.toml"


def test_missing_file_falls_back_to_defaults(tmp_path: Path) -> None:
    result = load_words(tmp_path / "words.toml")
    assert result.words == DEFAULT_WORDS
    assert result.breaks == DEFAULT_BREAKS
    assert result.errors == ()


def test_missing_file_creates_the_template(data_dir: Path) -> None:
    load_words(data_dir / "words.toml")
    assert (data_dir / "words.toml").exists()


def test_template_loads_cleanly(data_dir: Path) -> None:
    result = load_words(data_dir / "words.toml")
    assert result.errors == ()
    assert len(result.words) >= 1
    assert all(isinstance(word, str) and word.strip() for word in result.words)


def test_invalid_toml_uses_defaults_and_reports(data_dir: Path) -> None:
    target = data_dir / "words.toml"
    target.write_text("[[words]\ntext = ", encoding="utf-8")
    result = load_words(target)
    assert result.words == DEFAULT_WORDS
    assert result.breaks == DEFAULT_BREAKS
    assert result.errors and "mots par défaut" in result.errors[0]


def test_valid_file_without_words_block_is_respected(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text("# empty on purpose\n", encoding="utf-8")
    assert load_words(target) == WordsFile()


def test_words_key_of_wrong_type_uses_defaults(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text('words = "oops"', encoding="utf-8")
    result = load_words(target)
    assert result.words == DEFAULT_WORDS
    assert result.errors and "[[words]]" in result.errors[0]


def test_faulty_entries_are_skipped_valid_ones_kept(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text(
        "[[words]]\n"          # empty block: ignored silently
        "[[words]]\n"          # no text: error
        'label = "sans texte"\n'
        "[[words]]\n"
        "text = 'Bonjour'\n"
        "[[words]]\n"
        "text = 'Ça va ?'\n"
        "new_row = true\n",
        encoding="utf-8",
    )
    result = load_words(target)
    assert result.words == ("Bonjour", "Ça va ?")
    assert result.breaks == frozenset({1})
    assert len(result.errors) == 1


def test_new_row_before_first_word_is_a_noop(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text(
        '[[words]]\ntext = "Premier"\nnew_row = true\n'
        '[[words]]\ntext = "Second"\n',
        encoding="utf-8",
    )
    result = load_words(target)
    assert result.words == ("Premier", "Second")
    assert result.breaks == frozenset()


def test_words_are_capped_and_reported(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text(
        "".join(f'[[words]]\ntext = "mot{i}"\n' for i in range(MAX_WORDS + 2)),
        encoding="utf-8",
    )
    result = load_words(target)
    assert len(result.words) == MAX_WORDS
    assert result.errors and "24 mots" in result.errors[0]


def test_long_text_is_truncated_not_rejected(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    target.write_text(f'[[words]]\ntext = "{"x" * 500}"\n', encoding="utf-8")
    result = load_words(target)
    assert len(result.words[0]) == 200


def test_save_roundtrip(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "words.toml"
    save_words(target, ("Bonjour !", "", "Ça va ?"))
    # An empty text is dropped (an emptied input deletes the word).
    raw = tomllib.loads(target.read_text(encoding="utf-8"))
    assert raw == {"words": [{"text": "Bonjour !"}, {"text": "Ça va ?"}]}
    result = load_words(target)
    assert result.words == ("Bonjour !", "Ça va ?")
    assert result.errors == ()


def test_save_then_load_keeps_new_row(tmp_path: Path) -> None:
    target = tmp_path / "words.toml"
    save_words(target, ("Bonjour !", "Ça va ?"))
    # Rewrite with a new_row key by hand: the file wins over the panel.
    target.write_text(
        '[[words]]\ntext = "Bonjour !"\n\n'
        '[[words]]\ntext = "Ça va ?"\nnew_row = true\n',
        encoding="utf-8",
    )
    result = load_words(target)
    assert result.words == ("Bonjour !", "Ça va ?")
    assert result.breaks == frozenset({1})


def test_default_words_match_the_template() -> None:
    """DEFAULT_WORDS and resources/words.toml stay in sync."""
    from joyflow.paths import resources_dir

    raw = tomllib.loads((resources_dir() / "words.toml").read_text(encoding="utf-8"))
    texts = [entry["text"] for entry in raw["words"]]
    breaks = {
        index for index, entry in enumerate(raw["words"]) if entry.get("new_row")
    }
    assert tuple(texts) == DEFAULT_WORDS
    assert breaks == DEFAULT_BREAKS
