"""Tobii Eye Tracker integration via Tobii Stream Engine (ctypes).

Provides a small, lazy-loaded wrapper around ``tobii_stream_engine.dll``
(installed with Tobii Experience) plus pure coordinate-conversion helpers
so gaze tracking stays testable and independent of the OS cursor backend.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

_TOBII_ERROR_OK = 0
_TOBII_FIELD_OF_USE_INTERACTIVE = 1
_TOBII_VALIDITY_VALID = 1
_RECENT_SAMPLE_MAX_AGE_S = 0.05

_DEFAULT_DLL_CANDIDATES = (
    Path(r"C:\Program Files\Tobii\Tobii EyeX\tobii_stream_engine.dll"),
    Path(r"C:\Program Files (x86)\Tobii\Tobii EyeX\tobii_stream_engine.dll"),
)


@dataclass(frozen=True)
class GazeSample:
    """Raw normalized gaze sample from the tracker."""

    x: float
    y: float
    timestamp_us: int
    valid: bool


@dataclass(frozen=True)
class GazeCoordinates:
    """Resolved gaze position in both screen pixels and normalized units."""

    px: int
    py: int
    norm_x: float
    norm_y: float
    timestamp_us: int


class GazeTracker(Protocol):
    """Minimal interface for reading gaze samples (injectable in tests)."""

    def read_gaze(self, timeout_ms: int = 200) -> GazeSample | None: ...

    def close(self) -> None: ...


class _TobiiGazePoint(ctypes.Structure):
    _fields_ = [
        ("timestamp_us", ctypes.c_int64),
        ("validity", ctypes.c_int),
        ("position_xy", ctypes.c_float * 2),
    ]


def find_tobii_dll() -> Path | None:
    """Locate ``tobii_stream_engine.dll`` on the current system."""
    env_path = os.environ.get("TOBII_STREAM_ENGINE_DLL", "").strip()
    if env_path:
        candidate = Path(env_path)
        if candidate.is_file():
            return candidate

    for candidate in _DEFAULT_DLL_CANDIDATES:
        if candidate.is_file():
            return candidate

    found = ctypes.util.find_library("tobii_stream_engine")
    if found:
        return Path(found)
    return None


def normalized_to_screen(
    norm_x: float,
    norm_y: float,
    screen_width: int,
    screen_height: int,
    *,
    clamp: bool = True,
) -> tuple[int, int]:
    """Convert normalized ``[0.0, 1.0]`` gaze coordinates to screen pixels."""
    if screen_width <= 0 or screen_height <= 0:
        raise ValueError(f"résolution d'écran invalide : {screen_width}x{screen_height}")

    px = round(norm_x * (screen_width - 1))
    py = round(norm_y * (screen_height - 1))
    if clamp:
        px = max(0, min(screen_width - 1, px))
        py = max(0, min(screen_height - 1, py))
    return px, py


def read_gaze_coordinates(
    tracker: GazeTracker,
    screen_size: tuple[int, int],
    *,
    timeout_ms: int = 200,
    clamp: bool = True,
) -> GazeCoordinates:
    """Read a valid gaze sample and project it onto ``screen_size``."""
    sample = tracker.read_gaze(timeout_ms=timeout_ms)
    if sample is None or not sample.valid:
        raise RuntimeError("aucun point de regard Tobii valide détecté")

    width, height = screen_size
    px, py = normalized_to_screen(sample.x, sample.y, width, height, clamp=clamp)
    return GazeCoordinates(
        px=px,
        py=py,
        norm_x=sample.x,
        norm_y=sample.y,
        timestamp_us=sample.timestamp_us,
    )


def _configure_dll(dll: Any) -> None:
    """Bind ctypes argument and return types for the Stream Engine API."""
    dll.tobii_api_create.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    dll.tobii_api_create.restype = ctypes.c_int

    dll.tobii_api_destroy.argtypes = [ctypes.c_void_p]
    dll.tobii_api_destroy.restype = ctypes.c_int

    dll.tobii_enumerate_local_device_urls.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    dll.tobii_enumerate_local_device_urls.restype = ctypes.c_int

    dll.tobii_device_create.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    dll.tobii_device_create.restype = ctypes.c_int

    dll.tobii_device_destroy.argtypes = [ctypes.c_void_p]
    dll.tobii_device_destroy.restype = ctypes.c_int

    dll.tobii_gaze_point_subscribe.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    dll.tobii_gaze_point_subscribe.restype = ctypes.c_int

    dll.tobii_gaze_point_unsubscribe.argtypes = [ctypes.c_void_p]
    dll.tobii_gaze_point_unsubscribe.restype = ctypes.c_int

    dll.tobii_wait_for_callbacks.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
    dll.tobii_wait_for_callbacks.restype = ctypes.c_int

    dll.tobii_device_process_callbacks.argtypes = [ctypes.c_void_p]
    dll.tobii_device_process_callbacks.restype = ctypes.c_int


class TobiiStreamEngine:
    """Lazy, thread-safe reader for Tobii Eye Tracker gaze coordinates."""

    def __init__(self, dll_path: Path | None = None) -> None:
        self._dll_path = dll_path
        self._lock = threading.RLock()
        self._dll: Any = None
        self._api = ctypes.c_void_p()
        self._device = ctypes.c_void_p()
        self._subscribed = False
        self._latest_sample: GazeSample | None = None
        self._latest_wall_time: float = 0.0
        # Keep ctypes callback objects alive for the lifetime of the subscription.
        self._gaze_cb = ctypes.CFUNCTYPE(
            None, ctypes.POINTER(_TobiiGazePoint), ctypes.c_void_p
        )(self._on_gaze_point)

    def _on_gaze_point(self, ptr: Any, _user_data: Any) -> None:
        point = ptr.contents
        valid = int(point.validity) == _TOBII_VALIDITY_VALID
        if not valid:
            return
        self._latest_sample = GazeSample(
            x=float(point.position_xy[0]),
            y=float(point.position_xy[1]),
            timestamp_us=int(point.timestamp_us),
            valid=True,
        )
        self._latest_wall_time = time.monotonic()

    def _ensure_dll(self) -> Any:
        if self._dll is not None:
            return self._dll
        path = self._dll_path or find_tobii_dll()
        if path is None:
            raise RuntimeError(
                "DLL Tobii introuvable (tobii_stream_engine.dll) — vérifiez Tobii Experience"
            )
        dll = ctypes.CDLL(str(path))
        _configure_dll(dll)
        self._dll = dll
        return dll

    def _open_session(self) -> None:
        if self._subscribed and self._device.value:
            return
        dll = self._ensure_dll()
        api = ctypes.c_void_p()
        rc = dll.tobii_api_create(ctypes.byref(api), None, None)
        if rc != _TOBII_ERROR_OK:
            raise RuntimeError(f"initialisation API Tobii échouée (code {rc})")

        urls: list[bytes] = []
        url_cb = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_void_p)(
            lambda url, _ud: urls.append(url)
        )
        try:
            rc = dll.tobii_enumerate_local_device_urls(api, url_cb, None)
            if rc != _TOBII_ERROR_OK or not urls:
                raise RuntimeError("aucun capteur Tobii détecté")

            device = ctypes.c_void_p()
            rc = dll.tobii_device_create(
                api, urls[0], _TOBII_FIELD_OF_USE_INTERACTIVE, ctypes.byref(device)
            )
            if rc != _TOBII_ERROR_OK:
                raise RuntimeError(f"connexion au capteur Tobii échouée (code {rc})")

            rc = dll.tobii_gaze_point_subscribe(device, self._gaze_cb, None)
            if rc != _TOBII_ERROR_OK:
                dll.tobii_device_destroy(device)
                raise RuntimeError(f"abonnement au regard Tobii échoué (code {rc})")
        except Exception:
            dll.tobii_api_destroy(api)
            raise

        self._api = api
        self._device = device
        self._subscribed = True

    def _close_session(self) -> None:
        dll = self._dll
        if dll is None:
            return
        if self._device.value:
            if self._subscribed:
                try:
                    dll.tobii_gaze_point_unsubscribe(self._device)
                except Exception:  # noqa: BLE001
                    pass
            try:
                dll.tobii_device_destroy(self._device)
            except Exception:  # noqa: BLE001
                pass
        if self._api.value:
            try:
                dll.tobii_api_destroy(self._api)
            except Exception:  # noqa: BLE001
                pass
        self._api = ctypes.c_void_p()
        self._device = ctypes.c_void_p()
        self._subscribed = False
        self._latest_sample = None
        self._latest_wall_time = 0.0

    def _poll_once(self, timeout_ms: int) -> GazeSample | None:
        dll = self._ensure_dll()
        self._open_session()

        # Drain any queued callbacks so we don't mistake an old buffered point for fresh gaze.
        rc = dll.tobii_device_process_callbacks(self._device)
        if rc != _TOBII_ERROR_OK:
            raise RuntimeError(f"lecture des callbacks Tobii échouée (code {rc})")

        previous_ts = self._latest_sample.timestamp_us if self._latest_sample else -1
        deadline = time.monotonic() + max(0.01, timeout_ms / 1000.0)
        while time.monotonic() < deadline:
            rc_wait = dll.tobii_wait_for_callbacks(1, ctypes.byref(self._device))
            if rc_wait == _TOBII_ERROR_OK:
                rc_proc = dll.tobii_device_process_callbacks(self._device)
                if rc_proc != _TOBII_ERROR_OK:
                    raise RuntimeError(f"lecture Tobii interrompue (code {rc_proc})")
                if self._latest_sample and self._latest_sample.timestamp_us != previous_ts:
                    return self._latest_sample

        if (
            self._latest_sample is not None
            and (time.monotonic() - self._latest_wall_time) <= _RECENT_SAMPLE_MAX_AGE_S
        ):
            return self._latest_sample
        return None

    def read_gaze(self, timeout_ms: int = 200) -> GazeSample | None:
        """Read the freshest valid gaze sample within ``timeout_ms``."""
        with self._lock:
            try:
                return self._poll_once(timeout_ms)
            except RuntimeError:
                # Reconnect once if the Tobii service restarted or slept.
                self._close_session()
                return self._poll_once(timeout_ms)

    def close(self) -> None:
        """Release Tobii Stream Engine resources."""
        with self._lock:
            self._close_session()
