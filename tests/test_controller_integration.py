from __future__ import annotations

import time
from dataclasses import dataclass

from joyflow.domain.gamepad_state import GamepadState
from joyflow.inputs.desktop import FakeDesktop
from joyflow.inputs.gamepad import FakeGamepad
from joyflow.services.context import build_context
from joyflow.services.keyboard import KeyboardOverlay, KeyboardRequest
from joyflow.services.overlay import MacroPicker, OverlayRequest
from joyflow.services.window_control import WindowControl
from joyflow.services.words import WordsOverlay, WordsRequest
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


def test_macro_picker_warns_without_window(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        # Tests run without a GUI loop: the session is refused and the
        # unavailability is logged. The cursor is NOT centered here: the
        # pointer goes to the middle of the *panel* when the panel itself
        # opens, and no panel exists in headless mode.
        assert ctx.controller.show_macro_picker() is False
        assert desktop.moves_absolute == []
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


@dataclass
class FakeKeyboardPanel:
    """Stand-in for the Tk keyboard panel: no real window during tests."""

    request: KeyboardRequest
    closed: bool = False

    def start(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def test_keyboard_without_window_warns_and_never_blocks(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        # Tests run without a window loop: the panel is refused and the
        # unavailability is logged, but the command never fails the chain.
        assert ctx.controller.show_keyboard("toggle") is False
        assert ctx.controller.keyboard_overlay.is_open is False
        events = ctx.database.recent_events(limit=50)
        assert any("Clavier virtuel indisponible" in event["message"] for event in events)
        # Hiding while nothing is open is still a success.
        assert ctx.controller.show_keyboard("off") is True
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_window_without_loop_warns_and_off_always_wins(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        control = ctx.controller.window_control
        # Tests run without a window loop: show/toggle are refused and the
        # unavailability is logged, but the command never fails the chain.
        assert ctx.controller.show_window("toggle") is False
        assert ctx.controller.show_window("on") is False
        events = ctx.database.recent_events(limit=50)
        assert any("Fenêtre de contrôle indisponible" in event["message"] for event in events)
        assert control.visible is None
        # Hiding without a window succeeds silently, like the keyboard off.
        assert ctx.controller.show_window("off") is True
        assert control.visible is None
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_window_requests_queue_and_toggle_on_state():
    control = WindowControl()
    # No window loop yet: on/toggle are refused, off always wins.
    assert control.request("toggle") is None
    assert control.request("on") is None
    assert control.request("off") == "hide"
    assert control.drain() == ["hide"]
    # Once the window marks itself visible, toggle flips the tracked state.
    control.set_visible(True)
    assert control.request("toggle") == "hide"
    control.set_visible(False)
    assert control.request("toggle") == "show"
    assert control.request("on") == "show"
    assert control.drain() == ["hide", "show", "show"]
    assert control.drain() == []


def test_keyboard_toggle_opens_types_and_closes(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)

    panels: list[FakeKeyboardPanel] = []

    def factory(request: KeyboardRequest) -> FakeKeyboardPanel:
        panel = FakeKeyboardPanel(request)
        panels.append(panel)
        return panel

    keyboard = KeyboardOverlay(window_factory=factory, center_cursor=desktop.move_absolute)
    keyboard.mark_loop_running()
    ctx.controller._keyboard = keyboard
    ctx.controller.start()
    try:
        # First press: the panel opens; a typed key goes to the desktop
        # backend (it would land in the focused window).
        assert ctx.controller.show_keyboard("toggle") is True
        assert keyboard.is_open is True
        assert len(panels) == 1
        # The panel request carries the cursor-centering callback: the
        # pointer goes to the middle of the panel through the desktop backend.
        assert panels[0].request.center_cursor is not None
        panels[0].request.center_cursor(960, 540)
        assert desktop.moves_absolute == [(960, 540)]
        panels[0].request.on_char("a")
        assert desktop.texts == ["a"]
        # A utility key (hotkey: prefix) runs the combo instead of typing.
        panels[0].request.on_char("hotkey:ctrl+c")
        assert desktop.hotkeys == ["ctrl+c"]
        # A sequence of combos runs in order (sélectionner la ligne entière).
        panels[0].request.on_char("hotkey:home,shift+end")
        assert desktop.hotkeys == ["ctrl+c", "home", "shift+end"]
        # Typing never closes the keyboard: the user decides.
        assert keyboard.is_open is True
        # Second press: toggle — the panel closes.
        assert ctx.controller.show_keyboard("toggle") is True
        assert keyboard.is_open is False
        assert panels[0].closed is True
        # Third press: a fresh panel opens.
        assert ctx.controller.show_keyboard("toggle") is True
        assert len(panels) == 2
        # ✕ corner on the panel: the session is dropped and journaled.
        panels[1].request.on_close()
        assert keyboard.is_open is False
        events = ctx.database.recent_events(limit=60)
        assert any("Clavier virtuel masqué" in event["message"] for event in events)
    finally:
        ctx.controller.stop()
        ctx.database.close()


@dataclass
class FakeWordsPanel:
    """Stand-in for the Tk words panel: no real window during tests."""

    request: WordsRequest
    closed: bool = False

    def start(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def test_words_panel_opens_copies_and_persists(config, monkeypatch):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    # Keep the test hermetic: no write to the real Windows clipboard.
    copied: list[str] = []
    monkeypatch.setattr(
        "joyflow.services.controller_service.set_clipboard_text",
        lambda text: copied.append(text),
    )

    panels: list[FakeWordsPanel] = []

    def factory(request: WordsRequest) -> FakeWordsPanel:
        panel = FakeWordsPanel(request)
        panels.append(panel)
        return panel

    words = WordsOverlay(window_factory=factory, center_cursor=desktop.move_absolute)
    words.mark_loop_running()
    ctx.controller._words = words
    ctx.controller.start()
    try:
        # First press: the panel opens with the template words.
        assert ctx.controller.show_words("toggle") is True
        assert words.is_open is True
        assert len(panels) == 1
        request = panels[0].request
        assert request.options.words[0] == "Bonjour !"
        assert request.options.breaks == frozenset({6})
        assert request.center_cursor is not None
        request.center_cursor(960, 540)
        assert desktop.moves_absolute == [(960, 540)]
        # Copier writes to the clipboard (through the patched backend).
        request.on_copy("Bonjour !")
        assert copied == ["Bonjour !"]
        # A panel edit is written back to data/words.toml.
        request.on_words_changed(("Bonjour !", "Merci beaucoup", "Nouveau mot"))
        saved = (config.data_dir / "words.toml").read_text(encoding="utf-8")
        assert "Nouveau mot" in saved
        # The panel stays open: copying is meant to be repeated.
        assert words.is_open is True
        # Second press: toggle — the panel closes.
        assert ctx.controller.show_words("toggle") is True
        assert words.is_open is False
        assert panels[0].closed is True
        events = ctx.database.recent_events(limit=60)
        assert any("Panneau de mots masqué" in event["message"] for event in events)
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_words_disabled_in_settings_refuses_and_warns(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.settings_store.update({"words": {"enabled": False}})
    ctx.controller.start()
    try:
        assert ctx.controller.show_words("toggle") is False
        events = ctx.database.recent_events(limit=50)
        assert any("désactivé" in event["message"] for event in events)
        # Hiding while nothing is open is still a success.
        assert ctx.controller.show_words("off") is True
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_words_empty_file_refuses_and_warns(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    (config.data_dir / "words.toml").write_text("# empty on purpose\n", encoding="utf-8")
    ctx.controller.start()
    try:
        assert ctx.controller.show_words("toggle") is False
        events = ctx.database.recent_events(limit=50)
        assert any("Aucun mot" in event["message"] for event in events)
    finally:
        ctx.controller.stop()
        ctx.database.close()


def test_keyboard_command_keys_run_the_dsl(config):
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)

    panels: list[FakeKeyboardPanel] = []

    def factory(request: KeyboardRequest) -> FakeKeyboardPanel:
        panel = FakeKeyboardPanel(request)
        panels.append(panel)
        return panel

    keyboard = KeyboardOverlay(window_factory=factory, center_cursor=desktop.move_absolute)
    keyboard.mark_loop_running()
    ctx.controller._keyboard = keyboard
    ctx.controller.start()
    try:
        assert ctx.controller.show_keyboard("toggle") is True
        # One command: queued on the executor like a macro and run there.
        panels[0].request.on_char("command:scroll_steps(amount=3)")
        assert wait_for(lambda: desktop.scrolls == [3])
        assert wait_for(lambda: any(
            stat["name"] == "keyboard:scroll_steps(amount=3)"
            for stat in ctx.database.top_actions()
        ))
        # Several commands run in order (chain of the DSL).
        panels[0].request.on_char(
            "command:" + "\x1e".join(['key(keys="ctrl+a")', 'key(keys="ctrl+c")'])
        )
        assert wait_for(lambda: desktop.hotkeys == ["ctrl+a", "ctrl+c"])
        # The keyboard stays open: the user decides when to close it.
        assert keyboard.is_open is True
        # An invalid command is reported without typing anything.
        before = len(desktop.texts)
        panels[0].request.on_char("command:nope()")
        time.sleep(0.15)
        assert len(desktop.texts) == before
        events = ctx.database.recent_events(limit=60)
        assert any("commande invalide" in event["message"] for event in events)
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


def test_refresh_rereads_settings_toml(config):
    """refresh() re-reads data/settings.toml: a hand edit (hotkey, cursor
    multiplier) applies without a restart. The file is otherwise parsed only
    at startup, and the profile reload re-persists the freshly read state."""
    desktop = FakeDesktop()
    pad = FakeGamepad(GamepadState())
    ctx = make_context(config, pad, desktop)
    ctx.controller.start()
    try:
        applied: list[str] = []

        def record_settings(settings) -> None:
            applied.append(settings.hotkeys.toggle_joy)

        ctx.controller.on_settings_changed = record_settings
        (config.data_dir / "settings.toml").write_text(
            '[app]\nprofile = "afirst"\njoy_on_start = true\n\n'
            '[hotkeys]\ntoggle_joy = "<ctrl>+<alt>+k"\n',
            encoding="utf-8",
        )
        assert ctx.controller.refresh_app() is True
        assert ctx.settings_store.get().hotkeys.toggle_joy == "<ctrl>+<alt>+k"
        assert applied == ["<ctrl>+<alt>+k"]
        # The persisted file keeps the hand edit after the profile reload.
        assert "<ctrl>+<alt>+k" in (config.data_dir / "settings.toml").read_text(encoding="utf-8")
    finally:
        ctx.controller.stop()
        ctx.database.close()
