from __future__ import annotations

import pytest

from joyflow.domain.commands import parse_commands
from joyflow.domain.engine import Engine
from joyflow.domain.gamepad_state import GamepadState
from joyflow.domain.profile import ActionDef, GamepadMapping, ModeDef, ProfileDef


class FakeRuntime:
    def __init__(self) -> None:
        self.submits: list[str] = []
        self.analogs: list[tuple[str, float, float, float]] = []
        self.resets = 0
        self.entered: list[tuple[str, bool]] = []
        self.picks: list[tuple[int, int]] = []

    def submit(self, action: ActionDef) -> None:
        self.submits.append(action.name)

    def analog(self, action: ActionDef, x: float, y: float, dt: float) -> None:
        self.analogs.append((action.name, x, y, dt))

    def reset_analog(self) -> None:
        self.resets += 1

    def on_mode_entered(self, mode: str, grid: bool) -> None:
        self.entered.append((mode, grid))

    def on_grid_pick(self, col: int, row: int) -> None:
        self.picks.append((col, row))


def action(
    name: str,
    *,
    source: str = "a",
    trigger: str = "press",
    mode: str = "normal",
    commands: list[str] | None = None,
    repeat_ms: int = 130,
) -> ActionDef:
    calls, errors = parse_commands(commands or ['click(button="left")'])
    assert not errors
    return ActionDef(
        name=name,
        mode=mode,
        source=source,
        trigger=trigger,
        commands=tuple(calls),
        raw_commands=tuple(commands or ['click(button="left")']),
        repeat_ms=repeat_ms,
    )


def profile(*actions: ActionDef, modes: tuple[str, ...] = ("normal", "nav"), mode_defs: tuple[ModeDef, ...] = ()) -> ProfileDef:
    return ProfileDef(
        name="test",
        directory="test",
        default_mode="normal",
        modes=modes,
        mode_defs=mode_defs,
        actions=tuple(actions),
        mapping=GamepadMapping(),
    )


def state(buttons: set[str] | None = None, **axes: float) -> GamepadState:
    return GamepadState(buttons=frozenset(buttons or set()), axes=dict(axes))


def test_press_fires_once_until_release():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == ["click_left"]

    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["click_left", "click_left"]


def test_chatter_burst_fires_once():
    """A release/re-press burst within the chatter window is one press.

    Some pads report a single physical press as a short burst; without the
    filter the OS received two clicks and saw a double click.
    """
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)  # accepted press
    engine.update(state(), 0.13)  # chatter release
    engine.update(state({"a"}), 0.15)  # chatter re-press, swallowed
    engine.update(state(), 0.2)
    assert runtime.submits == ["click_left"]

    # A genuine re-press after the window still fires.
    engine.update(state({"a"}), 0.3)
    assert runtime.submits == ["click_left", "click_left"]


def test_unbound_actions_are_never_triggered():
    runtime = FakeRuntime()
    engine = Engine(
        profile(
            action("unbound", source=""),
            action("unbound_analog", source="", trigger="analog"),
            action("bound", source="a"),
        ),
        runtime,
    )
    engine.update(state(), 0.0)
    engine.update(state({"a"}, left_x=1.0), 0.1)
    engine.update(state(), 0.2)
    assert runtime.submits == ["bound"]
    assert runtime.analogs == []


def test_release_trigger():
    runtime = FakeRuntime()
    engine = Engine(profile(action("released", trigger="release")), runtime)
    engine.update(state({"a"}), 0.0)
    engine.update(state(), 0.1)
    assert runtime.submits == ["released"]


def test_trigger_axis_acts_as_thresholded_button():
    runtime = FakeRuntime()
    engine = Engine(profile(action("trigger_click", source="rt")), runtime)
    engine.update(state(rt=0.3), 0.0)
    assert runtime.submits == []
    engine.update(state(rt=0.8), 0.1)
    assert runtime.submits == ["trigger_click"]
    engine.update(state(rt=0.2), 0.2)
    engine.update(state(rt=0.9), 0.3)
    assert runtime.submits == ["trigger_click", "trigger_click"]


def test_analog_uses_dt_and_vector():
    runtime = FakeRuntime()
    engine = Engine(
        profile(action("cursor", source="left_stick", trigger="analog", commands=["move(speed=900)"])),
        runtime,
    )
    engine.update(state(left_x=0.5, left_y=-0.2), 0.0)
    assert runtime.analogs == []
    engine.update(state(left_x=0.5, left_y=-0.2), 0.1)
    assert len(runtime.analogs) == 1
    name, x, y, dt = runtime.analogs[0]
    assert name == "cursor"
    assert x == 0.5
    assert y == -0.2
    assert dt == pytest.approx(0.1)


def test_global_actions_apply_in_every_mode():
    runtime = FakeRuntime()
    engine = Engine(
        profile(
            action("click_left"),
            action("toggle_joy", source="guide", mode="*", commands=['joy(value="toggle")']),
        ),
        runtime,
    )
    engine.set_mode("nav")
    engine.update(state({"guide"}), 0.0)
    assert runtime.submits == ["toggle_joy"]


def test_hold_repeats_while_pressed():
    runtime = FakeRuntime()
    engine = Engine(profile(action("repeat", trigger="hold", repeat_ms=100)), runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    assert runtime.submits == ["repeat"]
    engine.update(state({"a"}), 0.15)
    assert runtime.submits == ["repeat"]
    engine.update(state({"a"}), 0.25)
    assert runtime.submits == ["repeat", "repeat"]
    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["repeat", "repeat", "repeat"]


def test_disabled_engine_ignores_edges():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.set_enabled(False)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)
    assert runtime.submits == []
    engine.set_enabled(True)
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == []

    engine.update(state(), 0.3)
    engine.update(state({"a"}), 0.4)
    assert runtime.submits == ["click_left"]


def test_set_mode_validates_and_resets_analog():
    runtime = FakeRuntime()
    engine = Engine(profile(action("cursor", source="left_stick", trigger="analog", commands=["move()"])), runtime)
    assert engine.set_mode("nav") is True
    assert engine.mode == "nav"
    assert runtime.resets >= 1
    assert engine.set_mode("missing") is False
    assert engine.mode == "nav"


def test_action_with_errors_is_not_executed():
    bad = ActionDef(
        name="bad",
        mode="normal",
        source="a",
        trigger="press",
        commands=(),
        raw_commands=(),
        errors=("broken",),
    )
    runtime = FakeRuntime()
    engine = Engine(profile(bad), runtime)
    engine.update(state({"a"}), 0.0)
    assert runtime.submits == []


def grid_definition(**overrides) -> ModeDef:
    values = {"name": "grid", "behavior": "oneshot", "grid": True, "stick": "left", "threshold": 0.5}
    values.update(overrides)
    return ModeDef(**values)


def grid_engine(runtime: FakeRuntime, stick: str = "left") -> Engine:
    definition = grid_definition(stick=stick)
    return Engine(
        profile(
            action("enter_grid", source="l3", commands=['mode(name="grid")']),
            modes=("normal", "grid"),
            mode_defs=(definition,),
        ),
        runtime,
    )


def test_grid_mode_notifies_runtime_on_entry():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    assert engine.set_mode("grid") is True
    assert runtime.entered == [("grid", True)]
    assert engine.mode == "grid"


def test_grid_pick_selects_cell_and_exits():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.set_mode("grid")
    engine.update(state(), 0.0)  # stick neutre : arme la sélection
    engine.update(state(left_x=0.9), 0.1)
    assert runtime.picks == [(2, 1)]
    assert engine.mode == "normal"


def test_grid_pick_diagonal_up_left():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.set_mode("grid")
    engine.update(state(), 0.0)
    engine.update(state(left_x=-0.9, left_y=-0.9), 0.1)
    assert runtime.picks == [(0, 0)]
    assert engine.mode == "normal"


def test_grid_pick_below_threshold_does_nothing():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.set_mode("grid")
    engine.update(state(), 0.0)
    engine.update(state(left_x=0.3), 0.1)
    assert runtime.picks == []
    assert engine.mode == "grid"
    engine.update(state(left_x=0.9), 0.2)
    assert runtime.picks == [(2, 1)]
    assert engine.mode == "normal"


def test_grid_requires_recenter_before_picking():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.set_mode("grid")
    # Stick déjà incliné à l'entrée : aucune sélection tant que le stick
    # ne revient pas proche du centre.
    engine.update(state(left_x=0.9), 0.0)
    assert runtime.picks == []
    assert engine.mode == "grid"
    engine.update(state(), 0.1)
    engine.update(state(left_x=-0.9), 0.2)
    assert runtime.picks == [(0, 1)]
    assert engine.mode == "normal"


def test_grid_uses_right_stick_when_configured():
    runtime = FakeRuntime()
    definition = grid_definition(stick="right")
    engine = Engine(
        profile(modes=("normal", "grid"), mode_defs=(definition,)),
        runtime,
    )
    engine.set_mode("grid")
    engine.update(state(), 0.0)
    engine.update(state(left_x=0.9, right_x=0.9, right_y=0.9), 0.1)
    assert runtime.picks == [(2, 2)]


def test_grid_button_press_exits_without_action():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.set_mode("grid")
    engine.update(state({"a"}), 0.0)
    # Grid mode is cursor-only: a button press only closes the oneshot mode.
    assert runtime.submits == []
    assert runtime.picks == []
    assert engine.mode == "normal"


def test_oneshot_mode_exits_on_next_press():
    runtime = FakeRuntime()
    definition = ModeDef(name="quick", behavior="oneshot")
    engine = Engine(
        profile(
            action("quick_click", mode="quick"),
            modes=("normal", "quick"),
            mode_defs=(definition,),
        ),
        runtime,
    )
    engine.set_mode("quick")
    engine.update(state({"a"}), 0.0)
    assert runtime.submits == ["quick_click"]
    assert engine.mode == "normal"


def test_grid_repress_same_button_exits():
    runtime = FakeRuntime()
    engine = grid_engine(runtime)
    engine.update(state({"l3"}), 0.0)  # press edge : soumet l'entrée (worker)
    assert engine.set_mode("grid") is True
    engine.update(state({"l3"}), 0.1)  # touche maintenue : pas de nouvelle arête
    assert engine.mode == "grid"
    engine.update(state(), 0.2)
    engine.update(state({"l3"}), 0.3)  # rappui : sortie du mode
    assert engine.mode == "normal"
    assert runtime.picks == []


def test_toggle_mode_stays_until_explicit_switch():
    runtime = FakeRuntime()
    engine = Engine(
        profile(
            action("click_left", mode="nav"),
            action("go_scroll", source="start", commands=['mode(name="nav")']),
        ),
        runtime,
    )
    engine.update(state({"start"}), 0.0)
    assert engine.set_mode("nav") is True
    engine.update(state(), 0.1)
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == ["go_scroll", "click_left"]
    assert engine.mode == "nav"


# -- one-shot grid pick (commande grid) --------------------------------

def armed_engine(runtime: FakeRuntime, *, stick: str = "left", threshold: float = 0.5, timeout_ms: int = 2000) -> Engine:
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)  # premier tick : horloge interne posée
    assert engine.arm_grid_pick(stick, threshold, timeout_ms) is True
    return engine


def test_grid_command_picks_cell_without_leaving_mode():
    runtime = FakeRuntime()
    engine = armed_engine(runtime)
    engine.update(state(), 0.0)  # stick neutre : arme la sélection
    engine.update(state(left_x=0.9), 0.1)
    assert runtime.picks == [(2, 1)]
    assert engine.mode == "normal"  # jamais quitté
    # Désarmé après le choix : un nouveau flick ne re-pique pas.
    engine.update(state(left_x=0.9), 0.2)
    assert runtime.picks == [(2, 1)]


def test_grid_command_press_cancels_and_is_consumed():
    runtime = FakeRuntime()
    engine = armed_engine(runtime)
    engine.update(state(), 0.0)
    engine.update(state({"a"}), 0.1)  # rappui : annule, appui avalé
    assert runtime.picks == []
    assert runtime.submits == []  # l'appui n'a pas déclenché click_left
    # Le flick suivant ne fait plus rien.
    engine.update(state(left_x=0.9), 0.2)
    assert runtime.picks == []


def test_grid_command_timeout_cancels():
    runtime = FakeRuntime()
    engine = armed_engine(runtime, timeout_ms=100)
    engine.update(state(), 0.0)
    engine.update(state(left_x=0.9), 0.2)  # deadline dépassée
    assert runtime.picks == []


def test_grid_command_uses_right_stick_when_configured():
    runtime = FakeRuntime()
    engine = armed_engine(runtime, stick="right")
    engine.update(state(), 0.0)
    engine.update(state(left_x=0.9, right_x=0.9, right_y=0.9), 0.1)
    assert runtime.picks == [(2, 2)]


def test_grid_command_requires_recenter_and_threshold():
    runtime = FakeRuntime()
    engine = armed_engine(runtime)
    engine.update(state(left_x=0.9), 0.0)  # incliné à l'armement : pas de choix
    assert runtime.picks == []
    engine.update(state(left_x=0.2), 0.1)  # sous le seuil de recentrage (0.25)
    assert runtime.picks == []
    engine.update(state(left_x=-0.9), 0.2)
    assert runtime.picks == [(0, 1)]


def test_grid_command_disarmed_when_disabled_or_mode_switch():
    runtime = FakeRuntime()
    engine = armed_engine(runtime)
    engine.set_enabled(False)
    assert engine.arm_grid_pick("left", 0.5, 1000) is False
    engine.set_enabled(True)
    engine.update(state(left_x=0.9), 0.0)
    assert runtime.picks == []  # désarmé par la désactivation


# -- mode picker (mode_pick) ------------------------------------------


def test_mode_picker_selects_mode_on_dpad_press():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    assert engine.arm_mode_picker({"up": "nav"}, 0) is True
    engine.update(state({"dpad_up"}), 0.1)
    assert engine.mode == "nav"
    assert runtime.submits == []


def test_mode_picker_press_is_swallowed_by_current_mode():
    runtime = FakeRuntime()
    engine = Engine(
        profile(
            action("click_left"),
            action("dpad_click", source="dpad_up"),
        ),
        runtime,
    )
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 0)
    engine.update(state({"dpad_up"}), 0.1)
    # The press selects the mode, it must not fire the current binding.
    assert runtime.submits == []
    assert engine.mode == "nav"


def test_mode_picker_unmapped_direction_cancels():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 0)
    engine.update(state({"dpad_down"}), 0.1)
    assert engine.mode == "normal"
    assert runtime.submits == []


def test_mode_picker_other_press_cancels_once():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 0)
    engine.update(state({"a"}), 0.1)
    assert engine.mode == "normal"
    assert runtime.submits == []
    engine.update(state(), 0.2)
    engine.update(state({"a"}), 0.3)
    assert runtime.submits == ["click_left"]
    assert engine.mode == "normal"


def test_mode_picker_diagonal_presses_use_first_mapped_direction():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"down": "nav", "right": "normal"}, 0)
    engine.update(state({"dpad_down", "dpad_right"}), 0.1)
    assert engine.mode == "nav"


def test_mode_picker_times_out_and_resumes():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 50)
    engine.update(state(), 0.1)  # deadline dépassée, aucun appui : désarmé
    engine.update(state({"a"}), 0.2)
    assert runtime.submits == ["click_left"]
    assert engine.mode == "normal"


def test_mode_picker_cleared_by_disable_and_profile_swap():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 0)
    engine.set_enabled(False)
    engine.set_enabled(True)
    engine.update(state({"dpad_up"}), 0.1)
    assert engine.mode == "normal"

    engine.arm_mode_picker({"up": "nav"}, 0)
    engine.set_profile(profile(action("click_left")))
    engine.update(state({"dpad_up"}), 0.2)
    assert engine.mode == "normal"


def test_mode_picker_requires_enabled_engine():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime, enabled=False)
    assert engine.arm_mode_picker({"up": "nav"}, 0) is False


def test_mode_picker_disarmed_by_explicit_mode_change():
    runtime = FakeRuntime()
    engine = Engine(profile(action("click_left")), runtime)
    engine.update(state(), 0.0)
    engine.arm_mode_picker({"up": "nav"}, 0)
    assert engine.set_mode("nav") is True
    engine.update(state(), 0.1)
    engine.update(state({"dpad_up"}), 0.2)
    assert engine.mode == "nav"
    assert runtime.submits == []
