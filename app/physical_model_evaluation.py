"""Recorded-activity evaluation for the cycling physical model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import numpy as np
import pandas as pd
from app.grade import distance_elevation_profile
from app.optimization import CourseOptimizer
from app.strava_calls import ACTIVITY_STREAM_KEYS


ROAD_SPORT_TYPES = {"Ride"}
GROUP_TITLE_TERMS = (
    "group",
    "club",
    "paceline",
    "pace line",
)
ACTIVITY_MANIFEST_COLUMNS = (
    "activity_id",
    "name",
    "start_date",
    "sport_type",
    "distance_m",
    "moving_time_s",
    "device_watts",
    "athlete_count",
    "eligibility_status",
    "exclusion_reasons",
    "review_flags",
)


@dataclass(frozen=True)
class ActivityEligibility:
    """Primary-calibration decision with auditable reasons and review flags."""

    status: str
    reasons: tuple[str, ...]
    review_flags: tuple[str, ...]

    @property
    def eligible_for_primary_calibration(self) -> bool:
        return self.status == "eligible"


def classify_activity(
    activity: dict[str, Any],
    *,
    minimum_distance_m: float = 5000.0,
    minimum_moving_time_s: float = 900.0,
) -> ActivityEligibility:
    """Classify one Strava activity for primary physical-model calibration."""
    reasons = []
    review_flags = []
    sport_type = activity.get("sport_type") or activity.get("type")

    if sport_type not in ROAD_SPORT_TYPES:
        reasons.append(f"unsupported sport type: {sport_type or 'missing'}")
    if activity.get("trainer") or sport_type == "VirtualRide":
        reasons.append("trainer or virtual activity")
    if activity.get("device_watts") is not True:
        reasons.append("power is absent or not device-recorded")
    if float(activity.get("distance") or 0) < minimum_distance_m:
        reasons.append(f"distance is below {minimum_distance_m:.0f} m")
    if float(activity.get("moving_time") or 0) < minimum_moving_time_s:
        reasons.append(f"moving time is below {minimum_moving_time_s:.0f} s")

    athlete_count = activity.get("athlete_count")
    if athlete_count is None:
        review_flags.append("athlete count is unavailable")
    elif int(athlete_count) > 1:
        reasons.append(f"matched group activity with {int(athlete_count)} athletes")

    title = str(activity.get("name") or "").lower()
    matched_terms = [term for term in GROUP_TITLE_TERMS if term in title]
    if matched_terms:
        review_flags.append(
            f"title suggests a group ride: {', '.join(matched_terms)}"
        )

    if reasons:
        status = "excluded"
    elif review_flags:
        status = "uncertain"
    else:
        status = "eligible"
    return ActivityEligibility(
        status=status,
        reasons=tuple(reasons),
        review_flags=tuple(review_flags),
    )


def build_activity_manifest(
    activities: Iterable[dict[str, Any]],
    *,
    minimum_distance_m: float = 5000.0,
    minimum_moving_time_s: float = 900.0,
) -> pd.DataFrame:
    """Summarize candidate activities without fetching expensive streams."""
    rows = []
    for activity in activities:
        decision = classify_activity(
            activity,
            minimum_distance_m=minimum_distance_m,
            minimum_moving_time_s=minimum_moving_time_s,
        )
        rows.append({
            "activity_id": activity.get("id"),
            "name": activity.get("name"),
            "start_date": activity.get("start_date"),
            "sport_type": activity.get("sport_type") or activity.get("type"),
            "distance_m": activity.get("distance"),
            "moving_time_s": activity.get("moving_time"),
            "device_watts": activity.get("device_watts"),
            "athlete_count": activity.get("athlete_count"),
            "eligibility_status": decision.status,
            "exclusion_reasons": "; ".join(decision.reasons),
            "review_flags": "; ".join(decision.review_flags),
        })
    return pd.DataFrame(rows, columns=ACTIVITY_MANIFEST_COLUMNS)


def build_activity_stream_frame(
    streams: dict[str, Iterable[Any]],
) -> pd.DataFrame:
    """Build a validated index-aligned frame from fetched Strava streams."""
    missing = [key for key in ACTIVITY_STREAM_KEYS if key not in streams]
    if missing:
        raise ValueError(f"Missing activity stream keys: {', '.join(missing)}")

    normalized = {
        key: list(streams[key])
        for key in ACTIVITY_STREAM_KEYS
    }
    lengths = {key: len(values) for key, values in normalized.items()}
    unique_lengths = set(lengths.values())
    if len(unique_lengths) != 1:
        detail = ", ".join(
            f"{key}={length}" for key, length in sorted(lengths.items())
        )
        raise ValueError(f"Activity streams are not aligned: {detail}")

    frame = pd.DataFrame(normalized)
    frame["time"] = pd.to_numeric(frame["time"], errors="coerce")
    frame["distance"] = pd.to_numeric(frame["distance"], errors="coerce")
    frame["altitude"] = pd.to_numeric(frame["altitude"], errors="coerce")
    frame["velocity_smooth"] = pd.to_numeric(
        frame["velocity_smooth"], errors="coerce")
    frame["watts"] = pd.to_numeric(frame["watts"], errors="coerce")
    frame["grade_smooth"] = pd.to_numeric(
        frame["grade_smooth"], errors="coerce")
    frame["moving"] = frame["moving"].astype("boolean")
    return frame


def summarize_activity_streams(samples: pd.DataFrame) -> dict[str, float]:
    """Reduce aligned activity streams to replay-readiness metrics."""
    required = {
        "time",
        "distance",
        "altitude",
        "velocity_smooth",
        "watts",
        "moving",
        "grade_smooth",
    }
    missing = sorted(required.difference(samples.columns))
    if missing:
        raise ValueError(f"Missing stream summary columns: {', '.join(missing)}")

    sample_count = len(samples)
    if sample_count == 0:
        raise ValueError("Activity streams contain no samples")

    time_values = pd.to_numeric(samples["time"], errors="coerce")
    distance_values = pd.to_numeric(samples["distance"], errors="coerce")
    watts = pd.to_numeric(samples["watts"], errors="coerce")
    moving = samples["moving"].astype("boolean")
    required_complete = samples[list(required)].notna().all(axis=1)

    return {
        "sample_count": float(sample_count),
        "duration_s": float(time_values.max() - time_values.min()),
        "distance_m": float(distance_values.max() - distance_values.min()),
        "power_coverage": float(watts.notna().mean()),
        "moving_coverage": float(moving.fillna(False).mean()),
        "required_stream_coverage": float(required_complete.mean()),
        "mean_recorded_power_w": float(watts.mean()),
        "zero_power_fraction": float(watts.fillna(0).le(0).mean()),
    }


def build_clean_activity_segments(
    samples: pd.DataFrame,
    *,
    target_distance_m: float = 2000.0,
    max_duration_s: float = 300.0,
    minimum_distance_m: float = 500.0,
    minimum_duration_s: float = 60.0,
    maximum_time_gap_s: float = 3.0,
    maximum_distance_gap_m: float = 100.0,
    minimum_speed_mps: float = 1.0,
) -> pd.DataFrame:
    """Split an activity into continuous, stop-free analysis chunks."""
    required = {
        "time",
        "distance",
        "altitude",
        "velocity_smooth",
        "watts",
        "moving",
        "grade_smooth",
    }
    missing = sorted(required.difference(samples.columns))
    if missing:
        raise ValueError(f"Missing segment columns: {', '.join(missing)}")

    frame = samples.reset_index(drop=True).copy()
    delta_time = frame["time"].diff()
    delta_distance = frame["distance"].diff()
    complete = frame[list(required)].notna().all(axis=1)
    valid_sample = (
        complete
        & frame["moving"].fillna(False).eq(True)
        & frame["velocity_smooth"].ge(minimum_speed_mps)
    )
    valid_step = (
        valid_sample
        & valid_sample.shift(1, fill_value=False)
        & delta_time.gt(0)
        & delta_time.le(maximum_time_gap_s)
        & delta_distance.ge(0)
        & delta_distance.le(maximum_distance_gap_m)
    )

    segments = []
    segment_start = None
    accumulated_time = 0.0
    accumulated_distance = 0.0

    def finalize(end_index: int) -> None:
        nonlocal segment_start, accumulated_time, accumulated_distance
        if (
            segment_start is not None
            and accumulated_distance >= minimum_distance_m
            and accumulated_time >= minimum_duration_s
        ):
            chunk = frame.iloc[segment_start:end_index + 1]
            segments.append({
                "start_index": segment_start,
                "end_index": end_index,
                "sample_count": len(chunk),
                "duration_s": accumulated_time,
                "distance_m": accumulated_distance,
                "start_time_s": float(chunk["time"].iloc[0]),
                "end_time_s": float(chunk["time"].iloc[-1]),
                "start_distance_m": float(chunk["distance"].iloc[0]),
                "end_distance_m": float(chunk["distance"].iloc[-1]),
                "mean_speed_mps": float(chunk["velocity_smooth"].mean()),
                "start_speed_mps": float(chunk["velocity_smooth"].iloc[0]),
                "end_speed_mps": float(chunk["velocity_smooth"].iloc[-1]),
                "mean_power_w": float(chunk["watts"].mean()),
                "zero_power_fraction": float(chunk["watts"].le(0).mean()),
                "mean_grade_percent": float(chunk["grade_smooth"].mean()),
                "grade_std_percent": float(chunk["grade_smooth"].std(ddof=0)),
                "net_elevation_m": float(
                    chunk["altitude"].iloc[-1] - chunk["altitude"].iloc[0]),
            })
        segment_start = None
        accumulated_time = 0.0
        accumulated_distance = 0.0

    for index in range(1, len(frame)):
        if not bool(valid_step.iloc[index]):
            finalize(index - 1)
            continue
        if segment_start is None:
            segment_start = index - 1
        accumulated_time += float(delta_time.iloc[index])
        accumulated_distance += float(delta_distance.iloc[index])
        if (
            accumulated_distance >= target_distance_m
            or accumulated_time >= max_duration_s
        ):
            finalize(index)

    finalize(len(frame) - 1)
    result = pd.DataFrame(segments)
    if not result.empty:
        result.insert(0, "segment_number", range(1, len(result) + 1))
    return result


def preprocess_activity_grade(
    samples: pd.DataFrame,
    *,
    window_m: float = 40.0,
) -> pd.DataFrame:
    """Derive percent grade on a 1 m grid, without changing archived streams.

    A centered half-window elevation median rejects isolated sensor noise before
    a full-window quadratic elevation smoother. Interval rise/run conserves the
    smoothed elevation change, unlike applying point-grade to interval endpoints.
    The existing centered kernel supplies grades at block starts/zero-distance
    samples, which do not contribute climbing work.
    Stops, missing measurements, resets and gaps are never interpolated across.
    Flags are review evidence, not proof of terrain or permission to fit defaults.
    """
    if not np.isfinite(window_m) or not 4 <= window_m <= 1000:
        raise ValueError("Grade window must be finite and between 4 and 1000 m")
    required = ["time", "distance", "altitude", "grade_smooth", "moving"]
    missing = sorted(set(required).difference(samples.columns))
    if missing:
        raise ValueError(f"Missing grade columns: {', '.join(missing)}")
    result = samples.copy()
    numeric = samples[required[:-1]].apply(pd.to_numeric, errors="coerce")
    distance = numeric["distance"]
    delta_distance = distance.diff()
    delta_time = numeric["time"].diff()
    delta_altitude = numeric["altitude"].diff()
    raw = numeric["grade_smooth"]
    result["grade_smooth_raw"] = samples["grade_smooth"]
    result["altitude_smoothed_m"] = np.nan
    result["grade_corrected_percent"] = np.nan
    result["flag_gps_distance_jump"] = (
        delta_distance.lt(0)
        | delta_distance.gt(100)
        | (delta_distance.div(delta_time.where(delta_time.gt(0))).gt(40))
    )
    result["flag_altitude_discontinuity"] = (
        delta_altitude.abs().gt(10)
        & delta_altitude.abs().div(delta_distance.clip(lower=1)).gt(0.5)
    )
    valid = (
        np.isfinite(numeric[["time", "distance", "altitude"]]).all(axis=1)
        & samples["moving"].fillna(False).eq(True)
    )
    boundary = (
        ~valid | ~valid.shift(1, fill_value=False)
        | delta_time.le(0) | delta_time.gt(3)
        | result["flag_gps_distance_jump"]
    )
    blocks = boundary.cumsum()
    for _, block in numeric.loc[valid].groupby(blocks.loc[valid], sort=False):
        sample_altitude, sample_grade = distance_elevation_profile(
            block["distance"].to_numpy(), block["altitude"].to_numpy(),
            window_m=window_m,
        )
        result.loc[block.index, "altitude_smoothed_m"] = sample_altitude
        result.loc[block.index, "grade_corrected_percent"] = sample_grade
    result["flag_implausible_grade_spike"] = (
        raw.abs().gt(25)
        | raw.sub(result["grade_corrected_percent"]).abs().gt(15)
    )
    grade_change = raw.diff()
    reversals = (
        grade_change.mul(grade_change.shift()).lt(0)
        & grade_change.abs().gt(5)
        & grade_change.shift().abs().gt(5)
    )
    result["flag_excessive_oscillation"] = False
    for _, block in numeric.loc[valid].groupby(blocks.loc[valid], sort=False):
        x = block["distance"].to_numpy()
        events = reversals.loc[block.index].to_numpy().copy()
        events[:2] = False
        counts = np.r_[0, np.cumsum(events)]
        left = np.searchsorted(x, x - 50, side="left")
        right = np.searchsorted(x, x + 50, side="right")
        result.loc[block.index, "flag_excessive_oscillation"] = (
            counts[right] - counts[left] >= 3)
    result["grade_status"] = np.where(
        result["grade_corrected_percent"].notna(), "corrected",
        "insufficient_contiguous_distance",
    )
    return result


def _apply_replay_weather(replay: pd.DataFrame, use_weather: bool) -> None:
    if not use_weather:
        return
    columns = ["wind_tailwind_mps", "air_density_kg_m3"]
    missing = sorted(set(columns).difference(replay.columns))
    if missing:
        raise ValueError(f"Missing replay weather columns: {', '.join(missing)}")
    invalid = (
        ~np.isfinite(replay[columns]).all(axis=1)
        | replay["air_density_kg_m3"].le(0)
    )
    replay.loc[replay["evaluation_status"].eq("eligible") & invalid,
               "evaluation_status"] = "weather_unavailable"


def replay_recorded_power_steady_state(
    optimizer: CourseOptimizer,
    samples: pd.DataFrame,
    *,
    use_weather: bool = False,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Replay valid powered samples through the steady-state speed model.

    Zero-power coasting is deliberately left unsupported in this baseline
    because an equilibrium solver cannot represent momentum. The summary makes
    modeled time and distance coverage explicit for comparison with the dynamic
    simulator.
    """
    required = {
        "time",
        "distance",
        "altitude",
        "velocity_smooth",
        "watts",
        "moving",
        "grade_smooth",
    }
    missing = sorted(required.difference(samples.columns))
    if missing:
        raise ValueError(f"Missing replay columns: {', '.join(missing)}")

    replay = samples.copy()
    replay["delta_time"] = replay["time"].diff()
    replay["delta_distance"] = replay["distance"].diff()
    replay["gradient"] = replay["grade_smooth"] / 100.0
    replay["predicted_speed"] = np.nan
    replay["predicted_time"] = np.nan
    replay["evaluation_status"] = "eligible"
    replay["simulation_error"] = None

    invalid_time = replay["delta_time"].isna() | (replay["delta_time"] <= 0)
    invalid_distance = (
        replay["delta_distance"].isna() | (replay["delta_distance"] < 0)
    )
    not_moving = replay["moving"].fillna(False) != True
    missing_measurement = replay[
        ["watts", "gradient", "altitude", "velocity_smooth"]
    ].isna().any(axis=1)
    coasting = replay["watts"].fillna(0) <= 0

    replay.loc[invalid_time, "evaluation_status"] = "invalid_time_step"
    replay.loc[~invalid_time & invalid_distance, "evaluation_status"] = (
        "invalid_distance_step"
    )
    replay.loc[
        ~invalid_time & ~invalid_distance & not_moving,
        "evaluation_status",
    ] = "not_moving"
    replay.loc[
        ~invalid_time & ~invalid_distance & ~not_moving & missing_measurement,
        "evaluation_status",
    ] = "missing_measurement"
    replay.loc[
        ~invalid_time
        & ~invalid_distance
        & ~not_moving
        & ~missing_measurement
        & coasting,
        "evaluation_status",
    ] = "coasting_requires_dynamic_model"

    _apply_replay_weather(replay, use_weather)
    eligible = replay["evaluation_status"] == "eligible"
    for index, row in replay.loc[eligible].iterrows():
        try:
            speed = optimizer._speed_for_power(
                float(row["watts"]),
                float(row["gradient"]),
                altitude=float(row["altitude"]),
                allow_fallback=False,
                wind=float(row["wind_tailwind_mps"]) if use_weather else 0.0,
                air_density=float(row["air_density_kg_m3"]) if use_weather else 1.225,
            )
        except Exception as error:
            replay.at[index, "evaluation_status"] = "physics_solver_failed"
            replay.at[index, "simulation_error"] = str(error)
            continue
        replay.at[index, "predicted_speed"] = speed
        replay.at[index, "predicted_time"] = (
            float(row["delta_distance"]) / speed
            if row["delta_distance"] > 0 else 0.0
        )

    observed_moving = (
        (replay["moving"].fillna(False) == True)
        & replay["delta_time"].gt(0)
        & replay["delta_distance"].ge(0)
    )
    modeled = replay["evaluation_status"] == "eligible"
    observed_distance = float(
        replay.loc[observed_moving, "delta_distance"].sum())
    observed_time = float(replay.loc[observed_moving, "delta_time"].sum())
    modeled_distance = float(replay.loc[modeled, "delta_distance"].sum())
    modeled_observed_time = float(replay.loc[modeled, "delta_time"].sum())
    predicted_time = float(replay.loc[modeled, "predicted_time"].sum())

    speed_error = (
        replay.loc[modeled, "predicted_speed"]
        - replay.loc[modeled, "velocity_smooth"]
    )
    summary = {
        "observed_moving_distance_m": observed_distance,
        "observed_moving_time_s": observed_time,
        "modeled_distance_m": modeled_distance,
        "modeled_observed_time_s": modeled_observed_time,
        "predicted_modeled_time_s": predicted_time,
        "distance_coverage": (
            modeled_distance / observed_distance if observed_distance > 0 else 0.0
        ),
        "time_coverage": (
            modeled_observed_time / observed_time if observed_time > 0 else 0.0
        ),
        "signed_time_error_s": predicted_time - modeled_observed_time,
        "speed_mae_mps": (
            float(speed_error.abs().mean()) if not speed_error.empty else np.nan
        ),
        "eligible_samples": float(modeled.sum()),
        "coasting_samples": float(
            (replay["evaluation_status"] == "coasting_requires_dynamic_model").sum()
        ),
        "failed_samples": float(
            (replay["evaluation_status"] == "physics_solver_failed").sum()
        ),
        "weather_unavailable_samples": float(
            replay["evaluation_status"].eq("weather_unavailable").sum()),
    }
    return replay, summary


def replay_recorded_power_dynamic(
    optimizer: CourseOptimizer,
    samples: pd.DataFrame,
    *,
    use_weather: bool = False,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Replay recorded power with continuous speed inside moving-data blocks."""
    required = {
        "time",
        "distance",
        "altitude",
        "velocity_smooth",
        "watts",
        "moving",
        "grade_smooth",
    }
    missing = sorted(required.difference(samples.columns))
    if missing:
        raise ValueError(f"Missing replay columns: {', '.join(missing)}")

    replay = samples.copy()
    replay["delta_time"] = replay["time"].diff()
    replay["delta_distance"] = replay["distance"].diff()
    replay["gradient"] = replay["grade_smooth"] / 100.0
    replay["predicted_speed"] = np.nan
    replay["predicted_time"] = np.nan
    replay["predicted_acceleration"] = np.nan
    replay["evaluation_status"] = "eligible"
    replay["simulation_error"] = None

    invalid_time = replay["delta_time"].isna() | (replay["delta_time"] <= 0)
    invalid_distance = (
        replay["delta_distance"].isna() | (replay["delta_distance"] < 0)
    )
    not_moving = replay["moving"].fillna(False) != True
    missing_measurement = replay[
        ["watts", "gradient", "altitude", "velocity_smooth"]
    ].isna().any(axis=1)

    replay.loc[invalid_time, "evaluation_status"] = "invalid_time_step"
    replay.loc[~invalid_time & invalid_distance, "evaluation_status"] = (
        "invalid_distance_step"
    )
    replay.loc[
        ~invalid_time & ~invalid_distance & not_moving,
        "evaluation_status",
    ] = "not_moving"
    replay.loc[
        ~invalid_time & ~invalid_distance & ~not_moving & missing_measurement,
        "evaluation_status",
    ] = "missing_measurement"

    _apply_replay_weather(replay, use_weather)
    current_speed = None
    previous_eligible = False
    for index, row in replay.iterrows():
        if row["evaluation_status"] != "eligible":
            previous_eligible = False
            current_speed = None
            continue
        if not previous_eligible:
            replay.at[index, "evaluation_status"] = "state_initialized"
            current_speed = max(float(row["velocity_smooth"]), 0.0)
            previous_eligible = True
            continue

        try:
            duration, current_speed, acceleration = (
                optimizer._integrate_distance_step(
                    power=float(row["watts"]),
                    gradient=float(row["gradient"]),
                    distance=float(row["delta_distance"]),
                    initial_speed=float(current_speed),
                    wind=float(row["wind_tailwind_mps"]) if use_weather else 0.0,
                    air_density=float(row["air_density_kg_m3"]) if use_weather else 1.225,
                )
            )
        except ValueError as error:
            replay.at[index, "evaluation_status"] = "dynamic_simulation_failed"
            replay.at[index, "simulation_error"] = str(error)
            previous_eligible = False
            current_speed = None
            continue

        replay.at[index, "predicted_speed"] = current_speed
        replay.at[index, "predicted_time"] = duration
        replay.at[index, "predicted_acceleration"] = acceleration
        previous_eligible = True

    observed_moving = (
        (replay["moving"].fillna(False) == True)
        & replay["delta_time"].gt(0)
        & replay["delta_distance"].ge(0)
    )
    modeled = replay["evaluation_status"] == "eligible"
    observed_distance = float(
        replay.loc[observed_moving, "delta_distance"].sum())
    observed_time = float(replay.loc[observed_moving, "delta_time"].sum())
    modeled_distance = float(replay.loc[modeled, "delta_distance"].sum())
    modeled_observed_time = float(replay.loc[modeled, "delta_time"].sum())
    predicted_time = float(replay.loc[modeled, "predicted_time"].sum())
    speed_error = (
        replay.loc[modeled, "predicted_speed"]
        - replay.loc[modeled, "velocity_smooth"]
    )

    summary = {
        "observed_moving_distance_m": observed_distance,
        "observed_moving_time_s": observed_time,
        "modeled_distance_m": modeled_distance,
        "modeled_observed_time_s": modeled_observed_time,
        "predicted_modeled_time_s": predicted_time,
        "distance_coverage": (
            modeled_distance / observed_distance if observed_distance > 0 else 0.0
        ),
        "time_coverage": (
            modeled_observed_time / observed_time if observed_time > 0 else 0.0
        ),
        "signed_time_error_s": predicted_time - modeled_observed_time,
        "speed_mae_mps": (
            float(speed_error.abs().mean()) if not speed_error.empty else np.nan
        ),
        "eligible_samples": float(modeled.sum()),
        "state_initializations": float(
            (replay["evaluation_status"] == "state_initialized").sum()
        ),
        "failed_samples": float(
            (replay["evaluation_status"] == "dynamic_simulation_failed").sum()
        ),
        "weather_unavailable_samples": float(
            replay["evaluation_status"].eq("weather_unavailable").sum()),
    }
    return replay, summary
