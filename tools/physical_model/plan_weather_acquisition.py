"""Plan private development-cohort weather acquisition without sending requests."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.physical_model_evaluation import build_activity_stream_frame
from app.weather import interpolate_weather, rider_bearing
from tools.physical_model.evaluate_activity_streams import _load_streams
from tools.physical_model.grade_cohorts import (
    KEYS, _outside_repo, _sha256, load_lock, validate_annotations,
)
from tools.physical_model.weather_cache import (
    MODEL, VARIABLES, load_weather_cache, request_identity,
)


def _requests(samples: pd.DataFrame, start_date: str) -> list[dict]:
    coordinates = np.asarray(samples["latlng"].tolist(), dtype=float)
    rider_bearing(coordinates)
    elapsed = pd.to_numeric(samples["time"], errors="raise").to_numpy(dtype=float)
    start = pd.Timestamp(start_date)
    if pd.isna(start) or start.tzinfo is None or not np.isfinite(elapsed).all():
        raise ValueError("Planning requires timezone-aware start and finite elapsed times")
    times = pd.to_datetime(start.timestamp() + elapsed, unit="s", utc=True)
    # These are query anchors, not a promise of the provider's returned grid.
    grid = np.floor(coordinates * 4 + 0.5) / 4
    grid[:, 1] = (grid[:, 1] + 180) % 360 - 180
    requests = []
    for latitude, longitude in sorted(set(map(tuple, grid))):
        selected = times[(grid == [latitude, longitude]).all(axis=1)]
        for date in pd.date_range(
            selected.min().floor("h").normalize(),
            selected.max().ceil("h").normalize(), freq="D",
        ):
            requests.append({
                "latitude": float(latitude), "longitude": float(longitude),
                "start_date": date.date().isoformat(), "end_date": date.date().isoformat(),
                "models": MODEL, "timezone": "UTC", "timeformat": "unixtime",
                "wind_speed_unit": "ms", "hourly": ",".join(VARIABLES),
            })
    return requests


def _batch_requests(requests: list[dict]) -> list[dict]:
    """Deduplicate grid-days, then batch consecutive dates up to two weeks."""
    locations: dict[tuple[float, float], set[str]] = {}
    for request in requests:
        key = (request["latitude"], request["longitude"])
        locations.setdefault(key, set()).add(request["start_date"])
    batches = []
    for (latitude, longitude), dates in sorted(locations.items()):
        first = previous = None
        for date in sorted(dates):
            day = pd.Timestamp(date)
            if first is not None and (
                day - previous != pd.Timedelta(days=1)
                or (day - first).days >= 14
            ):
                batches.append((latitude, longitude, first, previous))
                first = None
            if first is None:
                first = day
            previous = day
        if first is not None:
            batches.append((latitude, longitude, first, previous))
    return [{
        "latitude": latitude, "longitude": longitude,
        "start_date": first.date().isoformat(), "end_date": last.date().isoformat(),
        "models": MODEL, "timezone": "UTC", "timeformat": "unixtime",
        "wind_speed_unit": "ms", "hourly": ",".join(VARIABLES),
    } for latitude, longitude, first, last in batches]


def plan_acquisition(
    lock_dir: Path, annotations_path: Path, output: Path, *, cache_dir: Path | None = None,
    estimate_density: bool = False,
) -> dict:
    """Audit real local inputs; missing cache is a gate, never invented weather."""
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing acquisition audit")
    cohorts, archive = load_lock(lock_dir)
    annotations = validate_annotations(pd.read_csv(annotations_path), cohorts)
    development = cohorts.merge(annotations, on=KEYS, validate="one_to_one")
    holdout_ids = set(cohorts.loc[cohorts["split"].eq("holdout"), "activity_id"])
    development = development.loc[development["split"].ne("holdout")]
    if development.empty or set(development["activity_id"]) & holdout_ids:
        raise ValueError("Development membership is empty or overlaps whole-activity holdout")
    lock = json.loads((lock_dir / "lock.json").read_text())
    for filename, digest in lock.get("sources", {}).items():
        if _sha256(Path(filename)) != digest:
            raise ValueError(f"Locked source checksum mismatch: {Path(filename).name}")
    weather, provenance = (None, [])
    if cache_dir is not None:
        weather, provenance = load_weather_cache(_outside_repo(cache_dir))
    archive = archive.set_index("activity_id", verify_integrity=True)
    requests, rows, input_hashes = [], [], {}
    for activity_id, members in development.groupby("activity_id", sort=True):
        activity = archive.loc[activity_id]
        path = Path(activity["raw_stream_path"])
        digest = _sha256(path)
        if digest != activity["raw_stream_sha256"]:
            raise ValueError(f"Raw stream checksum mismatch: {path.name}")
        input_hashes[str(activity_id)] = digest
        frame = build_activity_stream_frame(_load_streams(path))
        enriched = (
            interpolate_weather(
                frame, str(activity["start_date"]), weather, estimate_density=estimate_density)
            if weather is not None else None
        )
        for member in members.to_dict("records"):
            first, last = member["start_index"], member["end_index"]
            if (
                not np.isfinite([first, last]).all()
                or first != int(first) or last != int(last)
                or not 0 <= first < last < len(frame)
            ):
                raise ValueError("Locked segment has invalid sample bounds")
            chunk = frame.iloc[int(first):int(last) + 1]
            requests.extend(_requests(chunk, str(activity["start_date"])))
            available = (
                enriched.iloc[int(first):int(last) + 1]["weather_status"].eq("available")
                if enriched is not None else None
            )
            rows.append({
                **member, "samples": len(chunk),
                "weather_input_status": "cache_audited" if weather is not None else "not_supplied",
                "estimate_density": estimate_density,
                "available_weather_samples": int(available.sum()) if available is not None else 0,
                "weather_sample_coverage": float(available.mean()) if available is not None else 0.0,
            })
    batches = _batch_requests(requests)
    output.mkdir(parents=True)
    (output / "requests").mkdir()
    cached_ids = {entry["source_id"] for entry in provenance}
    plan = []
    for request in batches:
        canonical, source_id = request_identity(request)
        filename = f"requests/{source_id}.json"
        (output / filename).write_text(canonical + "\n")
        plan.append({
            "source_id": source_id, "request_file": filename, **request,
            "cache_status": "immutable_entry_present" if source_id in cached_ids else "no_exact_entry",
        })
    pd.DataFrame(plan).to_csv(output / "request_plan.csv", index=False)
    coverage = pd.DataFrame(rows)
    coverage.to_csv(output / "segment_coverage.csv", index=False)
    annotations.to_csv(output / "annotations_snapshot.csv", index=False)
    metadata = {
        "schema_version": 1, "status": "acquisition_blocked",
        "no_network_calls": True, "private_local_only": True,
        "development_activities": len(input_hashes), "development_segments": len(rows),
        "holdout_segments_unopened": int(cohorts["split"].eq("holdout").sum()),
        "unique_grid_days": len({
            (request["latitude"], request["longitude"], request["start_date"])
            for request in requests
        }),
        "planned_requests": len(batches), "maximum_batch_days": 14,
        "query_grid_degrees": 0.25, "weather_cache": provenance,
        "available_weather_samples": int(coverage["available_weather_samples"].sum()),
        "segment_samples": int(coverage["samples"].sum()),
        "weather_input_status": "cache_audited" if weather is not None else "not_supplied",
        "accuracy_measured": False,
        "gates": [
            "Select provider and establish commercial-use permission and attribution.",
            "Approve non-route-derived public regional/station bulk acquisition scope; "
            "do not send these private grid/date requests or athlete identifiers.",
            "Configure credentials and shared rate/billing limits outside manifests.",
            "Import lawful historical inputs and verify actual space/time coverage.",
            "Validate matched replay errors/failures and confirmed surface strata.",
        ],
        "note": "Grid/date demand remains private and can reveal routes. Exact cache keys "
                "are inventory only, not proof of coverage or a download schedule. "
                "Overlapping cohort samples are counted per segment.",
        "lock_sha256": _sha256(lock_dir / "lock.json"),
        "annotations_sha256": _sha256(output / "annotations_snapshot.csv"),
        "development_stream_sha256": input_hashes,
        "code_sha256": {
            name: _sha256(Path(__file__).resolve().parents[2] / name)
            for name in (
                "tools/physical_model/plan_weather_acquisition.py",
                "tools/physical_model/weather_cache.py", "app/weather.py",
            )
        },
    }
    (output / "acquisition.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (output / "checksums.sha256").write_text("\n".join(
        f"{_sha256(path)}  {path.relative_to(output)}"
        for path in sorted(output.rglob("*")) if path.is_file()
    ) + "\n")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-dir", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--estimate-density", action="store_true")
    args = parser.parse_args()
    metadata = plan_acquisition(
        args.lock_dir, args.annotations, args.output_dir, cache_dir=args.cache_dir,
        estimate_density=args.estimate_density)
    print(
        f"Acquisition BLOCKED; {metadata['development_activities']} development activities, "
        f"{metadata['planned_requests']} private planned requests; "
        f"weather inputs {metadata['weather_input_status']}. No accuracy measured."
    )


if __name__ == "__main__":
    main()
