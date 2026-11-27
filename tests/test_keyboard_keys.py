"""Tests for the keyboard keys loader (data/keyboard.toml)."""

from __future__ import annotations

from pathlib import Path

from joyflow.services.keyboard_keys import (
    DEFAULT_BREAKS,
    DEFAULT_KEYS,
    KeyboardKeys,
    default_path,
    load_keys,
)
from joyflow.ui.keyboard_overlay import (
    COMMAND_PREFIX,
    COMMAND_SEPARATOR,
    HOTKEY_PREFIX,
    MAX_UTILITY_KEYS,
    MAX_UTILITY_ROWS,
)

# -- missing file / template -------------------------------------------


def test_missing_file_falls_back_to_the_template(tmp_path: Path):
    # First call copies the bundled template (which ships the defaults).
    result = load_keys(tmp_path / "keyboard.toml")
    assert result.errors == ()
    assert result.keys == DEFAULT_KEYS
    assert result.breaks == DEFAULT_BREAKS


def test_default_path_sits_in_the_data_dir():
    assert default_path().name == "keyboard.toml"


def test_template_ships_the_default_shortcuts(tmp_path: Path):
    from joyflow.services.keyboard_keys import ensure_file

    target = tmp_path / "keyboard.toml"
    ensure_file(target)
    # The shipped template must stay in sync with DEFAULT_KEYS.
    assert load_keys(target).keys == DEFAULT_KEYS
    assert load_keys(target).breaks == DEFAULT_BREAKS


# -- valid files -------------------------------------------------------


def test_keys_load_in_file_order(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                '[[keys]]',
                'label = "Tout sel."',
                'hotkey = "ctrl+a"',
                "",
                '[[keys]]',
                'label = "Ligne"',
                'hotkey = "home,shift+end"',
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.errors == ()
    assert result.keys == (
        ("Tout sel.", HOTKEY_PREFIX + "ctrl+a"),
        ("Ligne", HOTKEY_PREFIX + "home,shift+end"),
    )


def test_text_entries_type_literally(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Mail"\ntext = "moi@exemple.fr"\n',
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (("Mail", "moi@exemple.fr"),)
    assert result.errors == ()


def test_hotkey_wins_over_text(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Les deux"\nhotkey = "ctrl+a"\ntext = "oublié"\n',
        encoding="utf-8",
    )
    assert load_keys(target).keys == (("Les deux", HOTKEY_PREFIX + "ctrl+a"),)


# -- command entries (DSL des actions/macros) ---------------------------


def test_single_command_entry_is_prefixed(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Muet"\ncommands = \'volume(action="mute")\'\n',
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (("Muet", COMMAND_PREFIX + 'volume(action="mute")'),)
    assert result.errors == ()


def test_command_list_entry_joins_the_raws(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                "[[keys]]",
                'label = "Clic lent"',
                "commands = [",
                '  \'down(button="left")\',',
                '  \'sleep(ms=150)\',',
                '  \'up(button="left")\',',
                "]",
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (
        (
            "Clic lent",
            COMMAND_PREFIX + COMMAND_SEPARATOR.join(
                ['down(button="left")', "sleep(ms=150)", 'up(button="left")']
            ),
        ),
    )
    assert result.errors == ()


def test_hotkey_wins_over_commands(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Les deux"\nhotkey = "ctrl+a"\ncommands = \'log(message="x")\'\n',
        encoding="utf-8",
    )
    assert load_keys(target).keys == (("Les deux", HOTKEY_PREFIX + "ctrl+a"),)


def test_command_entries_support_new_row(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                "[[keys]]",
                'label = "A"',
                'hotkey = "f1"',
                "",
                "[[keys]]",
                'label = "B"',
                'commands = \'log(message="x")\'',
                "new_row = true",
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.breaks == frozenset({1})
    assert result.errors == ()


def test_unknown_command_is_skipped_and_reported(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                "[[keys]]",
                'label = "Faux"',
                "commands = 'nope()'",
                "",
                "[[keys]]",
                'label = "Bon"',
                'hotkey = "f1"',
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (("Bon", HOTKEY_PREFIX + "f1"),)
    assert len(result.errors) == 1
    assert "Faux" in result.errors[0]


def test_bad_parameter_is_skipped_and_reported(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Faux"\ncommands = \'volume(action="fort")\'\n',
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == ()
    assert len(result.errors) == 1
    assert "Faux" in result.errors[0]


def test_analog_command_is_rejected(tmp_path: Path):
    # move()/scroll()/stick_arrows() are stick-driven: they cannot run from
    # a button key, so the key is skipped at load time.
    target = tmp_path / "keyboard.toml"
    target.write_text('[[keys]]\nlabel = "Faux"\ncommands = \'move()\'\n', encoding="utf-8")
    result = load_keys(target)
    assert result.keys == ()
    assert len(result.errors) == 1
    assert "analogique" in result.errors[0]


def test_commands_of_wrong_type_is_skipped_and_reported(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text('[[keys]]\nlabel = "Faux"\ncommands = 42\n', encoding="utf-8")
    result = load_keys(target)
    assert result.keys == ()
    assert len(result.errors) == 1
    assert "Faux" in result.errors[0]


def test_empty_file_removes_every_shortcut(tmp_path: Path):
    # A valid file without any [[keys]] block is a deliberate empty block.
    target = tmp_path / "keyboard.toml"
    target.write_text("# vide\n", encoding="utf-8")
    assert load_keys(target) == KeyboardKeys()


# -- new_row breaks (comme dans macros.toml) ----------------------------


def test_new_row_starts_a_new_row_before_the_key(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                "[[keys]]",
                'label = "A"',
                'hotkey = "f1"',
                "",
                "[[keys]]",
                'label = "B"',
                'hotkey = "f2"',
                "new_row = true",
                "",
                "[[keys]]",
                'label = "C"',
                'hotkey = "f3"',
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (
        ("A", HOTKEY_PREFIX + "f1"),
        ("B", HOTKEY_PREFIX + "f2"),
        ("C", HOTKEY_PREFIX + "f3"),
    )
    assert result.breaks == frozenset({1})
    assert result.errors == ()


def test_new_row_before_the_first_key_is_a_noop(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "A"\nhotkey = "f1"\nnew_row = true\n', encoding="utf-8"
    )
    result = load_keys(target)
    assert result.keys == (("A", HOTKEY_PREFIX + "f1"),)
    assert result.breaks == frozenset()


def test_new_row_of_wrong_type_is_reported(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "A"\nhotkey = "f1"\nnew_row = "oui"\n', encoding="utf-8"
    )
    result = load_keys(target)
    assert result.keys == ()
    assert result.breaks == frozenset()
    assert len(result.errors) == 1
    assert "new_row" in result.errors[0]


def test_keys_beyond_the_row_cap_are_dropped(tmp_path: Path):
    # One key per row through breaks: only MAX_UTILITY_ROWS rows fit on the
    # panel, the following keys are dropped with a reported error.
    target = tmp_path / "keyboard.toml"
    blocks = "\n\n".join(
        f'[[keys]]\nlabel = "T{i}"\nhotkey = "f{i + 1}"\nnew_row = true'
        for i in range(MAX_UTILITY_ROWS + 3)
    )
    target.write_text(blocks, encoding="utf-8")
    result = load_keys(target)
    assert len(result.keys) == MAX_UTILITY_ROWS
    assert len(result.errors) == 1
    assert "rangées" in result.errors[0]


# -- invalid content is skipped, never fatal ---------------------------


def test_invalid_toml_falls_back_to_defaults(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text("[[keys]\nlabel =", encoding="utf-8")
    result = load_keys(target)
    assert result.keys == DEFAULT_KEYS
    assert len(result.errors) == 1


def test_keys_of_wrong_type_fall_back_to_defaults(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text("keys = 42\n", encoding="utf-8")
    result = load_keys(target)
    assert result.keys == DEFAULT_KEYS
    assert len(result.errors) == 1


def test_faulty_entries_are_skipped_but_valid_ones_load(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        "\n".join(
            [
                "[[keys]]",
                'hotkey = "ctrl+a"',  # no label
                "",
                "[[keys]]",
                'label = "Sans action"',  # neither hotkey nor text
                "",
                "[[keys]]",
                'label = "Vide"',
                'hotkey = ""',
                "",
                "[[keys]]",
                'label = "Combo mort"',
                'hotkey = "ctrl+"',
                "",
                "[[keys]]",
                "text = 42",  # no label
                "",
                "[[keys]]",
                'label = "  Perso  "',  # stripped
                'hotkey = "ctrl+a"',
            ]
        ),
        encoding="utf-8",
    )
    result = load_keys(target)
    assert result.keys == (("Perso", HOTKEY_PREFIX + "ctrl+a"),)
    assert len(result.errors) == 5


def test_extra_fields_are_tolerated(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "Perso"\nhotkey = "ctrl+a"\ncolor = "#fff"\n',
        encoding="utf-8",
    )
    assert load_keys(target).keys == (("Perso", HOTKEY_PREFIX + "ctrl+a"),)


# -- caps --------------------------------------------------------------


def test_keys_are_capped_and_report_the_overflow(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    blocks = "\n\n".join(
        f'[[keys]]\nlabel = "T{i}"\nhotkey = "f{i}"' for i in range(MAX_UTILITY_KEYS + 3)
    )
    target.write_text(blocks, encoding="utf-8")
    result = load_keys(target)
    assert len(result.keys) == MAX_UTILITY_KEYS
    assert len(result.errors) == 1


def test_long_labels_are_truncated(tmp_path: Path):
    target = tmp_path / "keyboard.toml"
    target.write_text(
        '[[keys]]\nlabel = "' + "L" * 40 + '"\nhotkey = "f1"\n', encoding="utf-8"
    )
    result = load_keys(target)
    assert len(result.keys[0][0]) == 12
