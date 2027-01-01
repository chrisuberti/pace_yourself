"""Typed course, job, and manual-rider boundary for the custom React frontend."""
from pathlib import Path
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
    assert "." in cookie


def test_guest_cookie_must_be_server_signed():
    forged = TestClient(app)
    forged.cookies.set(
        "pace_guest_id",
        "00000000-0000-0000-0000-000000000001",
    )
    response = forged.post("/api/plans/jobs", json=_job_request())
    assert response.status_code == 401

    session = forged.get("/api/session")
    minted = session.cookies.get("pace_guest_id")
    assert minted
    assert forged.post("/api/plans/jobs", json=_job_request()).status_code == 202

    forged.cookies.clear()
    forged.cookies.set("pace_guest_id", minted + "tampered")
    assert forged.post("/api/plans/jobs", json=_job_request()).status_code == 401


def test_non_ascii_guest_signature_is_rejected_and_session_replaces_it():
    guest_id = "00000000-0000-0000-0000-000000000001"
    headers = [(b"cookie", f"pace_guest_id={guest_id}.\xe9".encode("latin-1"))]
    with TestClient(app) as guest:
        assert guest.post(
            "/api/plans/jobs", json=_job_request(), headers=headers,
        ).status_code == 401
        assert guest.get("/api/plans/jobs/unknown", headers=headers).status_code == 401
        response = guest.get("/api/session", headers=headers)

    assert response.status_code == 200
    replacement = response.cookies["pace_guest_id"]
    assert replacement.isascii()
    assert replacement.split(".", 1)[0] != guest_id


def test_new_guest_sessions_and_job_creation_are_rate_limited(monkeypatch):
    from app.api import main as api_main

    monkeypatch.setattr(api_main, "_GUEST_SESSION_LIMIT_PER_IP", 2)
    monkeypatch.setattr(api_main, "_GUEST_JOB_LIMIT_PER_IP", 1)
    monkeypatch.setattr(jobs._EXECUTOR, "submit", lambda *_args, **_kwargs: None)
    api_main.reset_guest_rate_limits_for_tests()
    jobs.reset_jobs_for_tests()
    try:
        first_session = TestClient(app)
        second_session = TestClient(app)
        third_session = TestClient(app)
        assert first_session.get("/api/session").status_code == 200
        assert second_session.get("/api/session").status_code == 200
        limited_session = third_session.get("/api/session")
        assert limited_session.status_code == 429
        assert limited_session.headers["retry-after"] == "60"

        api_main.reset_guest_rate_limits_for_tests()
        assert first_session.post(
            "/api/plans/jobs", json=_job_request(),
        ).status_code == 202
        first_session.cookies.clear()
        first_session.get("/api/session")
        limited_job = first_session.post(
            "/api/plans/jobs", json=_job_request(),
        )
        assert limited_job.status_code == 429
        assert limited_job.headers["retry-after"] == "60"
    finally:
        api_main.reset_guest_rate_limits_for_tests()
        jobs.reset_jobs_for_tests()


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
    summary = next(course for course in courses if course["slug"] == payload["slug"])
    assert summary["distance_m"] == payload["distance_m"] == payload["points"][-1]["distance_m"]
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


def test_guest_csv_upload_segments_and_optimizes_without_persistence():
    jobs.reset_jobs_for_tests()
    csv = (Path(__file__).parents[1] / "fixtures" / "guest_course.csv").read_text()
    try:
        with TestClient(app) as guest:
            guest.get("/api/session")
            uploaded = guest.post(
                "/api/courses/upload",
                json={"name": "Synthetic Ridge", "csv": csv},
            )
            assert uploaded.status_code == 200
            course = uploaded.json()
            assert course["slug"].startswith("upload-")
            assert course["name"] == "Synthetic Ridge"
            assert course["elevation_source"] == "uploaded CSV"
            assert course["point_count"] == 13
            assert course["distance_m"] > 1_000

            segmentation = {
                "method": "equal",
                "n_segments": 3,
            }
            preview = guest.post(
                "/api/courses/segmentation/preview",
                json={"course": course, "segmentation": segmentation},
            )
            assert preview.status_code == 200
            assert preview.json()["segment_count"] == 3

            request = _job_request()
            request.pop("course_slug")
            request["course"] = course
            request["segmentation"] = segmentation
            submitted = guest.post("/api/plans/jobs", json=request)
            assert submitted.status_code == 202
            job_id = submitted.json()["job_id"]
            for _ in range(100):
                completed = guest.get(f"/api/plans/jobs/{job_id}")
                if completed.json()["status"] in ("succeeded", "failed"):
                    break
                time.sleep(0.05)
            assert completed.json()["status"] == "succeeded", completed.json()["error"]
            assert completed.json()["result"]["course"]["slug"] == course["slug"]
            assert completed.json()["result"]["course_points"] == course["points"]
    finally:
        jobs.reset_jobs_for_tests()


def test_invalid_guest_csv_returns_actionable_error_without_replacing_starter():
    with TestClient(app) as guest:
        guest.get("/api/session")
        response = guest.post(
            "/api/courses/upload",
            json={
                "name": "Broken course",
                "csv": "lat,lon\n47.0,-122.0\n47.1,-122.1\n",
            },
        )
        assert response.status_code == 422
        assert "elevation column" in response.json()["detail"]

        current_course = guest.get(
            "/api/courses/starter/mercer-island-loop-ccw"
        )
        assert current_course.status_code == 200
        assert current_course.json()["slug"] == "mercer-island-loop-ccw"


def test_mercer_island_starter_reaches_playbook_through_generic_course_contract():
    jobs.reset_jobs_for_tests()
    try:
        with TestClient(app) as guest:
            guest.get("/api/session")
            course = guest.get(
                "/api/courses/starter/mercer-island-loop-ccw"
            ).json()
            request = _job_request()
            request.pop("course_slug")
            request["course"] = course
            submitted = guest.post("/api/plans/jobs", json=request)
            assert submitted.status_code == 202
            job_id = submitted.json()["job_id"]
            for _ in range(100):
                completed = guest.get(f"/api/plans/jobs/{job_id}")
                if completed.json()["status"] in ("succeeded", "failed"):
                    break
                time.sleep(0.05)
            assert completed.json()["status"] == "succeeded", completed.json()["error"]
            result = completed.json()["result"]
            assert result["course"]["slug"] == "mercer-island-loop-ccw"
            assert result["recommended_points"]
            assert result["moments"]
    finally:
        jobs.reset_jobs_for_tests()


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


@pytest.mark.parametrize("critical_power_w", [99, 501])
def test_manual_rider_rejects_cp_outside_optimizer_support(critical_power_w):
    response = client.post(
        "/api/riders/manual/preview",
        json={
            "height_m": 1.78,
            "weight_kg": 80,
            "bike_type": "Road",
            "bike_mass_kg": 8.5,
            "position": "Hoods",
            "crr": 0.004,
            "critical_power_w": critical_power_w,
            "w_prime_j": 20000,
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "updates",
    [
        {"height_m": 1.4, "weight_kg": 35, "bike_mass_kg": 4},
        {"height_m": 2.2, "weight_kg": 160, "bike_mass_kg": 30},
        {"critical_power_w": 100, "w_prime_j": 1000, "crr": 0.0005},
        {"critical_power_w": 500, "w_prime_j": 100000, "crr": 0.03},
    ],
)
def test_manual_rider_bounds_are_inclusive(updates):
    payload = {
        "height_m": 1.78,
        "weight_kg": 80,
        "bike_type": "Road",
        "bike_mass_kg": 8.5,
        "position": "Hoods",
        "crr": 0.004,
        "critical_power_w": 250,
        "w_prime_j": 20000,
        **updates,
    }
    assert client.post("/api/riders/manual/preview", json=payload).status_code == 200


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
    assert all(
        right["start_m"] == pytest.approx(left["end_m"])
        for left, right in zip(payload["segments"], payload["segments"][1:])
    )
    assert all(
        segment["end_m"] - segment["start_m"]
        == pytest.approx(segment["distance_m"])
        for segment in payload["segments"]
    )


def test_equal_segmentation_exposes_point_ids():
    preview = client.post(
        "/api/courses/starter/central-park-full-loop/segmentation/preview",
        json={"method": "equal", "n_segments": 6},
    )
    assert preview.status_code == 200
    payload = preview.json()
    assert [segment["segment_id"] for segment in payload["segments"]] == list(range(1, 7))
    assert sorted(set(payload["point_segment_ids"])) == list(range(1, 7))


def test_segmentation_error_returns_real_validation_message(monkeypatch):
    from app.api import main as api_main

    def fail_preview(_slug, _segmentation):
        raise ValueError("Course does not contain enough terrain variation to cluster.")

    monkeypatch.setattr(api_main, "segmentation_preview", fail_preview)
    response = client.post(
        "/api/courses/starter/central-park-full-loop/segmentation/preview",
        json={"method": "clustering"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Course does not contain enough terrain variation to cluster."
    )


def test_irrelevant_segmentation_cross_field_values_are_ignored():
    equal = client.post(
        "/api/courses/starter/central-park-full-loop/segmentation/preview",
        json={
            "method": "equal",
            "n_segments": 4,
            "flat_threshold": 10,
            "steep_threshold": 2,
            "gradient_weight": 1,
            "bearing_weight": 0,
        },
    )
    assert equal.status_code == 200


def test_per_owner_queue_limit(monkeypatch):
    jobs.reset_jobs_for_tests()
    monkeypatch.setattr(jobs._EXECUTOR, "submit", lambda *_args, **_kwargs: None)
    owner = "queue-owner"
    first = jobs.submit_job(
        owner,
        OptimizationJobInput.model_validate({
            **_job_request(),
            "rider": {**_job_request()["rider"], "critical_power_w": 251},
        }),
    )
    second = jobs.submit_job(
        owner,
        OptimizationJobInput.model_validate({
            **_job_request(),
            "rider": {**_job_request()["rider"], "critical_power_w": 252},
        }),
    )
    assert first.status == second.status == "queued"
    with pytest.raises(Exception) as error:
        jobs.submit_job(
            owner,
            OptimizationJobInput.model_validate({
                **_job_request(),
                "rider": {**_job_request()["rider"], "critical_power_w": 253},
            }),
        )
    assert error.value.status_code == 429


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
    assert result.course.distance_m == result.course_points[-1].distance_m
    assert result.recommended_points[-1].distance_m == pytest.approx(result.course.distance_m)
    assert final_comparison.distance_m == pytest.approx(result.course.distance_m)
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
