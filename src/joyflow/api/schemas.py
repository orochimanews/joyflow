"""Pydantic request payloads for the local HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class JoyRequest(BaseModel):
    enabled: bool


class ModeRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class ProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    from_profile: str = Field(default="afirst", min_length=1, max_length=32)
    activate: bool = True


class UISettingsPatch(BaseModel):
    theme: Literal["dark", "light"] | None = None
    font_size: int | None = Field(default=None, ge=13, le=20)


class AppSettingsPatch(BaseModel):
    profile: str | None = Field(default=None, min_length=1, max_length=32)
    joy_on_start: bool | None = None


class HotkeyPatch(BaseModel):
    toggle_joy: str | None = Field(default=None, max_length=120)


class SettingsUpdateRequest(BaseModel):
    """Partial update: only provided keys are merged and saved."""

    ui: UISettingsPatch | None = None
    app: AppSettingsPatch | None = None
    hotkeys: HotkeyPatch | None = None


class OpenFileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=512)
