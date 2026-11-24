"""Minimal CustomTkinter fallback when the embedded webview is unavailable.

The API keeps running so the user can open the web UI in a normal browser.
"""

from __future__ import annotations

import logging
import webbrowser

LOGGER = logging.getLogger("joyflow.fallback")


def show_fallback_window(url: str, message: str) -> None:
    """Show a native error window with a 'open in browser' action."""
    try:
        import customtkinter as ctk

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("green")
        root = ctk.CTk()
        root.title("Joyflow - mode de secours")
        root.geometry("560x260")
        root.resizable(False, False)

        frame = ctk.CTkFrame(root, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=16, pady=16)

        title = ctk.CTkLabel(
            frame,
            text="La fenêtre intégrée n'a pas pu démarrer",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        title.pack(pady=(10, 6), padx=12, anchor="w")

        text = ctk.CTkLabel(
            frame,
            text=f"{message}\n\nL'interface reste accessible dans ton navigateur :\n{url}",
            justify="left",
            wraplength=500,
        )
        text.pack(pady=6, padx=12, anchor="w")

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(pady=12)

        def open_browser() -> None:
            webbrowser.open(url)

        ctk.CTkButton(buttons, text="Ouvrir dans le navigateur", command=open_browser, width=220).pack(
            side="left", padx=6
        )
        ctk.CTkButton(
            buttons,
            text="Quitter",
            command=root.destroy,
            width=120,
            fg_color="#39404f",
            hover_color="#4a5263",
        ).pack(side="left", padx=6)

        root.mainloop()
    except Exception:  # noqa: BLE001 - last-resort fallback
        LOGGER.exception("Unable to show the native fallback window")
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unable to open the browser")
