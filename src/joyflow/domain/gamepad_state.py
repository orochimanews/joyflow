"""Gamepad input snapshot shared by the reader and the engine."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GamepadState:
    """Normalised controller state for one poll."""

    buttons: frozenset[str] = field(default_factory=frozenset)
    axes: dict[str, float] = field(default_factory=dict)

    def vector(self, source: str) -> tuple[float, float]:
        """Return a normalised (x, y) vector for a stick or trigger source."""
        if source == "left_stick":
            return (self.axes.get("left_x", 0.0), self.axes.get("left_y", 0.0))
        if source == "right_stick":
            return (self.axes.get("right_x", 0.0), self.axes.get("right_y", 0.0))
        if source == "lt":
            return (0.0, self.axes.get("lt", 0.0))
        if source == "rt":
            return (0.0, self.axes.get("rt", 0.0))
        return (0.0, 0.0)


EMPTY_STATE = GamepadState()
