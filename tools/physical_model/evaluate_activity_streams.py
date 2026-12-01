"""Replay archived Strava streams through steady-state and dynamic models."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    replay_recorded_power_dynamic,
    replay_recorded_power_steady_state,
)


def _write_checkpoint(rows: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(temp_path, index=False)
    os.replace(temp_path, output_path)


def _load_streams(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def _prefixed(summary: dict, prefix: str) -> dict:
    return {f"{prefix}_{key}": value for key, value in summary.items()}


def evaluate_archive(
    archive_manifest_path: Path,
    output_path: Path,
    *,
    mass: float,
    cda: float,
    crr: float,
    rotational_mass: float,
    integration_time_step: float,
) -> None:
    archive = pd.read_csv(archive_manifest_path)
    archive["start_date"] = pd.to_datetime(
        archive["start_date"], utc=True, errors="coerce")
    archive = archive.sort_values("start_date", ascending=False)

    rows = (
        pd.read_csv(output_path).to_dict("records")
        if output_path.is_file() else []
    )
    completed_ids = {
        int(row["activity_id"]) for row in rows
        if row.get("status") == "completed"
    }
    pending = archive[
        ~archive["activity_id"].astype(int).isin(completed_ids)
    ]
    optimizer = CourseOptimizer(
        critical_power=250,
        w_prime=20000,
        mass=mass,
        cda=cda,
        crr=crr,
        rotational_mass=rotational_mass,
        integration_time_step=integration_time_step,
    )

    print(
        f"Replay starting: {len(pending)} pending, "
        f"{len(completed_ids)} completed",
        flush=True,
    )
    for position, activity in enumerate(pending.to_dict("records"), start=1):
        activity_id = int(activity["activity_id"])
        result = {
            "activity_id": activity_id,
            "start_date": activity.get("start_date"),
            "status": "completed",
            "error": None,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "mass_kg": mass,
            "cda": cda,
            "crr": crr,
            "rotational_mass_kg": rotational_mass,
            "integration_time_step_s": integration_time_step,
        }
        try:
            streams = _load_streams(Path(activity["raw_stream_path"]))
            frame = build_activity_stream_frame(streams)
            _, steady = replay_recorded_power_steady_state(optimizer, frame)
            _, dynamic = replay_recorded_power_dynamic(optimizer, frame)
            result.update(_prefixed(steady, "steady"))
            result.update(_prefixed(dynamic, "dynamic"))
        except Exception as error:
            result["status"] = "failed"
            result["error"] = f"{type(error).__name__}: {error}"

        rows = [
            row for row in rows
            if int(row.get("activity_id", -1)) != activity_id
        ]
        rows.append(result)
        _write_checkpoint(rows, output_path)
        if position % 5 == 0 or position == len(pending):
            print(
                f"Replay progress: {position}/{len(pending)}; "
                f"activity {activity_id} status={result['status']}",
                flush=True,
            )

    completed = sum(row.get("status") == "completed" for row in rows)
    failed = sum(row.get("status") == "failed" for row in rows)
    print(
        f"Replay complete: {completed} completed, {failed} failed. "
        f"Checkpoint: {output_path}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mass", type=float, default=88.5)
    parser.add_argument("--cda", type=float, default=0.32)
    parser.add_argument("--crr", type=float, default=0.004)
    parser.add_argument("--rotational-mass", type=float, default=1.5)
    parser.add_argument("--integration-time-step", type=float, default=0.25)
    args = parser.parse_args()
    evaluate_archive(
        args.archive_manifest,
        args.output,
        mass=args.mass,
        cda=args.cda,
        crr=args.crr,
        rotational_mass=args.rotational_mass,
        integration_time_step=args.integration_time_step,
    )


if __name__ == "__main__":
    main()
