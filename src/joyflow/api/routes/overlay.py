"""Stored macros and the macro picker overlay routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from joyflow.api.deps import get_context
from joyflow.api.schemas import OverlaySelectRequest
from joyflow.services.context import AppContext

router = APIRouter(prefix="/api", tags=["macros"])


@router.get("/macros")
def macros(context: AppContext = Depends(get_context)) -> dict:
    profile = context.controller.current_profile()
    if profile is None:
        raise HTTPException(status_code=503, detail="Le contrôleur n'est pas démarré.")
    items = [
        {
            "name": macro.name,
            "label": macro.display_name,
            "commands": list(macro.raw_commands),
            "enabled": macro.enabled,
            "errors": list(macro.errors),
        }
        for macro in profile.macros
    ]
    return {"profile": profile.name, "macros": items}


@router.get("/overlay")
def overlay_state(context: AppContext = Depends(get_context)) -> dict:
    """Session of the macro picker, consumed by the overlay page."""
    return context.controller.macro_picker.state()


@router.post("/overlay/select")
def overlay_select(
    payload: OverlaySelectRequest,
    context: AppContext = Depends(get_context),
) -> dict:
    if not context.controller.macro_picker.select(payload.name):
        raise HTTPException(
            status_code=400,
            detail=f"Sélecteur fermé ou macro inconnue : '{payload.name}'.",
        )
    return {"selected": payload.name}


@router.post("/overlay/cancel")
def overlay_cancel(context: AppContext = Depends(get_context)) -> dict:
    cancelled = context.controller.macro_picker.cancel()
    return {"cancelled": cancelled}
