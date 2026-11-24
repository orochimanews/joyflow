"""Cursor/scroll maths for analog commands.

Kept free of I/O so the behaviour is unit-testable and easy to tune.
"""

from __future__ import annotations

import math


def radial_deadzone(x: float, y: float, deadzone: float) -> tuple[float, float]:
    """Apply a radial deadzone and rescale the remaining range to 0..1.

    A radial deadzone avoids the 'square' feel of per-axis deadzones: small
    diagonal movements are ignored like small straight movements.
    """
    magnitude = math.hypot(x, y)
    if magnitude <= deadzone or magnitude == 0.0:
        return (0.0, 0.0)
    scaled = min(1.0, (magnitude - deadzone) / max(1e-6, 1.0 - deadzone))
    return (x / magnitude * scaled, y / magnitude * scaled)


def apply_curve(value: float, exponent: float) -> float:
    """Apply a symmetric power curve while preserving the sign."""
    if value == 0.0:
        return 0.0
    return math.copysign(abs(value) ** exponent, value)


def smooth_velocity(current: float, target: float, dt: float, accel: float) -> float:
    """Exponential smoothing, frame-rate independent.

    ``accel=0`` gives instant response. Higher values add inertia which makes
    small corrections easier. The stop is always immediate: when the stick is
    released (``target == 0``) the velocity halts right away instead of
    decaying, so there is no ice-rink glide. Very small residual speeds snap
    to zero to avoid endless cursor drift.
    """
    if target == 0.0:
        return 0.0
    if accel <= 0.0:
        result = target
    else:
        alpha = 1.0 - math.exp(-dt / max(0.001, accel))
        result = current + (target - current) * alpha
    if abs(result) < 4.0 and abs(target) < 1.0:
        return 0.0
    return result


def accumulate(residual: float, delta: float) -> tuple[int, float]:
    """Split a float delta into an integer step plus the remaining fraction."""
    total = residual + delta
    step = int(total)  # truncates toward zero, fine for both signs near 0
    return step, total - step
