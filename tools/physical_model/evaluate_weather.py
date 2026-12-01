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

from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    preprocess_activity_grade,
    replay_recorded_power_dynamic,
)
from app.weather import interpolate_weather
from tools.physical_model.evaluate_activity_streams import _load_streams
from tools.physical_model.grade_cohorts import (
    KEYS, MODEL_ASSUMPTIONS, _outside_repo, _sha256, load_lock, validate_annotations,
)
from tools.physical_model.grade_report import build_segment_figure
from tools.physical_model.weather_cache import load_weather_cache


def evaluate_weather(
    lock_dir: Path, annotations_path: Path, cache_dir: Path, output: Path,
    *, fallback_density: float | None = None,
) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing weather experiment")
    cohorts, archive = load_lock(lock_dir)
    annotations = validate_annotations(pd.read_csv(annotations_path), cohorts)
    development = cohorts.merge(annotations, on=KEYS, validate="one_to_one")
    development = development.loc[development["split"].ne("holdout")]
    if development.empty:
        raise ValueError("No development segments in this cohort lock")
    weather, provenance = load_weather_cache(cache_dir)
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000, **MODEL_ASSUMPTIONS)
    output.mkdir(parents=True)
    annotations.to_csv(output / "annotations_snapshot.csv", index=False)
    rows = []
    archive = archive.set_index("activity_id")
    for activity_id, members in development.groupby("activity_id", sort=True):
        activity = archive.loc[activity_id]
        path = Path(activity["raw_stream_path"])
        if _sha256(path) != activity["raw_stream_sha256"]:
            raise ValueError(f"Raw stream checksum mismatch: {path.name}")
        frame = preprocess_activity_grade(build_activity_stream_frame(_load_streams(path)))
        frame["grade_smooth"] = frame["grade_corrected_percent"]
        enriched = interpolate_weather(
            frame, str(activity["start_date"]), weather, fallback_density=fallback_density)
        enriched.to_csv(output / f"{activity_id}_weather_samples.csv", index=False)
        for member in members.to_dict("records"):
            chunk = enriched.iloc[int(member["start_index"]):int(member["end_index"]) + 1].copy()
            chunk = chunk.reset_index(drop=True)
            available = chunk["weather_status"].eq("available")
            matched = chunk.copy()
            matched.loc[~available, ["wind_tailwind_mps", "air_density_kg_m3"]] = np.nan
            zero = matched.copy()
            zero.loc[available, "wind_tailwind_mps"] = 0.0
            zero.loc[available, "air_density_kg_m3"] = 1.225
            wind_only = matched.copy()
            wind_only.loc[available, "air_density_kg_m3"] = 1.225
            labels = sorted(chunk.loc[available, "weather_cohort_derived"].unique())
            derived_cohort = labels[0] if len(labels) == 1 else (
                "mixed_weather" if labels else "weather_unavailable")
            for variant, values, apply_weather in (
                ("baseline_full", chunk, False), ("baseline_matched", zero, True),
                ("wind_only", wind_only, True), ("weather", matched, True),
            ):
                _, summary = replay_recorded_power_dynamic(
                    optimizer, values, use_weather=apply_weather)
                rows.append({
                    **member, **summary, "variant": variant,
                    "weather_cohort_derived": derived_cohort,
                    "density_fallback_samples": int(
                        chunk["density_source"].eq("explicit_fixed_fallback").sum()),
                    "weather_sample_coverage": float(available.mean()),
                    "absolute_time_error_s": abs(summary["signed_time_error_s"]),
                    "absolute_time_error_percent": (
                        100 * abs(summary["signed_time_error_s"])
                        / summary["modeled_observed_time_s"]
                        if summary["modeled_observed_time_s"] > 0 else np.nan
                    ),
                })
        pd.DataFrame(rows).to_csv(output / "segment_metrics.csv", index=False)
        print(f"Weather replayed activity {activity_id}; {len(rows) // 4} segments", flush=True)
    results = pd.DataFrame(rows)
    if results.loc[results["variant"].eq("weather"), "eligible_samples"].sum() == 0:
        raise ValueError(
            "No matching weather coverage: segment diagnostics were saved, "
            "but these cached locations/times cannot validate this cohort")
    groups = [
        "cohort", "split", "weather_cohort", "weather_cohort_derived",
        "surface_cohort", "variant",
    ]
    values = [
        "speed_mae_mps", "absolute_time_error_percent", "distance_coverage",
        "failed_samples", "weather_sample_coverage", "weather_unavailable_samples",
    ]
    per_activity = results.groupby(groups + ["activity_id"])[values].mean()
    summary = per_activity.groupby(groups).mean().reset_index()
    summary.to_csv(output / "stratified_metrics.csv", index=False)
    keys = KEYS + ["cohort"]
    comparisons = results.loc[results["variant"].eq("weather")].merge(
        results.loc[results["variant"].eq("baseline_matched"),
                    keys + ["speed_mae_mps", "distance_coverage", "failed_samples"]],
        on=keys, suffixes=("", "_baseline"), validate="one_to_one",
    )
    comparisons["speed_mae_change_mps"] = (
        comparisons["speed_mae_mps"] - comparisons["speed_mae_mps_baseline"])
    comparisons.to_csv(output / "matched_comparisons.csv", index=False)
    # Stable baseline-error quartiles, plus worst weather regression, not best wins.
    ranked = comparisons.sort_values(["speed_mae_mps_baseline"] + keys, na_position="last")
    selection = [
        (label, ranked.iloc[round((len(ranked) - 1) * quantile)])
        for label, quantile in (
            ("lower-quartile", 0.25), ("median", 0.5), ("upper-quartile", 0.75))
    ]
    selection.append((
        "regression-or-failure",
        comparisons.sort_values(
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
            enriched, member, optimizer, f"weather-{label}", include_weather=True)
        filename = f"weather-{label}.png"
        figure.savefig(output / filename, dpi=110)
        plt.close(figure)
        images.append(f"<h2>{escape(label)}</h2><img src='{filename}' alt='{escape(label)}'>")
    metadata = {
        "schema_version": 1, "lock_sha256": _sha256(lock_dir / "lock.json"),
        "annotations_sha256": _sha256(output / "annotations_snapshot.csv"),
        "model_assumptions": MODEL_ASSUMPTIONS, "grade_window_m": 40,
        "fixed_density_fallback": fallback_density,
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
        "humidity determine air density. No yaw-CdA, shelter or braking correction. "
        "10 m ERA5 grid winds cannot resolve local shelter or gust timing. "
        "Manual weather/surface annotations remain separate from derived cohorts. "
        "Unknown/mixed surfaces are not paved calibration evidence.</p>"
        "<p>Selection: quartiles of baseline error plus worst weather regression/"
        "failure. Weather data by Open-Meteo; ERA5 by ECMWF/Copernicus, CC BY 4.0.</p>"
        + "".join(images)
        + "<details><summary>Activity-weighted stratified metrics</summary>"
        + summary.to_html(index=False, float_format=lambda x: f"{x:.4f}")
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
    args = parser.parse_args()
    evaluate_weather(
        args.lock_dir, args.annotations, args.cache_dir, args.output_dir,
        fallback_density=args.fallback_density,
    )


if __name__ == "__main__":
    main()
