"""Profile domain models: actions, modes and gamepad mapping.

Profiles are immutable descriptions built by ``services.profile_store`` from
user-editable TOML files. Validation problems are collected instead of raised
so a single typo never prevents the application from starting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from joyflow.domain.buttons import TRIGGER_AXES, is_stick
from joyflow.domain.commands import ANALOG_COMMANDS, CommandCall

TriggerKind = Literal["press", "release", "hold", "analog"]
TRIGGERS: tuple[TriggerKind, ...] = ("press", "release", "hold", "analog")

GLOBAL_MODE = "*"


@dataclass(frozen=True)
class ActionDef:
    name: str
    mode: str
    source: str
    trigger: TriggerKind
    commands: tuple[CommandCall, ...]
    raw_commands: tuple[str, ...]
    label: str = ""
    repeat_ms: int = 130
    enabled: bool = True
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def kind(self) -> str:
        return "analog" if self.trigger == "analog" else "button"

    @property
    def analog(self) -> bool:
        return self.trigger == "analog"


@dataclass(frozen=True)
class GamepadMapping:
    """Raw device indices mapped to canonical input names."""

    device_index: int = 0
    device_name: str = ""
    buttons: dict[str, int] = field(default_factory=lambda: {
        "a": 0,
        "b": 1,
        "x": 2,
        "y": 3,
        "lb": 4,
        "rb": 5,
        "back": 6,
        "start": 7,
        "guide": 8,
        "l3": 9,
        "r3": 10,
    })
    hat_index: int = 0
    axes: dict[str, int] = field(default_factory=lambda: {
        "left_x": 0,
        "left_y": 1,
        "right_x": 2,
        "right_y": 3,
        "lt": 4,
        "rt": 5,
    })
    invert_axes: frozenset[str] = frozenset()
    stick_deadzone: float = 0.16
    trigger_raw_min: float = -1.0
    trigger_threshold: float = 0.5


@dataclass(frozen=True)
class ProfileDef:
    name: str
    directory: str
    description: str = ""
    default_mode: str = "desktop"
    modes: tuple[str, ...] = ("desktop",)
    actions: tuple[ActionDef, ...] = ()
    mapping: GamepadMapping = field(default_factory=GamepadMapping)
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    fatal: bool = False

    def actions_for_mode(self, mode: str) -> list[ActionDef]:
        """Mode-specific actions plus global actions, deduplicated by name."""
        result: list[ActionDef] = []
        seen: set[str] = set()
        for action in self.actions:
            if not action.enabled or not action.commands or action.errors:
                continue
            if action.mode not in (mode, GLOBAL_MODE):
                continue
            if action.name in seen:
                continue
            seen.add(action.name)
            result.append(action)
        return result


def infer_trigger(source: str, trigger: str | None) -> TriggerKind:
    """Infer the natural trigger for a source when not provided."""
    if trigger:
        return trigger  # type: ignore[return-value]
    if is_stick(source):
        return "analog"
    return "press"


def validate_action_trigger(source: str, trigger: str) -> list[str]:
    """Return human-readable errors for an incompatible source/trigger pair."""
    errors: list[str] = []
    if trigger not in TRIGGERS:
        return [f"trigger inconnu '{trigger}' (attendu : {', '.join(TRIGGERS)})"]
    if is_stick(source) and trigger != "analog":
        errors.append(f"le stick '{source}' doit utiliser trigger = \"analog\"")
    if trigger == "analog" and not (is_stick(source) or source in TRIGGER_AXES):
        errors.append(f"'{source}' n'est pas analogique (utilise un stick ou lt/rt)")
    return errors


def validate_analog_commands(calls: list[CommandCall]) -> list[str]:
    errors: list[str] = []
    for call in calls:
        if call.name not in ANALOG_COMMANDS:
            errors.append(
                f"commande '{call.name}' incompatible avec trigger = \"analog\" "
                f"(autorisées : {', '.join(sorted(ANALOG_COMMANDS))})"
            )
    return errors
