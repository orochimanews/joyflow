"""Joyflow CLI entry point: ``python -m joyflow`` / ``uv run joyflow``."""

from __future__ import annotations

import argparse
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from joyflow import __version__
from joyflow.api.http import create_app
from joyflow.config import AppConfig
from joyflow.logging_setup import ensure_standard_streams, setup_logging
from joyflow.services.app_exit import spawn_relauncher
from joyflow.services.context import build_context
from joyflow.ui.server import BackendServer, probe_existing_instance, wait_for_url
from joyflow.ui.window import run_window

LOGGER = logging.getLogger("joyflow.main")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="joyflow", description="Control your computer with a gamepad.")
    parser.add_argument("--dev", action="store_true", help="Load the Vite dev server instead of the built UI.")
    parser.add_argument("--devtools", action="store_true", help="Open the window with developer tools.")
    parser.add_argument(
        "--headless",
        "--api-only",
        dest="headless",
        action="store_true",
        help="Run the API without the main window (the mode square still shows).",
    )
    parser.add_argument("--host", help="Override JOYFLOW_HOST.")
    parser.add_argument("--port", type=int, help="Override JOYFLOW_PORT.")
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


def _shutdown(server: BackendServer, context) -> None:  # noqa: ANN001
    def _step(label: str, action) -> None:  # noqa: ANN001
        try:
            action()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Error while stopping the %s", label)

    # Stop every subsystem concurrently: the slowest join sets the wait
    # instead of the sum of all joins (seconds instead of ~10 s serial).
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="joyflow-shutdown") as pool:
        futures = (
            pool.submit(_step, "API server", server.stop),
            pool.submit(_step, "mode overlay", context.overlay.stop),
            pool.submit(_step, "controller", context.controller.stop),
        )
        for future in futures:
            future.result()
    _step("database", context.database.close)
    LOGGER.info("Joyflow stopped")


def _exit_from_command(server: BackendServer, context, restart: bool) -> None:  # noqa: ANN001
    """Quit the app (on a detached thread) for quit()/restart() commands."""
    try:
        if restart:
            try:
                spawn_relauncher()
            except Exception:  # noqa: BLE001
                LOGGER.exception("Restart cancelled: unable to spawn the new instance")
        _shutdown(server, context)
    finally:
        os._exit(0)


def main(argv: list[str] | None = None) -> int:
    ensure_standard_streams()
    args = parse_args(argv)
    if args.delay_start > 0:
        # restart(): give the previous instance time to release the port.
        time.sleep(args.delay_start)
    if args.port:
        os.environ["JOYFLOW_PORT"] = str(args.port)
    if args.host:
        os.environ["JOYFLOW_HOST"] = args.host

    config = AppConfig.load()
    logger = setup_logging(config.data_dir, config.log_level)
    logger.info("Joyflow %s starting (env=%s, port=%s)", __version__, config.env, config.port)

    existing = probe_existing_instance(config.api_base_url)
    if existing is not None:
        logger.error(
            "Une instance Joyflow répond déjà sur %s (uptime %.1fs). "
            "Ferme-la ou choisis un autre port avec JOYFLOW_PORT / --port.",
            config.api_base_url,
            float(existing.get("uptime_s") or 0.0),
        )
        return 1

    context = build_context(config, enable_global_hotkeys=not args.no_hotkeys)
    context.controller.start()

    # The mode square is independent of the main window: show it in headless
    # mode too, unless explicitly disabled (useful for API/browser runs).
    if not args.no_overlay:
        context.overlay.start()

    server = BackendServer(create_app(context), config)
    if not server.start():
        message = (
            f"Le serveur n'a pas pu démarrer sur {config.api_base_url}. "
            "Le port est peut-être déjà utilisé ou bloqué."
        )
        logger.error(message)
        if not args.headless:
            from joyflow.ui.native_fallback import show_fallback_window

            show_fallback_window(config.api_base_url, message)
        _shutdown(server, context)
        os._exit(1)

    # quit()/restart() commands and /api/app/quit|restart go through here.
    context.app_exit.set_handler(
        lambda restart: _exit_from_command(server, context, restart)
    )

    uvicorn_url = config.api_base_url + "/"
    window_url = uvicorn_url
    if args.dev:
        dev_url = config.dev_url.rstrip("/") + "/"
        if wait_for_url(dev_url, seconds=6.0):
            window_url = dev_url
            logger.info("Using Vite dev server at %s", dev_url)
        else:
            logger.warning("Vite dev server unreachable at %s; using the built UI", dev_url)

    try:
        if args.headless or not config.open_window:
            logger.info("Joyflow is running without a window: %s", uvicorn_url)
            while server.running:
                time.sleep(0.5)
        else:
            try:
                run_window(
                    window_url,
                    debug=args.devtools,
                    picker=context.controller.macro_picker,
                    keyboard=context.controller.keyboard_overlay,
                )
            except Exception as exc:  # noqa: BLE001 - webview may be unavailable
                logger.exception("Unable to open the desktop window")
                from joyflow.ui.native_fallback import show_fallback_window

                show_fallback_window(uvicorn_url, f"Détail : {exc}")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        _shutdown(server, context)
        # Everything is closed and flushed; interpreter teardown with the
        # leftover daemon threads (pynput, pygame, webview) can stall the
        # console for several seconds on Windows, so leave immediately.
        os._exit(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
