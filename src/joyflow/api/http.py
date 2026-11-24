"""FastAPI application factory and static frontend serving."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from joyflow import __version__
from joyflow.api.routes import app as app_routes
from joyflow.api.routes import overlay, profiles, settings, status
from joyflow.paths import frontend_dist_dir
from joyflow.services.context import AppContext

LOGGER = logging.getLogger("joyflow.api")

_MISSING_UI = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>Joyflow</title>
<style>body{font-family:Segoe UI,Arial,sans-serif;background:#12151c;color:#e7ecf3;
padding:2rem;max-width:720px;margin:auto}code{background:#202636;padding:.15rem .35rem;
border-radius:4px}a{color:#54d6b6}</style></head>
<body><h1>Joyflow</h1>
<p>L'interface n'est pas encore compilée.</p>
<p>Lance <code>pnpm --dir frontend build</code> ou utilise <code>dev.bat</code>
pour le mode développement avec Vite.</p>
<p>L'API reste disponible sur <a href="/api/status">/api/status</a>.</p>
</body></html>"""


def create_app(context: AppContext) -> FastAPI:
    app = FastAPI(
        title="Joyflow",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.context = context

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^http://(127\.0\.0\.1|localhost):\d+$",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(status.router)
    app.include_router(app_routes.router)
    app.include_router(profiles.router)
    app.include_router(settings.router)
    app.include_router(overlay.router)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):  # noqa: ANN001
        LOGGER.exception("Unhandled API error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur."})

    dist = frontend_dist_dir()
    if dist.exists() and (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    else:
        LOGGER.warning("Frontend build not found at %s", dist)

        @app.get("/", response_class=HTMLResponse)
        def _missing_ui() -> str:
            return _MISSING_UI

    return app
