"""Profiles, actions and command catalog routes."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, HTTPException

from joyflow.api.deps import get_context
from joyflow.api.schemas import OpenFileRequest, ProfileCreateRequest
from joyflow.domain.commands import command_catalog
from joyflow.services.context import AppContext
from joyflow.services.profile_store import ACTIONS_DIRNAME, ProfileError, validate_profile_name

router = APIRouter(prefix="/api", tags=["profiles"])


def _openable_file(path: str) -> bool:
    """Accept ``*.toml`` at the profile root or inside the actions folder."""
    if not path or "\\" in path:
        return False
    candidate = PurePosixPath(path)
    if candidate.suffix != ".toml" or candidate.is_absolute() or ".." in candidate.parts:
        return False
    return str(candidate.parent) in {".", ACTIONS_DIRNAME}


def _active_name(context: AppContext) -> str:
    profile = context.controller.current_profile()
    return profile.name if profile else context.settings_store.get().app.profile


@router.get("/profiles")
def list_profiles(context: AppContext = Depends(get_context)) -> dict:
    active = _active_name(context)
    items = [
        context.profiles.summarize(name, active=name == active)
        for name in context.profiles.list_names()
    ]
    return {"profiles": items, "active": active}


@router.post("/profiles")
def create_profile(payload: ProfileCreateRequest, context: AppContext = Depends(get_context)) -> dict:
    try:
        name = validate_profile_name(payload.name)
        profile = context.profiles.create(name, payload.from_profile)
    except ProfileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    activated = False
    if payload.activate:
        activated = context.controller.activate_profile(name)
    context.database.log_event("info", "profile", f"Profil « {name} » créé")
    summary = context.profiles.summarize(name, active=activated or _active_name(context) == name)
    return {"profile": summary, "activated": activated, "errors": list(profile.errors)}


@router.post("/profiles/reload")
def reload_profile(context: AppContext = Depends(get_context)) -> dict:
    if not context.controller.reload_profile():
        raise HTTPException(status_code=400, detail="Impossible de recharger le profil courant.")
    status = context.controller.status()
    return {
        "profile": status["profile"],
        "errors": status["config_errors"],
        "warnings": status["config_warnings"],
    }


@router.post("/profiles/{name}/activate")
def activate_profile(name: str, context: AppContext = Depends(get_context)) -> dict:
    if not context.controller.activate_profile(name):
        raise HTTPException(
            status_code=400,
            detail=f"Profil introuvable ou invalide : '{name}'.",
        )
    return {"profile": name, "status": context.controller.status()}


@router.delete("/profiles/{name}")
def delete_profile(name: str, context: AppContext = Depends(get_context)) -> dict:
    active = _active_name(context)
    if name == active:
        raise HTTPException(status_code=400, detail="Impossible de supprimer le profil actif.")
    try:
        context.profiles.delete(name)
    except ProfileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    context.database.log_event("info", "profile", f"Profil « {name} » supprimé")
    return {"deleted": name}


@router.get("/actions")
def actions(context: AppContext = Depends(get_context)) -> dict:
    profile = context.controller.current_profile()
    if profile is None:
        raise HTTPException(status_code=503, detail="Le contrôleur n'est pas démarré.")
    actions = []
    for action in profile.actions:
        actions.append(
            {
                "name": action.name,
                "label": action.label,
                "mode": action.mode,
                "button": action.source,
                "trigger": action.trigger,
                "kind": action.kind,
                "commands": list(action.raw_commands),
                "repeat_ms": action.repeat_ms,
                "enabled": action.enabled,
                "errors": list(action.errors),
                "warnings": list(action.warnings),
            }
        )
    counts: dict[str, int] = {}
    for item in actions:
        counts[item["mode"]] = counts.get(item["mode"], 0) + 1
    behaviors = {definition.name: definition.behavior for definition in profile.mode_defs}
    return {
        "profile": profile.name,
        "description": profile.description,
        "modes": [
            {"name": mode, "action_count": counts.get(mode, 0), "behavior": behaviors.get(mode, "toggle")}
            for mode in profile.modes
        ],
        "actions": actions,
        "errors": list(profile.errors),
        "warnings": list(profile.warnings),
    }


@router.get("/profile")
def profile_detail(context: AppContext = Depends(get_context)) -> dict:
    detail = context.controller.profile_detail()
    if detail is None:
        raise HTTPException(status_code=503, detail="Le contrôleur n'est pas démarré.")
    return detail


@router.get("/commands")
def commands() -> dict:
    return {"commands": command_catalog()}


@router.post("/profiles/{name}/open")
def open_profile_folder(name: str, context: AppContext = Depends(get_context)) -> dict:
    try:
        folder = context.profiles.open_folder(name)
        os.startfile(folder)  # type: ignore[attr-defined]
    except (ProfileError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"opened": str(folder)}


@router.post("/profiles/{name}/open-file")
def open_profile_file(name: str, payload: OpenFileRequest, context: AppContext = Depends(get_context)) -> dict:
    if not _openable_file(payload.path):
        raise HTTPException(status_code=400, detail="Fichier non autorisé.")
    try:
        folder = context.profiles.open_folder(name)
        target: Path = folder / payload.path
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Fichier absent : {payload.path}")
        os.startfile(target)  # type: ignore[attr-defined]
    except ProfileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"opened": str(target)}
