from __future__ import annotations

from pathlib import Path

import pytest

from joyflow.services.profile_store import ProfileError


def _write_actions(folder: Path, content: str, **kwargs) -> Path:
    """Write the main action file of a fixture profile."""
    actions_dir = folder / "actions"
    actions_dir.mkdir(exist_ok=True)
    path = actions_dir / "main.toml"
    path.write_text(content, **kwargs)
    return path


def test_default_profile_is_valid(context):
    profile = context.profiles.load("afirst")
    assert profile.fatal is False
    assert profile.errors == ()
    assert profile.modes == ("normal", "grid", "write")
    assert len(profile.actions) >= 15
    names = {action.name for action in profile.actions}
    assert {"cursor_move", "click_left", "drag_toggle", "toggle_joy"} <= names
    # Le mode write est un mode toggle (pas oneshot, pas grille).
    write = profile.mode_definition("write")
    assert write.behavior == "toggle"
    assert write.grid is False
    grid = profile.mode_definition("grid")
    assert grid.grid is True
    assert grid.oneshot is True
    assert grid.stick == "left"
    assert profile.mapping.buttons["a"] == 0
    assert profile.mapping.trigger_raw_min == -1.0


def test_grid_mode_has_no_click_actions(context):
    """The shipped grid mode is cursor-only: no button action clicks there."""
    profile = context.profiles.load("afirst")
    grid_actions = [action for action in profile.actions_for_mode("grid") if action.mode == "grid"]
    assert grid_actions
    commands = [call.name for action in grid_actions for call in action.commands]
    assert not {"click", "down", "drag"} & set(commands)


def test_mode_options_are_parsed(context):
    folder = context.config.data_dir / "options"
    folder.mkdir()
    (folder / "profile.toml").write_text(
        """
modes = ["normal", "quick", "cells"]

[mode_options.quick]
behavior = "oneshot"

[mode_options.cells]
grid = true
stick = "right"
threshold = 0.7
""",
        encoding="utf-8",
    )
    _write_actions(
        folder,
        """
[[action]]
name = "click_desktop"
mode = "normal"
button = "a"
commands = ['click(button="left")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("options")
    assert not profile.fatal
    assert profile.errors == ()
    # grid = true sans behavior implique un mode oneshot.
    cells = profile.mode_definition("cells")
    assert cells.behavior == "oneshot"
    assert cells.grid is True
    assert cells.stick == "right"
    assert cells.threshold == 0.7
    quick = profile.mode_definition("quick")
    assert quick.oneshot is True
    assert quick.grid is False
    # Un mode sans options reste en toggle par défaut.
    assert profile.mode_definition("normal").behavior == "toggle"


def test_mode_options_errors_are_collected(context):
    folder = context.config.data_dir / "badoptions"
    folder.mkdir()
    (folder / "profile.toml").write_text(
        """
modes = ["normal", "grid"]

[mode_options.grid]
behavior = "rapid"
stick = "middle"
threshold = "fort"
grid = "oui"

[mode_options.ghost]
behavior = "oneshot"
""",
        encoding="utf-8",
    )
    _write_actions(
        folder,
        """
[[action]]
name = "click_desktop"
mode = "normal"
button = "a"
commands = ['click(button="left")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("badoptions")
    assert not profile.fatal
    joined = "\n".join(profile.errors)
    assert "behavior" in joined
    assert "stick" in joined
    assert "threshold" in joined
    assert "grid" in joined
    assert "ghost" in joined
    # Valeurs invalides : défauts conservés.
    grid = profile.mode_definition("grid")
    assert grid.behavior == "toggle"
    assert grid.grid is False
    assert grid.stick == "left"
    assert grid.threshold == 0.5


def test_alias_and_automatic_mode(context):
    folder = context.config.data_dir / "aliases"
    folder.mkdir()
    (folder / "profile.toml").write_text(
        'description = "Alias"\ndefault_mode = "normal"\nmodes = ["normal"]\n',
        encoding="utf-8",
    )
    _write_actions(
        folder,
        """
[[action]]
name = "click_cross"
mode = "normal"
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


def test_mode_all_alias_is_global(context):
    folder = context.config.data_dir / "allalias"
    folder.mkdir()
    (folder / "profile.toml").write_text(
        'modes = ["normal", "nav"]\n',
        encoding="utf-8",
    )
    _write_actions(
        folder,
        """
[[action]]
name = "toggle_joy_all"
mode = "all"
button = "guide"
commands = ['joy(value="toggle")']

[[action]]
name = "screenshot_global"
mode = "global"
button = "r3"
commands = ['click(button="middle")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("allalias")
    assert not profile.fatal
    by_name = {action.name: action for action in profile.actions}
    assert by_name["toggle_joy_all"].mode == "*"
    assert by_name["screenshot_global"].mode == "*"
    # Global actions are active in every mode.
    for mode in ("normal", "nav"):
        active = {action.name for action in profile.actions_for_mode(mode)}
        assert {"toggle_joy_all", "screenshot_global"} <= active


def test_invalid_actions_are_reported_not_executed(context):
    folder = context.config.data_dir / "broken"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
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
    active = {action.name for action in profile.actions_for_mode("normal")}
    assert "analog_with_click" not in active
    assert "button_with_move" not in active
    assert "ok" in active


def test_action_without_button_is_kept_but_not_active(context):
    folder = context.config.data_dir / "nobutton"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        """
[[action]]
name = "empty_button"
button = ""
commands = ['click()']

[[action]]
name = "missing_button"
commands = ['click(button="right")']

[[action]]
name = "unbound_analog"
button = ""
trigger = "analog"
commands = ['move()']

[[action]]
name = "unknown_trigger"
button = ""
trigger = "bogus"
commands = ['click()']

[[action]]
name = "bound"
button = "a"
commands = ['click(button="middle")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("nobutton")
    assert not profile.fatal
    by_name = {action.name: action for action in profile.actions}
    assert set(by_name) == {
        "empty_button",
        "missing_button",
        "unbound_analog",
        "unknown_trigger",
        "bound",
    }
    assert by_name["empty_button"].source == ""
    assert by_name["missing_button"].source == ""
    assert by_name["empty_button"].trigger == "press"
    assert by_name["empty_button"].errors == ()
    assert by_name["missing_button"].errors == ()
    # An unbound action may keep any valid trigger (including "analog").
    assert by_name["unbound_analog"].trigger == "analog"
    assert by_name["unbound_analog"].errors == ()
    # An invalid trigger is still reported, even without a button.
    assert by_name["unknown_trigger"].errors
    assert any("trigger inconnu" in error for error in profile.errors)
    # Unbound actions stay visible but cannot be triggered by the gamepad.
    active = {action.name for action in profile.actions_for_mode("normal")}
    assert active == {"bound"}


def test_action_with_empty_commands_is_kept_but_not_active(context):
    folder = context.config.data_dir / "nocommands"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        """
[[action]]
name = "empty"
button = "a"
commands = []

[[action]]
name = "bound"
button = "b"
commands = ['click(button="left")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("nocommands")
    assert not profile.fatal
    by_name = {action.name: action for action in profile.actions}
    assert set(by_name) == {"empty", "bound"}
    empty = by_name["empty"]
    assert empty.commands == ()
    assert empty.raw_commands == ()
    assert empty.errors == ()
    # A warning tells the user why the action stays inactive.
    assert any("'commands' est vide" in warning for warning in profile.warnings)
    active = {action.name for action in profile.actions_for_mode("normal")}
    assert active == {"bound"}


def test_unreadable_actions_file_is_fatal(context):
    folder = context.config.data_dir / "syntax"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(folder, "this is not = valid toml [", encoding="utf-8")
    profile = context.profiles.load("syntax")
    assert profile.fatal is True
    assert any("illisible" in error for error in profile.errors)


def test_actions_folder_files_are_loaded_in_name_order(context):
    folder = context.config.data_dir / "split"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    actions_dir = folder / "actions"
    actions_dir.mkdir()
    (actions_dir / "b_media.toml").write_text(
        """
[[action]]
name = "media_play"
mode = "normal"
button = "a"
commands = ['media(action="play_pause")']

[[action]]
name = "click_desktop"
mode = "normal"
button = "y"
commands = ['click(button="middle")']
""",
        encoding="utf-8",
    )
    (actions_dir / "a_desktop.toml").write_text(
        """
[[action]]
name = "click_desktop"
mode = "normal"
button = "b"
commands = ['click(button="right")']
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("split")
    assert not profile.fatal
    assert "split" in context.profiles.list_names()
    # Files are read in name order, and the first definition of a name wins.
    assert [action.name for action in profile.actions] == ["click_desktop", "media_play"]
    assert profile.actions[0].source == "b"
    joined = "\n".join(profile.errors)
    assert "dupliquée" in joined
    assert "actions/b_media.toml, bloc 2" in joined


def test_actions_folder_bad_file_is_not_fatal(context):
    folder = context.config.data_dir / "splitbad"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        '[[action]]\nname = "click"\nbutton = "a"\ncommands = [\'click()\']\n',
        encoding="utf-8",
    )
    actions_dir = folder / "actions"
    (actions_dir / "broken.toml").write_text("this is not = valid toml [", encoding="utf-8")
    (actions_dir / "extra.toml").write_text(
        """
[[action]]
name = "extra_drag"
mode = "normal"
button = "y"
commands = ["drag()"]
""",
        encoding="utf-8",
    )
    profile = context.profiles.load("splitbad")
    assert not profile.fatal
    joined = "\n".join(profile.errors)
    assert "actions/broken.toml illisible" in joined
    # main.toml is read like any other file, in file-name order (extra < main).
    assert [action.name for action in profile.actions] == ["extra_drag", "click"]


def test_partial_gamepad_mapping_is_merged_with_defaults(context):
    folder = context.config.data_dir / "mapping"
    folder.mkdir()
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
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
    assert profile.mapping.buttons["share"] == 15
    assert profile.mapping.axes["left_x"] == 4
    assert profile.mapping.trigger_raw_min == 0.0


def test_create_and_delete_profile(context):
    created = context.profiles.create("monprofil")
    assert created.name == "monprofil"
    assert (context.config.data_dir / "monprofil" / "actions" / "main.toml").exists()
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
    assert summary["action_count"] >= 15
    assert summary["error_count"] == 0
    assert summary["fatal"] is False


def test_open_folder_returns_existing_path(context):
    path: Path = context.profiles.open_folder("afirst")
    assert path.is_dir()
    with pytest.raises(ProfileError):
        context.profiles.open_folder("nope")


def _write_profile(folder: Path, *, macros: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        '[[action]]\nname = "click"\nbutton = "a"\ncommands = [\'click()\']\n',
        encoding="utf-8",
    )
    (folder / "macros.toml").write_text(macros, encoding="utf-8")


def test_default_profile_ships_macros(context):
    profile = context.profiles.load("afirst")
    assert profile.errors == ()
    names = {macro.name for macro in profile.macros}
    assert {"capture", "copier", "coller", "afficher_bureau"} <= names
    capture = next(macro for macro in profile.macros if macro.name == "capture")
    assert capture.display_name == "Capture d'écran"
    assert [call.name for call in capture.commands] == ["key"]


def test_macros_are_parsed_with_commands_and_label(context):
    _write_profile(
        context.config.data_dir / "macros",
        macros="""
[[macro]]
name = "netflix"
label = "Netflix"
commands = ['open(target="https://netflix.com")', 'key(keys="f")']

[[macro]]
name = "plain"
commands = ["scroll_steps(amount=-3)"]
""",
    )
    profile = context.profiles.load("macros")
    assert profile.errors == ()
    assert len(profile.macros) == 2
    netflix = profile.macros[0]
    assert netflix.name == "netflix"
    assert netflix.display_name == "Netflix"
    assert [call.name for call in netflix.commands] == ["open", "key"]
    assert netflix.raw_commands[0] == 'open(target="https://netflix.com")'
    assert profile.macros[1].label == ""


def test_macros_parse_the_new_row_hint(context):
    _write_profile(
        context.config.data_dir / "rows",
        macros="""
[[macro]]
name = "first"
commands = ["log(message='a')"]

[[macro]]
name = "second"
new_row = true
commands = ["log(message='b')"]
""",
    )
    profile = context.profiles.load("rows")
    assert profile.errors == ()
    first, second = profile.macros
    assert first.new_row is False
    assert second.new_row is True


def test_macro_new_row_must_be_a_bool(context):
    _write_profile(
        context.config.data_dir / "badrow",
        macros="""
[[macro]]
name = "first"
new_row = "yes"
commands = ["log(message='a')"]
""",
    )
    profile = context.profiles.load("badrow")
    assert not profile.fatal
    assert "'new_row' doit être true ou false" in "\n".join(profile.errors)
    assert profile.macros[0].new_row is False


def test_macro_errors_are_collected_not_fatal(context):
    _write_profile(
        context.config.data_dir / "badmacros",
        macros="""
[[macro]]
name = "dup"
commands = ["log(message='a')"]

[[macro]]
name = "dup"
commands = ["log(message='b')"]

[[macro]]
name = "bad command"
commands = ["log(message='x')"]

[[macro]]
name = "empty"
commands = []

[[macro]]
name = "analog"
commands = ["move()"]

[[macro]]
name = "ok"
commands = ["log(message='fine')"]
""",
    )
    profile = context.profiles.load("badmacros")
    assert not profile.fatal
    joined = "\n".join(profile.errors)
    assert "dupliquée" in joined
    assert "nom invalide" in joined
    assert "'commands' doit être une liste non vide" in joined
    assert "interdite dans une macro" in joined
    assert "unknown command 'log'" not in joined
    names = [macro.name for macro in profile.macros]
    assert names.count("dup") == 1
    assert "analog" in names  # kept, but carries its own errors
    ok = next(macro for macro in profile.macros if macro.name == "ok")
    assert ok.errors == ()


def test_macros_file_is_optional(context):
    folder = context.config.data_dir / "nomacros"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        '[[action]]\nname = "click"\nbutton = "a"\ncommands = [\'click()\']\n',
        encoding="utf-8",
    )
    profile = context.profiles.load("nomacros")
    assert profile.errors == ()
    assert profile.macros == ()


def test_macros_in_actions_files_are_parsed(context):
    folder = context.config.data_dir / "actionmacros"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        """
[[action]]
name = "click"
button = "a"
commands = ['click()']

[[macro]]
name = "in_main"
label = "Dans main.toml"
commands = ['key(keys="ctrl+s")']
""",
        encoding="utf-8",
    )
    extra = folder / "actions" / "more.toml"
    extra.write_text(
        "[[macro]]\nname = \"in_more\"\ncommands = [\"log(message='x')\"]\n",
        encoding="utf-8",
    )
    profile = context.profiles.load("actionmacros")
    assert profile.errors == ()
    assert [macro.name for macro in profile.macros] == ["in_main", "in_more"]
    assert profile.macros[0].display_name == "Dans main.toml"
    assert [call.name for call in profile.macros[0].commands] == ["key"]


def test_macro_only_actions_file_is_not_fatal(context):
    folder = context.config.data_dir / "macronly"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        "[[macro]]\nname = \"solo\"\ncommands = [\"key(keys='f5')\"]\n",
        encoding="utf-8",
    )
    profile = context.profiles.load("macronly")
    assert profile.errors == ()
    assert not profile.fatal
    assert [macro.name for macro in profile.macros] == ["solo"]


def test_macro_errors_in_actions_file_are_prefixed(context):
    folder = context.config.data_dir / "badactionmacros"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        "[[macro]]\nname = \"analog\"\ncommands = [\"move()\"]\n",
        encoding="utf-8",
    )
    profile = context.profiles.load("badactionmacros")
    assert not profile.fatal
    joined = "\n".join(profile.errors)
    assert "actions/main.toml : Macro 'analog'" in joined
    assert "interdite dans une macro" in joined


def test_duplicate_macro_root_wins_over_actions(context):
    folder = context.config.data_dir / "dupmacros"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profile.toml").write_text('modes = ["normal"]\n', encoding="utf-8")
    _write_actions(
        folder,
        '[[action]]\nname = "click"\nbutton = "a"\ncommands = [\'click()\']\n'
        "[[macro]]\nname = \"dup\"\ncommands = [\"key(keys='from_actions')\"]\n",
        encoding="utf-8",
    )
    (folder / "macros.toml").write_text(
        "[[macro]]\nname = \"dup\"\ncommands = [\"key(keys='from_root')\"]\n",
        encoding="utf-8",
    )
    profile = context.profiles.load("dupmacros")
    assert not profile.fatal
    joined = "\n".join(profile.errors)
    assert "dupliquée" in joined
    assert [macro.name for macro in profile.macros] == ["dup"]
    assert "from_root" in profile.macros[0].raw_commands[0]


def test_unreadable_macros_file_is_reported(context):
    _write_profile(context.config.data_dir / "syntaxmacros", macros="not [ valid toml")
    profile = context.profiles.load("syntaxmacros")
    assert not profile.fatal
    assert any("macros.toml illisible" in error for error in profile.errors)
