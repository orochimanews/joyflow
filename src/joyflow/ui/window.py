"""Pywebview desktop window."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from joyflow.paths import project_root

if TYPE_CHECKING:
    from joyflow.services.keyboard import KeyboardOverlay
    from joyflow.services.overlay import MacroPicker

LOGGER = logging.getLogger("joyflow.window")


def app_icon_path() -> str | None:
    """Return the Windows .ico used by the window (PNG is not accepted)."""
    candidate = project_root() / "assets" / "icon.ico"
    return str(candidate) if candidate.exists() else None


def run_window(
    url: str,
    *,
    debug: bool = False,
    picker: MacroPicker | None = None,
    keyboard: KeyboardOverlay | None = None,
) -> None:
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

    def _on_loop_ready() -> None:
        # The GUI loop is up: runtime overlays (macro picker, virtual
        # keyboard) may now open.
        if picker is not None:
            picker.mark_loop_running()
        if keyboard is not None:
            keyboard.mark_loop_running()

    webview.start(
        _on_loop_ready,
        debug=debug,
        private_mode=False,
        icon=icon,
    )
