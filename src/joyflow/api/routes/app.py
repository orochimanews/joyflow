"""Application lifecycle routes: refresh, quit and restart."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from joyflow.api.deps import get_context
from joyflow.services.context import AppContext

router = APIRouter(prefix="/api", tags=["app"])


@router.post("/app/refresh")
def refresh_app(context: AppContext = Depends(get_context)) -> dict:
    """Reload the active profile and re-apply settings (command ``refresh()``)."""
    if not context.controller.refresh_app():
        raise HTTPException(status_code=400, detail="Impossible de recharger le profil actif.")
    return context.controller.status()


@router.post("/app/quit")
def quit_app(context: AppContext = Depends(get_context)) -> dict:
    """Quit Joyflow (command ``quit()``)."""
    if not context.app_exit.request(restart=False):
        raise HTTPException(status_code=503, detail="Arrêt indisponible (gestionnaire absent).")
    return {"quitting": True}


@router.post("/app/restart")
def restart_app(context: AppContext = Depends(get_context)) -> dict:
    """Restart Joyflow: quit then relaunch a fresh instance (command ``restart()``)."""
    if not context.app_exit.request(restart=True):
        raise HTTPException(status_code=503, detail="Redémarrage indisponible (gestionnaire absent).")
    return {"restarting": True}
