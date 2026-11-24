"""Pywebview desktop window."""

from __future__ import annotations

import logging

from joyflow.paths import project_root

LOGGER = logging.getLogger("joyflow.window")


def app_icon_path() -> str | None:
    """Return the Windows .ico used by the window (PNG is not accepted)."""
    candidate = project_root() / "assets" / "icon.ico"
    return str(candidate) if candidate.exists() else None


def run_window(url: str, *, debug: bool = False) -> None:
    """Open the main window (blocking until the user closes it)."""
    import webview

    LOGGER.info("Opening desktop window at %s", url)
    webview.create_window(
        "Joyflow",
        url,
        width=1180,
        height=820,
        min_size=(880, 600),
        background_color="#12151c",
        text_select=False,
        zoomable=True,
    )
    icon = app_icon_path()
    webview.start(
        debug=debug,
        private_mode=False,
        icon=icon,
    )
