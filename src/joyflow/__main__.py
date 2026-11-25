"""Joyflow CLI entry point: ``python -m joyflow`` / ``uv run joyflow``."""

from __future__ import annotations

import argparse
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from joyflow import __version__
from joyflow.config import AppConfig
from joyflow.logging_setup import ensure_standard_streams, setup_logging
from joyflow.services.app_exit import spawn_relauncher
from joyflow.services.context import build_context
from joyflow.services.single_instance import SingleInstanceLock
from joyflow.ui.window import run_window

LOGGER = logging.getLogger("joyflow.main")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="joyflow", description="Control your computer with a gamepad.")
    parser.add_argument(
        "--headless",
        dest="headless",
        action="store_true",
        help="Run without the control window (the mode square still shows).",
    )
    parser.add_argument("--no-hotkeys", action="store_true", help="Do not register global shortcuts.")
    parser.add_argument("--no-overlay", action="store_true", help="Do not show the mode indicator square.")
    parser.add_argument(
        "--delay-start",
        type=float,
        default=0.0,
        help=argparse.SUPPRESS,  # used by restart() to let the old instance exit
    )
    parser.add_argument("--version", action="version", version=f"Joyflow {__version__}")
    return parser.parse_args(argv)


def _shutdown(context) -> None:  # noqa: ANN001
    def _step(label: str, action) -> None:  # noqa: ANN001
        try:
            action()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Error while stopping the %s", label)

    # Stop every subsystem concurrently: the slowest join sets the wait
    # instead of the sum of all joins (seconds instead of ~10 s serial).
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="joyflow-shutdown") as pool:
        futures = (
            pool.submit(_step, "mode overlay", context.overlay.stop),
            pool.submit(_step, "controller", context.controller.stop),
        )
        for future in futures:
            future.result()
    _step("database", context.database.close)
    LOGGER.info("Joyflow stopped")


def _exit_from_command(context, restart: bool) -> None:  # noqa: ANN001
    """Quit the app (on a detached thread) for quit()/restart() commands."""
    try:
        if restart:
            try:
                spawn_relauncher()
            except Exception:  # noqa: BLE001
                LOGGER.exception("Restart cancelled: unable to spawn the new instance")
        _shutdown(context)
    finally:
        os._exit(0)


def main(argv: list[str] | None = None) -> int:
    ensure_standard_streams()
    args = parse_args(argv)
    if args.delay_start > 0:
        # restart(): give the previous instance time to release the lock.
        time.sleep(args.delay_start)

    config = AppConfig.load()
    logger = setup_logging(config.data_dir, config.log_level)
    logger.info("Joyflow %s starting (env=%s)", __version__, config.env)

    lock = SingleInstanceLock(config.data_dir)
    # restart() relaunches with --delay-start: still retry a little in case
    # the old instance takes longer than expected to shut down.
    if not lock.acquire(timeout_s=8.0 if args.delay_start else 0.5):
        logger.error(
            "Une instance Joyflow est déjà en cours (verrou %s). "
            "Ferme-la ou supprime le verrou si le processus est bien mort.",
            lock.path,
        )
        return 1

    context = build_context(config, enable_global_hotkeys=not args.no_hotkeys)
    context.controller.start()

    # The mode square is independent of the main window: show it in headless
    # mode too, unless explicitly disabled (useful for test/CI runs).
    if not args.no_overlay:
        context.overlay.start()

    # quit()/restart() commands go through here.
    context.app_exit.set_handler(lambda restart: _exit_from_command(context, restart))

    try:
        if args.headless or not config.open_window:
            logger.info("Joyflow is running without a window (headless)")
            while True:
                time.sleep(0.5)
        else:
            try:
                run_window(context)
            except Exception:  # noqa: BLE001 - Tk/customtkinter may be unavailable
                logger.exception("Unable to open the control window")
                logger.info("Joyflow keeps running headless; close this console to stop it")
                while True:
                    time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        _shutdown(context)
        lock.release()
        # Everything is closed and flushed; interpreter teardown with the
        # leftover daemon threads (pynput, pygame, Tk) can stall the console
        # for several seconds on Windows, so leave immediately.
        os._exit(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
