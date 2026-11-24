"""Status, Joy control, gamepad and activity routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from joyflow import __version__
from joyflow.api.deps import get_context
from joyflow.api.schemas import JoyRequest, ModeRequest
from joyflow.services.context import AppContext

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/health")
def health(context: AppContext = Depends(get_context)) -> dict:
    return {
        "status": "ok",
        "app": "joyflow",
        "version": __version__,
        "uptime_s": round(__import__("time").time() - context.started_at, 1),
    }


@router.get("/status")
def status(context: AppContext = Depends(get_context)) -> dict:
    payload = context.controller.status()
    payload["version"] = __version__
    return payload


@router.post("/joy")
def set_joy(payload: JoyRequest, context: AppContext = Depends(get_context)) -> dict:
    enabled = context.controller.set_joy(payload.enabled)
    return {"joy_enabled": enabled}


@router.post("/joy/toggle")
def toggle_joy(context: AppContext = Depends(get_context)) -> dict:
    return {"joy_enabled": context.controller.toggle_joy()}


@router.post("/mode")
def set_mode(payload: ModeRequest, context: AppContext = Depends(get_context)) -> dict:
    if not context.controller.set_mode(payload.name):
        raise HTTPException(status_code=400, detail=f"Mode inconnu : '{payload.name}'")
    return {"mode": payload.name}


@router.get("/gamepad")
def gamepad(context: AppContext = Depends(get_context)) -> dict:
    return context.controller.gamepad_snapshot()


@router.get("/stats")
def stats(context: AppContext = Depends(get_context), limit: int = Query(default=6, ge=1, le=20)) -> dict:
    return {"top_actions": context.database.top_actions(limit=limit)}
