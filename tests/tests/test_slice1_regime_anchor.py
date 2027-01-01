"""
Tests for Slice 1 of the long-course epic (issue #24, epic #22):
regime classifier + unified power-duration interface with the
60-minute anchor fix.

Validates:
  - Long tail anchors at measured 60-min power, not CP at 3600 s
  - Legacy anchor reproduces pre-Slice-1 values exactly (A/B check)
  - Reference-rider numbers from the 2026-12-31 research report:
    CP 352 / W' 16 kJ / 60-min 330 W, k=0.05 ->
    legacy 340.0 / 333.2 / 328.4 W and anchored 318.8 / 312.4 / 307.9 W
    at 2 h / 3 h / 4 h
  - Regime blending weights are monotonic, near-0 for a 5-min effort
    and near-1 for a 4-hour effort, with no 3600 s cliff
  - Short-duration behaviour is unchanged (CP + W'/t piece untouched)
"""

import numpy as np
import pandas as pd
import pytest

from app.optimization import CourseOptimizer
from app.rider import WTankCalculator


CP = 352.0
W_PRIME = 16000.0
HOUR_POWER = 330.0
K = 0.05


@pytest.fixture
def anchored():
    return CourseOptimizer(
        critical_power=CP, w_prime=W_PRIME, endurance_fatigue_k=K,
        sixty_min_power=HOUR_POWER)


@pytest.fixture
def legacy():
    return CourseOptimizer(
        critical_power=CP, w_prime=W_PRIME, endurance_fatigue_k=K,
        legacy_power_duration_anchor=True)


def _flat_course(distance_m):
    return pd.DataFrame({
        'distance': [distance_m],
        'gradient': [0.0],
        'altitude': [100],
        'wind': [0],
    })


class TestAnchoredTail:
    def test_anchor_is_sixty_min_power(self, anchored):
        assert anchored.power_duration_anchor() == HOUR_POWER

    def test_anchored_values_match_research_table(self, anchored):
        expected = {7200: 318.8, 10800: 312.4, 14400: 307.9}
        for t, want in expected.items():
            got = anchored.max_sustainable_power_for_duration(t)
            assert got == pytest.approx(want, abs=0.15), f"t={t}: {got}"

    def test_legacy_values_match_research_table(self, legacy):
        expected = {7200: 340.0, 10800: 333.2, 14400: 328.4}
        for t, want in expected.items():
            got = legacy.max_sustainable_power_for_duration(t)
            assert got == pytest.approx(want, abs=0.15), f"t={t}: {got}"

    def test_anchored_below_legacy_everywhere_long(self, anchored, legacy):
        for t in (3601, 5400, 7200, 10800, 14400, 21600):
            assert (anchored.max_sustainable_power_for_duration(t)
                    < legacy.max_sustainable_power_for_duration(t))

    def test_per_call_legacy_override(self, anchored):
        got = anchored.max_sustainable_power_for_duration(
            10800, legacy_anchor=True)
        want = WTankCalculator.piecewise_power_duration(
            10800, CP, W_PRIME, K)
        assert got == pytest.approx(want)

    def test_estimated_anchor_default(self):
        opt = CourseOptimizer(critical_power=CP, w_prime=W_PRIME)
        assert opt.power_duration_anchor() == pytest.approx(CP * 0.95)

    def test_tail_returns_anchor_at_one_hour(self):
        p = WTankCalculator.piecewise_power_duration(
            3600.1, CP, W_PRIME, K, hour_power=HOUR_POWER)
        assert p == pytest.approx(HOUR_POWER, abs=0.5)

    def test_legacy_piecewise_unchanged_without_hour_power(self):
        for t in (600, 3600, 7200, 14400):
            got = WTankCalculator.piecewise_power_duration(t, CP, W_PRIME, K)
            want = (CP + W_PRIME / t if t <= 3600
                    else CP * (3600.0 / t) ** K)
            assert got == pytest.approx(want)


class TestShortPieceUnchanged:
    def test_short_durations_above_cp(self, anchored):
        assert anchored.max_sustainable_power_for_duration(300) > CP
        assert anchored.max_sustainable_power_for_duration(1200) > CP

    def test_monotone_decreasing(self, anchored):
        durations = [600, 1800, 3600, 7200, 14400]
        powers = [anchored.max_sustainable_power_for_duration(d)
                  for d in durations]
        assert all(a > b for a, b in zip(powers, powers[1:]))


class TestRegimeWeights:
    def test_weights_monotonic_in_duration(self, anchored):
        durations = [300, 900, 1800, 2700, 3600, 5400, 10800, 14400]
        weights = [anchored._w_long_for_duration(t) for t in durations]
        assert all(a < b for a, b in zip(weights, weights[1:]))

    def test_five_minutes_is_pure_short(self, anchored):
        assert anchored._w_long_for_duration(300) < 0.01

    def test_four_hours_is_pure_long(self, anchored):
        assert anchored._w_long_for_duration(14400) > 0.99

    def test_no_cliff_at_one_hour(self, anchored):
        w_before = anchored._w_long_for_duration(3599)
        w_after = anchored._w_long_for_duration(3601)
        assert abs(w_after - w_before) < 0.01


class TestEffortRegime:
    def test_short_course_label(self, anchored):
        regime = anchored.effort_regime(_flat_course(2000))
        assert regime['label'] == 'short'
        assert regime['w_long'] < 0.25
        assert regime['w_short'] + regime['w_long'] == pytest.approx(1.0)

    def test_long_course_label_and_work(self, anchored):
        regime = anchored.effort_regime(_flat_course(90000))
        assert regime['label'] == 'long'
        assert regime['w_long'] > 0.75
        assert regime['estimated_duration_seconds'] > 3600
        # ~3 h at ~310 W for a 75 kg system mass is tens of kJ/kg
        assert regime['estimated_work_kj_per_kg'] > 20

    def test_is_long_effort_compatibility(self, anchored):
        # is_long_effort returns a numpy bool (pre-existing behaviour)
        assert bool(anchored.is_long_effort(_flat_course(90000))) is True
        assert bool(anchored.is_long_effort(_flat_course(2000))) is False


class TestConstructorValidation:
    def test_bad_sixty_min_power_rejected(self):
        with pytest.raises(ValueError):
            CourseOptimizer(critical_power=CP, w_prime=W_PRIME,
                            sixty_min_power=-10)

    def test_bad_anchor_fraction_rejected(self):
        with pytest.raises(ValueError):
            CourseOptimizer(critical_power=CP, w_prime=W_PRIME,
                            long_anchor_fraction=1.5)
