"""Screen placement shared by the overlay panels (keyboard, macro picker).

A panel is placed either by a named preset (``"center"``, ``"bottom"``,
``"top"``, ``"left"``, ``"right"``) or — axis by axis — by explicit pixel
offsets measured from the LEFT screen edge (``x``) and the TOP edge (``y``),
as chosen in ``data/settings.toml``. An unset offset (``None``) keeps the
preset for that axis. The final corner is always clamped so the panel stays
entirely on the primary screen, whatever the settings say.
"""

from __future__ import annotations

PANEL_POSITIONS = ("center", "bottom", "top", "left", "right")

_EDGE_MARGIN = 12  # gap for the top/left/right presets
# "bottom" preset: gap above the Windows taskbar. A bit more than the bare
# minimum so the panel floats clearly higher ("un peu en bas de l'écran"
# sans toucher la barre des tâches).
_BOTTOM_MARGIN = 200

_MAX_OFFSET = 10000  # sanity cap for hand-edited settings.toml values


def clean_offset(value: object) -> int | None:
    """Coerce a custom edge offset: ``None`` when unset or invalid, else px.

    Valid values are integers in ``0.._MAX_OFFSET`` — plain pixels from the
    LEFT (``x``) or TOP (``y``) screen edge. Anything else (missing key,
    wrong type, negative) means "no custom position for this axis": the
    named preset applies.
    """
    if value is None:
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    if number < 0 or number > _MAX_OFFSET:
        return None
    return number


def panel_origin(
    width: int,
    height: int,
    screen_w: int,
    screen_h: int,
    position: str = "center",
    x: int | None = None,
    y: int | None = None,
) -> tuple[int, int]:
    """Top-left corner ``(x, y)`` of a panel of ``width`` x ``height``.

    ``position`` picks the preset; ``x``/``y`` override it axis by axis when
    they are set (offsets in px from the left/top screen edges). ``None``
    keeps the preset for that axis. Unknown presets fall back to ``center``
    and the result never leaves the primary screen.
    """
    placement = position if position in PANEL_POSITIONS else "center"
    if placement == "bottom":
        px, py = (screen_w - width) // 2, screen_h - height - _BOTTOM_MARGIN
    elif placement == "top":
        px, py = (screen_w - width) // 2, _EDGE_MARGIN
    elif placement == "left":
        px, py = _EDGE_MARGIN, (screen_h - height) // 2
    elif placement == "right":
        px, py = screen_w - width - _EDGE_MARGIN, (screen_h - height) // 2
    else:  # center (also the fallback for unknown values)
        px, py = (screen_w - width) // 2, (screen_h - height) // 2
    if x is not None:
        px = x
    if y is not None:
        py = y
    # Clamp both axes: even a custom position must keep the panel on screen.
    px = max(0, min(px, screen_w - width))
    py = max(0, min(py, screen_h - height))
    return px, py


__all__ = ["PANEL_POSITIONS", "clean_offset", "panel_origin"]
