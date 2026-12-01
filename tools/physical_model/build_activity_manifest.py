"""Fetch and classify one consenting user's activity summaries locally."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.physical_model_evaluation import build_activity_manifest
from app.strava_calls import get_activities


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--user-id",
        required=True,
        help="Authenticated application user UUID whose Strava grant is used",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--days", type=int, default=365)
    args = parser.parse_args()
    if args.days <= 0:
        parser.error("--days must be positive")

    load_dotenv(".env")
    activities = get_activities(
        days=args.days,
        per_page=200,
        user_id=args.user_id,
    )
    manifest = build_activity_manifest(activities)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = args.output.with_suffix(".tmp")
    manifest.to_csv(temp_path, index=False)
    os.replace(temp_path, args.output)

    counts = manifest["eligibility_status"].value_counts()
    print(
        f"Activities: {len(manifest)} total, "
        f"{int(counts.get('eligible', 0))} eligible, "
        f"{int(counts.get('uncertain', 0))} uncertain, "
        f"{int(counts.get('excluded', 0))} excluded. "
        f"Manifest: {args.output}"
    )


if __name__ == "__main__":
    main()
