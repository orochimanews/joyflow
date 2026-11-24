"""User settings model (data/settings.toml).

Only settings that are actually wired to behaviour live here. The web UI
rewrites this file when the user saves; the TOML is still editable by hand
while the app is stopped.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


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


class Settings(BaseModel):
    ui: UISettings = Field(default_factory=UISettings)
    app: AppSettings = Field(default_factory=AppSettings)
    cursor: CursorSettings = Field(default_factory=CursorSettings)
    hotkeys: HotkeySettings = Field(default_factory=HotkeySettings)
    overlay: OverlaySettings = Field(default_factory=OverlaySettings)

    @field_validator("app")
    @classmethod
    def _valid_profile_name(cls, value: AppSettings) -> AppSettings:
        import re

        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", value.profile):
            raise ValueError("app.profile must match [a-zA-Z0-9_-]{1,32}")
        return value
