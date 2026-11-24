from __future__ import annotations

import pytest

from joyflow.domain.pointer import accumulate, apply_curve, radial_deadzone, smooth_velocity


def test_radial_deadzone_ignores_center():
    assert radial_deadzone(0.0, 0.0, 0.2) == (0.0, 0.0)
    assert radial_deadzone(0.1, 0.1, 0.2) == (0.0, 0.0)


def test_radial_deadzone_rescales_remaining_range():
    x, y = radial_deadzone(0.6, 0.0, 0.2)
    assert x == pytest.approx(0.5)
    assert y == 0.0

    x, y = radial_deadzone(1.0, 0.0, 0.2)
    assert x == pytest.approx(1.0)
    assert y == 0.0


def test_radial_deadzone_preserves_direction():
    x, y = radial_deadzone(0.3, 0.4, 0.2)
    assert x > 0 and y > 0
    assert x / y == pytest.approx(0.75)


def test_apply_curve_is_symmetric():
    assert apply_curve(0.5, 2.0) == pytest.approx(0.25)
    assert apply_curve(-0.5, 2.0) == pytest.approx(-0.25)
    assert apply_curve(0.0, 2.0) == 0.0


def test_smooth_velocity_instant_and_snapping():
    assert smooth_velocity(100.0, 300.0, 0.1, 0.0) == 300.0
    assert smooth_velocity(2.0, 0.0, 0.1, 0.1) == 0.0
    value = smooth_velocity(0.0, 1000.0, 0.01, 0.1)
    assert 0.0 < value < 1000.0


def test_smooth_velocity_stops_immediately_on_release():
    # Ice-rink guard: releasing the stick (target == 0) must stop the cursor
    # right away, whatever the inertia or the previous speed.
    assert smooth_velocity(1150.0, 0.0, 0.008, 0.08) == 0.0
    assert smooth_velocity(1150.0, 0.0, 0.1, 0.5) == 0.0


def test_accumulate_keeps_fraction_for_both_signs():
    step, residual = accumulate(0.0, 0.6)
    assert (step, residual) == (0, pytest.approx(0.6))
    step, residual = accumulate(residual, 0.6)
    assert (step, residual) == (1, pytest.approx(0.2))

    step, residual = accumulate(0.0, -1.5)
    assert (step, residual) == (-1, pytest.approx(-0.5))
