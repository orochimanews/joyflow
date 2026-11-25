from __future__ import annotations

import pytest

from joyflow.inputs.desktop import root_url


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
