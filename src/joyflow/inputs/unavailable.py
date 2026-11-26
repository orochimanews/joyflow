"""Desktop backend used when pynput cannot start (headless / locked session)."""

from __future__ import annotations


class UnavailableDesktop:
    """Every call raises a clear error; the UI reports Joy as unavailable."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def _fail(self) -> None:
        raise RuntimeError(f"Contrôle du bureau indisponible : {self.reason}")

    def move_relative(self, dx: int, dy: int) -> None:
        self._fail()

    def move_absolute(self, x: int, y: int) -> None:
        self._fail()

    def screen_size(self) -> tuple[int, int]:
        self._fail()

    def mouse_position(self) -> tuple[int, int]:
        self._fail()

    def click(self, button: str, count: int, interval_ms: int) -> None:
        self._fail()

    def press(self, button: str) -> None:
        self._fail()

    def release(self, button: str) -> None:
        self._fail()

    def scroll(self, steps: int) -> None:
        self._fail()

    def hotkey(self, keys: str) -> None:
        self._fail()

    def key_down(self, key: str) -> None:
        self._fail()

    def key_up(self, key: str) -> None:
        self._fail()

    def type_text(self, text: str) -> None:
        self._fail()

    def media_key(self, key: str) -> None:
        self._fail()

    def open_target(self, target: str) -> None:
        self._fail()

    def open_root_url(self) -> None:
        self._fail()

    def open_console(self, shell: str) -> None:
        self._fail()
