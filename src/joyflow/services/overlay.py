"""Macro picker overlay service.

The picker is a compact Tk canvas panel (``ui/macro_overlay.py``): slightly
transparent, centered on the screen, drawn with the macros of the active
profile. The real mouse cursor is centered first, the user aims with the
stick and clicks a block: the panel closes and the macro runs. The ✕ corner,
Escape or clicking outside the panel cancels.

The panel is only created when the app runtime is ready (desktop mode,
flagged by ``ui.window``); headless runs report "unavailable" instead. The
Tk dependency is injected through a factory so the session logic
stays testable.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from joyflow.domain.profile import MacroDef
from joyflow.domain.settings import MacroPickerSettings, Settings

LOGGER = logging.getLogger("joyflow.overlay")

OverlayFactory = Callable[["OverlayRequest"], Any]


class OverlayWindow(Protocol):
    """Anything the picker can dismiss: today the Tk panel, thread-safe."""

    def close(self) -> None: ...


@dataclass(frozen=True)
class OverlayRequest:
    """Everything the overlay needs to draw and report the user's choice.

    ``on_pick`` receives the chosen macro *name*, ``on_cancel`` nothing; both
    are already wired back into the picker session (see ``MacroPicker.open``).
    """

    macros: tuple[MacroDef, ...]
    profile: str
    on_pick: Callable[[str], None]
    on_cancel: Callable[[], None]
    layout: MacroPickerSettings | None = None


@dataclass(frozen=True)
class _Session:
    macros: tuple[MacroDef, ...]
    profile: str
    on_pick: Callable[[MacroDef], None]
    on_cancel: Callable[[], None]


class MacroPicker:
    """Thread-safe controller of the macro picker overlay panel.

    ``open`` is called by the executor worker thread, ``select``/``cancel``
    come from the panel callbacks (Tk thread); every path goes through the
    same lock and drops the session before dismissing the window.
    """

    def __init__(
        self,
        *,
        window_factory: OverlayFactory | None = None,
        settings_provider: Callable[[], Settings] | None = None,
    ) -> None:
        self._window_factory = window_factory or self._tk_overlay_factory
        self._settings_provider = settings_provider
        self._lock = threading.RLock()
        self._session: _Session | None = None
        self._window: Any | None = None
        self._runtime_ready = threading.Event()

    # -- wiring --------------------------------------------------------
    def mark_loop_running(self) -> None:
        """Flag the app runtime as ready (called once, from ``ui.window``)."""
        self._runtime_ready.set()

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._session is not None

    # -- lifecycle -----------------------------------------------------
    def open(
        self,
        macros: tuple[MacroDef, ...],
        profile: str,
        *,
        on_pick: Callable[[MacroDef], None],
        on_cancel: Callable[[], None],
    ) -> bool:
        """Show the picker; returns False when already open or unavailable.

        Re-opening an open picker is refused: the toggle lives in
        ``ControllerService.show_macro_picker`` (second press cancels).
        """
        with self._lock:
            if self._session is not None:
                LOGGER.debug("Macro picker is already open")
                return False
            if not self._runtime_ready.is_set():
                return False
            self._session = _Session(
                macros=tuple(macros),
                profile=profile,
                on_pick=on_pick,
                on_cancel=on_cancel,
            )
            request = OverlayRequest(
                macros=self._session.macros,
                profile=self._session.profile,
                on_pick=self.select,
                on_cancel=self.cancel,
                # Current layout at open time: settings saved in the UI apply
                # to the next ``macro()`` without any live-update plumbing.
                layout=(
                    self._settings_provider().macro_picker
                    if self._settings_provider is not None
                    else None
                ),
            )
            try:
                self._window = self._window_factory(request)
                starter = getattr(self._window, "start", None)
                if callable(starter):
                    # Real overlays build on their own thread (Tk); fakes
                    # without ``start`` skip this. The factory only builds.
                    starter()
            except Exception:  # noqa: BLE001 - never break the action chain
                LOGGER.exception("Unable to open the macro picker panel")
                self._session = None
                self._window = None
                return False
        return True

    def close(self) -> None:
        """Drop any active session without callbacks (shutdown path)."""
        _, window = self._take_session()
        self._dismiss(window)

    # -- user selection ------------------------------------------------
    def select(self, name: str) -> bool:
        """Pick a macro by name: close the panel then run it."""
        with self._lock:
            session = self._session
            if session is None:
                return False
            macro = next((item for item in session.macros if item.name == name), None)
            if macro is None:
                return False
            window = self._window
            self._session = None
            self._window = None
            on_pick = session.on_pick
        self._dismiss(window)
        self._run_callback("pick", on_pick, macro)
        return True

    def cancel(self) -> bool:
        """Close the panel without running anything."""
        session, window = self._take_session()
        if session is None:
            return False
        self._dismiss(window)
        self._run_callback("cancel", session.on_cancel)
        return True

    # -- internals -----------------------------------------------------
    def _take_session(self) -> tuple[_Session | None, Any | None]:
        with self._lock:
            session = self._session
            window = self._window
            self._session = None
            self._window = None
            return session, window

    def _dismiss(self, window: Any | None) -> None:
        if window is None:
            return
        try:
            window.close()
        except Exception:  # noqa: BLE001 - the session is already closed
            LOGGER.exception("Unable to dismiss the macro picker panel")

    @staticmethod
    def _run_callback(kind: str, callback: Callable[..., Any], *args: Any) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:  # noqa: BLE001 - callbacks only log/submit
            LOGGER.exception("Macro picker %s callback failed", kind)

    def _tk_overlay_factory(self, request: OverlayRequest) -> Any:
        """Default overlay: the compact Tk canvas panel (imported lazily)."""
        from joyflow.ui.macro_overlay import MacroOverlayPanel

        return MacroOverlayPanel(
            request.macros,
            request.profile,
            on_pick=request.on_pick,
            on_cancel=request.on_cancel,
            layout=request.layout,
        )


__all__ = ["MacroPicker", "OverlayFactory", "OverlayRequest", "OverlayWindow"]
