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

    @pytest.mark.parametrize("power,wind,rho", [
        (250, -5.0, 1.225),   # headwind
        (250, 5.0, 1.225),    # tailwind below rider speed
        (50, 15.0, 1.225),    # tailwind above calm speed: drag must push
        (250, 0.0, 0.9),      # thin air
        (250, -5.0, 1.4),     # dense air into a headwind
    ])
    def test_steady_state_parity_with_wind_and_air_density(
            self, power, wind, rho):
        """Steady-state and dynamic kernels share signed drag and density.

        Regression: the steady-state solver squared relative air speed, so
        a tailwind faster than the rider resisted instead of pushing, while
        the dynamic kernel already used signed drag.
        """
        speed = calculate_speed_and_plot(
            power, mass=80, CdA=0.30, Crr=0.004, gradient=0.0,
            v_wind=wind, rho=rho,
        )["speed_mps"]

        dynamics = calculate_longitudinal_acceleration(
            power=power,
            speed=speed,
            mass=80,
            CdA=0.30,
            Crr=0.004,
            gradient=0.0,
            v_wind=wind,
            rho=rho,
        )

        assert dynamics["acceleration"] == pytest.approx(0.0, abs=1e-8)

    def test_strong_tailwind_pushes_rider_past_calm_speed(self):
        calm = calculate_speed_and_plot(
            50, mass=80, CdA=0.30, Crr=0.004)["speed_mps"]
        pushed = calculate_speed_and_plot(
            50, mass=80, CdA=0.30, Crr=0.004, v_wind=15.0)["speed_mps"]

        assert pushed > 15.0 > calm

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


class TestOptimizerAirDensity:
    """Air density is explicit plumbing; defaults preserve prior behavior."""

    def test_default_density_matches_explicit_standard_density(self):
        optimizer = _optimizer()

        assert optimizer._speed_for_power(
            250, 0.0, allow_fallback=False) == pytest.approx(
                optimizer._speed_for_power(
                    250, 0.0, allow_fallback=False, air_density=1.225))

    def test_thinner_air_is_faster_steady_state_and_dynamic(self):
        optimizer = _optimizer()

        thin = optimizer._speed_for_power(
            250, 0.0, allow_fallback=False, air_density=0.9)
        standard = optimizer._speed_for_power(
            250, 0.0, allow_fallback=False, air_density=1.225)
        assert thin > standard

        thin_time, thin_speed, _ = optimizer._integrate_distance_step(
            power=250, gradient=0.0, distance=1000,
            initial_speed=standard, air_density=0.9)
        standard_time, standard_speed, _ = optimizer._integrate_distance_step(
            power=250, gradient=0.0, distance=1000,
            initial_speed=standard, air_density=1.225)
        assert thin_time < standard_time
        assert thin_speed > standard_speed

    @pytest.mark.parametrize("air_density", [0.0, -1.0, np.nan, np.inf])
    def test_invalid_air_density_is_rejected_not_fallen_back(
            self, air_density):
        optimizer = _optimizer()

        with pytest.raises(ValueError, match="Air density"):
            optimizer._speed_for_power(250, 0.0, air_density=air_density)
        with pytest.raises(ValueError, match="Air density"):
            optimizer._integrate_distance_step(
                power=250, gradient=0.0, distance=100,
                initial_speed=5.0, air_density=air_density)

    @pytest.mark.parametrize("wind", [np.nan, np.inf, -np.inf])
    def test_non_finite_wind_is_rejected_not_fallen_back(self, wind):
        optimizer = _optimizer()

        with pytest.raises(ValueError, match="wind finite"):
            optimizer._speed_for_power(250, 0.0, wind=wind)
        with pytest.raises(ValueError, match="wind finite"):
            optimizer._integrate_distance_step(
                power=250, gradient=0.0, distance=100,
                initial_speed=5.0, wind=wind)
