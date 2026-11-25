"""Application context shared by the control window and the background services."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from joyflow.config import AppConfig
from joyflow.domain.profile import GamepadMapping
from joyflow.inputs.desktop import DesktopInput
from joyflow.inputs.gamepad import GamepadReader
from joyflow.paths import ensure_directory
from joyflow.services.app_exit import AppExitManager
from joyflow.services.controller_service import ControllerService
from joyflow.services.database import Database
from joyflow.services.profile_store import ProfileStore
from joyflow.services.settings_store import SettingsStore
from joyflow.ui.overlay import ModeOverlay


@dataclass
class AppContext:
    config: AppConfig
    settings_store: SettingsStore
    profiles: ProfileStore
    database: Database
    controller: ControllerService
    overlay: ModeOverlay
    app_exit: AppExitManager
    started_at: float = field(default_factory=time.time)


def build_context(
    config: AppConfig | None = None,
    *,
    gamepad_factory: Callable[[GamepadMapping], GamepadReader] | None = None,
    desktop_factory: Callable[[], DesktopInput] | None = None,
    enable_global_hotkeys: bool = True,
) -> AppContext:
    """Wire stores, database and controller without starting background work."""
    config = config or AppConfig.load()
    data_dir = ensure_directory(config.data_dir)

    settings_store = SettingsStore(data_dir / "settings.toml")
    settings_store.load()

    profiles = ProfileStore(data_dir)
    profiles.ensure_defaults()

    database = Database(data_dir / "joyflow.db")
    app_exit = AppExitManager()
    controller = ControllerService(
        config,
        settings_store,
        profiles,
        database,
        gamepad_factory=gamepad_factory,
        desktop_factory=desktop_factory,
        enable_global_hotkeys=enable_global_hotkeys,
        app_exit=app_exit,
    )
    return AppContext(
        config=config,
        settings_store=settings_store,
        profiles=profiles,
        database=database,
        controller=controller,
        overlay=ModeOverlay(lambda: settings_store.get(), lambda: controller.status()),
        app_exit=app_exit,
    )
