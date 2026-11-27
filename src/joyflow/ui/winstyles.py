"""Windows-only styles shared by the overlay windows (mode square, panels).

The overlays are HUD elements, not programs: they must stay out of the
taskbar, Alt-Tab and the Win+Tab task view, and ideally live attached to the
Joyflow control window instead of appearing as their own application. On
Windows this means ``WS_EX_TOOLWINDOW`` (excluded from the shell's window
lists), ``WS_EX_NOACTIVATE`` (never activated by a click, for the overlays
that must never take the focus) and an *owner* window (``GWL_HWNDPARENT``):
an owned toolwindow is grouped with its owner and no longer listed by
Win+Tab at all.

Tk nests each widget inside a wrapper hierarchy, and can silently recreate
that wrapper while a borderless window maps: the styles set once are then
lost. That is why :func:`apply_overlay_styles` is idempotent and cheap —
overlay pump loops call it again on every tick instead of trusting a single
application at show time.
"""

from __future__ import annotations

import logging

LOGGER = logging.getLogger("joyflow.ui.winstyles")

# GWL_EXSTYLE flags. WS_EX_TRANSPARENT (click-through) is deliberately NOT
# used: on Windows it makes Tk's layered window fully invisible.
_GWL_EXSTYLE = -20
_GWL_HWNDPARENT = -8
_GA_ROOT = 2
_WS_EX_NOACTIVATE = 0x08000000
_WS_EX_TOOLWINDOW = 0x00000080
_SWP_FRAMECHANGED = 0x0020
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010


def _user32():
    """The user32 module with LONG_PTR-correct signatures for the helpers.

    ``ctypes`` prototypes every function as ``int`` by default, which would
    truncate 64-bit window handles.
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    get_ptr = getattr(user32, "GetWindowLongPtrW", None)
    if get_ptr is None:  # 32-bit Python keeps the plain variants
        get_ptr, set_ptr = user32.GetWindowLongW, user32.SetWindowLongW
    else:
        set_ptr = user32.SetWindowLongPtrW
    get_ptr.restype = ctypes.c_ssize_t
    get_ptr.argtypes = [wintypes.HWND, ctypes.c_int]
    set_ptr.restype = ctypes.c_ssize_t
    set_ptr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
    return user32, get_ptr, set_ptr


def toplevel_hwnd(widget) -> int:  # noqa: ANN001 - any Tk widget
    """HWND of the real Windows top-level window owning a Tk ``widget``.

    The shell (taskbar, Alt-Tab, Win+Tab) only sees the root of the wrapper
    hierarchy, never the Tk inner widget itself.
    """
    hwnd = int(widget.winfo_id())
    root = _user32()[0].GetAncestor(hwnd, _GA_ROOT)
    return int(root or hwnd)


def apply_overlay_styles(hwnd: int, *, owner_hwnd: int = 0, no_activate: bool = True) -> None:
    """Keep a top-level window out of the taskbar, Alt-Tab and Win+Tab.

    ``owner_hwnd`` attaches the window to another top-level window (the
    Joyflow control window): the overlay then lives with it instead of
    showing up as its own program. Passing ``owner_hwnd=0`` for a window
    that is currently owned *detaches* it on purpose (the mode square does
    this while its owner is minimized, see :func:`is_minimized`). Cheap and
    idempotent — nothing is written when the styles and the owner already
    match, so pump loops may call it on every tick to survive Tk recreating
    the wrapper window.
    """
    if not hwnd:
        return
    try:
        user32, get_ptr, set_ptr = _user32()
        wanted = _WS_EX_TOOLWINDOW | (_WS_EX_NOACTIVATE if no_activate else 0)
        style = int(get_ptr(hwnd, _GWL_EXSTYLE))
        owner = int(get_ptr(hwnd, _GWL_HWNDPARENT))
        if style & wanted == wanted and owner == owner_hwnd:
            return
        set_ptr(hwnd, _GWL_EXSTYLE, style | wanted)
        if owner != owner_hwnd and (not owner_hwnd or user32.IsWindow(owner_hwnd)):
            set_ptr(hwnd, _GWL_HWNDPARENT, owner_hwnd)
        user32.SetWindowPos(
            hwnd,
            0,
            0,
            0,
            0,
            0,
            _SWP_FRAMECHANGED | _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOZORDER | _SWP_NOACTIVATE,
        )
    except Exception:  # noqa: BLE001 - purely cosmetic window styles
        LOGGER.debug("Overlay window styles not applied", exc_info=True)


def is_minimized(hwnd: int) -> bool:
    """True while ``hwnd`` is minimized (iconic), whatever its Tk state."""
    if not hwnd:
        return False
    try:
        return bool(_user32()[0].IsIconic(hwnd))
    except Exception:  # noqa: BLE001 - a failed probe must not kill a pump loop
        LOGGER.debug("IsIconic probe failed", exc_info=True)
        return False


__all__ = ["apply_overlay_styles", "is_minimized", "toplevel_hwnd"]
