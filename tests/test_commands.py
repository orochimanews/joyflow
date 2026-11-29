from __future__ import annotations

import pytest

from joyflow.domain.commands import COMMANDS, CommandError, parse_command, parse_commands


def test_parse_command_with_defaults():
    call = parse_command("click")
    assert call.name == "click"
    assert call.params == {"button": "left", "count": 1, "interval": 60}


def test_parse_command_quoted_values_and_numbers():
    call = parse_command('move(speed=950.5, curve=2, deadzone=0.2, invert_x=true)')
    assert call.params["speed"] == 950.5
    assert call.params["curve"] == 2.0
    assert call.params["invert_x"] is True


def test_string_value_can_contain_commas_and_parentheses():
    call = parse_command('key(keys="ctrl+shift+esc")')
    assert call.params["keys"] == "ctrl+shift+esc"
    call = parse_command('text(value="Bonjour, (monde) !")')
    assert call.params["value"] == "Bonjour, (monde) !"


def test_escaped_quotes_in_string():
    call = parse_command('text(value="un \\"mot\\" ici")')
    assert call.params["value"] == 'un "mot" ici'


@pytest.mark.parametrize(
    "raw",
    [
        "unknown_command()",
        "click(button=left)",
        "click(unknown=1)",
        'sleep(ms="100")',
        "sleep(ms=100, ms=200)",
        'click(button="fourth")',
        "sleep(ms=-1)",
        "key()",
        "mode()",
        "click(",
        'click(button="left"',
        "click(",
        "",
    ],
)
def test_invalid_commands_raise(raw):
    with pytest.raises(CommandError):
        parse_command(raw)


def test_parse_commands_collects_errors():
    calls, errors = parse_commands(["click", "nope()", "sleep(ms=10)"])
    assert [call.name for call in calls] == ["click", "sleep"]
    assert len(errors) == 1
    assert "nope" in errors[0]


def test_every_registered_example_parses():
    for name, spec in COMMANDS.items():
        call = parse_command(spec.example)
        assert call.name == name
        stored = {param.name for param in spec.params}
        assert set(call.params).issubset(stored)
        assert all(param.name in call.params for param in spec.params)


def test_unknown_parameter_lists_allowed_names():
    with pytest.raises(CommandError) as exc:
        parse_command("move(speedd=100)")
    assert "unknown parameter" in str(exc.value)
    assert "speed" in str(exc.value)


def test_macro_without_name_opens_picker():
    call = parse_command("macro()")
    assert call.name == "macro"
    assert call.params["name"] is None


def test_macro_with_name_targets_stored_macro():
    call = parse_command('macro(name="capture")')
    assert call.params["name"] == "capture"


def test_parse_open_console_defaults():
    call = parse_command("open_console")
    assert call.name == "open_console"
    assert call.params == {"shell": "cmd"}


def test_parse_open_root_without_params():
    call = parse_command("open_root")
    assert call.name == "open_root"
    assert call.params == {}


def test_open_console_powershell_choice():
    call = parse_command('open_console(shell="powershell")')
    assert call.params["shell"] == "powershell"


def test_open_console_rejects_unknown_shell():
    with pytest.raises(CommandError):
        parse_command('open_console(shell="bash")')


def test_parse_window_defaults_and_choices():
    call = parse_command("window")
    assert call.params["value"] == "toggle"
    assert parse_command('window(value="off")').params["value"] == "off"
    with pytest.raises(CommandError):
        parse_command('window(value="maybe")')


def test_parse_erase_word_defaults():
    call = parse_command("erase_word")
    assert call.name == "erase_word"
    assert call.params == {"count": 1}


def test_erase_word_count_is_bounded():
    assert parse_command("erase_word(count=3)").params["count"] == 3
    with pytest.raises(CommandError):
        parse_command("erase_word(count=0)")
    with pytest.raises(CommandError):
        parse_command("erase_word(count=21)")


def test_parse_write_defaults():
    call = parse_command('write(value="a b c d")')
    assert call.name == "write"
    assert call.params["value"] == "a b c d"
    assert call.params["sep"] == " "


def test_parse_jump_coordinates():
    call = parse_command("jump(x=960, y=540)")
    assert call.name == "jump"
    assert call.params == {"x": 960, "y": 540}


def test_jump_requires_coordinates():
    with pytest.raises(CommandError):
        parse_command("jump()")
    with pytest.raises(CommandError):
        parse_command("jump(x=100)")


def test_jump_rejects_out_of_range_coordinates():
    with pytest.raises(CommandError):
        parse_command("jump(x=40000, y=0)")
    with pytest.raises(CommandError):
        parse_command("jump(x=0, y=-40000)")


def test_jump_accepts_secondary_monitor_coordinates():
    # Secondary monitor to the left of the primary: negative coordinates.
    call = parse_command("jump(x=-1920, y=1080)")
    assert call.params == {"x": -1920, "y": 1080}


def test_parse_write_custom_separator():
    call = parse_command('write(value="oui, non, peut-être", sep=",")')
    assert call.params["value"] == "oui, non, peut-être"
    assert call.params["sep"] == ","


def test_write_requires_value():
    with pytest.raises(CommandError):
        parse_command("write()")
    with pytest.raises(CommandError):
        parse_command('write(sep=",")')
