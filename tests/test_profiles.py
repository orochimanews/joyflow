from __future__ import annotations

from pathlib import Path

import pytest

from joyflow.services.profile_store import ProfileError


def test_default_profile_is_valid(context):
    profile = context.profiles.load("afirst")
    assert profile.fatal is False
    assert profile.errors == ()
    assert profile.modes == ("desktop", "scroll", "media")
    assert len(profile.actions) >= 20
    names = {action.name for action in profile.actions}
    assert {"cursor_move", "click_left", "drag_toggle", "toggle_joy"} <= names
    assert profile.mapping.buttons["a"] == 0
    assert profile.mapping.trigger_raw_min == -1.0


def test_alias_and_automatic_mode(context):
    folder = context.config.data_dir / "aliases"
    folder.mkdir()
    (folder / "profile.toml").write_text(
        'description = "Alias"\ndefault_mode = "desktop"\nmodes = ["desktop"]\n',
        encoding="utf-8",
    )
    (folder / "actions.toml").write_text(
        """
[[action]]
name = "click_cross"
mode = "desktop"
button = "cross"
commands = ['click(button="left")']

[[action]]
name = "click_extra"
mode = "extra"
button = "l1"
commands = ['click(button="middle")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("aliases")
    assert not profile.fatal
    by_name = {action.name: action for action in profile.actions}
    assert by_name["click_cross"].source == "a"
    assert by_name["click_extra"].source == "lb"
    assert by_name["click_extra"].mode == "extra"
    assert "extra" in profile.modes
    assert any("ajouté" in warning for warning in profile.warnings)


def test_invalid_actions_are_reported_not_executed(context):
    folder = context.config.data_dir / "broken"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["desktop"]\n', encoding="utf-8")
    (folder / "actions.toml").write_text(
        """
[[action]]
name = "bad_source"
button = "unknown_button"
commands = ['click()']

[[action]]
name = "analog_with_click"
button = "left_stick"
trigger = "analog"
commands = ['click()']

[[action]]
name = "button_with_move"
button = "a"
commands = ['move()']

[[action]]
name = "missing_commands"
button = "b"

[[action]]
name = "ok"
button = "x"
commands = ['click(button="middle")']

[[action]]
name = "ok"
button = "y"
commands = ['click(button="right")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("broken")
    assert profile.errors
    names = [action.name for action in profile.actions]
    assert "bad_source" not in names
    assert "missing_commands" not in names
    assert names.count("ok") == 1
    analog = next(action for action in profile.actions if action.name == "analog_with_click")
    assert analog.errors
    assert analog.commands
    # The engine skips actions carrying errors.
    active = {action.name for action in profile.actions_for_mode("desktop")}
    assert "analog_with_click" not in active
    assert "button_with_move" not in active
    assert "ok" in active


def test_unreadable_actions_file_is_fatal(context):
    folder = context.config.data_dir / "syntax"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["desktop"]\n', encoding="utf-8")
    (folder / "actions.toml").write_text("this is not = valid toml [", encoding="utf-8")
    profile = context.profiles.load("syntax")
    assert profile.fatal is True
    assert any("illisible" in error for error in profile.errors)


def test_partial_gamepad_mapping_is_merged_with_defaults(context):
    folder = context.config.data_dir / "mapping"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["desktop"]\n', encoding="utf-8")
    (folder / "actions.toml").write_text(
        '[[action]]\nname = "click"\nbutton = "a"\ncommands = [\'click()\']\n',
        encoding="utf-8",
    )
    (folder / "gamepad.toml").write_text(
        """
[device]
index = 2

[buttons]
a = 7

[axes]
left_x = 4

[triggers]
raw_min = 0.0
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("mapping")
    assert profile.mapping.device_index == 2
    assert profile.mapping.buttons["a"] == 7
    assert profile.mapping.buttons["b"] == 1
    assert profile.mapping.axes["left_x"] == 4
    assert profile.mapping.trigger_raw_min == 0.0


def test_create_and_delete_profile(context):
    created = context.profiles.create("monprofil")
    assert created.name == "monprofil"
    assert (context.config.data_dir / "monprofil" / "actions.toml").exists()
    assert "monprofil" in context.profiles.list_names()

    with pytest.raises(ProfileError):
        context.profiles.create("monprofil")
    with pytest.raises(ProfileError):
        context.profiles.create("bad name")
    with pytest.raises(ProfileError):
        context.profiles.create("logs")

    context.profiles.delete("monprofil")
    assert "monprofil" not in context.profiles.list_names()
    with pytest.raises(ProfileError):
        context.profiles.delete("afirst")
    with pytest.raises(ProfileError):
        context.profiles.delete("absent")


def test_summarize_counts(context):
    summary = context.profiles.summarize("afirst", active=True)
    assert summary["name"] == "afirst"
    assert summary["active"] is True
    assert summary["action_count"] >= 20
    assert summary["error_count"] == 0
    assert summary["fatal"] is False


def test_open_folder_returns_existing_path(context):
    path: Path = context.profiles.open_folder("afirst")
    assert path.is_dir()
    with pytest.raises(ProfileError):
        context.profiles.open_folder("nope")
