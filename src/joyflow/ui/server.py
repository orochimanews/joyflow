"""Uvicorn lifecycle and local URL helpers."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request

import uvicorn
from fastapi import FastAPI

from joyflow.config import AppConfig

LOGGER = logging.getLogger("joyflow.server")


class BackendServer:
    def __init__(self, app: FastAPI, config: AppConfig) -> None:
        self._config = config
        self._thread: threading.Thread | None = None
        self._server = uvicorn.Server(
            uvicorn.Config(
                app,
                host=config.host,
                port=config.port,
                log_level=config.log_level.lower(),
                access_log=False,
                lifespan="off",
            )
        )

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._server.started)

    def start(self, timeout: float = 10.0) -> bool:
        self._thread = threading.Thread(target=self._server.run, name="joyflow-api", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._server.started:
                LOGGER.info("API listening on http://%s:%s", self._config.host, self._config.port)
                return True
            if not self._thread.is_alive():
                return False
            time.sleep(0.05)
        LOGGER.error("API did not start within %.1fs (port %s may be busy)", timeout, self._config.port)
        return False

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


def fetch_json(url: str, timeout: float = 1.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - local URL
            payload = response.read().decode("utf-8", errors="replace")
            data = json.loads(payload)
            return data if isinstance(data, dict) else None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def probe_existing_instance(base_url: str) -> dict | None:
    """Return the health payload when a Joyflow instance already listens."""
    payload = fetch_json(base_url.rstrip("/") + "/api/health", timeout=0.8)
    if payload and payload.get("app") == "joyflow":
        return payload
    return None


def wait_for_url(url: str, seconds: float = 10.0) -> bool:
    """Wait until a URL answers (used to give Vite time to boot)."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.6) as response:  # noqa: S310 - local URL
                if response.status < 500:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    return False
