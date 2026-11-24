"""Tests for the mode overlay square: pure helpers, settings and API wiring."""

from __future__ import annotations

import tomllib

import pytest
from pydantic import ValidationError

from joyflow.domain.settings import OverlaySettings
from joyflow.ui.overlay import blend_colors, compute_geometry, label_for_mode


def test_defaults_are_small_xbox_green_gradient():
    overlay = OverlaySettings()
    assert overlay.size == 20
    assert overlay.margin_y == 64
    assert overlay.background == "#1dbf3b"
    assert overlay.background_to == "#0a5a14"
    assert overlay.text_color == "#ffffff"


def test_default_label_is_first_letter_uppercased():
    overlay = OverlaySettings()
    assert label_for_mode(overlay, "desktop") == "D"
    assert label_for_mode(overlay, "nav") == "N"


def test_custom_label_overrides_default():
    overlay = OverlaySettings(labels={"desktop": "Bureau"})
    assert label_for_mode(overlay, "desktop") == "Bureau"
    assert label_for_mode(overlay, "grid") == "G"


def test_label_for_unknown_mode():
    assert label_for_mode(OverlaySettings(), "") == "?"


def test_labels_are_trimmed_and_capped():
    overlay = OverlaySettings(labels={" desktop ": "  Bureau  "})
    assert overlay.labels == {"desktop": "Bureau"}

    with pytest.raises(ValidationError):
        OverlaySettings(labels={"": "D"})
    with pytest.raises(ValidationError):
        OverlaySettings(labels={"a" * 40: "D"})


def test_invalid_colors_are_rejected():
    with pytest.raises(ValidationError):
        OverlaySettings(background="red")
    with pytest.raises(ValidationError):
        OverlaySettings(background_to="red")
    with pytest.raises(ValidationError):
        OverlaySettings(text_color="#12345")


def test_blend_colors_interpolates():
    assert blend_colors("#000000", "#ffffff", 0.0) == "#000000"
    assert blend_colors("#000000", "#ffffff", 1.0) == "#ffffff"
    assert blend_colors("#000000", "#ffffff", 0.5) == "#808080"
    assert blend_colors("#1dbf3b", "#0a5a14", 0.0) == "#1dbf3b"


def test_geometry_places_ball_near_bottom_right():
    overlay = OverlaySettings(size=52, margin_x=16, margin_y=24)
    x, y, size = compute_geometry(overlay, 1920, 1080)
    assert size == 52
    assert x == 1920 - 52 - 16
    assert y == 1080 - 52 - 24


def test_geometry_clamps_inside_screen():
    overlay = OverlaySettings(size=100, margin_x=2000, margin_y=2000)
    x, y, _ = compute_geometry(overlay, 800, 600)
    assert (x, y) == (0, 0)


def test_overlay_settings_roundtrip(api_client, context):
    response = api_client.put(
        "/api/settings",
        json={
            "overlay": {
                "size": 20,
                "margin_x": 4,
                "background_to": "#123456",
                "labels": {"desktop": "D"},
            }
        },
    )
    assert response.status_code == 200
    overlay = response.json()["settings"]["overlay"]
    assert overlay["size"] == 20
    assert overlay["margin_x"] == 4
    assert overlay["background_to"] == "#123456"
    assert overlay["labels"]["desktop"] == "D"

    raw = tomllib.loads((context.config.data_dir / "settings.toml").read_text(encoding="utf-8"))
    assert raw["overlay"]["size"] == 20
    assert raw["overlay"]["background_to"] == "#123456"
    assert raw["overlay"]["labels"] == {"desktop": "D"}


def test_overlay_settings_partial_update_keeps_other_values(api_client):
    api_client.put("/api/settings", json={"overlay": {"size": 64}})
    response = api_client.put("/api/settings", json={"overlay": {"opacity": 50}})
    overlay = response.json()["settings"]["overlay"]
    assert overlay["size"] == 64
    assert overlay["opacity"] == 50
    assert overlay["enabled"] is True


def test_overlay_settings_invalid_values_are_rejected(api_client):
    assert api_client.put("/api/settings", json={"overlay": {"size": 999}}).status_code == 422
    assert api_client.put("/api/settings", json={"overlay": {"background": "red"}}).status_code == 422
    assert api_client.put("/api/settings", json={"overlay": {"background_to": "red"}}).status_code == 422
    assert api_client.get("/api/settings").json()["settings"]["overlay"]["size"] == 20
