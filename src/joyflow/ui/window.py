"""Small CustomTkinter main window.

The window is a control panel, not a settings UI: a Joy on/off switch, the
current mode, the gamepad state and a quit button. Every real setting lives
in ``data/*.toml`` and is edited by hand (``refresh()`` reloads it live).
Overlays (mode square, macro picker, virtual keyboard) are independent of
this window and keep their own Tk threads.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from joyflow.paths import project_root
from joyflow.ui.winstyles import toplevel_hwnd

if TYPE_CHECKING:
    from joyflow.services.context import AppContext

LOGGER = logging.getLogger("joyflow.window")

_POLL_MS = 500  # status refresh period; the controller status is cheap
_MOUSE_POLL_MS = 100  # fast period used to follow the mouse position
_TOPMOST_MS = 200  # duration of the -topmost boost used to grab the foreground


def app_icon_path() -> str | None:
    """Return the Windows .ico usable by Tk (PNG is not accepted)."""
    candidate = project_root() / "assets" / "icon.ico"
    return str(candidate) if candidate.exists() else None


class JoyflowWindow:
    """Compact control window; ``run()`` blocks until the user closes it."""

    def __init__(self, context: AppContext) -> None:
        self._context = context
        self._closing = False
        self._updating_switch = False

    # -- lifecycle -----------------------------------------------------
    def run(self) -> None:
        """Open the window and block until it is closed."""
        import customtkinter as ctk

        settings = self._context.settings_store.get()
        ctk.set_appearance_mode(settings.ui.theme)
        ctk.set_default_color_theme("green")

        root = ctk.CTk()
        self._root = root
        root.title("Joyflow")
        root.geometry("380x310")
        root.minsize(340, 270)
        root.resizable(True, True)
        icon = app_icon_path()
        if icon:
            try:
                root.iconbitmap(icon)
            except Exception:  # noqa: BLE001 - cosmetic only
                LOGGER.debug("Unable to set the window icon", exc_info=True)
        root.protocol("WM_DELETE_WINDOW", self._request_close)

        # The mode square attaches to this window: owned, it never appears as
        # its own program in the taskbar, Alt-Tab or the Win+Tab task view.
        try:
            self._context.overlay.attach_owner(toplevel_hwnd(root))
        except Exception:  # noqa: BLE001 - cosmetic only
            LOGGER.debug("Unable to attach the overlay to the main window", exc_info=True)

        base_font = ctk.CTkFont(size=settings.ui.font_size)
        title_font = ctk.CTkFont(size=settings.ui.font_size + 5, weight="bold")

        frame = ctk.CTkFrame(root, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(header, text="Joyflow", font=title_font).pack(side="left")
        self._profile_label = ctk.CTkLabel(
            header,
            text="",
            font=base_font,
            text_color="#8a93a5",
        )
        self._profile_label.pack(side="right")

        self._joy_switch = ctk.CTkSwitch(
            frame,
            text="Contrôle Joy",
            font=base_font,
            command=self._on_toggle_joy,
        )
        self._joy_switch.pack(anchor="w", padx=14, pady=(8, 4))

        rows = ctk.CTkFrame(frame, fg_color="transparent")
        rows.pack(fill="x", padx=14, pady=(8, 4))

        ctk.CTkLabel(rows, text="Mode", font=base_font, text_color="#8a93a5").grid(
            row=0, column=0, sticky="w", pady=2
        )
        self._mode_label = ctk.CTkLabel(
            rows, text="—", font=base_font, text_color="#e7ecf3"
        )
        self._mode_label.grid(row=0, column=1, sticky="w", padx=(16, 0), pady=2)

        ctk.CTkLabel(rows, text="Manette", font=base_font, text_color="#8a93a5").grid(
            row=1, column=0, sticky="w", pady=2
        )
        self._gamepad_label = ctk.CTkLabel(
            rows, text="—", font=base_font, text_color="#e7ecf3"
        )
        self._gamepad_label.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=2)

        self._warning_label = ctk.CTkLabel(
            frame,
            text="",
            font=ctk.CTkFont(size=max(10, settings.ui.font_size - 2)),
            text_color="#e0a63f",
            wraplength=330,
            justify="left",
            anchor="w",
        )
        self._warning_label.pack(fill="x", padx=14, pady=(2, 4))

        # Small single row: a checkbox plus the live mouse position (x, y).
        small_font = ctk.CTkFont(size=max(10, settings.ui.font_size - 2))
        mouse_row = ctk.CTkFrame(frame, fg_color="transparent")
        mouse_row.pack(fill="x", padx=14, pady=(0, 2))
        self._mouse_position_var = ctk.BooleanVar(value=False)
        self._mouse_position_check = ctk.CTkCheckBox(
            mouse_row,
            text="Position souris",
            variable=self._mouse_position_var,
            font=small_font,
            command=self._on_toggle_mouse_position,
        )
        self._mouse_position_check.pack(side="left")
        self._mouse_position_label = ctk.CTkLabel(
            mouse_row,
            text="",
            font=small_font,
            text_color="#8a93a5",
            anchor="w",
        )
        self._mouse_position_label.pack(side="left", padx=(8, 0))

        quit_button = ctk.CTkButton(
            frame,
            text="Quitter",
            command=self._request_close,
            width=120,
            fg_color="#39404f",
            hover_color="#4a5263",
        )
        quit_button.pack(anchor="e", padx=14, pady=(4, 12))

        # The GUI loop is up: runtime overlays (macro picker, virtual
        # keyboard) may now open, replacing the former ``webview.start`` hook.
        root.after(50, self._mark_ready)
        self._refresh_status()
        self._schedule_poll()
        LOGGER.info("Opening the main window")
        root.mainloop()
        self._root = None

    # -- callbacks -----------------------------------------------------
    def _mark_ready(self) -> None:
        controller = self._context.controller
        controller.macro_picker.mark_loop_running()
        controller.keyboard_overlay.mark_loop_running()
        controller.words_overlay.mark_loop_running()
        controller.window_control.set_visible(True)

    def _on_toggle_joy(self) -> None:
        if self._updating_switch:
            return
        controller = self._context.controller
        controller.set_joy(not controller.status()["joy_enabled"])

    def _on_toggle_mouse_position(self) -> None:
        if self._mouse_position_var.get():
            self._schedule_mouse_poll()
        else:
            self._mouse_position_label.configure(text="")

    def _schedule_mouse_poll(self) -> None:
        if self._closing or self._root is None:
            return
        self._root.after(_MOUSE_POLL_MS, self._poll_mouse_position)

    def _poll_mouse_position(self) -> None:
        """Update the x,y label while the checkbox is ticked."""
        if self._closing or self._root is None:
            return
        if not self._mouse_position_var.get():
            return
        position = self._context.controller.mouse_position()
        if position is None:
            self._mouse_position_label.configure(text="indisponible")
        else:
            self._mouse_position_label.configure(text=f"{position[0]}, {position[1]}")
        self._schedule_mouse_poll()

    def _request_close(self) -> None:
        self._closing = True
        if self._root is not None:
            self._root.destroy()

    # -- status polling --------------------------------------------------
    def _schedule_poll(self) -> None:
        if self._closing or self._root is None:
            return
        self._root.after(_POLL_MS, self._poll)

    def _poll(self) -> None:
        if self._closing or self._root is None:
            return
        try:
            self._refresh_status()
            self._apply_window_requests()
        except Exception:  # noqa: BLE001 - a failed refresh must not kill the loop
            LOGGER.exception("Status refresh failed")
        self._schedule_poll()

    def _apply_window_requests(self) -> None:
        """Apply ``window()`` commands queued by the executor thread."""
        control = self._context.controller.window_control
        if self._root is not None:
            # Restoring from the taskbar bypasses this method: re-derive the
            # visibility from the real Tk state so "toggle" stays in sync.
            control.set_visible(self._root.state() in ("normal", "zoomed"))
        for action in control.drain():
            if self._closing or self._root is None:
                return
            if action == "hide":
                # iconify() keeps the taskbar button clickable; withdraw()
                # would remove it entirely and lose the way back.
                self._root.iconify()
                control.set_visible(False)
            elif action == "show":
                self._root.deiconify()
                self._root.lift()
                self._bring_to_front()
                control.set_visible(True)

    def _bring_to_front(self) -> None:
        """Actually raise the window above the foreground application.

        Windows only lets the foreground process give itself focus, so a plain
        ``lift()`` from a background process redraws the window but leaves it
        behind the active one. Flipping ``-topmost`` on for a short moment
        bypasses that restriction, then the attribute is restored so the
        window behaves like a normal window again.
        """
        if self._root is None:
            return
        self._root.attributes("-topmost", True)
        self._root.focus_force()
        self._root.after(
            _TOPMOST_MS,
            self._clear_topmost,
        )

    def _clear_topmost(self) -> None:
        if self._closing or self._root is None:
            return
        try:
            self._root.attributes("-topmost", False)
        except Exception:  # noqa: BLE001 - the window may be closing
            LOGGER.debug("Unable to clear the topmost attribute", exc_info=True)

    def _refresh_status(self) -> None:
        status = self._context.controller.status()
        joy_enabled = bool(status["joy_enabled"])

        self._updating_switch = True
        try:
            if joy_enabled:
                self._joy_switch.select()
            else:
                self._joy_switch.deselect()
        finally:
            self._updating_switch = False

        mode = status["mode"] or "—"
        self._mode_label.configure(
            text=mode,
            text_color="#e7ecf3" if joy_enabled else "#8a93a5",
        )
        gamepad = status["gamepad"]
        connected = bool(gamepad.get("connected"))
        self._gamepad_label.configure(
            text=str(gamepad.get("name") or "—"),
            text_color="#54d66a" if connected else "#e06a5a",
        )
        self._profile_label.configure(text=status["profile"] or "—")

        warnings = list(status.get("config_warnings") or [])
        errors = list(status.get("config_errors") or [])
        warning = errors[0] if errors else (warnings[0] if warnings else "")
        self._warning_label.configure(text=warning)


def run_window(context: AppContext) -> None:
    """Open the main window (blocking until the user closes it)."""
    JoyflowWindow(context).run()
