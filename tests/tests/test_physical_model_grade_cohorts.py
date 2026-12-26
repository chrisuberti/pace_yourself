"""Distance-grade, frozen cohort, annotation and offline-report contracts."""

import gzip
import hashlib
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from app.optimization import CourseOptimizer
from app.course import Course
from app.physical_model_evaluation import preprocess_activity_grade
from tools.physical_model.grade_cohorts import (
    activity_weighted_metrics,
    assign_splits,
    compare_windows,
    evaluate_cohorts,
    group_routes,
    load_lock,
    lock_cohorts,
    validate_annotations,
)
from tools.physical_model.grade_report import build_segment_figure, select_representatives


def _samples(distance=None, altitude=None):
    distance = np.arange(0, 1001, 5, dtype=float) if distance is None else distance
    count = len(distance)
    return pd.DataFrame({
        "time": np.arange(count, dtype=float),
        "distance": distance,
        "altitude": 100 + distance * 0.05 if altitude is None else altitude,
        "grade_smooth": np.full(count, 5.0),
        "moving": True,
        "watts": 220.0,
        "velocity_smooth": 5.0,
        "latlng": [[45.0, -122 + value / 80000] for value in distance],
        "cadence": 85,
        "heartrate": 130,
    })


@pytest.mark.parametrize("window", [20, 40, 75, 100])
def test_distance_grade_preserves_sustained_slope_and_input(window):
    # Uneven recording density must not change a sustained 5% slope.
    distance = np.r_[np.arange(0, 500, 2), np.arange(500, 1001, 10), 1000.4].astype(float)
    samples = _samples(distance)
    original = samples.copy(deep=True)
    result = preprocess_activity_grade(samples, window_m=window)
    pd.testing.assert_frame_equal(samples, original)
    np.testing.assert_allclose(result["grade_corrected_percent"], 5, atol=1e-8)
    pd.testing.assert_series_equal(
        result["grade_smooth_raw"], original["grade_smooth"], check_names=False)


@pytest.mark.parametrize("window", [20, 40, 75, 100])
def test_centered_grade_does_not_delay_real_terrain_transition(window):
    samples = _samples()
    samples["altitude"] = 100 + np.maximum(samples["distance"] - 500, 0) * 0.08
    grade = preprocess_activity_grade(samples, window_m=window)["grade_corrected_percent"]
    midpoint = samples.loc[(grade - 4).abs().idxmin(), "distance"]
    assert abs(midpoint - 500) <= 5
    assert grade.loc[samples["distance"].between(600, 900)].min() >= 7.9


def test_grade_spike_reduction_and_quality_flags_are_measured():
    samples = _samples()
    samples["altitude"] = 100.0
    samples.loc[100, "altitude"] = 115.0
    samples.loc[98:103, "grade_smooth"] = [30, -30, 30, -30, 30, -30]
    corrected = preprocess_activity_grade(samples, window_m=75)
    assert corrected["grade_corrected_percent"].abs().max() < 6
    assert corrected["flag_implausible_grade_spike"].sum() >= 6
    assert corrected["flag_altitude_discontinuity"].sum() == 2
    assert corrected["flag_excessive_oscillation"].any()
    assert corrected["grade_corrected_percent"].notna().all()


def test_corrected_interval_grade_conserves_smoothed_elevation_work():
    samples = _samples()
    samples["altitude"] += 4 * np.sin(samples["distance"] / 30)
    result = preprocess_activity_grade(samples)
    implied_rise = (
        result["grade_corrected_percent"].iloc[1:].to_numpy()
        * np.diff(samples["distance"]) / 100
    ).sum()
    expected_rise = (
        result["altitude_smoothed_m"].iloc[-1] - result["altitude_smoothed_m"].iloc[0])
    assert implied_rise == pytest.approx(expected_rise, abs=1e-8)


def test_grade_never_smooths_across_stop_gap_or_distance_reset():
    samples = _samples()
    samples.loc[80, "moving"] = False
    samples.loc[81:, "altitude"] += 500
    samples.loc[120:, "time"] += 10
    samples.loc[120:, "altitude"] += 500
    samples.loc[160:, "distance"] -= 500
    samples.loc[160:, "altitude"] += 500
    corrected = preprocess_activity_grade(samples)
    assert np.isnan(corrected.loc[80, "grade_corrected_percent"])
    assert corrected.loc[160, "flag_gps_distance_jump"]
    np.testing.assert_allclose(corrected["grade_corrected_percent"].dropna(), 5)


def test_duplicate_distances_and_missing_altitude_are_explicit():
    samples = _samples()
    samples.loc[80, "distance"] = samples.loc[79, "distance"]
    samples.loc[120, "altitude"] = np.nan
    result = preprocess_activity_grade(samples)
    assert np.isfinite(result.loc[80, "grade_corrected_percent"])
    assert result.loc[120, "grade_status"] == "insufficient_contiguous_distance"
    assert np.isnan(result.loc[120, "grade_corrected_percent"])
    with pytest.raises(ValueError, match="between"):
        preprocess_activity_grade(samples, window_m=np.nan)


def test_route_groups_are_transitive_and_never_leak_across_splits():
    routes = {
        1: set((0, value) for value in range(10)),
        2: set((0, value) for value in range(1, 11)),
        3: set((0, value) for value in range(2, 12)),
        4: {(30, 30)}, 5: {(60, 60)}, 6: {(90, 90)},
    }
    groups = group_routes(routes)
    assert groups.iloc[:3]["route_group"].nunique() == 1
    split = assign_splits(groups)
    assert split.groupby("route_group")["split"].nunique().eq(1).all()
    assert set(split["split"]) == {"training", "validation", "holdout"}
    shuffled = assign_splits(groups.sample(frac=1, random_state=5)).sort_values("activity_id")
    pd.testing.assert_frame_equal(split, shuffled)


def _annotations():
    return pd.DataFrame({
        "activity_id": [1], "segment_number": [1],
        "weather_cohort": ["unknown"], "surface_cohort": ["unknown"],
        "annotation_source": ["unannotated"], "confidence": ["unknown"], "notes": [""],
    })


def test_annotations_require_auditable_membership_and_provenance():
    annotations = _annotations()
    cohorts = annotations[["activity_id", "segment_number"]]
    validate_annotations(annotations, cohorts)
    with pytest.raises(ValueError, match="unique"):
        validate_annotations(pd.concat([annotations, annotations]), cohorts)
    with pytest.raises(ValueError, match="membership"):
        validate_annotations(annotations.assign(activity_id=2), cohorts)
    with pytest.raises(ValueError, match="Invalid annotation"):
        validate_annotations(annotations.assign(surface_cohort="asphalt-ish"), cohorts)
    with pytest.raises(ValueError, match="source"):
        validate_annotations(annotations.assign(weather_cohort="adverse"), cohorts)
    validate_annotations(
        annotations.assign(weather_cohort="adverse", confidence="high",
                           annotation_source="manual ride notes"), cohorts)


def test_activity_weighting_does_not_reward_more_segments():
    rows = []
    for activity, errors in ((1, [1, 1, 1]), (2, [9])):
        for error in errors:
            rows.append({
                "cohort": "moderate", "split": "validation",
                "weather_cohort": "unknown", "surface_cohort": "unknown",
                "variant": "40m", "model": "dynamic", "activity_id": activity,
                "speed_mae_mps": error, "absolute_time_error_s": error,
                "powered_speed_mae_mps": error, "absolute_time_error_percent": error,
                "distance_coverage": 1.0, "failed_samples": 0,
            })
    summary = activity_weighted_metrics(pd.DataFrame(rows)).iloc[0]
    assert summary["speed_mae_mps"] == 5
    assert summary["activities"] == 2


def test_window_gates_reject_better_errors_from_lost_coverage():
    common = {
        "cohort": "moderate", "split": "validation", "weather_cohort": "unknown",
        "surface_cohort": "unknown", "model": "dynamic", "activity_id": 1,
        "absolute_time_error_s": 1, "powered_speed_mae_mps": 1,
        "absolute_time_error_percent": 1, "failed_samples": 0,
    }
    results = pd.DataFrame([
        {**common, "variant": "raw", "speed_mae_mps": 1, "distance_coverage": 1},
        {**common, "variant": "40m", "speed_mae_mps": 0.9, "distance_coverage": 0.9},
        {**common, "variant": "75m", "speed_mae_mps": 1.01, "distance_coverage": 1},
    ])
    gates = compare_windows(results).set_index("variant")
    assert not gates.loc["40m", "passes_non_regression"]
    assert gates.loc["75m", "passes_non_regression"]


@pytest.fixture
def locked_cohorts(tmp_path):
    segments, archive, checksums = [], [], []
    for activity_id in (1, 2, 3):
        samples = _samples(np.arange(0, 2001, 10, dtype=float))
        path = tmp_path / f"{activity_id}.json.gz"
        with gzip.open(path, "wt") as handle:
            json.dump(samples.to_dict("list"), handle)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        checksums.append(f"{digest}  {path.name}")
        archive.append({
            "activity_id": activity_id, "status": "completed", "raw_stream_path": str(path),
        })
        segments.append({
            "activity_id": activity_id, "segment_number": 1,
            "start_index": 0, "end_index": 200, "grade_std_percent": activity_id * 3,
            "distance_m": 2000, "duration_s": 200,
        })
    segments = pd.DataFrame(segments)
    for name, frame in (
        ("segments.csv", segments), ("moderate.csv", segments.iloc[:2]),
        ("stress.csv", segments.iloc[2:]), ("archive.csv", pd.DataFrame(archive)),
        ("groups.csv", pd.DataFrame({
            "activity_id": [1, 2, 3], "route_group": ["one", "two", "three"]})),
    ):
        frame.to_csv(tmp_path / name, index=False)
    (tmp_path / "streams.sha256").write_text("\n".join(checksums) + "\n")
    output = tmp_path / "locked"
    lock_cohorts(
        tmp_path / "segments.csv", tmp_path / "moderate.csv", tmp_path / "stress.csv",
        tmp_path / "archive.csv", tmp_path / "streams.sha256", output,
        route_groups_path=tmp_path / "groups.csv",
    )
    return output


def test_lock_preserves_sources_and_rejects_mutated_membership(locked_cohorts):
    directory = locked_cohorts
    cohorts, _ = load_lock(directory)
    assert len(cohorts) == 3
    assert (directory / "moderate_source.csv").read_bytes() == (
        directory.parent / "moderate.csv").read_bytes()
    assert len(cohorts.loc[cohorts["cohort"].eq("moderate")]) == 2
    with (directory / "cohorts.csv").open("a") as handle:
        handle.write("\n")
    with pytest.raises(ValueError, match="checksum"):
        load_lock(directory)


def test_end_to_end_replay_is_offline_checksummed_and_keeps_holdout_closed(locked_cohorts):
    directory = locked_cohorts
    cohorts, _ = load_lock(directory)
    output = directory.parent / "report"
    evaluate_cohorts(directory, directory / "annotations.csv", output)
    metrics = pd.read_csv(output / "segment_metrics.csv")
    assert set(metrics["variant"]) == {"raw", "20m", "40m", "75m", "100m"}
    assert set(metrics["model"]) == {"steady", "dynamic"}
    assert not set(metrics["activity_id"]) & set(
        cohorts.loc[cohorts["split"].eq("holdout"), "activity_id"])
    assert json.loads((output / "experiment.json").read_text())[
        "holdout_segments_unopened"] == 1
    html = (output / "index.html").read_text()
    assert "https://" not in html
    assert "img" in html and "PRIVATE" in html
    for line in (output / "checksums.sha256").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        assert hashlib.sha256((output / filename).read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError, match="overwrite"):
        evaluate_cohorts(directory, directory / "annotations.csv", output)


def test_report_figure_contains_aligned_lines_and_route_direction():
    member = pd.Series({
        "activity_id": 1, "segment_number": 1, "start_index": 20, "end_index": 180,
        "weather_cohort": "unknown", "surface_cohort": "unknown",
    })
    figure = build_segment_figure(
        _samples(), member, CourseOptimizer(critical_power=250, w_prime=20000), "median")
    try:
        assert len(figure.axes[0].lines) == 4
        route, overview, information, terrain = figure.axes[4:]
        assert terrain.get_ylabel() == "Elevation (m)"
        np.testing.assert_array_equal(terrain.lines[0].get_xdata(), figure.axes[0].lines[0].get_xdata())
        np.testing.assert_array_equal(terrain.lines[0].get_ydata(), _samples()["altitude"].iloc[20:181])
        assert route.get_title() == "Evaluated segment"
        assert overview.get_title() == "Full activity context"
        assert len(route.texts) >= 5
        assert len(route.collections) == 2
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        assert not route.get_window_extent().overlaps(overview.get_tightbbox(renderer))
        assert not information.texts[0].get_window_extent(renderer).overlaps(
            route.get_window_extent())
        assert not information.texts[0].get_window_extent(renderer).overlaps(
            information.get_legend().get_window_extent(renderer))
    finally:
        plt.close(figure)


def test_representative_selection_uses_quartiles_and_includes_regression():
    rows = []
    for segment in range(1, 10):
        for variant, model, error in (
            ("raw", "steady", 10), ("raw", "dynamic", segment),
            ("40m", "dynamic", segment + (2 if segment == 8 else -0.5)),
        ):
            rows.append({
                "cohort": "moderate", "activity_id": 1, "segment_number": segment,
                "variant": variant, "model": model, "speed_mae_mps": error,
                "powered_speed_mae_mps": error,
                "weather_cohort": "adverse" if segment == 4 else "unknown",
                "surface_cohort": "unknown",
            })
    selection = dict(select_representatives(pd.DataFrame(rows)))
    assert selection["moderate-lower-quartile"]["segment_number"] == 7
    assert selection["moderate-median"]["segment_number"] == 5
    assert selection["moderate-upper-quartile"]["segment_number"] == 3
    assert selection["moderate-regression"]["segment_number"] == 8
    assert selection["adverse-weather"]["segment_number"] == 4


def test_new_course_uses_same_40m_grade_kernel_as_recorded_replay():
    distance = np.r_[np.arange(0, 1000, 5), 1000.4]
    samples = _samples(distance)
    samples["altitude"] += 2 * np.sin(distance / 30)
    raw = pd.DataFrame({
        "lat": np.zeros(len(samples)),
        "lon": distance / 111139,
        "altitude": samples["altitude"],
    })
    course = Course(raw)
    samples["distance"] = course.df["cumulative_distance"].to_numpy()
    prepared = preprocess_activity_grade(samples)
    np.testing.assert_allclose(
        course.df["altitude_smoothed"], prepared["altitude_smoothed_m"], atol=1e-10)
    np.testing.assert_allclose(
        course.df["gradient_unclipped"], prepared["grade_corrected_percent"], atol=1e-8)
    implied_rise = (
        course.df["gradient_unclipped"] * course.df["distance"] / 100).sum()
    assert implied_rise == pytest.approx(
        course.df["altitude_smoothed"].iloc[-1] - course.df["altitude_smoothed"].iloc[0])
    assert course.gradient_window_distance == 20


def test_course_preserves_loaded_profiles_and_explicit_legacy_path():
    samples = _samples()
    raw = pd.DataFrame({
        "lat": np.zeros(len(samples)),
        "lon": samples["distance"] / 111139,
        "altitude": samples["altitude"],
    })
    legacy = Course(raw, grade_method="legacy")
    assert legacy.gradient_window_distance == 50
    assert "gradient_unclipped" not in legacy.df
    saved = legacy.df.copy(deep=True)
    loaded = Course(saved, skip_processing=True)
    pd.testing.assert_frame_equal(loaded.df, saved)
    raw.loc[100, "altitude"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        Course(raw)
