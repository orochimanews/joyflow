"""Canonical gamepad input names and friendly aliases.

The whole application speaks a single vocabulary, independent from SDL button
indices. Profiles map raw device indices to these names in ``gamepad.toml``.
"""

from __future__ import annotations

# Digital buttons exposed by a typical gamepad.
BUTTON_NAMES: tuple[str, ...] = (
    "a",
    "b",
    "x",
    "y",
    "lb",
    "rb",
    "l3",
    "r3",
    "dpad_up",
    "dpad_down",
    "dpad_left",
    "dpad_right",
    "back",
    "start",
    "guide",
    "share",
)

# Analog axes. Triggers are analog but can also be used as buttons through a
# threshold (the engine synthesises press/release edges).
AXIS_NAMES: tuple[str, ...] = (
    "left_stick",
    "right_stick",
    "lt",
    "rt",
)

TRIGGER_AXES: frozenset[str] = frozenset({"lt", "rt"})
STICK_AXES: frozenset[str] = frozenset({"left_stick", "right_stick"})

INPUT_NAMES: tuple[str, ...] = BUTTON_NAMES + AXIS_NAMES

ALIASES: dict[str, str] = {
    # PlayStation style face buttons
    "cross": "a",
    "circle": "b",
    "square": "x",
    "triangle": "y",
    # Shoulder / trigger aliases
    "l1": "lb",
    "r1": "rb",
    "l2": "lt",
    "r2": "rt",
    "left_bumper": "lb",
    "right_bumper": "rb",
    "left_shoulder": "lb",
    "right_shoulder": "rb",
    "left_trigger": "lt",
    "right_trigger": "rt",
    # Stick clicks
    "left_stick_button": "l3",
    "right_stick_button": "r3",
    "l3_click": "l3",
    "r3_click": "r3",
    # D-pad variants
    "dpad-up": "dpad_up",
    "dpad-down": "dpad_down",
    "dpad-left": "dpad_left",
    "dpad-right": "dpad_right",
    "up": "dpad_up",
    "down": "dpad_down",
    "left": "dpad_left",
    "right": "dpad_right",
    # Menu buttons
    "select": "back",
    "options": "start",
    "home": "guide",
    "xbox": "guide",
    "ps": "guide",
    # SDL names the Xbox Series Share button "misc1" in its gamecontroller map
    "misc1": "share",
}

ALIASES.update({name: name for name in INPUT_NAMES})


def normalize_input(raw: str) -> str:
    """Normalise a user-provided input name or raise ``KeyError``."""
    key = str(raw).strip().lower()
    try:
        return ALIASES[key]
    except KeyError as exc:
        raise KeyError(raw) from exc


def is_button(name: str) -> bool:
    return name in BUTTON_NAMES or name in TRIGGER_AXES


def is_axis(name: str) -> bool:
    return name in AXIS_NAMES


def is_stick(name: str) -> bool:
    return name in STICK_AXES


def is_trigger(name: str) -> bool:
    return name in TRIGGER_AXES
