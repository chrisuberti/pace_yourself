"""Recorded-activity evaluation for the cycling physical model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import numpy as np
import pandas as pd

from app.optimization import CourseOptimizer
from app.strava_calls import ACTIVITY_STREAM_KEYS


ROAD_SPORT_TYPES = {"Ride"}
GROUP_TITLE_TERMS = (
    "group",
    "club",
    "paceline",
    "pace line",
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
    return pd.DataFrame(rows)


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


def replay_recorded_power_steady_state(
    optimizer: CourseOptimizer,
    samples: pd.DataFrame,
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

    eligible = replay["evaluation_status"] == "eligible"
    for index, row in replay.loc[eligible].iterrows():
        speed = optimizer._speed_for_power(
            float(row["watts"]),
            float(row["gradient"]),
            altitude=float(row["altitude"]),
            allow_fallback=False,
        )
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
    }
    return replay, summary


def replay_recorded_power_dynamic(
    optimizer: CourseOptimizer,
    samples: pd.DataFrame,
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
    }
    return replay, summary
