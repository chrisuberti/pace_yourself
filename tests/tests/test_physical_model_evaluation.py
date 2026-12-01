"""Contracts for recorded-activity physical-model evaluation."""

import gzip
import json

import numpy as np
import pandas as pd
import pytest

from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    build_activity_manifest,
    classify_activity,
    build_clean_activity_segments,
    replay_recorded_power_dynamic,
    replay_recorded_power_steady_state,
    summarize_activity_streams,
)
from app.strava_calls import ACTIVITY_STREAM_KEYS
from tools.physical_model.fetch_activity_streams import _write_raw_streams


def _activity(**overrides):
    activity = {
        "id": 123,
        "name": "Solo endurance ride",
        "sport_type": "Ride",
        "trainer": False,
        "device_watts": True,
        "distance": 40000,
        "moving_time": 5400,
        "athlete_count": 1,
    }
    activity.update(overrides)
    return activity


def _streams():
    values = {
        "time": [0, 1, 2, 3],
        "distance": [0, 8, 16, 25],
        "latlng": [[45, -122], [45, -122], [45, -122], [45, -122]],
        "altitude": [100, 100, 100, 100],
        "velocity_smooth": [8, 8, 8, 9],
        "watts": [200, 200, 0, 220],
        "moving": [True, True, True, True],
        "grade_smooth": [0, 0, 0, 0],
        "cadence": [85, 85, 0, 90],
        "heartrate": [130, 131, 130, 133],
    }
    assert set(values) == set(ACTIVITY_STREAM_KEYS)
    return values


class TestActivityEligibility:
    def test_clean_solo_device_power_ride_is_eligible(self):
        decision = classify_activity(_activity())

        assert decision.status == "eligible"
        assert decision.eligible_for_primary_calibration
        assert decision.reasons == ()

    def test_matched_group_ride_is_excluded(self):
        decision = classify_activity(_activity(athlete_count=4))

        assert decision.status == "excluded"
        assert "matched group activity" in decision.reasons[0]

    def test_missing_athlete_count_requires_review(self):
        decision = classify_activity(_activity(athlete_count=None))

        assert decision.status == "uncertain"
        assert not decision.eligible_for_primary_calibration
        assert "athlete count is unavailable" in decision.review_flags

    @pytest.mark.parametrize("field,value", [
        ("device_watts", False),
        ("sport_type", "GravelRide"),
        ("trainer", True),
        ("distance", 3000),
        ("moving_time", 600),
    ])
    def test_primary_exclusions_are_explicit(self, field, value):
        decision = classify_activity(_activity(**{field: value}))

        assert decision.status == "excluded"
        assert decision.reasons

    def test_group_title_is_review_flag_not_automatic_proof(self):
        decision = classify_activity(_activity(name="Tuesday Club Ride"))

        assert decision.status == "uncertain"
        assert decision.reasons == ()
        assert "title suggests a group ride" in decision.review_flags[0]

    def test_manifest_preserves_decisions_and_reasons(self):
        manifest = build_activity_manifest([
            _activity(id=1),
            _activity(id=2, athlete_count=3),
            _activity(id=3, athlete_count=None),
        ])

        assert manifest["activity_id"].tolist() == [1, 2, 3]
        assert manifest["eligibility_status"].tolist() == [
            "eligible", "excluded", "uncertain"]
        assert "matched group activity" in manifest.loc[
            manifest["activity_id"] == 2, "exclusion_reasons"
        ].iloc[0]


class TestActivityStreams:
    def test_builds_typed_aligned_frame(self):
        frame = build_activity_stream_frame(_streams())

        assert len(frame) == 4
        assert frame["moving"].dtype.name == "boolean"
        assert frame["watts"].tolist() == [200, 200, 0, 220]

    def test_rejects_different_stream_lengths(self):
        streams = _streams()
        streams["cadence"] = [85]

        with pytest.raises(ValueError, match="not aligned"):
            build_activity_stream_frame(streams)

    def test_summarizes_replay_readiness_without_retaining_streams(self):
        frame = build_activity_stream_frame(_streams())

        summary = summarize_activity_streams(frame)

        assert summary["sample_count"] == 4
        assert summary["duration_s"] == 3
        assert summary["distance_m"] == 25
        assert summary["power_coverage"] == 1
        assert summary["required_stream_coverage"] == 1
        assert summary["zero_power_fraction"] == pytest.approx(0.25)

    def test_writes_complete_compressed_raw_stream_payload(self, tmp_path):
        streams = _streams()

        output = _write_raw_streams(
            streams,
            activity_id=123,
            raw_directory=tmp_path,
        )

        assert output == tmp_path / "123.json.gz"
        assert not (tmp_path / "123.json.gz.tmp").exists()
        with gzip.open(output, "rt", encoding="utf-8") as handle:
            assert json.load(handle) == streams

    def test_clean_segments_split_at_stops_and_time_gaps(self):
        count = 242
        streams = {
            "time": list(range(count)),
            "distance": [index * 10 for index in range(count)],
            "latlng": [[45, -122]] * count,
            "altitude": [100.0] * count,
            "velocity_smooth": [10.0] * count,
            "watts": [200.0] * count,
            "moving": [True] * count,
            "grade_smooth": [0.0] * count,
            "cadence": [85.0] * count,
            "heartrate": [130.0] * count,
        }
        streams["moving"][121] = False
        frame = build_activity_stream_frame(streams)

        segments = build_clean_activity_segments(
            frame,
            target_distance_m=5000,
            max_duration_s=300,
            minimum_distance_m=500,
            minimum_duration_s=60,
        )

        assert len(segments) == 2
        assert segments["duration_s"].tolist() == [120.0, 119.0]
        assert segments["distance_m"].tolist() == [1200.0, 1190.0]
        assert segments.iloc[0]["end_index"] < segments.iloc[1]["start_index"]


class TestSteadyStateReplay:
    def test_reports_coasting_as_dynamic_model_gap(self):
        optimizer = CourseOptimizer(
            critical_power=250,
            w_prime=20000,
            mass=80,
            cda=0.3,
            crr=0.004,
        )
        frame = build_activity_stream_frame(_streams())

        replay, summary = replay_recorded_power_steady_state(optimizer, frame)

        assert (
            replay.loc[2, "evaluation_status"]
            == "coasting_requires_dynamic_model"
        )
        assert summary["coasting_samples"] == 1
        assert 0 < summary["distance_coverage"] < 1
        assert np.isfinite(summary["speed_mae_mps"])

    def test_rejects_missing_required_replay_column(self):
        optimizer = CourseOptimizer(critical_power=250, w_prime=20000)
        frame = build_activity_stream_frame(_streams()).drop(
            columns=["grade_smooth"])

        with pytest.raises(ValueError, match="grade_smooth"):
            replay_recorded_power_steady_state(optimizer, frame)


class TestDynamicReplay:
    def test_models_zero_power_coasting_with_continuous_speed(self):
        optimizer = CourseOptimizer(
            critical_power=250,
            w_prime=20000,
            mass=80,
            cda=0.3,
            crr=0.004,
        )
        streams = _streams()
        streams["grade_smooth"] = [0, -2, -2, -2]
        frame = build_activity_stream_frame(streams)

        replay, summary = replay_recorded_power_dynamic(optimizer, frame)

        assert replay.loc[1, "evaluation_status"] == "state_initialized"
        assert replay.loc[2, "evaluation_status"] == "eligible"
        assert np.isfinite(replay.loc[2, "predicted_speed"])
        assert summary["failed_samples"] == 0
        assert summary["distance_coverage"] > 0

    def test_reinitializes_after_nonmoving_gap(self):
        optimizer = CourseOptimizer(critical_power=250, w_prime=20000)
        streams = _streams()
        streams["moving"] = [True, True, False, True]
        frame = build_activity_stream_frame(streams)

        replay, summary = replay_recorded_power_dynamic(optimizer, frame)

        assert replay.loc[2, "evaluation_status"] == "not_moving"
        assert replay.loc[3, "evaluation_status"] == "state_initialized"
        assert summary["state_initializations"] == 2
