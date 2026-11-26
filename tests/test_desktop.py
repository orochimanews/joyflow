from __future__ import annotations

import pytest

from joyflow.inputs.desktop import FakeDesktop, root_url


def test_root_url_keeps_scheme_and_host():
    assert root_url("https://www.youtube.com/watch?v=abc") == "https://www.youtube.com/"


def test_root_url_adds_missing_scheme():
    assert root_url("youtube.com/watch") == "https://youtube.com/"


def test_root_url_drops_port_and_path():
    assert root_url("http://localhost:8765/docs/page") == "http://localhost:8765/"


def test_root_url_rejects_garbage():
    with pytest.raises(ValueError):
        root_url("not an url")
    with pytest.raises(ValueError):
        root_url("")


def test_fake_desktop_tracks_mouse_position():
    desktop = FakeDesktop()
    assert desktop.mouse_position() == (0, 0)
    desktop.move_relative(10, -4)
    assert desktop.mouse_position() == (10, -4)
    desktop.move_absolute(5, 7)
    assert desktop.mouse_position() == (5, 7)


def test_unavailable_desktop_rejects_mouse_position():
    from joyflow.inputs.unavailable import UnavailableDesktop

    with pytest.raises(RuntimeError):
        UnavailableDesktop("test").mouse_position()
