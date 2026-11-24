from __future__ import annotations

from pathlib import Path

from joyflow.domain.buttons import INPUT_NAMES
from joyflow.domain.commands import COMMANDS
from joyflow.services.hotkeys import normalize_hotkey

ROOT = Path(__file__).resolve().parents[1]


def test_every_command_is_documented():
    text = (ROOT / "commands.md").read_text(encoding="utf-8")
    missing = [name for name in COMMANDS if f"`{name}`" not in text]
    assert not missing, f"Commandes absentes de commands.md : {missing}"


def test_every_gamepad_input_is_documented():
    text = (ROOT / "joypad.md").read_text(encoding="utf-8")
    missing = [name for name in INPUT_NAMES if f"`{name}`" not in text]
    assert not missing, f"Entrées absentes de joypad.md : {missing}"


def test_settings_documented_in_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "data/settings.toml" in readme
    assert "commands.md" in readme
    assert "joypad.md" in readme


def test_hotkey_normalisation_accepts_both_syntaxes():
    assert normalize_hotkey("ctrl+alt+j") == "<ctrl>+<alt>+j"
    assert normalize_hotkey("<ctrl>+<alt>+j") == "<ctrl>+<alt>+j"
    assert normalize_hotkey("win+shift+F5") == "<cmd>+<shift>+<f5>"
    assert normalize_hotkey("control+escape") == "<ctrl>+<esc>"
