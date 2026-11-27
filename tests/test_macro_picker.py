"""Tests for the macro picker session logic (overlay factory is faked)."""

from __future__ import annotations

from dataclasses import dataclass, field

from joyflow.domain.commands import parse_commands
from joyflow.domain.profile import MacroDef
from joyflow.services.overlay import MacroPicker, OverlayRequest


@dataclass
class FakePanel:
    request: OverlayRequest
    closed: bool = field(default=False)
    started: int = field(default=0)

    def start(self) -> None:
        self.started += 1

    def close(self) -> None:
        self.closed = True


def macro(name: str, *, label: str = "") -> MacroDef:
    calls, errors = parse_commands(["log(message='x')"])
    assert not errors
    return MacroDef(name=name, commands=tuple(calls), raw_commands=("log(message='x')",), label=label)


def make_picker(*, ready: bool = True) -> tuple[MacroPicker, list[FakePanel]]:
    panels: list[FakePanel] = []

    def factory(request: OverlayRequest) -> FakePanel:
        panel = FakePanel(request=request)
        panels.append(panel)
        return panel

    picker = MacroPicker(window_factory=factory)
    if ready:
        picker.mark_loop_running()
    return picker, panels


def test_open_without_ready_runtime_is_rejected():
    picker, panels = make_picker(ready=False)
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is False
    assert picker.is_open is False
    assert panels == []


def test_open_builds_the_overlay_request():
    picker, panels = make_picker()
    picked: list[str] = []
    assert picker.open(
        (macro("a", label="A"),), "afirst", on_pick=lambda m: picked.append(m.name), on_cancel=lambda: None
    ) is True
    request = panels[0].request
    assert request.profile == "afirst"
    assert [item.name for item in request.macros] == ["a"]
    assert picker.is_open is True
    # The panel callbacks report back into the session.
    request.on_pick("a")
    assert picked == ["a"]


def test_open_starts_the_overlay_exactly_once():
    """Regression: the Tk panel thread must actually be started by open()."""
    picker, panels = make_picker()
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    assert panels[0].started == 1
    assert panels[0].closed is False


def test_open_carries_the_current_macro_picker_layout():
    """The [macro_picker] settings snapshot reaches the panel factory."""
    from joyflow.domain.settings import MacroPickerSettings, Settings

    settings = Settings.model_validate({"macro_picker": {"block_width": 240, "columns": 5}})

    def provider() -> Settings:
        return settings

    panels: list[FakePanel] = []

    def factory(request: OverlayRequest) -> FakePanel:
        panel = FakePanel(request=request)
        panels.append(panel)
        return panel

    picker = MacroPicker(window_factory=factory, settings_provider=provider)
    picker.mark_loop_running()
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    assert panels[0].request.layout == MacroPickerSettings(block_width=240, columns=5)

    # Without a provider the layout stays None: the panel uses its defaults.
    picker2, panels2 = make_picker()
    assert picker2.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    assert panels2[0].request.layout is None


def test_open_carries_the_placement_and_cursor_centering():
    """[macro_picker] position/x/y and center_cursor reach the panel factory."""
    from joyflow.domain.settings import Settings

    settings = Settings.model_validate(
        {
            "macro_picker": {
                "position": "bottom",
                "x": 40,
                "y": 120,
                "center_cursor": True,
            }
        }
    )
    panels: list[FakePanel] = []

    def factory(request: OverlayRequest) -> FakePanel:
        panel = FakePanel(request=request)
        panels.append(panel)
        return panel

    picker = MacroPicker(
        window_factory=factory,
        settings_provider=lambda: settings,
        center_cursor=lambda x, y: None,
    )
    picker.mark_loop_running()
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    request = panels[0].request
    assert request.position == "bottom"
    assert request.x == 40 and request.y == 120
    # The pointer centering runs on the panel itself, at its middle.
    assert request.center_cursor is not None

    # center_cursor = false leaves the pointer where it is.
    settings = Settings.model_validate({"macro_picker": {"center_cursor": False}})
    picker.cancel()
    assert picker.open((macro("b"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    assert panels[1].request.center_cursor is None


def test_open_twice_is_rejected_until_closed():
    picker, _ = make_picker()
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is True
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is False


def test_select_runs_macro_and_dismisses_panel():
    picked: list[str] = []
    picker, panels = make_picker()
    picker.open(
        (macro("a", label="A"), macro("b")),
        "afirst",
        on_pick=lambda m: picked.append(m.name),
        on_cancel=lambda: picked.append("cancelled"),
    )
    assert picker.select("a") is True
    assert picked == ["a"]
    assert panels[0].closed is True
    assert picker.is_open is False


def test_select_unknown_macro_keeps_session():
    picker, panels = make_picker()
    picked: list[str] = []
    picker.open((macro("a"),), "afirst", on_pick=lambda m: picked.append(m.name), on_cancel=lambda: None)
    assert picker.select("nope") is False
    assert picked == []
    assert panels[0].closed is False
    assert picker.is_open is True


def test_cancel_closes_without_picking():
    picked: list[str] = []
    cancelled: list[int] = []
    picker, panels = make_picker()
    picker.open((macro("a"),), "afirst", on_pick=lambda m: picked.append(m.name), on_cancel=lambda: cancelled.append(1))
    assert picker.cancel() is True
    assert picked == [] and cancelled == [1]
    assert panels[0].closed is True
    assert picker.cancel() is False


def test_panel_cancel_callback_counts_as_cancel():
    picker, panels = make_picker()
    cancelled: list[int] = []
    picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: cancelled.append(1))
    panels[0].request.on_cancel()  # Escape, ✕ corner or click outside the panel
    assert cancelled == [1]
    assert picker.is_open is False


def test_window_factory_failure_is_contained():
    def broken(request: OverlayRequest) -> FakePanel:
        raise RuntimeError("no display")

    picker = MacroPicker(window_factory=broken)
    picker.mark_loop_running()
    assert picker.open((macro("a"),), "afirst", on_pick=lambda m: None, on_cancel=lambda: None) is False
    assert picker.is_open is False


def test_close_drops_session_without_callbacks():
    picked: list[str] = []
    cancelled: list[int] = []
    picker, panels = make_picker()
    picker.open((macro("a"),), "afirst", on_pick=lambda m: picked.append(m.name), on_cancel=lambda: cancelled.append(1))
    picker.close()
    assert picked == [] and cancelled == []
    assert panels[0].closed is True
    assert picker.is_open is False


def test_select_dismisses_panel_before_running_macro():
    order: list[str] = []
    panels: list[FakePanel] = []

    def on_pick(m: MacroDef) -> None:
        assert panels[0].closed, "the panel must be gone before the macro runs"
        order.append("pick")

    def factory(request: OverlayRequest) -> FakePanel:
        panel = FakePanel(request=request)
        panels.append(panel)
        return panel

    picker = MacroPicker(window_factory=factory)
    picker.mark_loop_running()
    picker.open((macro("a"),), "afirst", on_pick=on_pick, on_cancel=lambda: order.append("cancel"))
    assert picker.select("a") is True
    assert order == ["pick"]
