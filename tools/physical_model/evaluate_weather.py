"""Compare cached historical weather against matched zero-wind replay locally."""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from importlib.metadata import version
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.helpers import mps_to_mph
from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    preprocess_activity_grade,
    replay_recorded_power_dynamic,
)
from app.weather import interpolate_weather, neutral_wind_height_factor
from tools.physical_model.evaluate_activity_streams import _load_streams
from tools.physical_model.grade_cohorts import (
    KEYS, MODEL_ASSUMPTIONS, _outside_repo, _sha256, load_lock, validate_annotations,
)
from tools.physical_model.grade_report import build_segment_figure
from tools.physical_model.weather_cache import load_weather_cache


def _variants(chunk: pd.DataFrame):
    available = chunk["weather_status"].eq("available")
    matched = chunk.copy()
    matched.loc[~available, ["wind_tailwind_mps", "air_density_kg_m3"]] = np.nan
    zero = matched.copy()
    zero.loc[available, "wind_tailwind_mps"] = 0.0
    zero.loc[available, "air_density_kg_m3"] = 1.225
    wind_only = matched.copy()
    wind_only.loc[available, "air_density_kg_m3"] = 1.225
    return (
        ("baseline_full", chunk, False), ("baseline_matched", zero, True),
        ("wind_only", wind_only, True), ("weather", matched, True),
    )


def interval_miss(replay: pd.DataFrame) -> dict:
    modeled = replay.loc[replay["evaluation_status"].eq("eligible")]
    dt = modeled["delta_time"]
    area = ((modeled["predicted_speed"] - modeled["velocity_smooth"]).abs() * dt).sum(min_count=1)
    return {
        "absolute_speed_error_area_m": area,
        "interval_speed_mae_mps": area / dt.sum() if dt.sum() else np.nan,
        "absolute_interval_time_miss_s": (
            modeled["predicted_time"] - dt).abs().sum(min_count=1),
    }


def _time_errors(summary: dict) -> dict:
    observed = summary["modeled_observed_time_s"]
    signed = summary["signed_time_error_s"]
    return {
        "absolute_time_error_s": abs(signed),
        "absolute_time_error_percent": 100 * abs(signed) / observed if observed > 0 else np.nan,
        "signed_time_error_percent": 100 * signed / observed if observed > 0 else np.nan,
    }


def evaluate_weather(
    lock_dir: Path, annotations_path: Path, cache_dir: Path, output: Path,
    *, fallback_density: float | None = None, estimate_density: bool = False,
    wind_height_m: float = 2.0, wind_roughness_m: float = 0.03,
) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing weather experiment")
    if wind_height_m != 2.0:
        raise ValueError("Only rider-height (2 m) wind can be compared")
    wind_factor = neutral_wind_height_factor(wind_height_m, wind_roughness_m)
    cohorts, archive = load_lock(lock_dir)
    annotations = validate_annotations(pd.read_csv(annotations_path), cohorts)
    development = cohorts.merge(annotations, on=KEYS, validate="one_to_one")
    development = development.loc[development["split"].ne("holdout")]
    if development.empty:
        raise ValueError("No development segments in this cohort lock")
    if set(development["activity_id"]) & set(
        cohorts.loc[cohorts["split"].eq("holdout"), "activity_id"]
    ):
        raise ValueError("Whole-activity holdout overlaps development")
    weather, provenance = load_weather_cache(cache_dir)
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000, **MODEL_ASSUMPTIONS)
    output.mkdir(parents=True)
    annotations.to_csv(output / "annotations_snapshot.csv", index=False)
    rows, activity_rows = [], []
    archive = archive.set_index("activity_id")
    for activity_id, members in development.groupby("activity_id", sort=True):
        activity = archive.loc[activity_id]
        path = Path(activity["raw_stream_path"])
        if _sha256(path) != activity["raw_stream_sha256"]:
            raise ValueError(f"Raw stream checksum mismatch: {path.name}")
        frame = preprocess_activity_grade(build_activity_stream_frame(_load_streams(path)))
        frame["grade_smooth"] = frame["grade_corrected_percent"]
        enriched = interpolate_weather(
            frame, str(activity["start_date"]), weather, fallback_density=fallback_density,
            estimate_density=estimate_density, wind_height_m=wind_height_m,
            wind_roughness_m=wind_roughness_m)
        enriched.to_csv(output / f"{activity_id}_weather_samples.csv", index=False)
        activity_runs = {}
        for variant, values, apply_weather in _variants(enriched):
            replay, summary = replay_recorded_power_dynamic(
                optimizer, values, use_weather=apply_weather)
            activity_runs[variant] = (
                summary | interval_miss(replay), replay["evaluation_status"].eq("eligible").to_numpy())
        baseline_mask = activity_runs["baseline_matched"][1]
        for variant, (summary, eligible) in activity_runs.items():
            activity_rows.append({
                "activity_id": activity_id, "split": members["split"].iloc[0],
                "variant": variant, **summary, **_time_errors(summary),
                "weather_sample_coverage": float(enriched["weather_status"].eq("available").mean()),
                "eligible_mask_matches_baseline": bool(np.array_equal(eligible, baseline_mask)),
                "eligible_mask_differences": int(np.count_nonzero(eligible != baseline_mask)),
            })
        for member in members.to_dict("records"):
            chunk = enriched.iloc[int(member["start_index"]):int(member["end_index"]) + 1].copy()
            chunk = chunk.reset_index(drop=True)
            available = chunk["weather_status"].eq("available")
            labels = sorted(chunk.loc[available, "weather_cohort_derived"].unique())
            derived_cohort = labels[0] if len(labels) == 1 else (
                "mixed_weather" if labels else "weather_unavailable")
            wind_labels = sorted(chunk.loc[available, "wind_cohort_derived"].unique())
            wind_cohort = wind_labels[0] if len(wind_labels) == 1 else (
                "mixed_wind" if wind_labels else "wind_unavailable")
            segment_runs = []
            for variant, values, apply_weather in _variants(chunk):
                replay, summary = replay_recorded_power_dynamic(
                    optimizer, values, use_weather=apply_weather)
                segment_runs.append((variant, summary | interval_miss(replay), replay["evaluation_status"].eq("eligible").to_numpy()))
            baseline_segment_mask = next(
                mask for variant, _, mask in segment_runs if variant == "baseline_matched")
            for variant, summary, eligible in segment_runs:
                rows.append({
                    **member, **summary, "variant": variant,
                    "eligible_mask_matches_baseline": bool(
                        np.array_equal(eligible, baseline_segment_mask)),
                    "weather_cohort_derived": derived_cohort,
                    "wind_cohort_derived": wind_cohort,
                    "density_fallback_samples": int(
                        chunk["density_source"].eq("explicit_fixed_fallback").sum()),
                    "estimated_density_samples": int(
                        chunk["density_source"].str.startswith("estimated_").sum()),
                    "weather_sample_coverage": float(available.mean()),
                    **_time_errors(summary),
                })
        pd.DataFrame(rows).to_csv(output / "segment_metrics.csv", index=False)
        pd.DataFrame(activity_rows).to_csv(output / "activity_metrics.csv", index=False)
        print(f"Weather replayed activity {activity_id}; {len(rows) // 4} segments", flush=True)
    results = pd.DataFrame(rows)
    activity_results = pd.DataFrame(activity_rows)
    baseline = activity_results.loc[
        activity_results["variant"].eq("baseline_matched"),
        ["activity_id", "interval_speed_mae_mps", "absolute_time_error_percent", "signed_time_error_percent",
         "time_coverage", "distance_coverage", "failed_samples"],
    ]
    activity_comparisons = activity_results.loc[
        activity_results["variant"].isin(["wind_only", "weather"])
    ].merge(baseline, on="activity_id", suffixes=("", "_baseline"), validate="many_to_one")
    activity_comparisons["comparable"] = (
        activity_comparisons["eligible_mask_matches_baseline"]
        & activity_comparisons["eligible_samples"].gt(0)
    )
    activity_comparisons["absolute_time_error_change_percentage_points"] = (
        activity_comparisons["absolute_time_error_percent"]
        - activity_comparisons["absolute_time_error_percent_baseline"]
    ).where(activity_comparisons["comparable"])
    activity_comparisons.to_csv(output / "activity_comparisons.csv", index=False)
    comparable_activities = activity_comparisons.loc[activity_comparisons["comparable"]]
    activity_summary = comparable_activities.groupby("variant").agg(
        activities=("activity_id", "size"),
        calm_interval_mae_mph=("interval_speed_mae_mps_baseline", lambda x: mps_to_mph(x.mean())),
        interval_mae_mph=("interval_speed_mae_mps", lambda x: mps_to_mph(x.mean())),
        matched_zero_signed_error_pct=("signed_time_error_percent_baseline", "mean"),
        matched_zero_absolute_error_pct=("absolute_time_error_percent_baseline", "mean"),
        signed_error_pct=("signed_time_error_percent", "mean"),
        absolute_error_pct=("absolute_time_error_percent", "mean"),
        mean_time_coverage=("time_coverage", "mean"),
        mean_distance_coverage=("distance_coverage", "mean"),
        total_failed_samples=("failed_samples", "sum"),
    ).reset_index()
    if results.loc[results["variant"].eq("weather"), "eligible_samples"].sum() == 0:
        raise ValueError(
            "No matching weather coverage: segment diagnostics were saved, "
            "but these cached locations/times cannot validate this cohort")
    groups = [
        "cohort", "split", "weather_cohort", "weather_cohort_derived",
        "wind_cohort_derived", "surface_cohort", "variant",
    ]
    values = [
        "speed_mae_mps", "absolute_time_error_percent", "distance_coverage",
        "failed_samples", "weather_sample_coverage", "weather_unavailable_samples",
    ]
    per_activity = results.groupby(groups + ["activity_id"])[values].mean()
    summary = per_activity.groupby(groups).mean().reset_index()
    summary.to_csv(output / "stratified_metrics.csv", index=False)
    display_summary = summary.rename(columns={"speed_mae_mps": "speed_mae_mph"})
    display_summary["speed_mae_mph"] = mps_to_mph(display_summary["speed_mae_mph"])
    keys = KEYS + ["cohort"]
    comparisons = results.loc[results["variant"].eq("weather")].merge(
        results.loc[results["variant"].eq("baseline_matched"),
                    keys + ["speed_mae_mps", "distance_coverage", "failed_samples"]],
        on=keys, suffixes=("", "_baseline"), validate="one_to_one",
    )
    comparisons["comparable"] = (
        comparisons["eligible_mask_matches_baseline"] & comparisons["eligible_samples"].gt(0))
    comparisons["speed_mae_change_mps"] = (
        comparisons["speed_mae_mps"] - comparisons["speed_mae_mps_baseline"]
    ).where(comparisons["comparable"])
    comparisons.to_csv(output / "matched_comparisons.csv", index=False)
    # Stable baseline-error quartiles, plus worst weather regression, not best wins.
    covered = comparisons.loc[comparisons["eligible_samples"].gt(0)]
    ranked = covered.sort_values(["speed_mae_mps_baseline"] + keys, na_position="last")
    selection = [
        (label, ranked.iloc[round((len(ranked) - 1) * quantile)])
        for label, quantile in (
            ("lower-quartile", 0.25), ("median", 0.5), ("upper-quartile", 0.75))
    ]
    selection.append((
        "regression-or-failure",
        covered.sort_values(
            ["failed_samples", "speed_mae_change_mps"] + keys,
            ascending=[False, False, True, True, True], na_position="first",
        ).iloc[0],
    ))
    images = []
    for label, member in selection:
        enriched = pd.read_csv(output / f"{int(member['activity_id'])}_weather_samples.csv")
        # CSV retains GPS as text; load original coordinates, not executable literals.
        original = build_activity_stream_frame(_load_streams(
            Path(archive.loc[int(member["activity_id"]), "raw_stream_path"])))
        enriched["latlng"] = original["latlng"]
        enriched["grade_smooth"] = original["grade_smooth"]
        figure = build_segment_figure(
            enriched, member, optimizer, f"weather-{label}", include_weather=True,
            wind_height_note="Wind: adjusted to rider height (2 m)")
        filename = f"weather-{label}.png"
        figure.savefig(output / filename, dpi=110)
        plt.close(figure)
        images.append(f"<h2>{escape(label)}</h2><img src='{filename}' alt='{escape(label)}'>")
    metadata = {
        "schema_version": 1, "lock_sha256": _sha256(lock_dir / "lock.json"),
        "annotations_sha256": _sha256(output / "annotations_snapshot.csv"),
        "model_assumptions": MODEL_ASSUMPTIONS, "grade_window_m": 40,
        "fixed_density_fallback": fallback_density,
        "estimate_density": estimate_density,
        "wind_height_adjustment": {
            "method": "neutral logarithmic profile",
            "reference_height_m": 10,
            "target_height_m": wind_height_m,
            "roughness_length_m": wind_roughness_m,
            "mean_wind_factor": wind_factor,
            "gusts": "unadjusted reference observations; used for stratification only",
        },
        "weather_cache": provenance,
        "holdout_segments_unopened": int(cohorts["split"].eq("holdout").sum()),
        "interpolation": {
            "method": "wind-vector temporal linear + inverse-distance-squared spatial",
            "maximum_time_gap_s": 7200, "maximum_distance_km": 50,
            "precipitation": "preceding-hour total of containing provider hour",
            "gust": "bracketing maximum",
        },
        "no_network_calls": True,
        "runtime": {
            "python": sys.version,
            "packages": {name: version(name) for name in ("numpy", "pandas", "scipy", "matplotlib")},
        },
        "code_sha256": {
            name: _sha256(Path(__file__).resolve().parents[2] / name)
            for name in (
                "app/weather.py", "app/cycling_physics.py", "app/optimization.py",
                "app/grade.py", "app/physical_model_evaluation.py",
                "tools/physical_model/weather_cache.py",
                "tools/physical_model/import_asos.py",
                "tools/physical_model/evaluate_weather.py",
                "tools/physical_model/grade_report.py",
            )
        },
    }
    (output / "experiment.json").write_text(json.dumps(metadata, indent=2) + "\n")
    html = (
        "<!doctype html><meta charset='utf-8'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "img-src 'self'; style-src 'unsafe-inline'\">"
        "<title>Local weather replay</title><style>"
        "body{background:#12161c;color:#eee;font:15px sans-serif;margin:2em}"
        "img{width:100%}details{overflow-x:auto}</style>"
        "<h1>Local direction-aware weather replay</h1>"
        "<p>PRIVATE: exact GPS; do not share. No network calls; holdout unopened.</p>"
        "<p>Compare weather to baseline_matched, not baseline_full: both matched "
        "runs reset at the same missing-weather intervals. Coverage loss and "
        "failures can invalidate apparent error improvements.</p>"
        "<p>40 m grade; fixed rider assumptions unchanged. Wind vectors are "
        "interpolated before direction projection; surface pressure/temperature/"
        "humidity determine air density; estimated pressure is labeled and opt-in. "
        "Missing precipitation is not dry weather. No yaw-CdA, shelter or braking correction. "
        "Station/model winds cannot resolve local shelter or gust timing. "
        f"Mean-wind height factor: {wind_factor:.3f}; see experiment.json for assumptions. "
        "Manual weather/surface annotations remain separate from derived cohorts. "
        "Unknown/mixed surfaces are not paved calibration evidence.</p>"
        "<p>Selection: quartiles of baseline error plus worst weather regression/"
        "failure. Weather source and attribution are recorded in experiment.json.</p>"
        "<p>Activity timing uses modeled moving intervals, not a complete elapsed-time "
        "prediction. Activity comparisons require identical eligible interval masks; "
        "inspect coverage and failures before interpreting their errors.</p>"
        "<h2>Matched activity timing (equal weight per activity)</h2>"
        + activity_summary.to_html(index=False, float_format=lambda x: f"{x:.4f}")
        + "<p>Noncomparable and uncovered activities are excluded; see "
        "activity_comparisons.csv for all activities and coverage.</p>"
        + "".join(images)
        + "<details><summary>Activity-weighted stratified metrics</summary>"
        + display_summary.to_html(index=False, float_format=lambda x: f"{x:.4f}")
        + "</details>"
    )
    (output / "index.html").write_text(html)
    (output / "checksums.sha256").write_text("\n".join(
        f"{_sha256(path)}  {path.name}" for path in sorted(output.iterdir()) if path.is_file()
    ) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-dir", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--fallback-density", type=float)
    parser.add_argument("--estimate-density", action="store_true")
    parser.add_argument("--wind-height-m", type=float, choices=[2.0], default=2.0)
    parser.add_argument("--wind-roughness-m", type=float, default=0.03)
    args = parser.parse_args()
    evaluate_weather(
        args.lock_dir, args.annotations, args.cache_dir, args.output_dir,
        fallback_density=args.fallback_density, estimate_density=args.estimate_density,
        wind_height_m=args.wind_height_m, wind_roughness_m=args.wind_roughness_m,
    )


if __name__ == "__main__":
    main()
