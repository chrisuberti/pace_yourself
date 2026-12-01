"""Pure, course-aligned explanations of a successful detailed simulation."""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
import pandas as pd

from app.course import BAND_LABELS, classify_gradient_band


@dataclass(frozen=True)
class CourseMoment:
    start_index: int
    stop_index: int
    start_m: float
    end_m: float
    power_w: float
    grade_pct: float
    band: str
    advice: str

    @property
    def label(self) -> str:
        return (
            f"{BAND_LABELS[self.band]} at {self.start_m / 1000:.1f}"
            f"-{self.end_m / 1000:.1f} km"
        )

    @property
    def midpoint_m(self) -> float:
        return (self.start_m + self.end_m) / 2


@dataclass(frozen=True)
class PacingStory:
    strategy: str
    headline: str
    comparison: str
    finish_seconds: float
    critical_power: float
    points: pd.DataFrame
    runs: tuple[CourseMoment, ...]
    moments: tuple[CourseMoment, ...]

    @property
    def has_elevation(self) -> bool:
        return (
            'altitude' in self.points
            and bool(np.isfinite(self.points['altitude']).all())
        )


def format_elapsed(seconds: float) -> str:
    """Format modeled elapsed time without claiming sub-second precision."""
    minutes, seconds = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def build_pacing_story(results: dict, rider: dict) -> PacingStory:
    """Choose the faster detailed strategy and explain its contiguous runs.

    Detailed simulation grades are decimals and row i describes the distance
    step ending at cumulative_distance[i], unlike percentage-grade course frames.
    """
    available = [name for name in ('constant', 'variable') if name in results]
    if not available:
        raise ValueError("No constant or variable simulation is available.")
    times = {name: float(results[name]['detailed_time']) for name in available}
    if any(not math.isfinite(value) or value <= 0 for value in times.values()):
        raise ValueError("Detailed simulation times must be finite and positive.")
    cp = float(rider['critical_power'])
    if not math.isfinite(cp) or cp <= 0:
        raise ValueError("The saved rider's critical power must be positive.")
    strategy = min(available, key=times.__getitem__)
    points = results[strategy]['detailed'].copy(deep=True).reset_index(drop=True)
    required = ['cumulative_distance', 'power', 'gradient']
    if not set(required).issubset(points.columns) or len(points) < 2:
        raise ValueError("The simulation needs distance, power, and grade points.")
    values = points[required].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Simulation distance, power, and grade must be finite.")
    distance = points['cumulative_distance'].to_numpy(dtype=float)
    if distance[0] < 0 or np.any(np.diff(distance) < 0) or distance[-1] <= 0:
        raise ValueError("Simulation distance must increase along the course.")
    if (points['power'] < 0).any():
        raise ValueError("Simulation power cannot be negative.")
    if 'w_remaining' in points and not np.isfinite(points['w_remaining']).all():
        raise ValueError("The simulation energy reserve must be finite.")

    changes = points['power'].diff().abs().gt(0.5)
    if 'segment_index' in points:
        changes |= points['segment_index'].ne(points['segment_index'].shift())
    starts = [0, *(np.flatnonzero(changes.to_numpy()[1:]) + 1).tolist()]
    runs = []
    for start, stop in zip(starts, [*starts[1:], len(points)]):
        start_m = float(distance[start - 1]) if start else 0.0
        end_m = float(distance[stop - 1])
        if end_m <= start_m:
            continue
        weights = np.diff(np.r_[start_m, distance[start:stop]])
        power = float(np.average(points['power'].iloc[start:stop], weights=weights))
        grade_pct = float(np.average(
            points['gradient'].iloc[start:stop], weights=weights) * 100)
        band = classify_gradient_band(grade_pct)
        if strategy == 'constant':
            advice = "Hold the constant-power target through this section."
        elif power > cp + 0.5:
            advice = (
                "Spend effort above CP here; the model uses your limited "
                "energy reserve."
            )
        elif power < cp - 0.5:
            before = (
                float(points['w_remaining'].iloc[start - 1])
                if 'w_remaining' in points and start
                else float(rider['w_prime'])
            )
            recovers = (
                'w_remaining' in points
                and float(points['w_remaining'].iloc[stop - 1]) > before + 1
            )
            advice = (
                "Ease below CP here; the simulation rebuilds your energy reserve."
                if recovers else
                "Settle below CP here. Keep the effort controlled."
            )
        else:
            advice = "Stay close to CP here. Keep the effort steady."
        runs.append(CourseMoment(
            start, stop, start_m, end_m, power, grade_pct, band, advice,
        ))

    # Keep a climb, descent, and flat where present, rather than merging all
    # recurrences or letting several downhill bands crowd out the climbs.
    representatives: dict[str, CourseMoment] = {}
    for run in runs:
        family = (
            'climb' if 'climb' in run.band
            else 'descent' if 'descent' in run.band else 'flat'
        )
        previous = representatives.get(family)
        if previous is None or run.end_m - run.start_m > previous.end_m - previous.start_m:
            representatives[family] = run
    moments = tuple(sorted(
        sorted(
            representatives.values(),
            key=lambda run: run.end_m - run.start_m,
            reverse=True,
        )[:3],
        key=lambda run: run.start_m,
    ))
    if not moments:
        raise ValueError("The simulation has no positive-distance course sections.")

    headline = "Follow the terrain, not a single average."
    if strategy == 'constant':
        headline = "Keep a steady effort."
    elif any(m.band in ('climb', 'steep_climb') and m.power_w > cp for m in moments):
        headline = "Save your bigger effort for the climbs."
    elif len(moments) == 1:
        headline = "Find your rhythm and keep it controlled."

    comparison = "Only one strategy is available; no time-saving comparison was made."
    if len(available) == 2:
        delta = times['constant'] - times['variable']
        baseline = format_elapsed(times['constant'])
        if abs(delta) < 0.5:
            headline = "Keep it simple: the modeled times are effectively equal."
            comparison = (
                f"Less than 1 second separates terrain-aware and constant-power "
                f"pacing (constant-power baseline {baseline})."
            )
        elif delta > 0:
            comparison = (
                f"Terrain-aware pacing is modeled {delta:.1f} seconds faster "
                f"than the constant-power baseline ({baseline})."
            )
        else:
            headline = "The constant-power plan is faster here."
            comparison = (
                f"Terrain-aware pacing is modeled {abs(delta):.1f} seconds slower "
                f"than the constant-power baseline ({baseline}). "
                "The guidance below uses the faster constant-power plan."
            )
    return PacingStory(
        strategy, headline, comparison, times[strategy], cp,
        points, tuple(runs), moments,
    )
