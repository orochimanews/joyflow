"""Tests for app_exit: relaunch command and PyInstaller restart handling."""

from __future__ import annotations

import subprocess
import sys
from unittest import mock

from joyflow.services.app_exit import relaunch_command, spawn_relauncher


def test_relaunch_command_runs_the_module_in_dev(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "argv", ["/some/python", "--headless"])
    assert relaunch_command() == [sys.executable, "-m", "joyflow", "--headless"]


def test_relaunch_command_reruns_the_executable_when_frozen(monkeypatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["Joyflow.exe", "--headless"])
    assert relaunch_command() == [sys.executable, "--headless"]


def test_spawn_relauncher_resets_pyinstaller_environment(monkeypatch) -> None:
    """The relaunched process must boot as a fresh PyInstaller top-level process.

    Without PYINSTALLER_RESET_ENVIRONMENT, PyInstaller >= 6.10 treats the
    relaunched exe as a worker sub-process reusing the parent _MEI directory,
    which the dying instance deletes: the new instance then crashes with
    ModuleNotFoundError (e.g. "_sqlite3").
    """
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["Joyflow.exe"])
    monkeypatch.setattr(sys, "platform", "win32")
    captured = {}
    with mock.patch.object(subprocess, "Popen", autospec=True) as popen:
        popen.side_effect = lambda cmd, **kwargs: captured.update(
            cmd=cmd, kwargs=kwargs
        ) or mock.Mock()
        spawn_relauncher(delay_s=2.5)
    assert captured["cmd"] == [sys.executable, "--delay-start", "2.5"]
    assert captured["kwargs"]["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_spawn_relauncher_keeps_environment_in_dev(monkeypatch) -> None:
    """No PyInstaller reset outside a frozen build (nothing to reset)."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "argv", ["/some/python", "-m", "joyflow"])
    monkeypatch.setattr(sys, "platform", "win32")
    captured = {}
    with mock.patch.object(subprocess, "Popen", autospec=True) as popen:
        popen.side_effect = lambda cmd, **kwargs: captured.update(
            kwargs=kwargs
        ) or mock.Mock()
        spawn_relauncher(delay_s=2.5)
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in captured["kwargs"]["env"]
