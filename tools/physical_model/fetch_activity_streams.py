"""Fetch eligible Strava streams in rate-limit-aware, resumable batches."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.physical_model_evaluation import (
    build_activity_stream_frame,
    summarize_activity_streams,
)
from app.strava_calls import (
    StravaAPIError,
    StravaRateLimitError,
    get_activity_streams,
)


def _seconds_until_next_quarter_hour(buffer_seconds: int = 5) -> float:
    now = datetime.now(timezone.utc)
    next_minute = ((now.minute // 15) + 1) * 15
    if next_minute == 60:
        reset = (now + timedelta(hours=1)).replace(
            minute=0, second=buffer_seconds, microsecond=0)
    else:
        reset = now.replace(
            minute=next_minute, second=buffer_seconds, microsecond=0)
    return max((reset - now).total_seconds(), 1.0)


def _write_checkpoint(rows: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(temp_path, index=False)
    os.replace(temp_path, output_path)


def _write_raw_streams(
    streams: dict,
    *,
    activity_id: int,
    raw_directory: Path,
) -> Path:
    """Atomically retain one complete aligned stream payload as gzip JSON."""
    raw_directory.mkdir(parents=True, exist_ok=True)
    output_path = raw_directory / f"{activity_id}.json.gz"
    temp_path = raw_directory / f"{activity_id}.json.gz.tmp"
    with gzip.open(temp_path, "wt", encoding="utf-8") as handle:
        json.dump(streams, handle, separators=(",", ":"), allow_nan=False)
    os.replace(temp_path, output_path)
    return output_path


def _archive_streams(
    streams: dict,
    *,
    activity_id: int,
    raw_directory: Path,
) -> dict:
    raw_path = _write_raw_streams(
        streams,
        activity_id=activity_id,
        raw_directory=raw_directory,
    )
    return {
        "raw_stream_path": str(raw_path),
        "raw_stream_bytes": raw_path.stat().st_size,
        "raw_stream_sha256": hashlib.sha256(
            raw_path.read_bytes()
        ).hexdigest(),
    }


def _load_checkpoint(output_path: Path) -> list[dict]:
    if not output_path.is_file():
        return []
    return pd.read_csv(output_path).to_dict("records")


def fetch_batches(
    manifest_path: Path,
    output_path: Path,
    *,
    user_id: str,
    batch_size: int = 75,
    raw_directory: Path,
) -> None:
    manifest = pd.read_csv(manifest_path)
    eligible = manifest[
        manifest["eligibility_status"].eq("eligible")
    ].copy()
    eligible["start_date"] = pd.to_datetime(
        eligible["start_date"], utc=True, errors="coerce")
    eligible = eligible.sort_values("start_date", ascending=False)

    rows = _load_checkpoint(output_path)
    completed_ids = set()
    for row in rows:
        activity_id = pd.to_numeric(row.get("activity_id"), errors="coerce")
        if pd.isna(activity_id) or row.get("status") != "completed":
            continue
        raw_path = raw_directory / f"{int(activity_id)}.json.gz"
        if not raw_path.is_file():
            continue
        completed_ids.add(int(activity_id))
    pending = eligible[
        ~eligible["activity_id"].astype(int).isin(completed_ids)
    ]
    print(
        f"Starting stream fetch: {len(pending)} pending, "
        f"{len(completed_ids)} checkpointed, batch size {batch_size}",
        flush=True,
    )
    pending_records = pending.to_dict("records")
    for offset in range(0, len(pending_records), batch_size):
        batch = pending_records[offset:offset + batch_size]
        batch_number = offset // batch_size + 1
        for item_number, activity in enumerate(batch, start=1):
            activity_id = int(activity["activity_id"])
            result = {
                "activity_id": activity_id,
                "start_date": activity.get("start_date"),
                "manifest_distance_m": activity.get("distance_m"),
                "status": "completed",
                "error": None,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
            try:
                streams = get_activity_streams(
                    activity_id,
                    user_id=user_id,
                )
                frame = build_activity_stream_frame(streams)
                result.update(summarize_activity_streams(frame))
                result.update(_archive_streams(
                    streams,
                    activity_id=activity_id,
                    raw_directory=raw_directory,
                ))
            except StravaRateLimitError:
                wait_seconds = _seconds_until_next_quarter_hour()
                print(
                    f"Rate limit reached; waiting {wait_seconds:.0f}s",
                    flush=True,
                )
                time.sleep(wait_seconds)
                try:
                    streams = get_activity_streams(
                        activity_id,
                        user_id=user_id,
                    )
                    frame = build_activity_stream_frame(streams)
                    result.update(summarize_activity_streams(frame))
                    result.update(_archive_streams(
                        streams,
                        activity_id=activity_id,
                        raw_directory=raw_directory,
                    ))
                except StravaAPIError as error:
                    result["status"] = "failed"
                    result["error"] = str(error)
            except StravaAPIError as error:
                result["status"] = "failed"
                result["error"] = str(error)

            rows = [
                row for row in rows
                if int(row.get("activity_id", -1)) != activity_id
            ]
            rows.append(result)
            completed_ids.add(activity_id)
            _write_checkpoint(rows, output_path)
            if item_number % 10 == 0 or item_number == len(batch):
                print(
                    f"Batch {batch_number}: {item_number}/{len(batch)} "
                    f"processed; total checkpointed {len(rows)}",
                    flush=True,
                )

        remaining = len(pending_records) - (offset + len(batch))
        if remaining > 0:
            wait_seconds = _seconds_until_next_quarter_hour()
            print(
                f"Batch {batch_number} complete; {remaining} remaining. "
                f"Waiting {wait_seconds:.0f}s for quota reset.",
                flush=True,
            )
            time.sleep(wait_seconds)

    completed = sum(row.get("status") == "completed" for row in rows)
    failed = sum(row.get("status") == "failed" for row in rows)
    print(
        f"Stream fetch complete: {completed} completed, {failed} failed. "
        f"Checkpoint: {output_path}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--user-id",
        required=True,
        help="Authenticated application user UUID whose Strava grant is used",
    )
    parser.add_argument("--batch-size", type=int, default=75)
    parser.add_argument(
        "--raw-directory",
        type=Path,
        required=True,
        help="Retain each full aligned stream payload as <activity_id>.json.gz",
    )
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 75:
        parser.error("--batch-size must be between 1 and 75")

    load_dotenv(".env")
    fetch_batches(
        args.manifest,
        args.output,
        user_id=args.user_id,
        batch_size=args.batch_size,
        raw_directory=args.raw_directory,
    )


if __name__ == "__main__":
    main()
