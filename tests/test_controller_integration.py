from __future__ import annotations

import time
from dataclasses import dataclass

from joyflow.domain.gamepad_state import GamepadState
from joyflow.inputs.desktop import FakeDesktop
from joyflow.inputs.gamepad import FakeGamepad
from joyflow.services.context import build_context
from joyflow.services.overlay import MacroPicker, OverlayRequest
from tests.conftest import wait_for


def make_context(config, pad: FakeGamepad, desktop: FakeDesktop):
    return build_context(
        config,
        gamepad_factory=lambda mapping: pad,
        desktop_factory=lambda: desktop,
        enable_global_hotkeys=False,
    )


def test_real_controller_pipeline(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        assert wait_for(lambda: ctx.controller.status()["gamepad"]["name"] == "Fake Pad")

        pad.feed(GamepadState(buttons=frozenset({"a"})))
        assert wait_for(lambda: desktop.clicks == [("left", 1)])
        pad.feed(GamepadState())

        # LB scrolls three notches up through the executor chain.
        pad.feed(GamepadState(buttons=frozenset({"lb"})))
        assert wait_for(lambda: desktop.scrolls == [3])
        pad.feed(GamepadState())
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_guide_toggles_joy_and_blocks_clicks(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        pad.feed(GamepadState(buttons=frozenset({"guide"})))
        assert wait_for(lambda: ctx.controller.status()["joy_enabled"] is False)
        pad.feed(GamepadState())
        time.sleep(0.05)
        pad.feed(GamepadState(buttons=frozenset({"a"})))
        time.sleep(0.15)
        assert desktop.clicks == []
        pad.feed(GamepadState())
        time.sleep(0.1)

        assert ctx.controller.set_joy(True) is True
        pad.feed(GamepadState(buttons=frozenset({"a"})))
        assert wait_for(lambda: desktop.clicks == [("left", 1)])
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_profile_activation_swaps_bindings(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        ctx.profiles.create("alternate")
        # The alternate profile is a copy, so A still clicks. Move its binding
        # to an unused button to prove the engine swapped profiles.
        actions_path = config.data_dir / "alternate" / "actions" / "main.toml"
        actions_path.write_text(
            actions_path.read_text(encoding="utf-8").replace(
                'button = "a"', 'button = "r3"'
            ),
            encoding="utf-8",
        )
        assert ctx.controller.activate_profile("alternate") is True
        assert wait_for(lambda: ctx.controller.status()["profile"] == "alternate")

        pad.feed(GamepadState(buttons=frozenset({"a"})))
        time.sleep(0.15)
        assert desktop.clicks == []
        pad.feed(GamepadState())
        time.sleep(0.1)

        pad.feed(GamepadState(buttons=frozenset({"r3"})))
        assert wait_for(lambda: desktop.clicks == [("left", 1)])
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_stats_and_events_are_recorded(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        pad.feed(GamepadState(buttons=frozenset({"a"})))
        assert wait_for(lambda: desktop.clicks)
        assert wait_for(lambda: ctx.database.top_actions())
        events = ctx.database.recent_events(limit=20)
        assert any("Démarrage" in event["message"] for event in events)
        assert wait_for(lambda: any(stat["name"] == "click_left" for stat in ctx.database.top_actions()))
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_macro_picker_centers_cursor_and_warns_without_window(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        # Tests run without a webview loop: the session is refused, but the
        # cursor is centered first and the unavailability is logged.
        assert ctx.controller.show_macro_picker() is False
        assert desktop.moves_absolute == [(960, 540)]
        assert ctx.controller.macro_picker.is_open is False
        events = ctx.database.recent_events(limit=50)
        assert any("Sélecteur de macros indisponible" in event["message"] for event in events)
    finally:
        ctx.controller.stop()
        ctx.database.close()


@dataclass
class FakePanel:
    """Stand-in for the Tk panel: no real window during tests."""

    request: OverlayRequest
    closed: bool = False

    def start(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def test_show_macro_picker_second_press_closes_panel(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)

    panels: list[FakePanel] = []

    def factory(request: OverlayRequest) -> FakePanel:
        panel = FakePanel(request)
        panels.append(panel)
        return panel

    picker = MacroPicker(window_factory=factory)
    picker.mark_loop_running()
    ctx.controller._picker = picker
    ctx.controller.start()
    try:
        # First press: the panel opens.
        assert ctx.controller.show_macro_picker() is True
        assert picker.is_open is True
        assert len(panels) == 1
        # Second press on the macro button: the panel closes.
        assert ctx.controller.show_macro_picker() is True
        assert picker.is_open is False
        assert panels[0].closed is True
        # Third press: a fresh panel opens.
        assert ctx.controller.show_macro_picker() is True
        assert picker.is_open is True
        assert len(panels) == 2
        events = ctx.database.recent_events(limit=50)
        assert any("Sélecteur de macros annulé" in event["message"] for event in events)
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_run_macro_executes_stored_chain(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        assert ctx.controller.run_macro("capture") is True
        assert wait_for(lambda: desktop.hotkeys == ["win+shift+s"])
        assert wait_for(lambda: any(
            stat["name"] == "macro:capture" for stat in ctx.database.top_actions()
        ))
        assert ctx.controller.run_macro("nope") is False
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_missing_profile_falls_back_to_afirst(config):
    ctx = build_context(
        config,
        gamepad_factory=lambda mapping: FakeGamepad(),
        desktop_factory=FakeDesktop,
        enable_global_hotkeys=False,
    )
    config.data_dir.joinpath("settings.toml").write_text(
        '[app]\nprofile = "does-not-exist"\njoy_on_start = true\n',
        encoding="utf-8",
    )
    ctx.settings_store.load()
    ctx.controller.start()
    try:
        assert ctx.controller.status()["profile"] == "afirst"
    finally:
        ctx.controller.stop()
        ctx.database.close()
