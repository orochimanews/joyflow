"""Filesystem layout helpers.

The application must work both from a source checkout and from a frozen
PyInstaller executable. User data always lives next to the executable in the
frozen build, so the same ``data/`` folder is shared by dev and dist.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """Directory that owns ``data/`` and ``frontend/``.

    Frozen: directory containing ``Joyflow.exe``.
    Source: repository root (two levels above ``src/joyflow``).
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Return the active data directory (overridable for tests)."""
    override = os.getenv("JOYFLOW_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return project_root() / "data"


def frontend_dist_dir() -> Path:
    """Return the built frontend directory."""
    if is_frozen():
        bundle_root = Path(getattr(sys, "_MEIPASS", project_root()))
        return bundle_root / "frontend"
    return project_root() / "frontend" / "dist"


def resources_dir() -> Path:
    """Return the bundled default resources directory."""
    if is_frozen():
        bundle_root = Path(getattr(sys, "_MEIPASS", project_root()))
        return bundle_root / "joyflow_resources"
    return Path(__file__).resolve().parent / "resources"


def default_profiles_dir() -> Path:
    """Return the directory with bundled default profiles."""
    return resources_dir() / "profiles"


def ensure_directory(path: Path) -> Path:
    """Create ``path`` (and parents) when missing and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
