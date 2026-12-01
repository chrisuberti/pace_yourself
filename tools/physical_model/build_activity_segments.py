"""Build stop-free analysis segments from archived Strava streams."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.physical_model_evaluation import (
    build_activity_stream_frame,
    build_clean_activity_segments,
)


def _write_checkpoint(rows: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(temp_path, index=False)
    os.replace(temp_path, output_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    archive = pd.read_csv(args.archive_manifest)
    rows = []
    for position, activity in enumerate(archive.to_dict("records"), start=1):
        activity_id = int(activity["activity_id"])
        with gzip.open(
            activity["raw_stream_path"], "rt", encoding="utf-8"
        ) as handle:
            streams = json.load(handle)
        frame = build_activity_stream_frame(streams)
        segments = build_clean_activity_segments(frame)
        if not segments.empty:
            segments.insert(0, "activity_id", activity_id)
            segments.insert(1, "activity_start_date", activity.get("start_date"))
            rows.extend(segments.to_dict("records"))
        _write_checkpoint(rows, args.output)
        if position % 25 == 0 or position == len(archive):
            print(
                f"Segmented {position}/{len(archive)} activities; "
                f"{len(rows)} clean segments",
                flush=True,
            )


if __name__ == "__main__":
    main()
