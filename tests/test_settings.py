from __future__ import annotations

import tomllib

import pytest
from pydantic import ValidationError

from joyflow.domain.settings import Settings
from joyflow.services.settings_store import SettingsStore, deep_merge


def test_defaults_are_seeded_and_loaded(tmp_path):
    path = tmp_path / "settings.toml"
    store = SettingsStore(path)
    settings = store.load()
    assert path.exists()
    assert settings.ui.theme == "dark"
    assert settings.app.profile == "afirst"
    assert settings.hotkeys.toggle_joy == "<ctrl>+<alt>+j"
    assert "Joyflow" in path.read_text(encoding="utf-8")


def test_partial_update_preserves_other_values(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    store.update({"app": {"profile": "gaming", "joy_on_start": False}})
    updated = store.update({"ui": {"font_size": 18}})
    assert updated.app.profile == "gaming"
    assert updated.app.joy_on_start is False
    assert updated.ui.font_size == 18
    assert updated.ui.theme == "dark"

    raw = tomllib.loads((tmp_path / "settings.toml").read_text(encoding="utf-8"))
    assert raw["app"]["profile"] == "gaming"
    assert raw["ui"]["font_size"] == 18

    reloaded = SettingsStore(tmp_path / "settings.toml").load()
    assert reloaded.app.profile == "gaming"
    assert reloaded.ui.font_size == 18


def test_invalid_font_size_is_rejected(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    with pytest.raises(ValidationError):
        store.update({"ui": {"font_size": 99}})
    assert store.get().ui.font_size == 15


def test_empty_hotkey_is_allowed(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    store.update({"hotkeys": {"toggle_joy": ""}})
    assert store.get().hotkeys.toggle_joy == ""


def test_cursor_speed_persists_and_validates(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    assert store.get().cursor.speed == 1.0

    updated = store.update({"cursor": {"speed": 1.8}})
    assert updated.cursor.speed == 1.8
    reloaded = SettingsStore(tmp_path / "settings.toml").load()
    assert reloaded.cursor.speed == 1.8

    with pytest.raises(ValidationError):
        store.update({"cursor": {"speed": 10.0}})
    assert store.get().cursor.speed == 1.8


def test_cursor_x_ratio_persists_and_validates(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    assert store.get().cursor.x_ratio == 1.0

    updated = store.update({"cursor": {"x_ratio": 1.5}})
    assert updated.cursor.x_ratio == 1.5
    assert updated.cursor.speed == 1.0
    reloaded = SettingsStore(tmp_path / "settings.toml").load()
    assert reloaded.cursor.x_ratio == 1.5

    with pytest.raises(ValidationError):
        store.update({"cursor": {"x_ratio": 10.0}})
    assert store.get().cursor.x_ratio == 1.5


def test_macro_picker_layout_persists_and_validates(tmp_path):
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    assert store.get().macro_picker.block_width == 110

    updated = store.update({"macro_picker": {"block_width": 220, "columns": 6}})
    assert updated.macro_picker.block_width == 220
    assert updated.macro_picker.columns == 6
    assert updated.macro_picker.block_height == 32  # untouched default
    reloaded = SettingsStore(tmp_path / "settings.toml").load()
    assert reloaded.macro_picker.block_width == 220
    assert reloaded.macro_picker.columns == 6

    with pytest.raises(ValidationError):
        store.update({"macro_picker": {"columns": 99}})


def test_panel_placement_persists_and_validates(tmp_path):
    """position / x / y / center_cursor of [macro_picker] and [keyboard]."""
    store = SettingsStore(tmp_path / "settings.toml")
    store.load()
    # Defaults: macro picker centered, keyboard "un peu en bas de l'écran",
    # no custom offset (x/y unset = the named preset applies).
    assert store.get().macro_picker.position == "center"
    assert store.get().keyboard.position == "bottom"
    assert store.get().keyboard.x is None and store.get().keyboard.y is None
    assert store.get().keyboard.center_cursor is True

    updated = store.update(
        {
            "keyboard": {"position": "center", "x": 120, "y": 640, "center_cursor": False},
            "macro_picker": {"position": "left", "y": 90},
        }
    )
    assert updated.keyboard.position == "center"
    assert updated.keyboard.x == 120 and updated.keyboard.y == 640
    assert updated.keyboard.center_cursor is False
    assert updated.macro_picker.position == "left"
    assert updated.macro_picker.x is None  # untouched default
    reloaded = SettingsStore(tmp_path / "settings.toml").load()
    assert reloaded.keyboard.x == 120 and reloaded.keyboard.center_cursor is False
    # Unset x/y are not written as None into the file: the key can be
    # added by hand later (tomli_w cannot serialize None).
    raw = (tmp_path / "settings.toml").read_text(encoding="utf-8")
    assert "macro_picker" in raw and "x = None" not in raw and "y = None" not in raw

    with pytest.raises(ValidationError):
        store.update({"keyboard": {"position": "diagonal"}})
    with pytest.raises(ValidationError):
        store.update({"keyboard": {"x": -5}})
    with pytest.raises(ValidationError):
        store.update({"macro_picker": {"y": 20000}})


def test_invalid_toml_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text("this is not toml = [", encoding="utf-8")
    store = SettingsStore(path)
    settings = store.load()
    assert settings.ui.font_size == 15
    assert store.last_error


def test_deep_merge_does_not_replace_nested_tables():
    base = {"ui": {"theme": "dark", "font_size": 15}, "app": {"profile": "afirst"}}
    merged = deep_merge(base, {"ui": {"theme": "light"}})
    assert merged["ui"] == {"theme": "light", "font_size": 15}
    assert merged["app"]["profile"] == "afirst"


def test_settings_model_validates_profile_name():
    with pytest.raises(ValidationError):
        Settings.model_validate({"app": {"profile": "bad name!"}})
