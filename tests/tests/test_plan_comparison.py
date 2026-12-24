import numpy as np
import pandas as pd
import pytest

from tools.physical_model.plan_comparison import Budget, compare_plans, synthetic_fixtures


def _powers(report, key):
    return np.array([row[key] for row in report["power_movement"]["segments"]])


@pytest.mark.parametrize("name", list(synthetic_fixtures()))
def test_synthetic_fixtures_enforce_shared_planning_budget(name):
    course, speed, direction = synthetic_fixtures()[name]
    budget = Budget(critical_power=275, w_prime=23000, finish_reserve=4000,
                    min_power=120, max_power=400)
    report = compare_plans(course, budget, speed, direction, speed, direction)
    assert report["budget"]["critical_power"] == 275
    assert report["budget"]["w_prime"] == 23000
    assert report["budget"]["finish_reserve"] == 4000
    assert report["planning"]["plan_a_calm"]["feasible"]
    assert report["planning"]["plan_b_forecast"]["feasible"]
    for key in ("plan_a_w", "plan_b_w"):
        assert np.all((_powers(report, key) >= 120) & (_powers(report, key) <= 400))
    assert len(report["power_movement"]["segments"]) == len(course)
    assert len(report["cue_robustness"]["scenarios"]) == 6


def test_zero_forecast_wind_has_identical_plans():
    course, _, _ = synthetic_fixtures()["rolling_loop"]
    report = compare_plans(course, Budget(), 0, 0, 0, 0)
    np.testing.assert_array_equal(_powers(report, "plan_a_w"), _powers(report, "plan_b_w"))
    assert report["finish"]["same_budget_gain_s"] == pytest.approx(0)


def test_headwind_out_and_back_wind_plan_not_slower_on_forecast():
    course, speed, direction = synthetic_fixtures()["out_and_back"]
    report = compare_plans(course, Budget(), speed, direction, speed, direction)
    assert report["finish"]["same_budget_gain_s"] >= -1e-5
    delta = _powers(report, "plan_b_w") - _powers(report, "plan_a_w")
    assert delta[:2].mean() > delta[2:].mean()


def test_reversal_replans_against_calm_baseline_and_fixed_replay_is_labeled():
    course, speed, direction = synthetic_fixtures()["out_and_back"]
    report = compare_plans(course, Budget(), speed, direction, speed, 180)
    scenarios = report["cue_robustness"]["scenarios"]
    assert any(set(scenario["reversed_segments"]) == {0, 1, 2, 3}
               for scenario in scenarios)
    assert all("fixed_plan_a" in scenario and "fixed_plan_b" in scenario
               for scenario in scenarios)


def test_infeasible_realized_plan_does_not_claim_same_budget_gain():
    course, speed, direction = synthetic_fixtures()["flat_tt"]
    report = compare_plans(course, Budget(), speed, direction, speed, direction)
    assert not report["finish"]["plan_a"]["feasible"]
    assert report["finish"]["same_budget_gain_s"] is None


def test_reject_invalid_budget_and_wind():
    with pytest.raises(ValueError):
        Budget(finish_reserve=21000)
    course = pd.DataFrame({"distance": [1000], "gradient": [0], "bearing": [0]})
    with pytest.raises(ValueError):
        compare_plans(course, Budget(), -1, 0, 0, 0)
