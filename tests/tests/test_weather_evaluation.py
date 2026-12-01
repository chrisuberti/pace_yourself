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
from tools.physical_model.evaluate_weather import evaluate_weather
from tools.physical_model.weather_cache import (
    VARIABLES, import_response, load_weather_cache, normalize_open_meteo,
)


START = "2026-01-01T00:00:00+00:00"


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
    np.testing.assert_allclose(enriched["headwind_mps"].iloc[1:], [5, 5, -5], atol=1e-10)
    assert np.isnan(enriched.loc[0, "rider_bearing_degrees"])
    assert enriched.loc[1, "relative_air_along_mps"] == pytest.approx(15)


def test_wind_direction_interpolates_vectors_across_north_not_angles():
    payload = _payload()
    payload["hourly"]["wind_direction_10m"] = [350, 10, 10]
    samples = _samples(2)
    samples["time"] = [1800, 1801]
    weather = normalize_open_meteo(payload, _request(), "source")
    enriched = interpolate_weather(samples, START, weather)
    assert enriched.loc[0, "wind_north_mps"] < -4.9
    assert abs(enriched.loc[0, "wind_east_mps"]) < 1e-10
    assert np.isnan(rider_bearing(np.array([[0, 0], [0, 0]]))).all()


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
    assert enriched.loc[0, "wind_east_mps"] == pytest.approx(-4)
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


def test_local_weather_report_runs_end_to_end_and_keeps_holdout_unopened(cache, weather_lock, tmp_path):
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
    assert len(list(output.glob("*.png"))) == 4
    for line in (output / "checksums.sha256").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        assert hashlib.sha256((output / filename).read_bytes()).hexdigest() == digest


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
