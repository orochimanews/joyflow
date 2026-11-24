"""Shared pytest fixtures: isolated data dir, fake input backends, API client."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from joyflow.api.http import create_app
from joyflow.config import AppConfig
from joyflow.inputs.desktop import FakeDesktop
from joyflow.inputs.gamepad import FakeGamepad
from joyflow.services.context import build_context


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "data"
    directory.mkdir()
    monkeypatch.setenv("JOYFLOW_DATA_DIR", str(directory))
    return directory


@pytest.fixture()
def config(data_dir: Path) -> AppConfig:
    config = AppConfig.load()
    assert config.data_dir == data_dir
    return config


@pytest.fixture()
def fake_desktop() -> FakeDesktop:
    return FakeDesktop()


@pytest.fixture()
def context(config: AppConfig, fake_desktop: FakeDesktop):
    ctx = build_context(
        config,
        gamepad_factory=lambda mapping: FakeGamepad(),
        desktop_factory=lambda: fake_desktop,
        enable_global_hotkeys=False,
    )
    yield ctx
    ctx.controller.stop()
    ctx.database.close()


@pytest.fixture()
def api_client(context):
    from fastapi.testclient import TestClient

    context.controller.start()
    app = create_app(context)
    with TestClient(app) as client:
        yield client


def wait_for(predicate, timeout: float = 3.0, interval: float = 0.01):
    """Small polling helper for threaded integration tests."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return predicate()
