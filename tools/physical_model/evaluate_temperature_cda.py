"""Explore a small, temperature-indexed CdA sensitivity on private development rides."""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.optimization import CourseOptimizer
from app.physical_model_evaluation import build_activity_stream_frame, replay_recorded_power_dynamic
from tools.physical_model.evaluate_activity_streams import _load_streams
from tools.physical_model.evaluate_weather import _time_errors
from tools.physical_model.grade_cohorts import (
    KEYS, MODEL_ASSUMPTIONS, _outside_repo, _sha256, load_lock, validate_annotations,
)
from tools.physical_model.grade_report import build_segment_figure


FIT_BPS = (0, 250, 500, 750, 1000)
CANDIDATE_BPS = tuple(sorted(set(FIT_BPS + tuple(value // 2 for value in FIT_BPS))))
MIN_COVERAGE = 0.95


def temperature_cda(base_cda: float, temperature_c: float, cold_uplift_bps: int) -> float:
    """Linear illustrative uplift from 20 C to 0 C, capped at both ends."""
    if (
        not np.isfinite(base_cda) or base_cda <= 0 or not np.isfinite(temperature_c)
        or cold_uplift_bps not in CANDIDATE_BPS
    ):
        raise ValueError("CdA sensitivity requires finite inputs and a declared candidate")
    cold_fraction = np.clip((20.0 - temperature_c) / 20.0, 0.0, 1.0)
    return float(base_cda * (1.0 + cold_uplift_bps / 10_000 * cold_fraction))


def _optimizer(temperature_c: float, cold_uplift_bps: int) -> CourseOptimizer:
    assumptions = {
        **MODEL_ASSUMPTIONS,
        "cda": temperature_cda(MODEL_ASSUMPTIONS["cda"], temperature_c, cold_uplift_bps),
    }
    return CourseOptimizer(critical_power=250, w_prime=20000, **assumptions)


def select_training_effect(metrics: pd.DataFrame) -> tuple[int, pd.DataFrame]:
    """Select using equal-activity training MAE; lower uplift wins exact ties."""
    training = metrics.loc[metrics["split"].eq("training") & metrics["cold_uplift_bps"].isin(FIT_BPS)]
    if training["activity_id"].nunique() < 2 or not training["temperature_c"].lt(20).any():
        raise ValueError("At least two comparable training activities and cold samples are required")
    segment_sets = {
        candidate: set(map(tuple, group[KEYS].to_numpy()))
        for candidate, group in training.groupby("cold_uplift_bps")
    }
    if (
        set(segment_sets) != set(FIT_BPS)
        or any(segments != segment_sets[0] for segments in segment_sets.values())
        or training.duplicated(["cold_uplift_bps", *KEYS]).any()
    ):
        raise ValueError("Training candidates must share the same segment set")
    scores = (
        training.groupby(["cold_uplift_bps", "activity_id"])["speed_mae_mps"].mean()
        .groupby("cold_uplift_bps").mean().rename("speed_mae_mps").reset_index()
    )
    selected = int(scores.sort_values(["speed_mae_mps", "cold_uplift_bps"]).iloc[0]["cold_uplift_bps"])
    return selected, scores


def _verify_report(report: Path, lock_dir: Path) -> tuple[dict, set[str]]:
    checked = set()
    for line in (report / "checksums.sha256").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        if (
            Path(filename).name != filename or filename in checked
            or _sha256(report / filename) != digest
        ):
            raise ValueError("Weather report checksum mismatch")
        checked.add(filename)
    if not {"experiment.json", "annotations_snapshot.csv"} <= checked:
        raise ValueError("Weather report metadata and annotations must be checksummed")
    metadata = json.loads((report / "experiment.json").read_text())
    if metadata["lock_sha256"] != _sha256(lock_dir / "lock.json"):
        raise ValueError("Weather report belongs to a different lock")
    if (
        metadata["wind_height_adjustment"]["target_height_m"] != 2
        or not metadata["estimate_density"]
    ):
        raise ValueError("Sensitivity requires the 2 m estimated-density weather experiment")
    for name in (
        "app/weather.py", "app/cycling_physics.py", "app/optimization.py",
        "app/grade.py", "app/physical_model_evaluation.py",
    ):
        if _sha256(Path(__file__).resolve().parents[2] / name) != metadata["code_sha256"][name]:
            raise ValueError(f"Weather experiment physics code differs: {name}")
    return metadata, checked


def evaluate_temperature_cda(lock_dir: Path, weather_report: Path, output: Path) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing CdA sensitivity experiment")
    cohorts, archive = load_lock(lock_dir)
    lock = json.loads((lock_dir / "lock.json").read_text())
    for path, digest in lock.get("sources", {}).items():
        if _sha256(Path(path)) != digest:
            raise ValueError("Locked source checksum mismatch")
    metadata, checked = _verify_report(weather_report, lock_dir)
    annotations = validate_annotations(pd.read_csv(weather_report / "annotations_snapshot.csv"), cohorts)
    development = cohorts.merge(annotations, on=KEYS, validate="one_to_one")
    development = development.loc[development["split"].ne("holdout")]
    if development.empty or set(development["activity_id"]) & set(
        cohorts.loc[cohorts["split"].eq("holdout"), "activity_id"]
    ):
        raise ValueError("Development membership is empty or overlaps holdout")
    if not {f"{activity_id}_weather_samples.csv" for activity_id in development["activity_id"]} <= checked:
        raise ValueError("Development weather samples must all be checksummed")
    archive = archive.set_index("activity_id")
    output.mkdir(parents=True)
    rows, diagnostics = [], []
    for activity_id, members in development.groupby("activity_id", sort=True):
        activity = archive.loc[activity_id]
        raw = Path(activity["raw_stream_path"])
        if _sha256(raw) != activity["raw_stream_sha256"]:
            raise ValueError("Development stream checksum mismatch")
        enriched = pd.read_csv(weather_report / f"{activity_id}_weather_samples.csv", low_memory=False)
        for member in members.to_dict("records"):
            chunk = enriched.iloc[int(member["start_index"]):int(member["end_index"]) + 1].reset_index(drop=True)
            available = chunk["weather_status"].eq("available")
            coverage = float(available.mean())
            diagnostic = {**{key: member[key] for key in KEYS}, "split": member["split"],
                          "weather_sample_coverage": coverage}
            if coverage < MIN_COVERAGE:
                diagnostics.append({**diagnostic, "status": "insufficient_weather_coverage"})
                continue
            temperature = pd.to_numeric(chunk.loc[available, "temperature_c"], errors="raise")
            if not np.isfinite(temperature).all():
                diagnostics.append({**diagnostic, "status": "temperature_unavailable"})
                continue
            mean_temperature = float(temperature.mean())
            temperature_band = (
                "at_or_below_0_C" if mean_temperature <= 0 else
                "0_to_10_C" if mean_temperature < 10 else
                "10_to_20_C" if mean_temperature < 20 else "20_C_or_above"
            )
            runs = []
            for bps in CANDIDATE_BPS:
                optimizer = _optimizer(mean_temperature, bps)
                replay, summary = replay_recorded_power_dynamic(optimizer, chunk, use_weather=True)
                runs.append((bps, optimizer.cda, summary, replay["evaluation_status"].eq("eligible").to_numpy()))
            baseline_mask = runs[0][3]
            masks_match = all(np.array_equal(mask, baseline_mask) for _, _, _, mask in runs)
            if not masks_match or runs[0][2]["eligible_samples"] == 0:
                diagnostics.append({**diagnostic, "status": "candidate_mask_mismatch_or_no_intervals"})
                continue
            if runs[0][2]["distance_coverage"] < MIN_COVERAGE:
                diagnostics.append({**diagnostic, "status": "insufficient_modeled_distance"})
                continue
            diagnostics.append({**diagnostic, "status": "comparable"})
            for bps, cda, summary, _ in runs:
                rows.append({
                    **member, "temperature_c": mean_temperature, "temperature_band": temperature_band,
                    "cold_uplift_bps": bps,
                    "cda_m2": cda, "weather_sample_coverage": coverage,
                    **summary, **_time_errors(summary),
                })
        print(f"CdA sensitivity replayed development activity {activity_id}", flush=True)
    pd.DataFrame(diagnostics).to_csv(output / "segment_diagnostics.csv", index=False)
    metrics = pd.DataFrame(rows)
    if metrics.empty:
        raise ValueError("No comparable segments; diagnostics were saved")
    metrics.to_csv(output / "candidate_metrics.csv", index=False)
    fitted, training_scores = select_training_effect(metrics)
    applied = fitted // 2
    training_scores.to_csv(output / "training_scores.csv", index=False)
    selected = metrics.loc[metrics["cold_uplift_bps"].isin({0, fitted, applied})]
    summary = (
        selected.groupby(["split", "cold_uplift_bps", "activity_id"])[
            ["speed_mae_mps", "absolute_time_error_percent", "signed_time_error_percent", "distance_coverage"]
        ].mean().groupby(["split", "cold_uplift_bps"]).mean().reset_index()
    )
    counts = selected.groupby(["split", "cold_uplift_bps"]).agg(
        segments=("segment_number", "size"), activities=("activity_id", "nunique"))
    summary = summary.merge(counts.reset_index(), on=["split", "cold_uplift_bps"])
    summary.to_csv(output / "comparison_summary.csv", index=False)
    stratified = (
        selected.groupby(["split", "temperature_band", "cold_uplift_bps", "activity_id"])[
            ["speed_mae_mps", "absolute_time_error_percent", "distance_coverage"]
        ].mean().groupby(["split", "temperature_band", "cold_uplift_bps"]).mean().reset_index()
    )
    stratified_counts = selected.groupby(["split", "temperature_band", "cold_uplift_bps"]).agg(
        segments=("segment_number", "size"), activities=("activity_id", "nunique"))
    stratified = stratified.merge(
        stratified_counts.reset_index(), on=["split", "temperature_band", "cold_uplift_bps"])
    stratified.to_csv(output / "temperature_stratified.csv", index=False)
    baseline = metrics.loc[metrics["cold_uplift_bps"].eq(0)]
    ranked = baseline.sort_values(["speed_mae_mps"] + KEYS)
    images = []
    examples = [
        (label, ranked.iloc[round((len(ranked) - 1) * fraction)])
        for label, fraction in (("lower-quartile", 0.25), ("median", 0.5), ("upper-quartile", 0.75))
    ]
    changes = baseline.merge(
        metrics.loc[metrics["cold_uplift_bps"].eq(applied), KEYS + ["speed_mae_mps"]],
        on=KEYS, suffixes=("", "_adjusted"), validate="one_to_one")
    changes["regression"] = changes["speed_mae_mps_adjusted"] - changes["speed_mae_mps"]
    examples.append(("worst-regression", changes.sort_values(
        ["regression", *KEYS], ascending=[False, True, True]).iloc[0]))
    for label, member in examples:
        activity_id = int(member["activity_id"])
        full = pd.read_csv(weather_report / f"{activity_id}_weather_samples.csv", low_memory=False)
        original = build_activity_stream_frame(_load_streams(Path(archive.loc[activity_id, "raw_stream_path"])))
        full["latlng"], full["grade_smooth"] = original["latlng"], original["grade_smooth"]
        optimizer = _optimizer(float(member["temperature_c"]), 0)
        adjusted = _optimizer(float(member["temperature_c"]), applied)
        label_text = (f"{label}: {member['temperature_c']:.1f} C; "
                      f"CdA +{100 * (adjusted.cda / optimizer.cda - 1):.2f}%")
        figure = build_segment_figure(
            full, member, optimizer, label_text, include_weather=True,
            wind_height_note="Wind: nominal 10 m -> 2 m", comparison_optimizer=adjusted)
        filename = f"temperature-cda-{label}.png"
        figure.savefig(output / filename, dpi=110)
        plt.close(figure)
        images.append(f"<h2>{escape(label_text)}</h2><img src='{filename}' alt='{escape(label_text)}'>")
    provenance = {
        "lock_sha256": _sha256(lock_dir / "lock.json"),
        "weather_report_checksums_sha256": _sha256(weather_report / "checksums.sha256"),
        "weather_experiment": metadata,
        "holdout_segments_unopened": int(cohorts["split"].eq("holdout").sum()),
        "fit_candidate_bps_at_0_c": FIT_BPS, "fitted_bps_at_0_c": fitted,
        "fit_at_upper_boundary": fitted == max(FIT_BPS),
        "applied_bps_at_0_c": applied, "temperature_reference_c": 20,
        "cold_cap_temperature_c": 0, "temperature_method": "mean of available segment samples",
        "minimum_weather_sample_and_modeled_distance_coverage": MIN_COVERAGE,
        "selection": "training-only equal-activity segment speed MAE; ties favor lower uplift",
        "warning": "Exploratory; temperature is not measured clothing and CdA is confounded.",
        "code_sha256": {
            name: _sha256(Path(__file__).resolve().parents[2] / name)
            for name in ("tools/physical_model/evaluate_temperature_cda.py",
                         "tools/physical_model/grade_report.py")
        },
    }
    (output / "experiment.json").write_text(json.dumps(provenance, indent=2) + "\n")
    html = (
        "<!doctype html><meta charset='utf-8'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "img-src 'self'; style-src 'unsafe-inline'\">"
        "<title>Private temperature CdA sensitivity</title><style>"
        "body{background:#12161c;color:#eee;font:15px sans-serif;margin:2em}img{width:100%}</style>"
        "<h1>Private temperature CdA sensitivity</h1>"
        "<p>PRIVATE: exact GPS; do not share. No network calls; holdout unopened.</p>"
        f"<p>Training-selected uplift at 0 C: {fitted / 100:.2f}%; "
        f"half applied: {applied / 100:.2f}%. No uplift at or above 20 C; "
        "linear between, capped below 0 C. Segment mean temperature is used.</p>"
        + ("<p>The training search reached its upper bound; it did not identify "
           "an unconstrained optimum.</p>" if fitted == max(FIT_BPS) else "")
        + "<p>Illustrative sensitivity, not measured clothing or a validated personal CdA. "
        "Unknown surfaces, wind, shelter, position and braking confound the estimate. "
        "Timing covers modeled moving intervals, not elapsed time.</p>"
        "<h2>Equal-activity, matched-segment comparison</h2>"
        + summary.to_html(index=False, float_format=lambda x: f"{x:.4f}")
        + "<h2>Temperature strata</h2>"
        + stratified.to_html(index=False, float_format=lambda x: f"{x:.4f}")
        + "".join(images)
    )
    (output / "index.html").write_text(html)
    (output / "checksums.sha256").write_text("\n".join(
        f"{_sha256(path)}  {path.name}" for path in sorted(output.iterdir()) if path.is_file()
    ) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-dir", type=Path, required=True)
    parser.add_argument("--weather-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    evaluate_temperature_cda(args.lock_dir, args.weather_report, args.output_dir)


if __name__ == "__main__":
    main()
