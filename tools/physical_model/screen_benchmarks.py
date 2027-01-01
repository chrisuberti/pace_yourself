"""Screen locked development windows and optional exact Strava efforts, offline."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.helpers import mps_to_mph
from app.optimization import CourseOptimizer
from app.physical_model_evaluation import replay_recorded_power_dynamic
from tools.physical_model.evaluate_weather import _variants, _time_errors
from tools.physical_model.grade_cohorts import MODEL_ASSUMPTIONS, _outside_repo, _sha256, load_lock


def screen(frame):
    """Conservative triage before looking at prediction residuals; not a calibration gate."""
    dt = np.diff(frame.time)
    dd = np.diff(frame.distance)
    w = frame.watts.to_numpy()[1:]
    bearing = frame.rider_bearing_degrees.to_numpy()[1:]
    z = frame.altitude_smoothed_m.to_numpy()
    if (not len(dt) or not all(np.isfinite(v).all() for v in (dt, dd, w, bearing, z))
            or (dt <= 0).any() or (dt > 5).any() or (dd <= 0).any()
            or (w < 0).any() or not frame.moving.eq(True).all()):
        return {"screen": "stopped_or_invalid_stream"}
    mean = np.average(w, weights=dt)
    if mean <= 0 or dd.sum() < 100:
        return {"screen": "no_power_or_too_short"}
    cv = np.sqrt(np.average((w - mean) ** 2, weights=dt)) / mean
    coast = dt[w <= 0].sum() / dt.sum()
    distance = np.r_[0, dd.cumsum()]
    # Rolling 50 m elevation loss catches descents hidden by a flat net grade.
    starts = np.union1d(np.clip(distance, 0, distance[-1] - 50),
                        np.clip(distance - 50, 0, distance[-1] - 50))
    grade = 2 * (np.interp(starts + 50, distance, z) - np.interp(starts, distance, z))
    radians = np.radians(bearing)
    # Direction of each 25 m displacement, then largest change between neighbours.
    edges = np.linspace(0, distance[-1], int(distance[-1] // 25) + 1)
    east, north = [np.diff(np.interp(edges, distance, np.r_[0, (dd * component).cumsum()]))
                   for component in (np.sin(radians), np.cos(radians))]
    turns = np.abs(np.diff(np.unwrap(np.arctan2(east, north))))
    max_turn = np.degrees(turns.max())
    straightness = np.hypot(east.sum(), north.sum()) / dd.sum()
    reasons = [reason for failed, reason in (
        (dt.sum() < 120, "short"), (cv > 0.15, "variable_power"), (coast > 0.01, "coasting"),
        (grade.min() < -4, "descent"), (grade.max() > 5, "climb"),
        (max_turn > 30 or straightness < 0.95, "turns"),
    ) if failed]
    return {"screen": ";".join(reasons) or "needs_surface_and_exposure_review",
            "duration_s": dt.sum(), "power_cv": cv, "zero_power_time_fraction": coast,
            "min_50m_grade_pct": grade.min(), "max_50m_grade_pct": grade.max(),
            "max_turn_deg": max_turn, "straightness": straightness}


def effort_bounds(detail, activity_id, segment_id, frame, start_date):
    if detail["id"] != activity_id:
        raise ValueError("Activity detail ID does not match the development activity")
    matches = [e for e in detail["segment_efforts"] if e["segment"]["id"] == segment_id]
    if not matches:
        raise ValueError("Requested segment has no official effort in the linked activity")
    for e in matches:
        start, end = e["start_index"], e["end_index"]
        if not (type(start) is int and type(end) is int and 0 <= start < end < len(frame)):
            raise ValueError("Effort indices are outside the cached stream")
        elapsed = frame.time.iloc[end] - frame.time.iloc[start]
        offset = (pd.Timestamp(e["start_date"]) - pd.Timestamp(start_date)).total_seconds()
        if not (abs(elapsed - e["elapsed_time"]) <= 5 and abs(frame.time.iloc[start] - offset) <= 5):
            raise ValueError("Official effort times and cached stream indices do not align")
        yield e["id"], start, end


def run(lock_dir, report, output, *, activity_id=None, segment_id=None, detail=None):
    cohorts, archive = load_lock(lock_dir)
    for path, digest in json.loads((lock_dir / "lock.json").read_text()).get("sources", {}).items():
        if _sha256(Path(path)) != digest:
            raise ValueError("Locked source checksum mismatch")
    hashes = dict(line.split(maxsplit=1)[::-1] for line in (report / "checksums.sha256").read_text().splitlines())
    if _sha256(report / "experiment.json") != hashes["experiment.json"]:
        raise ValueError("Weather report metadata checksum mismatch")
    lock_hash = _sha256(lock_dir / "lock.json")
    experiment = json.loads((report / "experiment.json").read_text())
    if experiment["wind_height_adjustment"]["target_height_m"] != 2:
        raise ValueError("Benchmark comparisons require rider-height (2 m) wind")
    if experiment["lock_sha256"] != lock_hash:
        raise ValueError("Weather report and cohort lock differ")
    development = cohorts.loc[cohorts.split.isin(["training", "validation"])]
    if set(development.activity_id) & set(cohorts.loc[cohorts.split.eq("holdout"), "activity_id"]):
        raise ValueError("Holdout overlaps development")
    if activity_id is not None and activity_id not in set(development.activity_id):
        raise ValueError("Linked ride must be a locked development activity")
    archive = archive.set_index("activity_id")
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000, **MODEL_ASSUMPTIONS)
    output = _outside_repo(output)
    rows = []
    for aid, members in development.groupby("activity_id"):
        archived = archive.loc[aid]
        if _sha256(Path(archived.raw_stream_path)) != archived.raw_stream_sha256:
            raise ValueError("Development stream checksum mismatch")
        name = f"{aid}_weather_samples.csv"
        if _sha256(report / name) != hashes[name]:
            raise ValueError("Development weather sample checksum mismatch")
        frame = pd.read_csv(report / name, low_memory=False)
        windows = [("locked_window", int(m.segment_number), int(m.start_index), int(m.end_index))
                   for m in members.itertuples()]
        if aid == activity_id:
            # Fixed non-overlapping time bins, not chosen by speed error or segment geometry.
            times = frame.time.to_numpy()
            edges = np.searchsorted(times, np.arange(times[0], times[-1] + 1, 180))
            windows += [("ride_screen_180s", i, int(start), int(end))
                        for i, (start, end) in enumerate(zip(edges[:-1], edges[1:]), 1)
                        if end > start]
        if detail is not None and aid == activity_id:
            windows += [("official_effort", eid, start, end) for eid, start, end in effort_bounds(
                detail, aid, segment_id, frame, archive.loc[aid, "start_date"])]
        for kind, number, start, end in windows:
            chunk = frame.iloc[start:end + 1].reset_index(drop=True)
            row = {"activity_id": aid, "split": members.split.iloc[0], "kind": kind, "id": number,
                   "strava_segment_id": segment_id if kind == "official_effort" else None,
                   "start_index": start, "end_index": end, **screen(chunk)}
            if kind == "official_effort" or row["screen"] == "needs_surface_and_exposure_review":
                masks, metrics = [], {}
                for variant, values, apply_weather in _variants(chunk):
                    if variant == "baseline_full":
                        continue
                    replay, summary = replay_recorded_power_dynamic(optimizer, values, use_weather=apply_weather)
                    masks.append(replay.evaluation_status.eq("eligible").to_numpy())
                    metrics[f"{variant}_mae_mph"] = mps_to_mph(summary["speed_mae_mps"])
                    metrics[f"{variant}_signed_time_pct"] = _time_errors(summary)["signed_time_error_percent"]
                    row[f"{variant}_distance_coverage"] = summary["distance_coverage"]
                    row[f"{variant}_failed_samples"] = summary["failed_samples"]
                row["comparable"] = masks[0].any() and all(np.array_equal(masks[0], m) for m in masks[1:])
                if row["comparable"]:
                    row.update(metrics)
            rows.append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, mode="x", index=False)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("lock-dir", "weather-report", "output"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--activity-detail", type=Path)
    parser.add_argument("--activity-id", type=int)
    parser.add_argument("--segment-id", type=int)
    args = parser.parse_args()
    if (args.activity_detail is None) != (args.segment_id is None) or (
        args.activity_detail and args.activity_id is None
    ):
        parser.error("Exact efforts require --activity-detail, --activity-id and --segment-id")
    if args.activity_detail:
        membership, _ = load_lock(args.lock_dir)
        splits = set(membership.loc[membership.activity_id.eq(args.activity_id), "split"])
        if splits not in ({"training"}, {"validation"}):
            parser.error("Activity is not exclusively in a development split")
    detail = json.loads(args.activity_detail.read_text()) if args.activity_detail else None
    results = run(args.lock_dir, args.weather_report, args.output, activity_id=args.activity_id,
                  segment_id=args.segment_id, detail=detail)
    print(results.groupby(["kind", "screen"]).size().to_string())


if __name__ == "__main__":
    main()
