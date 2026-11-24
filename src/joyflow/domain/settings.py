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


class HotkeySettings(BaseModel):
    toggle_joy: str = "<ctrl>+<alt>+j"

    @field_validator("toggle_joy")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class Settings(BaseModel):
    ui: UISettings = Field(default_factory=UISettings)
    app: AppSettings = Field(default_factory=AppSettings)
    hotkeys: HotkeySettings = Field(default_factory=HotkeySettings)

    @field_validator("app")
    @classmethod
    def _valid_profile_name(cls, value: AppSettings) -> AppSettings:
        import re

        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", value.profile):
            raise ValueError("app.profile must match [a-zA-Z0-9_-]{1,32}")
        return value
