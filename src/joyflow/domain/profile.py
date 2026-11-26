"""Profile domain models: actions, modes and gamepad mapping.

Profiles are immutable descriptions built by ``services.profile_store`` from
user-editable TOML files. Validation problems are collected instead of raised
so a single typo never prevents the application from starting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from joyflow.domain.buttons import TRIGGER_AXES, is_stick
from joyflow.domain.commands import ANALOG_COMMANDS, CommandCall

TriggerKind = Literal["press", "release", "hold", "analog"]
TRIGGERS: tuple[TriggerKind, ...] = ("press", "release", "hold", "analog")

ModeBehavior = Literal["toggle", "oneshot"]
MODE_BEHAVIORS: tuple[str, ...] = ("toggle", "oneshot")
MODE_STICKS: tuple[str, ...] = ("left", "right")

GLOBAL_MODE = "*"


@dataclass(frozen=True)
class ModeDef:
    """Per-mode behaviour declared in ``profile.toml`` (``[mode_options.*]``).

    ``behavior`` drives how the mode is left: "toggle" (default) waits for an
    explicit ``mode()`` command, "oneshot" leaves on the next button press.
    ``grid`` enables the 3x3 screen-grid behaviour: the cursor is centered on
    entry and a flick of ``stick`` jumps to a cell center then leaves the mode.
    """

    name: str
    behavior: ModeBehavior = "toggle"
    grid: bool = False
    stick: str = "left"
    threshold: float = 0.5

    @property
    def oneshot(self) -> bool:
        return self.behavior == "oneshot"


def parse_mode_options(name: str, raw: Any) -> tuple[ModeDef, list[str]]:
    """Parse one ``[mode_options.<name>]`` table, collecting French errors."""
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ModeDef(name=name), [f"[mode_options.{name}] doit être une table"]

    behavior: ModeBehavior = "toggle"
    raw_behavior = raw.get("behavior")
    if raw_behavior is not None:
        text = str(raw_behavior).strip().lower()
        if text in MODE_BEHAVIORS:
            behavior = text  # type: ignore[assignment]
        else:
            errors.append(
                f"[mode_options.{name}] : behavior doit être 'toggle' ou 'oneshot'"
            )

    grid = False
    raw_grid = raw.get("grid", False)
    if isinstance(raw_grid, bool):
        grid = raw_grid
    else:
        errors.append(f"[mode_options.{name}] : grid doit être true ou false")
    if grid and raw_behavior is None:
        # The grid behaviour is designed to be left automatically.
        behavior = "oneshot"

    stick = "left"
    raw_stick = raw.get("stick")
    if raw_stick is not None:
        text = str(raw_stick).strip().lower()
        if text in MODE_STICKS:
            stick = text
        else:
            errors.append(f"[mode_options.{name}] : stick doit être 'left' ou 'right'")

    threshold = 0.5
    raw_threshold = raw.get("threshold")
    if raw_threshold is None:
        pass
    elif isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float)):
        errors.append(f"[mode_options.{name}] : threshold doit être un nombre")
    else:
        threshold = max(0.1, min(0.95, float(raw_threshold)))

    return ModeDef(name=name, behavior=behavior, grid=grid, stick=stick, threshold=threshold), errors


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
class MacroDef:
    """Stored macro: a named chain of commands shown in the macro picker.

    Macros live in the optional root ``macros.toml`` or inside any
    ``actions/*.toml`` file of the profile. They behave
    like button actions (no analog commands) and can be run with the ``macro``
    command, either through the fullscreen picker or directly by name.
    """

    name: str
    commands: tuple[CommandCall, ...]
    raw_commands: tuple[str, ...]
    label: str = ""
    enabled: bool = True
    # Picker layout hint: the macro starts a new row of blocks.
    new_row: bool = False
    errors: tuple[str, ...] = ()

    @property
    def display_name(self) -> str:
        return self.label or self.name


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
        "share": 15,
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
    default_mode: str = "normal"
    modes: tuple[str, ...] = ("normal",)
    mode_defs: tuple[ModeDef, ...] = ()
    actions: tuple[ActionDef, ...] = ()
    macros: tuple[MacroDef, ...] = ()
    mapping: GamepadMapping = field(default_factory=GamepadMapping)
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    fatal: bool = False

    def actions_for_mode(self, mode: str) -> list[ActionDef]:
        """Active actions for a mode (mode-specific + global, deduplicated).

        Actions without a bound input stay in the profile for display/editing
        but are not active: no gamepad input can ever trigger them.
        """
        result: list[ActionDef] = []
        seen: set[str] = set()
        for action in self.actions:
            if not action.enabled or not action.commands or action.errors:
                continue
            if not action.source:
                continue
            if action.mode not in (mode, GLOBAL_MODE):
                continue
            if action.name in seen:
                continue
            seen.add(action.name)
            result.append(action)
        return result

    def mode_definition(self, mode: str) -> ModeDef:
        """Options declared for a mode, or neutral defaults when undeclared."""
        for definition in self.mode_defs:
            if definition.name == mode:
                return definition
        return ModeDef(name=mode)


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
    if not source:
        # Unbound action: no input to match, any valid trigger is accepted.
        return errors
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
