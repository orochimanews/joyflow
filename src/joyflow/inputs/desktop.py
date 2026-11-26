"""Desktop input abstraction.

Concrete implementation uses pynput on Windows. Tests inject a fake backend,
and another backend (e.g. SendInput) could replace it without touching the
engine.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from typing import Any, Protocol
from urllib.parse import urlsplit

LOGGER = logging.getLogger("joyflow.desktop")

MOUSE_BUTTONS = ("left", "middle", "right")

KEY_ALIASES = {
    "control": "ctrl",
    "ctrl": "ctrl",
    "win": "cmd",
    "windows": "cmd",
    "super": "cmd",
    "meta": "cmd",
    "escape": "esc",
    "return": "enter",
    "del": "delete",
    "pgup": "page_up",
    "pgdn": "page_down",
    "ins": "insert",
    "prtsc": "print_screen",
    "volume_up": "media_volume_up",
    "volume_down": "media_volume_down",
    "volume_mute": "media_volume_mute",
    "play_pause": "media_play_pause",
    "next_track": "media_next",
    "previous_track": "media_previous",
}

MEDIA_KEYS = {
    "play_pause": "media_play_pause",
    "next": "media_next",
    "previous": "media_previous",
    "mute": "media_volume_mute",
}

VOLUME_KEYS = {
    "up": "media_volume_up",
    "down": "media_volume_down",
    "mute": "media_volume_mute",
}


class DesktopInput(Protocol):
    def move_relative(self, dx: int, dy: int) -> None: ...

    def move_absolute(self, x: int, y: int) -> None: ...

    def screen_size(self) -> tuple[int, int]: ...

    def mouse_position(self) -> tuple[int, int]: ...

    def click(self, button: str, count: int, interval_ms: int) -> None: ...

    def press(self, button: str) -> None: ...

    def release(self, button: str) -> None: ...

    def scroll(self, steps: int) -> None: ...

    def hotkey(self, keys: str) -> None: ...

    def key_down(self, key: str) -> None: ...

    def key_up(self, key: str) -> None: ...

    def type_text(self, text: str) -> None: ...

    def media_key(self, key: str) -> None: ...

    def open_target(self, target: str) -> None: ...

    def open_root_url(self) -> None: ...

    def open_console(self, shell: str) -> None: ...


def root_url(url: str) -> str:
    """Reduce an URL to its site root: ``scheme://host/``.

    ``https://www.youtube.com/watch?v=x`` becomes ``https://www.youtube.com/``.
    A scheme-less value (``youtube.com/watch``) is assumed to be HTTPS.
    """
    text = url.strip()
    if "://" not in text:
        text = f"https://{text}"
    parts = urlsplit(text)
    if not parts.scheme or not parts.netloc or any(c.isspace() for c in parts.netloc):
        raise ValueError(f"URL illisible : {url!r}")
    return f"{parts.scheme}://{parts.netloc}/"


class PynputDesktop:
    """Windows desktop backend based on pynput (SendInput under the hood)."""

    def __init__(self) -> None:
        from pynput.keyboard import Controller as KeyboardController
        from pynput.mouse import Controller as MouseController

        self._mouse = MouseController()
        self._keyboard = KeyboardController()
        self._lock = threading.RLock()

    # -- mouse --------------------------------------------------------
    def move_relative(self, dx: int, dy: int) -> None:
        if dx == 0 and dy == 0:
            return
        with self._lock:
            self._mouse.move(int(dx), int(dy))

    def move_absolute(self, x: int, y: int) -> None:
        with self._lock:
            self._mouse.position = (int(x), int(y))

    def screen_size(self) -> tuple[int, int]:
        """Primary screen size in pixels (Windows GetSystemMetrics)."""
        if sys.platform == "win32":
            import ctypes

            user32 = ctypes.windll.user32
            return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        return (0, 0)

    def mouse_position(self) -> tuple[int, int]:
        """Current mouse position in screen pixels."""
        with self._lock:
            x, y = self._mouse.position
        return int(x), int(y)

    def click(self, button: str, count: int, interval_ms: int) -> None:
        from pynput.mouse import Button

        target = getattr(Button, button, Button.left)
        with self._lock:
            for index in range(max(1, count)):
                self._mouse.click(target)
                if index + 1 < count and interval_ms > 0:
                    time.sleep(interval_ms / 1000.0)

    def press(self, button: str) -> None:
        from pynput.mouse import Button

        with self._lock:
            self._mouse.press(getattr(Button, button, Button.left))

    def release(self, button: str) -> None:
        from pynput.mouse import Button

        with self._lock:
            self._mouse.release(getattr(Button, button, Button.left))

    def scroll(self, steps: int) -> None:
        if steps == 0:
            return
        with self._lock:
            self._mouse.scroll(0, int(steps))

    # -- keyboard -----------------------------------------------------
    def _resolve_key(self, token: str) -> Any:
        from pynput.keyboard import Key

        lowered = token.strip().lower()
        lowered = KEY_ALIASES.get(lowered, lowered)
        if len(lowered) == 1:
            return lowered
        key = getattr(Key, lowered, None)
        if key is None:
            raise ValueError(f"unknown key name '{token}'")
        return key

    def hotkey(self, keys: str) -> None:
        tokens = [token for token in keys.split("+") if token.strip()]
        if not tokens:
            raise ValueError("empty key combination")
        resolved = [self._resolve_key(token) for token in tokens]
        with self._lock:
            for key in resolved:
                self._keyboard.press(key)
            for key in reversed(resolved):
                self._keyboard.release(key)

    def key_down(self, key: str) -> None:
        with self._lock:
            self._keyboard.press(self._resolve_key(key))

    def key_up(self, key: str) -> None:
        with self._lock:
            self._keyboard.release(self._resolve_key(key))

    def type_text(self, text: str) -> None:
        with self._lock:
            self._keyboard.type(text)

    def media_key(self, key: str) -> None:
        with self._lock:
            self._keyboard.press(self._resolve_key(key))
            self._keyboard.release(self._resolve_key(key))

    # -- system -------------------------------------------------------
    def open_target(self, target: str) -> None:
        target = target.strip()
        if not target:
            raise ValueError("empty target")
        LOGGER.info("Opening target: %s", target)
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]  # noqa: S606
        elif target.startswith(("http://", "https://")):
            webbrowser.open(target)
        else:
            subprocess.Popen([target])  # noqa: S603

    def open_root_url(self) -> None:
        """Open the site root of the URL shown by the foreground browser."""
        root = root_url(self._foreground_url())
        LOGGER.info("Opening site root: %s", root)
        if sys.platform == "win32":
            os.startfile(root)  # type: ignore[attr-defined]  # noqa: S606
        else:
            webbrowser.open(root)

    def _foreground_url(self) -> str:
        """URL shown in the address bar of the foreground browser window.

        Read through UI Automation (Windows PowerShell): the browser exposes
        its address bar as an edit control whose value is the full URL. The
        first edit whose value looks like a URL wins, but an edit named like
        an address bar (any language) is preferred over a random page input.
        """
        if sys.platform != "win32":  # pragma: no cover - Windows-only feature
            raise ValueError("browser URL lookup requires Windows")
        import ctypes

        foreground = int(ctypes.windll.user32.GetForegroundWindow())
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes;"
            f"$root = [System.Windows.Automation.AutomationElement]::FromHandle({foreground});"
            "$cond = New-Object System.Windows.Automation.PropertyCondition("
            "[System.Windows.Automation.AutomationElement]::ControlTypeProperty,"
            "[System.Windows.Automation.ControlType]::Edit);"
            "$edits = @($root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond));"
            "$known = 'address|adresse|omnibox|url|recherche|search|barre';"
            "foreach ($pass in 1, 2) {"
            "  foreach ($e in $edits) {"
            "    $name = [string]$e.Current.Name;"
            "    if ($pass -eq 1 -and $name -notmatch $known) { continue }"
            "    try {"
            "      $p = $e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern);"
            "      $v = [string]$p.Current.Value;"
            "      if ($v -match '^[a-zA-Z][a-zA-Z0-9+.\\-]{1,31}://\\S+$') { Write-Output $v }"
            "    } catch {}"
            "  }"
            "}"
        )
        result = subprocess.run(  # noqa: S603
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for line in result.stdout.splitlines():
            url = line.strip()
            if url:
                return url
        raise ValueError(
            "Aucune adresse de site trouvée dans la fenêtre au premier plan."
        )

    def open_console(self, shell: str) -> None:
        folder = self._explorer_folder()
        command = ["powershell", "-NoLogo"] if shell == "powershell" else ["cmd"]
        LOGGER.info("Opening console (%s) in: %s", shell, folder)
        if sys.platform == "win32":
            # CREATE_NEW_CONSOLE gives the child its own window, hosted by the
            # default terminal application (Windows Terminal on Windows 11).
            subprocess.Popen(  # noqa: S603
                command, cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE
            )
        else:
            subprocess.Popen(command, cwd=folder)  # noqa: S603

    def _explorer_folder(self) -> str:
        """Path shown by the active Explorer window (or any Explorer window)."""
        if sys.platform != "win32":  # pragma: no cover - Windows-only feature
            raise ValueError("explorer folder lookup requires Windows")
        import ctypes

        foreground = int(ctypes.windll.user32.GetForegroundWindow())
        # Shell.Application COM gives every Explorer window path (LocationURL).
        # The one matching the foreground window wins; otherwise any window.
        # (Done through PowerShell: SHGetIDListFromWindow is not exported by
        # shell32 on every system and pywin32 is not a dependency.)
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
            "$shell = New-Object -ComObject Shell.Application;"
            "$windows = @($shell.Windows() | Where-Object { $_.FullName -like '*\\explorer.exe' });"
            "$match = @($windows | Where-Object { $_.HWND -eq " + str(foreground) + " });"
            "if (-not $match.Count) { $match = $windows };"
            "foreach ($w in $match) {"
            "  try { $u = New-Object System.Uri($w.LocationURL); if ($u.IsFile) { $u.LocalPath } } catch {}"
            "}"
        )
        result = subprocess.run(  # noqa: S603
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for line in result.stdout.splitlines():
            folder = line.strip()
            if folder:
                return folder
        raise ValueError("Aucun dossier réel ouvert dans l'Explorateur de fichiers.")


class FakeDesktop:
    """Recording backend used by tests and dry-run mode."""

    def __init__(self, screen: tuple[int, int] = (1920, 1080)) -> None:
        self.moves: list[tuple[int, int]] = []
        self.moves_absolute: list[tuple[int, int]] = []
        self.screen = screen
        self.position = (0, 0)
        self.clicks: list[tuple[str, int]] = []
        self.pressed: list[str] = []
        self.released: list[str] = []
        self.scrolls: list[int] = []
        self.hotkeys: list[str] = []
        self.keys_down: list[str] = []
        self.keys_up: list[str] = []
        self.texts: list[str] = []
        self.media: list[str] = []
        self.opened: list[str] = []
        self.consoles: list[str] = []
        self.opened_roots: list[str] = []
        # URL simulated for open_root_url() (as read in a browser address bar).
        self.foreground_url = ""

    def move_relative(self, dx: int, dy: int) -> None:
        self.moves.append((dx, dy))
        x, y = self.position
        self.position = (x + int(dx), y + int(dy))

    def move_absolute(self, x: int, y: int) -> None:
        self.moves_absolute.append((int(x), int(y)))
        self.position = (int(x), int(y))

    def screen_size(self) -> tuple[int, int]:
        return self.screen

    def mouse_position(self) -> tuple[int, int]:
        return self.position

    def click(self, button: str, count: int, interval_ms: int) -> None:
        self.clicks.append((button, count))

    def press(self, button: str) -> None:
        self.pressed.append(button)

    def release(self, button: str) -> None:
        self.released.append(button)

    def scroll(self, steps: int) -> None:
        self.scrolls.append(steps)

    def hotkey(self, keys: str) -> None:
        self.hotkeys.append(keys)

    def key_down(self, key: str) -> None:
        self.keys_down.append(key)

    def key_up(self, key: str) -> None:
        self.keys_up.append(key)

    def type_text(self, text: str) -> None:
        self.texts.append(text)

    def media_key(self, key: str) -> None:
        self.media.append(key)

    def open_target(self, target: str) -> None:
        self.opened.append(target)

    def open_console(self, shell: str) -> None:
        self.consoles.append(shell)

    def open_root_url(self) -> None:
        self.opened_roots.append(root_url(self.foreground_url))

    @property
    def cursor(self) -> tuple[int, int]:
        x = sum(dx for dx, _ in self.moves)
        y = sum(dy for _, dy in self.moves)
        return x, y
