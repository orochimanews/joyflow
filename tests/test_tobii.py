from __future__ import annotations

import pytest

from joyflow.inputs.tobii import (
    GazeSample,
    find_tobii_dll,
    normalized_to_screen,
    read_gaze_coordinates,
)


class _FakeTracker:
    def __init__(self, sample: GazeSample | None) -> None:
        self._sample = sample
        self.calls: list[int] = []

    def read_gaze(self, timeout_ms: int = 200) -> GazeSample | None:
        self.calls.append(timeout_ms)
        return self._sample

    def close(self) -> None:
        pass


def test_normalized_to_screen_center_and_corners():
    assert normalized_to_screen(0.0, 0.0, 1920, 1080) == (0, 0)
    assert normalized_to_screen(1.0, 1.0, 1920, 1080) == (1919, 1079)
    assert normalized_to_screen(0.5, 0.5, 1920, 1080) == (960, 540)


def test_normalized_to_screen_clamp_and_unclamped():
    assert normalized_to_screen(-0.2, 1.4, 1920, 1080, clamp=True) == (0, 1079)
    assert normalized_to_screen(-0.1, 1.1, 1001, 1001, clamp=False) == (-100, 1100)


def test_normalized_to_screen_rejects_invalid_resolution():
    with pytest.raises(ValueError):
        normalized_to_screen(0.5, 0.5, 0, 1080)


def test_read_gaze_coordinates_projects_valid_sample():
    tracker = _FakeTracker(GazeSample(x=0.5, y=0.25, timestamp_us=42, valid=True))
    coords = read_gaze_coordinates(tracker, (1920, 1080), timeout_ms=150)
    assert tracker.calls == [150]
    assert coords.px == 960
    assert coords.py == 270
    assert coords.norm_x == 0.5
    assert coords.norm_y == 0.25
    assert coords.timestamp_us == 42


def test_read_gaze_coordinates_raises_when_missing_or_invalid():
    with pytest.raises(RuntimeError, match="regard Tobii"):
        read_gaze_coordinates(_FakeTracker(None), (1920, 1080))
    with pytest.raises(RuntimeError, match="regard Tobii"):
        read_gaze_coordinates(
            _FakeTracker(GazeSample(x=0.5, y=0.5, timestamp_us=1, valid=False)),
            (1920, 1080),
        )


def test_find_tobii_dll_respects_env_override(tmp_path, monkeypatch):
    fake_dll = tmp_path / "tobii_stream_engine.dll"
    fake_dll.write_bytes(b"")
    monkeypatch.setenv("TOBII_STREAM_ENGINE_DLL", str(fake_dll))
    assert find_tobii_dll() == fake_dll
