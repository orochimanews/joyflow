"""Joyflow CLI entry point: ``python -m joyflow`` / ``uv run joyflow``."""

from __future__ import annotations

import argparse
import logging
import os
import time

from joyflow import __version__
from joyflow.api.http import create_app
from joyflow.config import AppConfig
from joyflow.logging_setup import ensure_standard_streams, setup_logging
from joyflow.services.context import build_context
from joyflow.ui.server import BackendServer, probe_existing_instance, wait_for_url
from joyflow.ui.window import run_window

LOGGER = logging.getLogger("joyflow.main")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="joyflow", description="Control your computer with a gamepad.")
    parser.add_argument("--dev", action="store_true", help="Load the Vite dev server instead of the built UI.")
    parser.add_argument(
        "--headless",
        "--api-only",
        dest="headless",
        action="store_true",
        help="Run the API without opening a desktop window.",
    )
    parser.add_argument("--host", help="Override JOYFLOW_HOST.")
    parser.add_argument("--port", type=int, help="Override JOYFLOW_PORT.")
    parser.add_argument("--no-hotkeys", action="store_true", help="Do not register global shortcuts.")
    parser.add_argument("--version", action="version", version=f"Joyflow {__version__}")
    return parser.parse_args(argv)


def _shutdown(server: BackendServer, context) -> None:  # noqa: ANN001
    try:
        server.stop()
    except Exception:  # noqa: BLE001
        LOGGER.exception("Error while stopping the API server")
    try:
        context.controller.stop()
    except Exception:  # noqa: BLE001
        LOGGER.exception("Error while stopping the controller")
    try:
        context.database.close()
    except Exception:  # noqa: BLE001
        LOGGER.exception("Error while closing the database")


def main(argv: list[str] | None = None) -> int:
    ensure_standard_streams()
    args = parse_args(argv)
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
        return 1

    uvicorn_url = config.api_base_url + "/"
    window_url = uvicorn_url
    if args.dev:
        dev_url = config.dev_url.rstrip("/") + "/"
        if wait_for_url(dev_url, seconds=12.0):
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
                run_window(window_url, debug=args.dev)
            except Exception as exc:  # noqa: BLE001 - webview may be unavailable
                logger.exception("Unable to open the desktop window")
                from joyflow.ui.native_fallback import show_fallback_window

                show_fallback_window(uvicorn_url, f"Détail : {exc}")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        _shutdown(server, context)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
