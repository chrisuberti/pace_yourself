"""Typed course, job, and manual-rider boundary for the custom React frontend."""
import time

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api import jobs
from app.api.schemas import (
    ManualRiderInput,
    OptimizationJobInput,
    RacePlanResult,
    SegmentationInput,
)
from app.api.services import run_optimization


client = TestClient(app)


def test_session_is_guest_and_does_not_advertise_unimplemented_features():
    response = client.get("/api/session")
    assert response.status_code == 200
    assert response.json() == {
        "authenticated": False,
        "capabilities": {
            "starter_courses": True,
            "manual_rider": True,
            "optimization": True,
            "strava": False,
        },
    }
    cookie = response.cookies.get("pace_guest_id")
    assert cookie
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]


def test_real_starter_course_catalog_and_geometry_have_explicit_units():
    catalog = client.get("/api/courses/starter")
    assert catalog.status_code == 200
    courses = catalog.json()
    assert len(courses) >= 5
    assert {course["slug"] for course in courses}.issuperset({
        "central-park-full-loop",
        "alpe-d-huez-official-683473",
    })

    course = client.get(
        "/api/courses/starter/central-park-full-loop"
    )
    assert course.status_code == 200
    payload = course.json()
    assert payload["is_virtual"] is False
    assert payload["point_count"] == len(payload["points"])
    assert payload["point_count"] > 100
    assert payload["is_loop"] is True
    assert payload["points"][0]["distance_m"] == 0
    assert payload["points"][-1]["distance_m"] > 9000
    assert all(
        point["distance_m"] >= previous["distance_m"]
        for previous, point in zip(payload["points"], payload["points"][1:])
    )
    assert all(
        -180 <= point["lon"] <= 180 and -90 <= point["lat"] <= 90
        for point in payload["points"]
    )
    assert payload["elevation_min_m"] <= payload["elevation_max_m"]
    assert any(abs(point["gradient_pct"]) > 1 for point in payload["points"])


def test_unknown_course_is_not_replaced_with_synthetic_data():
    response = client.get("/api/courses/starter/not-a-course")
    assert response.status_code == 404
    assert response.json() == {"detail": "Starter course not found."}


def test_manual_rider_preview_uses_domain_cda_defaults_and_body_mass_wkg():
    response = client.post(
        "/api/riders/manual/preview",
        json={
            "height_m": 1.78,
            "weight_kg": 80,
            "bike_type": "Road",
            "bike_mass_kg": 8.5,
            "position": "Hoods",
            "crr": 0.004,
            "critical_power_w": 250,
            "w_prime_j": 20000,
        },
    )
    assert response.status_code == 200
    assert response.json() == {
        "height_m": 1.78,
        "weight_kg": 80,
        "bike_type": "Road",
        "bike_mass_kg": 8.5,
        "system_mass_kg": 88.5,
        "position": "Hoods",
        "crr": 0.004,
        "cda_m2": 0.356,
        "critical_power_w": 250,
        "w_prime_j": 20000,
        "watts_per_kg": 3.125,
    }


def test_invalid_bike_position_and_extra_fields_are_rejected():
    invalid_position = client.post(
        "/api/riders/manual/preview",
        json={
            "height_m": 1.78,
            "weight_kg": 80,
            "bike_type": "Road",
            "bike_mass_kg": 8.5,
            "position": "Flat",
            "crr": 0.004,
            "critical_power_w": 250,
            "w_prime_j": 20000,
        },
    )
    assert invalid_position.status_code == 422
    assert any(
        "Flat is not valid for Road" in error
        for error in [
            detail.get("msg", "")
            for detail in invalid_position.json()["detail"]
        ]
    )

    extra = client.post(
        "/api/riders/manual/preview",
        json={
            "height_m": 1.78,
            "weight_kg": 80,
            "bike_type": "Road",
            "bike_mass_kg": 8.5,
            "position": "Hoods",
            "crr": 0.004,
            "critical_power_w": 250,
            "w_prime_j": 20000,
            "strava_access_token": "must-not-come-from-browser",
        },
    )
    assert extra.status_code == 422


def _job_request():
    return {
        "course_slug": "box-hill-527881",
        "segmentation": {
            "method": "terrain",
            "flat_threshold": 2,
            "steep_threshold": 6,
            "min_segment_distance_m": 200,
        },
        "rider": {
            "height_m": 1.78,
            "weight_kg": 80,
            "bike_type": "Road",
            "bike_mass_kg": 8.5,
            "position": "Hoods",
            "crr": 0.004,
            "critical_power_w": 250,
            "w_prime_j": 20000,
        },
    }


def test_segmentation_preview_is_explicit_and_returns_contiguous_occurrences():
    preview = client.post(
        "/api/courses/starter/central-park-full-loop/segmentation/preview",
        json={
            "method": "terrain",
            "flat_threshold": 2,
            "steep_threshold": 6,
            "min_segment_distance_m": 200,
        },
    )
    assert preview.status_code == 200
    payload = preview.json()
    assert payload["method"] == "terrain"
    assert payload["occurrence_count"] == len(payload["segments"])
    assert payload["occurrence_count"] > 1
    assert len(payload["point_segment_ids"]) > 100
    assert payload["segments"][0]["start_m"] == 0
    assert all(
        segment["end_m"] > segment["start_m"]
        for segment in payload["segments"]
    )
    assert all(
        segment["distance_m"] > 0 and segment["gradient_pct"]
        for segment in payload["segments"]
    )


def test_job_requires_guest_session_and_reuses_matching_submission(monkeypatch):
    jobs.reset_jobs_for_tests()
    other = TestClient(app)
    unauthorized = other.post("/api/plans/jobs", json=_job_request())
    assert unauthorized.status_code == 401
    other.cookies.set("pace_guest_id", "00000000-0000-0000-0000-000000000001")
    unissued = other.post("/api/plans/jobs", json=_job_request())
    assert unissued.status_code == 401

    client.get("/api/session")
    result = _completed_result()
    monkeypatch.setattr(jobs, "run_optimization", lambda *_args, **_kwargs: result)
    first = client.post("/api/plans/jobs", json=_job_request())
    second = client.post("/api/plans/jobs", json=_job_request())
    assert first.status_code == second.status_code == 202
    assert first.json()["job_id"] == second.json()["job_id"]
    for _ in range(50):
        completed = client.get(f"/api/plans/jobs/{first.json()['job_id']}")
        if completed.json()["status"] == "succeeded":
            break
        time.sleep(0.01)
    assert completed.json()["status"] == "succeeded"
    assert completed.json()["result"]["result_id"] == "result-test"
    assert completed.json()["result"]["input_fingerprint"] == completed.json()["input_fingerprint"]

    cross_owner = TestClient(app)
    cross_owner.get("/api/session")
    hidden = cross_owner.get(f"/api/plans/jobs/{first.json()['job_id']}")
    assert hidden.status_code == 404


def test_real_optimizer_result_is_finite_and_recommends_a_detailed_strategy():
    result = run_optimization(
        OptimizationJobInput(
            course_slug="box-hill-527881",
            rider=ManualRiderInput(
                height_m=1.78,
                weight_kg=80,
                bike_type="Road",
                bike_mass_kg=8.5,
                position="Hoods",
                crr=0.004,
                critical_power_w=250,
                w_prime_j=20000,
            ),
            segmentation=SegmentationInput(),
        ),
        lambda _stage: None,
    )
    assert result.recommended_strategy in ("constant", "variable")
    assert result.constant.elapsed_seconds > 0
    assert result.variable.elapsed_seconds > 0
    assert result.moments
    assert result.recommended_points
    assert result.recommended_points[-1].distance_m > 2400
    assert result.time_comparison_points
    assert result.time_comparison_points[0].distance_m == 0
    assert result.time_comparison_points[0].variable_ahead_s == 0
    final_comparison = result.time_comparison_points[-1]
    expected_final_delta = (
        result.constant.elapsed_seconds - result.variable.elapsed_seconds
    )
    assert final_comparison.variable_ahead_s == pytest.approx(
        expected_final_delta,
        abs=0.01,
    )
    assert final_comparison.constant_cumulative_time_s == pytest.approx(
        result.constant.elapsed_seconds,
        abs=0.01,
    )
    assert final_comparison.variable_cumulative_time_s == pytest.approx(
        result.variable.elapsed_seconds,
        abs=0.01,
    )
    assert len(result.result_id) == 36
    assert all(
        point.power_w >= 0 and point.w_remaining_j == point.w_remaining_j
        for point in result.recommended_points
    )
    assert result.comparison
    assert "plan" in result.headline.lower() or "steady" in result.headline.lower()


def _completed_result() -> RacePlanResult:
    catalog = client.get("/api/courses/starter/box-hill-527881").json()
    rider = client.post(
        "/api/riders/manual/preview", json=_job_request()["rider"]
    ).json()
    return RacePlanResult.model_validate({
        "result_id": "result-test",
        "input_fingerprint": "replace-at-publish",
        "course": {
            key: catalog[key]
            for key in (
                "slug", "name", "location", "description", "distance_m",
                "elevation_gain_m", "elevation_source", "source_url",
                "research_url", "is_virtual",
            )
        },
        "course_points": catalog["points"],
        "rider": rider,
        "segmentation": {
            "method": "terrain",
            "params": {},
            "segment_count": 1,
            "occurrence_count": 1,
            "point_segment_ids": [0] * catalog["point_count"],
            "segments": [{
                "sequence": 1,
                "segment_id": 0,
                "occurrence": 1,
                "terrain": "climb",
                "start_m": 0,
                "end_m": catalog["distance_m"],
                "distance_m": catalog["distance_m"],
                "gradient_pct": 5,
                "elevation_m": 100,
            }],
        },
        "recommended_strategy": "constant",
        "headline": "Hold a steady 291 W.",
        "comparison": "Both plans finish within 1 second.",
        "constant": {
            "power_w": 291,
            "average_power_w": 291,
            "elapsed_seconds": 541,
            "total_work_j": 157431,
        },
        "variable": {
            "power_w": None,
            "average_power_w": 283,
            "elapsed_seconds": 541,
            "total_work_j": 153103,
        },
        "moments": [{
            "number": 1,
            "label": "Climb at 0.0-2.5 km",
            "band": "climb",
            "start_m": 0,
            "end_m": catalog["distance_m"],
            "power_w": 291,
            "grade_pct": 5.5,
            "advice": "Hold the constant power target.",
            "start_index": 0,
            "stop_index": catalog["point_count"],
        }],
        "recommended_points": [{
            "distance_m": point["distance_m"],
            "elevation_m": point["elevation_m"],
            "gradient_pct": point["gradient_pct"],
            "power_w": 291,
            "speed_kmh": 16.5,
            "w_remaining_j": 18000,
            "cumulative_time_s": point["distance_m"] / 4.5,
        } for point in catalog["points"][:2]],
    })
