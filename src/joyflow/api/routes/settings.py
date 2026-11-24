"""Settings, logs and system-folder routes."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError

from joyflow.api.deps import get_context
from joyflow.api.schemas import OpenFileRequest, SettingsUpdateRequest
from joyflow.services.context import AppContext

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def get_settings(context: AppContext = Depends(get_context)) -> dict:
    settings = context.settings_store.get()
    data_dir = context.config.data_dir
    return {
        "settings": settings.model_dump(),
        "paths": {
            "data_dir": str(data_dir),
            "settings_file": str(context.settings_store.path),
        },
        "hotkey_status": {
            "configured": context.controller.status()["hotkey"]["configured"],
            "error": context.controller.status()["hotkey"]["error"],
        },
        "load_error": context.settings_store.last_error,
    }


@router.put("/settings")
def update_settings(payload: SettingsUpdateRequest, context: AppContext = Depends(get_context)) -> dict:
    patch = payload.model_dump(exclude_none=True)
    if not patch:
        return {"settings": context.settings_store.get().model_dump()}

    target_profile = patch.get("app", {}).get("profile")
    if target_profile and not context.profiles.exists(target_profile):
        raise HTTPException(status_code=400, detail=f"Profil introuvable : '{target_profile}'.")
    try:
        settings = context.settings_store.update(patch)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_url=False)) from exc

    if target_profile and not context.controller.activate_profile(target_profile):
        raise HTTPException(status_code=400, detail="Impossible de charger ce profil.")
    context.controller.on_settings_changed(settings)
    context.overlay.apply_settings(settings)
    context.database.log_event("info", "settings", "Paramètres enregistrés")
    status = context.controller.status()
    return {
        "settings": settings.model_dump(),
        "hotkey_status": {
            "configured": status["hotkey"]["configured"],
            "error": status["hotkey"]["error"],
        },
    }


@router.get("/logs")
def logs(
    context: AppContext = Depends(get_context),
    limit: int = Query(default=100, ge=1, le=500),
    level: str | None = Query(default=None, pattern="^(debug|info|warning|error)$"),
) -> dict:
    return {"events": context.database.recent_events(limit=limit, level=level)}


@router.post("/system/open-data")
def open_data_folder(context: AppContext = Depends(get_context)) -> dict:
    try:
        os.startfile(context.config.data_dir)  # type: ignore[attr-defined]
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"opened": str(context.config.data_dir)}


@router.post("/system/open-file")
def open_data_file(payload: OpenFileRequest, context: AppContext = Depends(get_context)) -> dict:
    """Open a file located inside the data directory (whitelist by extension)."""
    data_dir: Path = context.config.data_dir
    candidate = (data_dir / payload.path).resolve()
    try:
        candidate.relative_to(data_dir.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin hors du dossier data.") from exc
    if candidate.suffix.lower() not in {".toml", ".md", ".json"} or not candidate.exists():
        raise HTTPException(status_code=400, detail="Fichier non autorisé ou absent.")
    try:
        os.startfile(candidate)  # type: ignore[attr-defined]
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"opened": str(candidate)}
