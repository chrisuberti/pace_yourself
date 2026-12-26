"""Synthetic, opt-in comparison of pacing plans under rider-height wind."""

from dataclasses import asdict, dataclass
from functools import lru_cache
import json

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from app.optimization import CourseOptimizer
from app.weather import meteorological_wind


@dataclass(frozen=True)
class Budget:
    critical_power: float = 250.0
    w_prime: float = 20000.0
    mass: float = 84.0
    cda: float = 0.3
    crr: float = 0.004
    min_power: float = 100.0
    max_power: float = 450.0
    finish_reserve: float = 2000.0

    def __post_init__(self):
        values = np.array(list(asdict(self).values()), dtype=float)
        if (not np.isfinite(values).all() or self.critical_power <= 0
                or self.w_prime <= 0 or self.mass <= 0 or self.cda <= 0
                or self.crr < 0 or self.min_power <= 0
                or self.max_power < self.min_power
                or not 0 <= self.finish_reserve <= self.w_prime):
            raise ValueError("Invalid rider parameters or pacing budget")


def _field(course, speed, direction):
    """Project 2 m meteorological wind-from onto each segment bearing."""
    speed = np.broadcast_to(np.asarray(speed, dtype=float), (len(course),))
    direction = np.broadcast_to(np.asarray(direction, dtype=float), (len(course),))
    east, north = meteorological_wind(speed, direction % 360)
    bearing = np.radians(course["bearing"].to_numpy())
    return east * np.sin(bearing) + north * np.cos(bearing)


def _validate_course(course):
    columns = ["distance", "gradient", "bearing"]
    course = course.loc[:, columns].astype(float).reset_index(drop=True).copy()
    if (course.empty or not np.isfinite(course.to_numpy()).all()
            or (course["distance"] <= 0).any()):
        raise ValueError("Course must have finite bearings, grades and positive distances")
    course["altitude"] = 0.0
    return course


def _simulation(optimizer, course, wind, powers):
    segments = course.assign(wind=wind)
    return optimizer._simulate_variable_pacing(segments, powers)


def _plan(optimizer, course, wind, budget, candidates=()):
    """Minimize time with explicit per-segment W' and finish constraints."""
    @lru_cache(maxsize=256)
    def simulate(key):
        return _simulation(optimizer, course, wind, np.array(key))

    def run(x):
        return simulate(tuple(x))

    def constraints(x):
        sim = run(x)
        path = np.array([s["w_remaining"] for s in sim["segment_results"]])
        return np.r_[path / budget.w_prime,
                     (path[-1] - budget.finish_reserve) / budget.w_prime]

    initial = np.full(len(course), min(budget.critical_power, budget.max_power))
    initial = np.maximum(initial, budget.min_power)
    seeds = [initial, *[np.asarray(c, dtype=float) for c in candidates]]
    best = None
    for seed in seeds:
        result = minimize(lambda x: run(x)["total_time"], seed, method="SLSQP",
                          bounds=[(budget.min_power, budget.max_power)] * len(course),
                          constraints=[{"type": "ineq", "fun": constraints}],
                          options={"ftol": 1e-8, "maxiter": 200})
        for x in (seed, result.x):
            if (np.isfinite(x).all() and np.min(constraints(x)) >= -1e-6 / budget.w_prime
                    and np.all(x >= budget.min_power - 1e-8)
                    and np.all(x <= budget.max_power + 1e-8)):
                sim = run(x)
                if best is None or sim["total_time"] < best[1]:
                    best = (x.copy(), sim["total_time"])
    if best is None:
        raise ValueError("No feasible plan found for the specified budget and wind")
    return best[0]


def _replay_summary(sim, budget):
    path = [float(s["w_remaining"]) for s in sim["segment_results"]]
    return {
        "time_s": float(sim["total_time"]),
        "finish_w_prime_j": path[-1],
        "minimum_w_prime_j": min(path),
        "feasible": min(path) >= -1e-6 and path[-1] >= budget.finish_reserve - 1e-6,
    }


def compare_plans(course, budget, forecast_speed, forecast_direction,
                  realized_speed, realized_direction, *, cue_threshold_w=1.0):
    """Compare fixed plans, then replan under six perturbed realized winds.

    Speed is 2 m wind in m/s; directions and segment bearings are clockwise
    from north, with wind directions meteorological (from). The same scalar or
    one value per segment is accepted for each wind field.
    """
    course = _validate_course(course)
    if not np.isfinite(cue_threshold_w) or cue_threshold_w < 0:
        raise ValueError("Cue threshold must be finite and nonnegative")
    forecast = _field(course, forecast_speed, forecast_direction)
    realized = _field(course, realized_speed, realized_direction)
    optimizer = CourseOptimizer(budget.critical_power, budget.w_prime,
                                mass=budget.mass, cda=budget.cda, crr=budget.crr)
    calm = np.zeros(len(course))
    plan_a = _plan(optimizer, course, calm, budget)
    plan_b = (plan_a.copy() if np.all(forecast == 0) else
              _plan(optimizer, course, forecast, budget, candidates=[plan_a]))
    a = _replay_summary(_simulation(optimizer, course, realized, plan_a), budget)
    b = _replay_summary(_simulation(optimizer, course, realized, plan_b), budget)
    delta = plan_b - plan_a
    grade = np.where(course.gradient > .01, "climb",
                     np.where(course.gradient < -.01, "descent", "flat"))
    wind_bin = np.where(realized < -1, "head", np.where(realized > 1, "tail", "cross"))
    rows = [{"segment": int(i), "grade_bin": grade[i], "wind_bin": wind_bin[i],
             "plan_a_w": float(plan_a[i]), "plan_b_w": float(plan_b[i]),
             "delta_w": float(delta[i])} for i in range(len(course))]
    bins = []
    for (g, w), group in pd.DataFrame(rows).groupby(["grade_bin", "wind_bin"], sort=True):
        bins.append({"grade": g, "wind": w, "segments": len(group),
                     "mean_delta_w": float(group.delta_w.mean())})
    scenarios = []
    speed = np.broadcast_to(np.asarray(realized_speed, dtype=float), (len(course),))
    direction = np.broadcast_to(np.asarray(realized_direction, dtype=float), (len(course),))
    for factor, turn in [(0.7, 0), (1.3, 0), (1, -30), (1, 30),
                         (0.7, -30), (1.3, 30)]:
        wind = _field(course, speed * factor, direction + turn)
        adjusted = _plan(optimizer, course, wind, budget, candidates=[plan_a, plan_b])
        adjusted_delta = adjusted - plan_a
        reversals = np.flatnonzero(
            (np.abs(delta) > cue_threshold_w)
            & (np.abs(adjusted_delta) > cue_threshold_w)
            & (delta * adjusted_delta < 0)).tolist()
        scenarios.append({
            "speed_factor": factor, "direction_offset_degrees": turn,
            "reversed_segments": reversals,
            "replanned_delta_w": adjusted_delta.tolist(),
            "fixed_plan_a": _replay_summary(_simulation(optimizer, course, wind, plan_a), budget),
            "fixed_plan_b": _replay_summary(_simulation(optimizer, course, wind, plan_b), budget),
        })
    return {
        "budget": asdict(budget),
        "planning": {
            "plan_a_calm": _replay_summary(_simulation(optimizer, course, calm, plan_a), budget),
            "plan_b_forecast": _replay_summary(_simulation(optimizer, course, forecast, plan_b), budget),
        },
        "finish": {
            "plan_a": a, "plan_b": b,
            "raw_time_difference_s": a["time_s"] - b["time_s"],
            "same_budget_gain_s": a["time_s"] - b["time_s"] if a["feasible"] and b["feasible"] else None,
        },
        "power_movement": {"segments": rows, "bins": bins},
        "cue_robustness": {"threshold_w": cue_threshold_w, "scenarios": scenarios},
    }


def synthetic_fixtures():
    """Small deterministic, entirely artificial route and 2 m wind fields."""
    return {
        "flat_tt": (pd.DataFrame({"distance": [1500] * 4, "gradient": [0] * 4,
                                  "bearing": [0] * 4}), 3, 0),
        "steady_climb": (pd.DataFrame({"distance": [1000] * 4, "gradient": [.04] * 4,
                                       "bearing": [0] * 4}), 3, 0),
        "rolling_loop": (pd.DataFrame({"distance": [800] * 4,
                                       "gradient": [.03, -.03, .02, -.02],
                                       "bearing": [0, 90, 180, 270]}), 4, 0),
        "out_and_back": (pd.DataFrame({"distance": [1200] * 4, "gradient": [0] * 4,
                                       "bearing": [0, 0, 180, 180]}), [3, 3, 6, 6], 0),
    }


def main():
    results = {}
    for name, (course, speed, direction) in synthetic_fixtures().items():
        results[name] = compare_plans(course, Budget(), speed, direction, speed, direction)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
