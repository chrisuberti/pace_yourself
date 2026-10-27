"""Physical and numerical contracts for longitudinal momentum simulation."""

import numpy as np
import pandas as pd
import pytest

from app.cycling_physics import (
    calculate_longitudinal_acceleration,
    calculate_speed_and_plot,
)
from app.optimization import CourseOptimizer


def _optimizer(**overrides):
    defaults = {
        "critical_power": 250,
        "w_prime": 20000,
        "mass": 80,
        "cda": 0.30,
        "crr": 0.004,
    }
    defaults.update(overrides)
    return CourseOptimizer(**defaults)


class TestLongitudinalForces:
    def test_steady_state_speed_has_near_zero_acceleration(self):
        speed = calculate_speed_and_plot(
            250, mass=80, CdA=0.30, Crr=0.004, gradient=0.02
        )["speed_mps"]

        dynamics = calculate_longitudinal_acceleration(
            power=250,
            speed=speed,
            mass=80,
            CdA=0.30,
            Crr=0.004,
            gradient=0.02,
        )

        assert dynamics["acceleration"] == pytest.approx(0.0, abs=1e-8)

    def test_zero_power_downhill_accelerates_at_moderate_speed(self):
        dynamics = calculate_longitudinal_acceleration(
            power=0,
            speed=5,
            gradient=-0.05,
            mass=80,
            CdA=0.30,
            Crr=0.004,
        )

        assert dynamics["acceleration"] > 0

    def test_zero_power_uphill_decelerates_without_reversing_at_rest(self):
        moving = calculate_longitudinal_acceleration(
            power=0, speed=5, gradient=0.05, mass=80)
        stopped = calculate_longitudinal_acceleration(
            power=0, speed=0, gradient=0.05, mass=80)

        assert moving["acceleration"] < 0
        assert stopped["acceleration"] == 0

    def test_rotational_mass_reduces_acceleration_not_force(self):
        light = calculate_longitudinal_acceleration(
            power=300, speed=5, mass=80, rotational_mass=0)
        heavy = calculate_longitudinal_acceleration(
            power=300, speed=5, mass=80, rotational_mass=4)

        assert heavy["net_force"] == pytest.approx(light["net_force"])
        assert heavy["acceleration"] < light["acceleration"]


class TestDynamicIntegration:
    def test_long_flat_effort_approaches_equilibrium_speed(self):
        optimizer = _optimizer(integration_time_step=0.25)
        equilibrium = optimizer._speed_for_power(
            250, 0.0, allow_fallback=False)

        _, final_speed, _ = optimizer._integrate_distance_step(
            power=250,
            gradient=0.0,
            distance=5000,
            initial_speed=0.0,
        )

        assert final_speed == pytest.approx(equilibrium, rel=0.002)

    def test_smaller_time_steps_converge(self):
        coarse = _optimizer(integration_time_step=0.5)
        fine = _optimizer(integration_time_step=0.1)

        coarse_time, coarse_speed, _ = coarse._integrate_distance_step(
            power=260,
            gradient=0.03,
            distance=2000,
            initial_speed=4.0,
        )
        fine_time, fine_speed, _ = fine._integrate_distance_step(
            power=260,
            gradient=0.03,
            distance=2000,
            initial_speed=4.0,
        )

        assert coarse_time == pytest.approx(fine_time, rel=0.002)
        assert coarse_speed == pytest.approx(fine_speed, rel=0.002)

    def test_speed_carries_across_course_boundaries(self):
        optimizer = _optimizer()
        points = pd.DataFrame({
            "distance": [500.0, 500.0],
            "gradient": [0.0, 0.0],
            "altitude": [100.0, 100.0],
            "wind": [0.0, 0.0],
        })
        powers = np.array([250.0, 250.0])

        continuous = optimizer._simulate_with_acceleration(points, powers)
        first_time, _, _ = optimizer._integrate_distance_step(
            power=250,
            gradient=0.0,
            distance=500,
            initial_speed=0.0,
        )

        assert continuous["times"][1] < first_time
        assert continuous["speeds"][1] >= continuous["speeds"][0]

    def test_zero_power_descent_preserves_forward_motion(self):
        optimizer = _optimizer()

        duration, final_speed, acceleration = (
            optimizer._integrate_distance_step(
                power=0,
                gradient=-0.05,
                distance=500,
                initial_speed=5.0,
            )
        )

        assert duration > 0
        assert final_speed > 5.0
        assert acceleration > 0

    def test_impossible_zero_power_flat_start_is_explicit(self):
        optimizer = _optimizer()

        with pytest.raises(ValueError, match="stalled"):
            optimizer._integrate_distance_step(
                power=0,
                gradient=0.0,
                distance=10,
                initial_speed=0.0,
            )
