"""Direction, density, immutable-cache and matched-replay weather contracts."""

import gzip
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from app.cycling_physics import calculate_longitudinal_acceleration
from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    replay_recorded_power_dynamic,
    replay_recorded_power_steady_state,
)
from app.weather import (
    air_density_from_weather, interpolate_weather, meteorological_wind, rider_bearing,
)
from tools.physical_model.evaluate_weather import evaluate_weather, interval_miss
from tools.physical_model.screen_benchmarks import effort_bounds, screen
from tools.physical_model.evaluate_temperature_cda import (
    FIT_BPS, evaluate_temperature_cda, select_training_effect, temperature_cda,
)
from tools.physical_model.import_asos import import_asos
from tools.physical_model.grade_report import build_segment_figure
from tools.physical_model.plan_weather_acquisition import (
    _batch_requests, _requests, plan_acquisition,
)
from tools.physical_model.weather_cache import (
    VARIABLES, import_response, load_weather_cache, normalize_open_meteo,
)


START = "2026-01-01T00:00:00+00:00"


def test_benchmark_screen_checks_effort_and_terrain_not_net_grade():
    frame = pd.DataFrame({
        "time": np.arange(181), "distance": np.arange(181) * 8, "watts": 250.0,
        "moving": True, "altitude_smoothed_m": 10.0, "rider_bearing_degrees": 359.0,
    })
    frame.loc[90:, "rider_bearing_degrees"] = 1.0
    assert screen(frame)["screen"] == "needs_surface_and_exposure_review"
    frame.loc[60:70, "watts"] = 0
    frame.loc[60:70, "altitude_smoothed_m"] = 0
    frame.loc[90:, "rider_bearing_degrees"] = 180.0
    reasons = screen(frame)["screen"].split(";")
    assert {"variable_power", "coasting", "descent", "turns"} <= set(reasons)


def test_official_effort_requires_matching_id_and_stream_times():
    frame = pd.DataFrame({"time": np.arange(181)})
    effort = {"segment": {"id": 9}, "id": 100, "start_index": 60, "end_index": 180,
              "elapsed_time": 120, "start_date": "2026-01-01T00:01:00Z"}
    detail = {"id": 1, "segment_efforts": [effort]}
    assert list(effort_bounds(detail, 1, 9, frame, START)) == [(100, 60, 180)]
    with pytest.raises(ValueError, match="no official effort"):
        list(effort_bounds(detail, 1, 8, frame, START))
    effort.update(start_index=45, end_index=165)
    with pytest.raises(ValueError, match="align"):
        list(effort_bounds(detail, 1, 9, frame, START))


def test_temperature_cda_uplift_is_bounded_and_halvable():
    assert temperature_cda(0.32, 25, 1000) == pytest.approx(0.32)
    assert temperature_cda(0.32, 0, 1000) == pytest.approx(0.352)
    assert temperature_cda(0.32, -10, 500) == pytest.approx(0.336)
    assert temperature_cda(0.32, 10, 500) == pytest.approx(0.328)
    with pytest.raises(ValueError, match="finite"):
        temperature_cda(0.32, np.nan, 500)
    with pytest.raises(ValueError, match="candidate"):
        temperature_cda(0.32, 10, 501)


def test_temperature_fit_uses_only_training_and_equal_activity_weights():
    rows = []
    for candidate in FIT_BPS:
        for activity, split, segments in ((1, "training", 3), (2, "training", 1), (3, "validation", 1)):
            for segment in range(segments):
                loss = abs(candidate - (500 if activity == 1 else 0)) / 250
                if split == "validation":
                    loss = abs(candidate - 1000)
                rows.append({
                    "activity_id": activity, "segment_number": segment, "split": split,
                    "cold_uplift_bps": candidate, "temperature_c": 5, "speed_mae_mps": loss,
                })
    metrics = pd.DataFrame(rows)
    selected, scores = select_training_effect(metrics)
    assert selected == 0  # Equal activity weights make 0, 250 and 500 tied.
    assert scores.set_index("cold_uplift_bps").loc[0, "speed_mae_mps"] == pytest.approx(1)
    with pytest.raises(ValueError, match="same segment set"):
        select_training_effect(metrics.drop(metrics.index[0]))


def _request():
    return {
        "latitude": 0.0, "longitude": 0.0, "start_date": "2026-01-01",
        "end_date": "2026-01-01", "models": "era5", "timezone": "UTC",
        "wind_speed_unit": "ms", "timeformat": "unixtime",
        "hourly": ",".join(VARIABLES),
    }


def _payload(speed=5.0, direction=90.0):
    hourly = {"time": [int(pd.Timestamp(START).timestamp()) + hour * 3600 for hour in range(3)]}
    for key, value in {
        "wind_speed_10m": speed, "wind_direction_10m": direction,
        "wind_gusts_10m": 7.0, "temperature_2m": 15.0,
        "surface_pressure": 1013.25, "relative_humidity_2m": 50.0,
        "precipitation": 0.0,
    }.items():
        hourly[key] = [value] * 3
    return {
        "latitude": 0.0, "longitude": 0.0, "elevation": 0,
        "utc_offset_seconds": 0, "hourly": hourly,
        "hourly_units": {"time": "unixtime", **{key: unit for key, (_, unit) in VARIABLES.items()}},
    }


def _samples(count=101):
    return pd.DataFrame({
        "time": np.arange(count, dtype=float),
        "distance": np.arange(count, dtype=float) * 10,
        "latlng": [[0.0, index * 10 / 111139] for index in range(count)],
        "altitude": 0.0, "velocity_smooth": 10.0, "watts": 250.0,
        "grade_smooth": 0.0, "moving": True, "cadence": 85, "heartrate": 130,
    })


def test_headwind_tailwind_and_turns_use_meteorological_from_convention():
    east, north = meteorological_wind(np.array([5, 5, 5, 5]), np.array([0, 90, 180, 270]))
    np.testing.assert_allclose(east, [0, -5, 0, 5], atol=1e-12)
    np.testing.assert_allclose(north, [-5, 0, 5, 0], atol=1e-12)
    samples = _samples(4)
    samples["latlng"] = [[0, 0], [0, 0.001], [0, 0.002], [0, 0.001]]
    weather = normalize_open_meteo(_payload(), _request(), "source")
    enriched = interpolate_weather(samples, START, weather)
    wind = 5 * np.log(2 / .03) / np.log(10 / .03)
    np.testing.assert_allclose(enriched["headwind_mps"].iloc[1:], [wind, wind, -wind], atol=1e-10)
    assert np.isnan(enriched.loc[0, "rider_bearing_degrees"])
    assert enriched.loc[1, "relative_air_along_mps"] == pytest.approx(10 + wind)


def test_wind_direction_interpolates_vectors_across_north_not_angles():
    payload = _payload()
    payload["hourly"]["wind_direction_10m"] = [350, 10, 10]
    samples = _samples(2)
    samples["time"] = [1800, 1801]
    weather = normalize_open_meteo(payload, _request(), "source")
    enriched = interpolate_weather(samples, START, weather)
    assert enriched.loc[0, "wind_north_mps"] < -3.5
    assert abs(enriched.loc[0, "wind_east_mps"]) < 1e-10
    assert np.isnan(rider_bearing(np.array([[0, 0], [0, 0]]))).all()


def test_neutral_wind_height_adjustment_preserves_reference_and_direction():
    weather = normalize_open_meteo(_payload(), _request(), "source")
    samples = _samples(3)
    original = interpolate_weather(samples, START, weather)
    adjusted = interpolate_weather(samples, START, weather, wind_height_m=2)
    factor = np.log(2 / 0.03) / np.log(10 / 0.03)
    assert adjusted.loc[1, "wind_speed_mps"] == pytest.approx(5 * factor)
    assert adjusted.loc[1, "headwind_mps"] == pytest.approx(5 * factor)
    assert adjusted.loc[1, "reference_wind_speed_mps"] == pytest.approx(5)
    assert adjusted.loc[1, "wind_from_degrees"] == pytest.approx(90)
    assert adjusted.loc[1, "gust_mps"] == original.loc[1, "gust_mps"]
    assert adjusted["wind_cohort_derived"].equals(original["wind_cohort_derived"])
    missing = interpolate_weather(samples.assign(time=[20000, 20001, 20002]), START, weather,
                                  wind_height_m=2)
    assert missing["wind_east_mps"].isna().all()
    for height, roughness in [(None, .03), (10, .03), (0, 0.03), (0.03, 0.03), (11, 0.03), (2, 0), (np.nan, 0.03)]:
        with pytest.raises(ValueError, match="heights"):
            interpolate_weather(samples, START, weather, wind_height_m=height,
                                wind_roughness_m=roughness)


def test_air_density_uses_surface_pressure_and_humidity_without_altitude_double_count():
    dry = air_density_from_weather(np.array([101325]), np.array([15]), np.array([0]))[0]
    humid = air_density_from_weather(np.array([101325]), np.array([15]), np.array([100]))[0]
    assert dry == pytest.approx(1.225, abs=0.001)
    assert humid < dry
    assert air_density_from_weather(np.array([80000]), np.array([15]), np.array([50]))[0] < 1
    with pytest.raises(ValueError, match="humidity"):
        air_density_from_weather(np.array([101325]), np.array([15]), np.array([101]))


def test_spatial_interpolation_and_weather_gaps_are_not_silent_zero_wind():
    west = normalize_open_meteo(_payload(speed=2), _request(), "west")
    east = normalize_open_meteo(_payload(speed=6), _request(), "east")
    west["longitude"], east["longitude"] = -0.1, 0.1
    samples = _samples(2)
    samples["latlng"] = [[0, 0], [0, 0]]
    enriched = interpolate_weather(samples, START, pd.concat([west, east]))
    assert enriched.loc[0, "wind_east_mps"] == pytest.approx(-4 * np.log(2/.03) / np.log(10/.03))
    assert enriched.loc[0, "weather_source_ids"] == "west;east"
    samples["time"] = [20000, 20001]
    unavailable = interpolate_weather(samples, START, west)
    assert unavailable["weather_status"].eq("unavailable").all()
    assert unavailable["wind_east_mps"].isna().all()
    far = west.assign(latitude=40)
    assert interpolate_weather(_samples(), START, far)["weather_status"].eq("unavailable").all()
    gap = west.iloc[[0, 2]].copy()
    gap["timestamp"] = [pd.Timestamp(START), pd.Timestamp(START) + pd.Timedelta(hours=4)]
    samples["time"] = [1000, 1001]
    assert interpolate_weather(samples, START, gap)["weather_status"].eq("unavailable").all()


def test_fallback_density_requires_explicit_choice_and_retains_provenance():
    weather = normalize_open_meteo(_payload(), _request(), "source")
    weather["surface_pressure_pa"] = np.nan
    absent = interpolate_weather(_samples(), START, weather)
    assert absent["air_density_kg_m3"].isna().all()
    fallback = interpolate_weather(_samples(), START, weather, fallback_density=1.2)
    assert fallback["density_source"].eq("explicit_fixed_fallback").all()
    assert fallback["air_density_kg_m3"].eq(1.2).all()


def test_precipitation_is_hour_accumulation_not_instantaneous_linear_rate():
    payload = _payload()
    payload["hourly"]["precipitation"] = [0, 2, 0]
    payload["hourly"]["wind_gusts_10m"] = [3, 12, 4]
    samples = _samples(3)
    samples["time"] = [900, 1800, 4500]
    result = interpolate_weather(
        samples, START, normalize_open_meteo(payload, _request(), "source"))
    assert result["precipitation_mm"].tolist() == [2, 2, 0]
    assert result["gust_mps"].tolist() == [12, 12, 12]


@pytest.mark.parametrize("replay", [replay_recorded_power_dynamic, replay_recorded_power_steady_state])
def test_replay_applies_wind_and_density_only_when_explicitly_requested(replay):
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000)
    samples = _samples()
    samples["wind_tailwind_mps"] = -5.0
    samples["air_density_kg_m3"] = 1.225
    _, default = replay(optimizer, samples)
    _, headwind = replay(optimizer, samples, use_weather=True)
    _, clean = replay(optimizer, samples.drop(columns=["wind_tailwind_mps", "air_density_kg_m3"]))
    assert default == clean
    assert headwind["predicted_modeled_time_s"] > default["predicted_modeled_time_s"]
    samples["wind_tailwind_mps"] = 5.0
    _, tailwind = replay(optimizer, samples, use_weather=True)
    assert tailwind["predicted_modeled_time_s"] < default["predicted_modeled_time_s"]
    samples["wind_tailwind_mps"] = 0
    samples["air_density_kg_m3"] = 0.9
    _, thin_air = replay(optimizer, samples, use_weather=True)
    assert thin_air["predicted_modeled_time_s"] < default["predicted_modeled_time_s"]


def test_unavailable_weather_resets_dynamic_state_and_reports_lost_coverage():
    samples = _samples(8)
    samples["wind_tailwind_mps"] = 0.0
    samples["air_density_kg_m3"] = 1.225
    samples.loc[4, "wind_tailwind_mps"] = np.nan
    replay, summary = replay_recorded_power_dynamic(
        CourseOptimizer(critical_power=250, w_prime=20000), samples, use_weather=True)
    assert replay.loc[4, "evaluation_status"] == "weather_unavailable"
    assert replay.loc[5, "evaluation_status"] == "state_initialized"
    assert summary["weather_unavailable_samples"] == 1
    assert summary["distance_coverage"] < 1


def test_strong_tailwind_aero_force_is_signed_in_both_kernels():
    forces = calculate_longitudinal_acceleration(power=0, speed=5, v_wind=15)
    assert forces["aerodynamic_force"] < 0
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000)
    speed = optimizer._speed_for_power(0, 0, wind=15, allow_fallback=False)
    assert 5 < speed < 15
    with pytest.raises(ValueError, match="Air density"):
        optimizer._speed_for_power(250, 0, air_density=np.nan)


@pytest.fixture
def cache(tmp_path):
    response_path, request_path = tmp_path / "response.json", tmp_path / "request.json"
    response_path.write_text(json.dumps(_payload()))
    request_path.write_text(json.dumps(_request()))
    root = tmp_path / "cache"
    imported = import_response(
        response_path, request_path, root, retrieved_at="2026-01-02T00:00:00Z")
    return root, imported, response_path, request_path


def test_cache_resumes_without_overwriting_and_verifies_checksums(cache):
    root, imported, response, request = cache
    before = (imported / "metadata.json").read_bytes()
    assert import_response(
        response, request, root, retrieved_at="2026-01-03T00:00:00Z") == imported
    assert (imported / "metadata.json").read_bytes() == before
    normalized, provenance = load_weather_cache(root)
    assert len(normalized) == 3
    assert provenance[0]["spatial_resolution_degrees"] == 0.25
    changed = _payload(speed=10)
    response.write_text(json.dumps(changed))
    with pytest.raises(FileExistsError, match="overwrite"):
        import_response(response, request, root, retrieved_at="2026-01-03T00:00:00Z")
    (imported / "hourly.csv").write_text("corrupted")
    with pytest.raises(ValueError, match="checksum"):
        load_weather_cache(root)


def test_cache_rejects_wrong_units_and_keeps_optional_gust_missing():
    payload = _payload()
    payload["hourly_units"]["wind_speed_10m"] = "km/h"
    with pytest.raises(ValueError, match="units"):
        normalize_open_meteo(payload, _request(), "source")
    payload = _payload()
    del payload["hourly"]["wind_gusts_10m"]
    assert normalize_open_meteo(payload, _request(), "source")["gust_mps"].isna().all()
    with pytest.raises(ValueError, match="timezone"):
        normalize_open_meteo(_payload(), {**_request(), "timezone": "auto"}, "source")


@pytest.fixture
def weather_lock(tmp_path):
    lock = tmp_path / "lock"
    lock.mkdir()
    archive, members = [], []
    for activity_id, split in [(1, "training"), (2, "holdout")]:
        path = tmp_path / f"{activity_id}.json.gz"
        with gzip.open(path, "wt") as handle:
            json.dump(_samples().to_dict("list"), handle)
        archive.append({
            "activity_id": activity_id, "raw_stream_path": str(path),
            "raw_stream_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "start_date": START,
        })
        members.append({
            "activity_id": activity_id, "segment_number": 1,
            "start_index": 0, "end_index": 100, "cohort": "moderate",
            "split": split,
        })
    pd.DataFrame(archive).to_csv(lock / "archive.csv", index=False)
    pd.DataFrame(members).to_csv(lock / "cohorts.csv", index=False)
    (lock / "lock.json").write_text(json.dumps({
        "schema_version": 1, "files": {
            name: hashlib.sha256((lock / name).read_bytes()).hexdigest()
            for name in ("cohorts.csv", "archive.csv")
        },
    }))
    annotations = pd.DataFrame(members)[["activity_id", "segment_number"]]
    annotations = annotations.assign(
        weather_cohort="unknown", surface_cohort="unknown",
        confidence="unknown", annotation_source="unannotated", notes="")
    annotations.to_csv(lock / "annotations.csv", index=False)
    return lock


def test_interval_miss_uses_elapsed_area_and_no_signed_cancellation():
    replay = pd.DataFrame({
        "evaluation_status": ["eligible", "eligible", "weather_unavailable"],
        "delta_time": [1, 3, 10], "predicted_time": [2, 2, np.nan],
        "predicted_speed": [12, 9, np.nan], "velocity_smooth": [10, 10, 10],
    })
    assert interval_miss(replay) == {"absolute_speed_error_area_m": 5,
                                     "interval_speed_mae_mps": 1.25,
                                     "absolute_interval_time_miss_s": 2}
    assert all(pd.isna(v) for v in interval_miss(replay.iloc[2:]).values())


def test_local_weather_report_runs_end_to_end_and_keeps_holdout_unopened(
    cache, weather_lock, tmp_path,
):
    root, _, _, _ = cache
    lock = weather_lock
    output = tmp_path / "weather_report"
    evaluate_weather(lock, lock / "annotations.csv", root, output)
    metrics = pd.read_csv(output / "segment_metrics.csv")
    assert set(metrics["activity_id"]) == {1}
    assert set(metrics["variant"]) == {
        "baseline_full", "baseline_matched", "wind_only", "weather"}
    metadata = json.loads((output / "experiment.json").read_text())
    assert metadata["holdout_segments_unopened"] == 1
    assert metadata["no_network_calls"]
    assert metadata["wind_height_adjustment"]["target_height_m"] == 2
    expected_factor = np.log(2 / 0.03) / np.log(10 / 0.03)
    assert metadata["wind_height_adjustment"]["mean_wind_factor"] == pytest.approx(expected_factor)
    activities = pd.read_csv(output / "activity_metrics.csv")
    assert set(activities["activity_id"]) == {1}
    comparisons = pd.read_csv(output / "activity_comparisons.csv")
    assert comparisons["comparable"].all()
    assert comparisons["eligible_mask_differences"].eq(0).all()
    report = (output / "index.html").read_text()
    assert "Matched activity timing (equal weight per activity)" in report
    assert "matched_zero_absolute_error_pct" in report
    stratified = pd.read_csv(output / "stratified_metrics.csv")
    assert "speed_mae_mph" in report and "speed_mae_mps" not in report
    assert f"{stratified['speed_mae_mps'].iloc[0] / 0.44704:.4f}" in report
    assert len(list(output.glob("*.png"))) == 4
    for line in (output / "checksums.sha256").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        assert hashlib.sha256((output / filename).read_bytes()).hexdigest() == digest


def test_temperature_sensitivity_uses_verified_development_data(cache, weather_lock, tmp_path, monkeypatch):
    import tools.physical_model.evaluate_temperature_cda as sensitivity

    archive_path = weather_lock / "archive.csv"
    cohorts_path = weather_lock / "cohorts.csv"
    annotations_path = weather_lock / "annotations.csv"
    archive = pd.read_csv(archive_path)
    cohorts = pd.read_csv(cohorts_path)
    annotations = pd.read_csv(annotations_path)
    archive = pd.concat([archive, archive.iloc[[0]].assign(activity_id=3)], ignore_index=True)
    cohorts = pd.concat([cohorts, cohorts.iloc[[0]].assign(activity_id=3)], ignore_index=True)
    annotations = pd.concat([annotations, annotations.iloc[[0]].assign(activity_id=3)], ignore_index=True)
    archive.to_csv(archive_path, index=False)
    cohorts.to_csv(cohorts_path, index=False)
    annotations.to_csv(annotations_path, index=False)
    lock_path = weather_lock / "lock.json"
    lock = json.loads(lock_path.read_text())
    for path in (archive_path, cohorts_path):
        lock["files"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    lock_path.write_text(json.dumps(lock))
    report = tmp_path / "weather"
    evaluate_weather(weather_lock, annotations_path, cache[0], report,
                     estimate_density=True, wind_height_m=2)
    original = sensitivity._load_streams

    def development_only(path):
        assert path.name != "2.json.gz"
        return original(path)

    monkeypatch.setattr(sensitivity, "_load_streams", development_only)
    output = tmp_path / "sensitivity"
    evaluate_temperature_cda(weather_lock, report, output)
    provenance = json.loads((output / "experiment.json").read_text())
    assert provenance["holdout_segments_unopened"] == 1
    assert provenance["applied_bps_at_0_c"] * 2 == provenance["fitted_bps_at_0_c"]
    assert set(pd.read_csv(output / "candidate_metrics.csv")["activity_id"]) == {1, 3}
    assert len(list(output.glob("*.png"))) == 4
    (report / "1_weather_samples.csv").write_text("corrupted")
    with pytest.raises(ValueError, match="checksum"):
        evaluate_temperature_cda(weather_lock, report, tmp_path / "corrupt")


def test_activity_timing_rejects_mismatched_solver_coverage(cache, weather_lock, tmp_path, monkeypatch):
    import tools.physical_model.evaluate_weather as evaluator

    original = evaluator.replay_recorded_power_dynamic

    def replay_with_failure(optimizer, samples, *, use_weather=False):
        replay, summary = original(optimizer, samples, use_weather=use_weather)
        if use_weather and samples["wind_tailwind_mps"].dropna().ne(0).any():
            index = replay.index[replay["evaluation_status"].eq("eligible")][0]
            replay.loc[index, "evaluation_status"] = "dynamic_simulation_failed"
        return replay, summary

    monkeypatch.setattr(evaluator, "replay_recorded_power_dynamic", replay_with_failure)
    output = tmp_path / "report"
    evaluate_weather(weather_lock, weather_lock / "annotations.csv", cache[0], output)
    rows = pd.read_csv(output / "activity_comparisons.csv").set_index("variant")
    assert not rows.loc["weather", "comparable"]
    assert rows.loc["weather", "eligible_mask_differences"] == 1
    assert pd.isna(rows.loc["weather", "absolute_time_error_change_percentage_points"])
    assert rows.loc["wind_only", "comparable"] == False


def test_weather_without_matching_dates_is_failed_not_success_shaped(cache, weather_lock, tmp_path):
    root, _, _, _ = cache
    archive_path = weather_lock / "archive.csv"
    archive = pd.read_csv(archive_path)
    archive["start_date"] = "2026-02-01T00:00:00Z"
    archive.to_csv(archive_path, index=False)
    manifest_path = weather_lock / "lock.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["archive.csv"] = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="No matching weather coverage"):
        evaluate_weather(
            weather_lock, weather_lock / "annotations.csv", root, tmp_path / "unavailable")


def test_acquisition_plan_brackets_utc_midnight_deduplicates_and_caps_batches():
    requests = _requests(_samples(3), "2025-12-31T23:59:50Z")
    assert {item["start_date"] for item in requests} == {"2025-12-31", "2026-01-01"}
    days = [
        {**_request(), "start_date": day.date().isoformat()}
        for day in pd.date_range("2026-01-01", periods=30)
    ]
    batches = _batch_requests(days + days)
    assert [(item["start_date"], item["end_date"]) for item in batches] == [
        ("2026-01-01", "2026-01-14"), ("2026-01-15", "2026-01-28"),
        ("2026-01-29", "2026-01-30"),
    ]
    assert len(_batch_requests([days[0], days[2]])) == 2


@pytest.mark.parametrize("with_cache", [False, True])
def test_acquisition_audit_is_local_immutable_and_does_not_open_holdout(
    cache, weather_lock, tmp_path, monkeypatch, with_cache,
):
    import tools.physical_model.plan_weather_acquisition as planner

    original_load = planner._load_streams

    def development_only(path):
        assert path.name == "1.json.gz"
        return original_load(path)

    monkeypatch.setattr(planner, "_load_streams", development_only)
    before = (weather_lock / "annotations.csv").read_bytes()
    output = tmp_path / "audit"
    metadata = plan_acquisition(
        weather_lock, weather_lock / "annotations.csv", output,
        cache_dir=cache[0] if with_cache else None,
    )
    assert metadata["status"] == "acquisition_blocked"
    assert metadata["development_activities"] == metadata["development_segments"] == 1
    assert metadata["holdout_segments_unopened"] == 1
    assert metadata["available_weather_samples"] == (100 if with_cache else 0)
    assert not metadata["accuracy_measured"]
    assert (weather_lock / "annotations.csv").read_bytes() == before
    request = json.loads(next((output / "requests").glob("*.json")).read_text())
    assert request == _request()
    for line in (output / "checksums.sha256").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError, match="overwrite"):
        plan_acquisition(weather_lock, weather_lock / "annotations.csv", output)


def test_acquisition_rejects_corrupt_development_inputs_before_writing(weather_lock, tmp_path):
    (tmp_path / "1.json.gz").write_bytes(b"corrupt")
    output = tmp_path / "audit"
    with pytest.raises(ValueError, match="checksum"):
        plan_acquisition(weather_lock, weather_lock / "annotations.csv", output)
    assert not output.exists()


def test_acquisition_rejects_activity_split_leakage(weather_lock, tmp_path, cache):
    cohort_path = weather_lock / "cohorts.csv"
    cohorts = pd.read_csv(cohort_path)
    cohorts.loc[1, "activity_id"] = 1
    cohorts.loc[1, "segment_number"] = 2
    cohorts.to_csv(cohort_path, index=False)
    annotations = pd.read_csv(weather_lock / "annotations.csv")
    annotations.loc[1, ["activity_id", "segment_number"]] = [1, 2]
    annotations.to_csv(weather_lock / "annotations.csv", index=False)
    manifest_path = weather_lock / "lock.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["cohorts.csv"] = hashlib.sha256(cohort_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="holdout"):
        plan_acquisition(weather_lock, weather_lock / "annotations.csv", tmp_path / "audit")
    with pytest.raises(ValueError, match="holdout"):
        evaluate_weather(
            weather_lock, weather_lock / "annotations.csv", cache[0], tmp_path / "report")


def _asos_rows():
    return pd.DataFrame([
        {
            "station": "AAA", "valid": f"2026-01-01 {hour:02}:00",
            "lat": 0.0, "lon": 0.0, "elevation": 10,
            "tmpf": 59, "dwpf": 48, "relh": 50, "drct": 90, "sknt": 10,
            "p01i": 0, "mslp": 1013.25, "gust": 15,
        }
        for hour in range(3)
    ])


def test_asos_import_preserves_units_gaps_and_estimated_density(tmp_path):
    rows = _asos_rows()
    rows.loc[1, "mslp"] = np.nan
    rows.loc[1, "relh"] = np.nan
    rows.loc[2, "drct"] = np.nan
    response = tmp_path / "public.csv"
    rows.to_csv(response, index=False)
    cache = tmp_path / "cache"
    entry = import_asos(response, cache, date="2026-01-01", retrieved_at="2026-01-03T00:00:00Z")
    assert import_asos(response, cache, date="2026-01-01", retrieved_at="2026-01-04T00:00:00Z") == entry
    weather, provenance = load_weather_cache(cache)
    assert provenance[0]["provider"] == "Iowa Environmental Mesonet"
    assert provenance[0]["relative_humidity_from_dewpoint_observations"] == 1
    assert weather.loc[0, "wind_east_mps"] == pytest.approx(-5.1444444)
    assert pd.isna(weather.loc[2, "wind_east_mps"])
    assert weather["surface_pressure_pa"].isna().all()
    assert weather["precipitation_mm"].isna().all()
    samples = _samples(3)
    samples["time"] = [0, 3600, 7200]
    samples["altitude"] = 1000
    assert interpolate_weather(samples, START, weather)["air_density_kg_m3"].isna().all()
    enriched = interpolate_weather(samples, START, weather, estimate_density=True)
    assert enriched.loc[0, "density_source"] == "estimated_sea_level_pressure"
    assert enriched.loc[0, "air_density_kg_m3"] == pytest.approx(1.09, abs=0.02)
    assert enriched.loc[1, "density_source"] == "estimated_standard_pressure"
    assert enriched.loc[1, "weather_status"] == "available"
    assert enriched.loc[1, "weather_cohort_derived"] == "precipitation_unknown"
    assert enriched.loc[1, "wind_cohort_derived"] == "moderate_wind"
    assert enriched.loc[2, "weather_status"] == "unavailable"
    no_altitude = samples.assign(altitude=np.nan)
    assert interpolate_weather(
        no_altitude, START, weather, estimate_density=True)["air_density_kg_m3"].isna().all()
    (entry / "hourly.csv").write_text("corrupt")
    with pytest.raises(ValueError, match="checksum"):
        import_asos(response, cache, date="2026-01-01", retrieved_at="2026-01-04T00:00:00Z")


def test_asos_drops_ambiguous_station_times_and_rejects_wrong_date(tmp_path):
    rows = _asos_rows()
    rows = pd.concat([rows, rows.iloc[[1]]], ignore_index=True)
    response = tmp_path / "public.csv"
    rows.to_csv(response, index=False)
    entry = import_asos(response, tmp_path / "cache", date="2026-01-01",
                        retrieved_at="2026-01-02T00:00:00Z")
    assert json.loads((entry / "metadata.json").read_text())[
        "ambiguous_coordinate_timestamp_rows_dropped"] == 2
    assert len(pd.read_csv(entry / "hourly.csv")) == 2
    with pytest.raises(ValueError, match="timestamps"):
        import_asos(response, tmp_path / "other", date="2026-01-02",
                    retrieved_at="2026-01-03T00:00:00Z")


def test_asos_weather_report_uses_estimated_density_and_preserves_holdout(
    weather_lock, tmp_path,
):
    response = tmp_path / "public.csv"
    _asos_rows().to_csv(response, index=False)
    cache = tmp_path / "cache"
    import_asos(response, cache, date="2026-01-01", retrieved_at="2026-01-02T00:00:00Z")
    output = tmp_path / "report"
    evaluate_weather(weather_lock, weather_lock / "annotations.csv", cache, output,
                     estimate_density=True)
    metrics = pd.read_csv(output / "segment_metrics.csv")
    assert set(metrics["activity_id"]) == {1}
    assert metrics["estimated_density_samples"].min() > 0
    assert json.loads((output / "experiment.json").read_text())["estimate_density"]


def test_weather_provenance_only_names_bracketing_sources():
    west = normalize_open_meteo(_payload(), _request(), "first")
    west.loc[west.index[2], "source_id"] = "later"
    samples = _samples(3)
    samples["time"] = [900, 3600, 5400]
    enriched = interpolate_weather(samples, START, west)
    assert enriched["weather_source_ids"].tolist() == ["first", "first", "first;later"]


def test_segment_map_wind_arrows_follow_airflow_and_skip_missing_wind():
    import matplotlib.pyplot as plt
    from matplotlib.quiver import Quiver

    samples = _samples()
    samples["wind_tailwind_mps"] = 0.0
    samples["air_density_kg_m3"] = 1.225
    samples["headwind_mps"] = 0.0
    samples.loc[25, "headwind_mps"] = -5.0
    samples["wind_east_mps"] = 0.0
    samples["wind_north_mps"] = 0.0
    samples.loc[25, ["wind_east_mps", "wind_north_mps"]] = [5.0, 0.0]
    samples.loc[50, ["wind_east_mps", "wind_north_mps"]] = [0.0, -5.0]
    samples.loc[75, ["wind_east_mps", "wind_north_mps"]] = np.nan
    member = pd.Series({
        "activity_id": 1, "segment_number": 1, "start_index": 0, "end_index": 100,
        "weather_cohort": "unknown", "surface_cohort": "unknown",
    })
    figure = build_segment_figure(
        samples, member, CourseOptimizer(critical_power=250, w_prime=20000),
        "wind", include_weather=True)
    try:
        assert figure.axes[0].get_ylabel() == "Speed (mph)"
        assert figure.axes[0].lines[0].get_ydata()[25] == pytest.approx(10 / 0.44704, rel=1e-5)
        assert figure.axes[4].get_ylabel() == "Headwind (mph)\nnegative = tailwind"
        assert figure.axes[4].lines[0].get_ydata()[25] == pytest.approx(-5 / 0.44704, rel=1e-5)
        route = figure.axes[5]
        arrows = [item for item in route.collections if isinstance(item, Quiver)]
        assert len(arrows) == 1
        assert len(arrows[0].U) == 2
        assert arrows[0].U[0] > 0 and arrows[0].V[0] == 0
        assert arrows[0].U[1] == 0 and arrows[0].V[1] < 0
        assert arrows[0].get_label() == "Wind flow (direction only)"
    finally:
        plt.close(figure)


def test_weather_spatial_filter_handles_dateline_and_rejects_invalid_metadata():
    weather = normalize_open_meteo(_payload(), _request(), "source")
    weather["longitude"] = 179.9
    samples = _samples(2)
    samples["latlng"] = [[0, -179.9], [0, -179.899]]
    enriched = interpolate_weather(samples, START, weather)
    assert enriched.loc[1, "weather_status"] == "available"
    with pytest.raises(ValueError, match="timestamps"):
        interpolate_weather(samples, START, weather.assign(timestamp=pd.NaT))
    with pytest.raises(ValueError, match="coordinates"):
        interpolate_weather(samples, START, weather.assign(latitude=np.nan))


def test_public_month_fetch_is_rate_limited_resumable_and_stops_on_errors(tmp_path, monkeypatch):
    import io
    import tools.physical_model.fetch_asos_month as fetcher

    calls = []
    sleeps = []

    def fake_open(url, timeout):
        calls.append(url)
        if len(calls) == 2:
            raise OSError("provider unavailable")
        return io.BytesIO(
            b"station,valid,lat,lon,tmpf,drct,sknt\nAAA,2026-01-01 00:00,0,0,59,90,10\n")

    monkeypatch.setattr(fetcher, "urlopen", fake_open)
    monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
    with pytest.raises(OSError, match="provider unavailable"):
        fetcher.fetch_month("2026-01", tmp_path / "public")
    assert sleeps == [2, 2]
    assert "station=" not in calls[0]
    receipt = json.loads((tmp_path / "public/2026-01-01/receipt.json").read_text())
    assert receipt["query"]["network"].count("_ASOS") == 50
    calls.clear()
    with pytest.raises(OSError, match="provider unavailable"):
        fetcher.fetch_month("2026-01", tmp_path / "public")
    assert "2026-01-02" in calls[0]
    (tmp_path / "public/2026-01-01/response.csv").write_text("corrupt")
    with pytest.raises(ValueError, match="corrupt"):
        fetcher.fetch_month("2026-01", tmp_path / "public")


def test_public_bulk_fetch_uses_full_month_and_checks_cache(tmp_path, monkeypatch):
    import io
    import tools.physical_model.fetch_asos_bulk as bulk

    calls = []

    def fake_open(url, timeout):
        calls.append(url)
        return io.BytesIO(_asos_rows().to_csv(index=False).encode())

    monkeypatch.setattr(bulk, "urlopen", fake_open)
    monkeypatch.setattr(bulk.time, "sleep", lambda _: None)
    stations = ["AAA", "BBB"]
    digest = bulk.catalog_digest(stations)
    root = tmp_path / "batches"
    bulk.fetch_month("2026-01", root, stations, digest)
    receipt = json.loads((root / "2026-01/batch-000/receipt.json").read_text())
    assert receipt["query"] == bulk.batch_query("2026-01", stations)
    assert receipt["query"]["ets"] == "2026-02-01T00:00:00Z"
    bulk.fetch_month("2026-01", root, stations, digest)
    assert len(calls) == 1
    (root / "2026-01/batch-000/response.csv").write_text("corrupt")
    with pytest.raises(ValueError, match="corrupt"):
        bulk.fetch_month("2026-01", root, stations, digest)


def test_public_station_selection_and_development_cache_are_local(tmp_path, weather_lock, monkeypatch):
    import tools.physical_model.build_asos_development_cache as builder
    from tools.physical_model.fetch_asos_bulk import (
        STATES, URL, batch_query, catalog_digest, public_catalog,
    )
    from tools.physical_model.fetch_asos_month import daily_query

    public = tmp_path / "public"
    public.mkdir()
    entries = []
    for day in range(1, 32):
        date = f"2026-01-{day:02d}"
        rows = _asos_rows()
        rows["valid"] = rows["valid"].str.replace("2026-01-01", date)
        path = public / f"{date}.csv"
        rows.to_csv(path, index=False)
        entries.append({
            "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "retrieved_at": "2026-02-01T00:00:00Z",
        })
    parameters = daily_query(pd.Timestamp("2026-01-01", tz="UTC"))
    for field in ("network", "sts", "ets"):
        parameters.pop(field)
    (public / "acquisition.json").write_text(json.dumps({
        "url": URL, "parameters": parameters,
        "calendar_month_utc": "2026-01",
        "network": [f"{state}_ASOS" for state in STATES], "entries": entries,
    }))
    assert public_catalog(public) == ["AAA"]
    archive_path = weather_lock / "archive.csv"
    archive = pd.read_csv(archive_path)
    archive.loc[archive["activity_id"].eq(1), "start_date"] = "2026-01-02T01:00:00Z"
    archive.to_csv(archive_path, index=False)
    lock_path = weather_lock / "lock.json"
    lock = json.loads(lock_path.read_text())
    lock["files"]["archive.csv"] = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    lock_path.write_text(json.dumps(lock))
    original = builder._load_streams

    def development_only(path):
        assert path.name == "1.json.gz"
        return original(path)

    monkeypatch.setattr(builder, "_load_streams", development_only)
    output = tmp_path / "derived"
    builder.build_cache(weather_lock, public, tmp_path / "unused", output)
    provenance = json.loads((output / "provenance.json").read_text())
    assert provenance["holdout_segments_unopened"] == 1
    assert provenance["station_count"] == 1
    assert [row["status"] for row in provenance["daily"]] == ["imported", "imported"]
    weather, _ = load_weather_cache(output / "cache")
    assert len(weather) == 6
    with pytest.raises(FileExistsError, match="overwrite"):
        builder.build_cache(weather_lock, public, tmp_path / "unused", output)

    archive.loc[archive["activity_id"].eq(1), "start_date"] = "2026-02-02T01:00:00Z"
    archive.to_csv(archive_path, index=False)
    lock["files"]["archive.csv"] = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    lock_path.write_text(json.dumps(lock))
    batch = tmp_path / "batches/2026-02/batch-000"
    batch.mkdir(parents=True)
    february = pd.concat([
        _asos_rows().assign(valid=lambda df: df["valid"].str.replace("2026-01-01", date))
        for date in ("2026-02-01", "2026-02-02")
    ])
    february.to_csv(batch / "response.csv", index=False)
    receipt = {
        "url": URL, "query": batch_query("2026-02", ["AAA"]),
        "catalog_sha256": catalog_digest(["AAA"]),
        "sha256": hashlib.sha256((batch / "response.csv").read_bytes()).hexdigest(),
        "retrieved_at": "2026-03-01T00:00:00Z",
    }
    (batch / "receipt.json").write_text(json.dumps(receipt))
    feb_output = tmp_path / "february"
    builder.build_cache(weather_lock, public, tmp_path / "batches", feb_output)
    feb_weather, _ = load_weather_cache(feb_output / "cache")
    assert len(feb_weather) == 6
    receipt["query"]["station"] = "BBB"
    (batch / "receipt.json").write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="mismatch"):
        builder.build_cache(weather_lock, public, tmp_path / "batches", tmp_path / "mismatch")

    (public / "2026-01-02.csv").write_text("corrupt")
    with pytest.raises(ValueError, match="checksum"):
        public_catalog(public)


def test_catalog_accepts_daily_download_receipts(tmp_path):
    from tools.physical_model.fetch_asos_bulk import URL, public_catalog
    from tools.physical_model.fetch_asos_month import daily_query

    for day in pd.date_range("2026-01-01", "2026-01-31", tz="UTC"):
        directory = tmp_path / day.strftime("%Y-%m-%d")
        directory.mkdir()
        path = directory / "response.csv"
        _asos_rows().to_csv(path, index=False)
        (directory / "receipt.json").write_text(json.dumps({
            "url": URL, "query": daily_query(day),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "retrieved_at": "2026-02-01T00:00:00Z",
        }))
    assert public_catalog(tmp_path) == ["AAA"]
