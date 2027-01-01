import warnings

import numpy as np
import pytest
from scipy.optimize import lsq_linear

from app.rider import Rider, WTankCalculator, fit_power_profile


def test_default_window_recovers_synthetic_profile_and_reports_errors():
    efforts = {t: 250 + 21000 / t for t in (120, 180, 300, 600, 900)}
    efforts.update({60: 2000, 1200: 180, 1800: 150})

    profile = fit_power_profile(efforts)

    assert profile == pytest.approx((250, 21000))
    assert profile.critical_power_standard_error == pytest.approx(0, abs=1e-8)
    assert profile.w_prime_standard_error == pytest.approx(0, abs=1e-5)
    rider = Rider(height=1.75, weight=70, best_efforts=efforts)
    assert rider.critical_power == pytest.approx(profile.critical_power)
    assert rider.WTank == pytest.approx(profile.w_prime)
    assert rider.fit_standard_errors == pytest.approx(
        (profile.critical_power_standard_error, profile.w_prime_standard_error))


def test_standard_errors_match_residual_covariance():
    durations = np.array([120, 180, 300, 600, 900])
    powers = 250 + 21000 / durations + np.array([1, -2, 1, 2, -1])
    profile = fit_power_profile(dict(zip(durations, powers)))
    design = np.column_stack((np.ones(len(durations)), 1 / durations))
    residual = powers - design @ profile
    expected = np.sqrt(np.diag(
        (residual @ residual / (len(durations) - 2))
        * np.linalg.inv(design.T @ design)))
    assert (profile.critical_power_standard_error,
            profile.w_prime_standard_error) == pytest.approx(expected)


def test_two_point_fit_uncertainty_is_unavailable():
    profile = fit_power_profile({300: 320, 600: 285})
    assert profile.critical_power_standard_error is None
    assert profile.w_prime_standard_error is None


def test_nonfinite_efforts_do_not_enter_the_fit():
    efforts = {120: float("inf"), 180: float("nan"), 300: 320, 600: 285}
    assert fit_power_profile(efforts) == pytest.approx((250, 21000))
    calculator = WTankCalculator(best_efforts=efforts)
    assert calculator.calculate_w_tank() == pytest.approx(21000)
    assert calculator.critical_power == pytest.approx(250)
    assert fit_power_profile({120: float("inf"), 300: 320}) is None


@pytest.mark.parametrize("rider_type", ["time_trialist", "sprinter", "all_rounder"])
def test_profile_estimate_reports_synthetic_fit_uncertainty(rider_type):
    rider = Rider(height=1.75, weight=70, rider_type=rider_type, critical_power=250)
    assert all(np.isfinite(error) and error >= 0 for error in rider.fit_standard_errors)
    assert rider.WTank_calculator.popt.shape == (2,)


def test_twenty_minute_window_is_opt_in():
    efforts = {300: 320, 600: 285, 1200: 260, 1800: 200}
    default = fit_power_profile(efforts)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        extended = fit_power_profile(efforts, max_fit_duration=1200)
    assert default != pytest.approx(extended)
    assert extended == pytest.approx(fit_power_profile(
        {300: 320, 600: 285, 1200: 260}, max_fit_duration=1200))
    assert fit_power_profile({300: 320, 1200: 260}) is None


def test_legacy_fit_reproduces_old_bounded_fit_and_warns():
    efforts = {60: 900, 120: 480, 300: 400, 900: 360, 1200: 350, 1800: 330, 3600: 280}
    durations = np.array([120, 300, 900, 1200, 1800])
    powers = np.array([efforts[t] for t in durations])
    design = np.column_stack((np.ones_like(durations), 1.0 / durations))
    old_fit = lsq_linear(
        design, powers,
        bounds=((0.0, 0.0), (np.nextafter(float(min(powers)), 0.0), np.inf)))

    with pytest.warns(UserWarning, match="longer than 20 minutes"):
        profile = fit_power_profile(efforts, legacy_fit=True)
    assert profile == pytest.approx(old_fit.x, abs=1e-10)
    with pytest.warns(UserWarning, match="longer than 20 minutes"):
        rider = Rider(height=1.75, weight=70, best_efforts=efforts, legacy_fit=True)
    assert (rider.critical_power, rider.WTank) == pytest.approx(old_fit.x)


@pytest.mark.parametrize("maximum", [120, 1201, 1800])
def test_invalid_fit_window_is_rejected(maximum):
    with pytest.raises(ValueError, match="max_fit_duration"):
        WTankCalculator(max_fit_duration=maximum)


def test_legacy_flag_cannot_be_combined_with_custom_window():
    with pytest.raises(ValueError, match="legacy_fit"):
        WTankCalculator(max_fit_duration=1200, legacy_fit=True)
