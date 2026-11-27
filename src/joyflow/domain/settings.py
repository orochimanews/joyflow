"""User settings model (data/settings.toml).

Only settings that are actually wired to behaviour live here. The app
rewrites this file on a profile switch; edit it by hand while the app is
stopped, then run the ``refresh()`` command (or restart) to apply changes.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

# Screen placement presets of the overlay panels (keyboard, macro picker);
# the custom x/y offsets from data/settings.toml override them axis by axis.
PanelPosition = Literal["center", "bottom", "top", "left", "right"]


class PanelPlacementSettings(BaseModel):
    """Screen placement shared by the overlay panels.

    ``position`` is the named preset; when ``x``/``y`` are set they are real
    pixel offsets measured from the LEFT screen edge and the TOP edge (they
    override the preset for that axis — leave them out to keep the preset).
    ``center_cursor`` moves the pointer to the middle of the panel when it
    shows, so the gamepad cursor starts centered.
    """

    position: PanelPosition = "center"
    x: int | None = Field(default=None, ge=0, le=10000)
    y: int | None = Field(default=None, ge=0, le=10000)
    center_cursor: bool = True


class UISettings(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    font_size: int = Field(default=15, ge=13, le=20)


class AppSettings(BaseModel):
    profile: str = "afirst"
    joy_on_start: bool = True


class CursorSettings(BaseModel):
    """Cursor behaviour applied on top of the profile ``move()`` actions."""

    # Multiplier applied to every move() speed (1.0 = use the profile value).
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    # Horizontal/vertical travel ratio (1.0 = symmetric, 1.5 = 1.5x wider).
    x_ratio: float = Field(default=1.0, ge=0.25, le=4.0)


class HotkeySettings(BaseModel):
    toggle_joy: str = "<ctrl>+<alt>+j"

    @field_validator("toggle_joy")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class OverlaySettings(BaseModel):
    """Small mode indicator square near the bottom-right corner."""

    enabled: bool = True
    # Square side in px and distance to the right/bottom screen edges.
    size: int = Field(default=20, ge=12, le=160)
    margin_x: int = Field(default=16, ge=0, le=2000)
    margin_y: int = Field(default=64, ge=0, le=2000)
    # Whole-window transparency in percent (100 = fully opaque).
    opacity: int = Field(default=100, ge=20, le=100)
    # Vertical gradient: top stop -> bottom stop (Xbox-style green by default).
    background: str = Field(default="#1dbf3b", pattern="^#[0-9a-fA-F]{6}$")
    background_to: str = Field(default="#0a5a14", pattern="^#[0-9a-fA-F]{6}$")
    text_color: str = Field(default="#ffffff", pattern="^#[0-9a-fA-F]{6}$")
    # Optional custom text per mode; an empty value keeps the first letter.
    labels: dict[str, str] = Field(default_factory=dict)

    @field_validator("labels")
    @classmethod
    def _clean_labels(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for mode, text in value.items():
            name = str(mode).strip()
            if not name or len(name) > 32:
                raise ValueError("overlay.labels keys must be 1-32 characters")
            cleaned[name] = str(text).strip()[:8]
        return cleaned


class MacroPickerSettings(PanelPlacementSettings):
    """Layout and placement of the macro picker panel (``macro()`` command)."""

    # Block size and spacing in px; blocks flow on rows capped at ``columns``.
    block_width: int = Field(default=110, ge=60, le=320)
    block_height: int = Field(default=32, ge=24, le=96)
    gap: int = Field(default=10, ge=0, le=48)
    columns: int = Field(default=10, ge=1, le=14)
    # Font size (Tk points) of the block labels.
    font_size: int = Field(default=10, ge=7, le=20)


class WordsSettings(PanelPlacementSettings):
    """Layout and placement of the words panel (``words()`` command).

    ``enabled = false`` makes the ``words()`` command a no-op that is logged.
    Blocks flow on rows capped at ``columns``; ``block_width``/``block_height``
    size one word block, ``font_size`` is the label size (Tk points).
    """

    enabled: bool = True
    # Blocks are wide by default: they hold whole phrases.
    block_width: int = Field(default=260, ge=60, le=480)
    block_height: int = Field(default=36, ge=24, le=96)
    gap: int = Field(default=12, ge=0, le=48)
    columns: int = Field(default=4, ge=1, le=14)
    font_size: int = Field(default=10, ge=7, le=20)


class KeyboardSettings(PanelPlacementSettings):
    """Placement of the virtual keyboard panel.

    These are the defaults of the ``keyboard()`` command: a ``position``
    given in the command wins, otherwise the panel uses the placement from
    ``[keyboard]`` in ``data/settings.toml``. ``bottom`` keeps the panel "un
    peu en bas de l'écran" (above the taskbar) unless ``x``/``y`` say
    otherwise.
    """

    position: PanelPosition = "bottom"


class TobiiSettings(BaseModel):
    """Tobii Eye Tracker settings used by ``tobii()`` and ``tobii_coords()``."""

    enabled: bool = True
    timeout_ms: int = Field(default=200, ge=20, le=2000)
    clamp: bool = True
    offset_x: int = Field(default=0, ge=-500, le=500)
    offset_y: int = Field(default=0, ge=-500, le=500)
    dll_path: str = ""

    @field_validator("dll_path")
    @classmethod
    def _strip_dll_path(cls, value: str) -> str:
        return value.strip()


class Settings(BaseModel):
    ui: UISettings = Field(default_factory=UISettings)
    app: AppSettings = Field(default_factory=AppSettings)
    cursor: CursorSettings = Field(default_factory=CursorSettings)
    hotkeys: HotkeySettings = Field(default_factory=HotkeySettings)
    overlay: OverlaySettings = Field(default_factory=OverlaySettings)
    macro_picker: MacroPickerSettings = Field(default_factory=MacroPickerSettings)
    words: WordsSettings = Field(default_factory=WordsSettings)
    keyboard: KeyboardSettings = Field(default_factory=KeyboardSettings)
    tobii: TobiiSettings = Field(default_factory=TobiiSettings)

    @field_validator("app")
    @classmethod
    def _valid_profile_name(cls, value: AppSettings) -> AppSettings:
        import re

        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", value.profile):
            raise ValueError("app.profile must match [a-zA-Z0-9_-]{1,32}")
        return value
