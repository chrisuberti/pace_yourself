"""Match public nationwide ASOS batches to locked development times locally."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.physical_model.evaluate_activity_streams import _load_streams
from tools.physical_model.fetch_asos_bulk import (
    URL, batch_query, catalog_digest, public_catalog, public_month_entries,
)
from tools.physical_model.grade_cohorts import _outside_repo, _sha256, load_lock
from tools.physical_model.import_asos import import_asos


def build_cache(lock_dir: Path, public_dir: Path, batches_dir: Path, output: Path) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing development weather cache")
    cohorts, archive = load_lock(lock_dir)
    lock = json.loads((lock_dir / "lock.json").read_text())
    for path, digest in lock.get("sources", {}).items():
        if _sha256(Path(path)) != digest:
            raise ValueError("Locked source checksum mismatch")
    ids = set(cohorts.loc[cohorts["split"].ne("holdout"), "activity_id"])
    if not ids or ids & set(cohorts.loc[cohorts["split"].eq("holdout"), "activity_id"]):
        raise ValueError("Development membership is empty or overlaps holdout")
    selected = archive.loc[archive["activity_id"].isin(ids)]
    if len(selected) != len(ids):
        raise ValueError("Development archive membership is missing or duplicated")
    days = set()
    for row in selected.itertuples():
        raw = Path(row.raw_stream_path)
        if _sha256(raw) != row.raw_stream_sha256:
            raise ValueError("Development stream checksum mismatch")
        elapsed = pd.to_numeric(pd.Series(_load_streams(raw)["time"]), errors="raise")
        start = pd.Timestamp(row.start_date)
        if start.tzinfo is None or elapsed.empty or not np.isfinite(elapsed).all():
            raise ValueError("Invalid development activity timestamps")
        first = start + pd.Timedelta(seconds=float(elapsed.min()) - 7200)
        last = start + pd.Timedelta(seconds=float(elapsed.max()) + 7200)
        days.update(day.strftime("%Y-%m-%d") for day in pd.date_range(
            first.normalize(), last.normalize(), freq="D"))
    stations = public_catalog(public_dir)
    catalog_hash = catalog_digest(stations)
    catalog = set(stations)
    january = public_month_entries(public_dir)
    sources: dict[str, list[dict]] = {}
    for month in sorted({day[:7] for day in days}):
        if month == "2026-01":
            sources[month] = [
                january[day]
                for day in sorted(days) if day[:7] == month
            ]
            continue
        sources[month] = []
        for offset in range(0, len(stations), 500):
            folder = batches_dir / month / f"batch-{offset // 500:03d}"
            receipt = json.loads((folder / "receipt.json").read_text())
            request = receipt["query"]
            if (
                receipt["url"] != URL or receipt["catalog_sha256"] != catalog_hash
                or request != batch_query(month, stations[offset:offset + 500])
                or _sha256(folder / "response.csv") != receipt["sha256"]
            ):
                raise ValueError("Public monthly batch checksum or request mismatch")
            sources[month].append({
                "path": str(folder / "response.csv"), "sha256": receipt["sha256"],
                "retrieved_at": receipt["retrieved_at"], "receipt_sha256": _sha256(folder / "receipt.json"),
            })
    output.mkdir(parents=True)
    daily = output / "daily"
    daily.mkdir()
    cache = output / "cache"
    retrievals: dict[str, list[str]] = {day: [] for day in days}
    for month, inputs in sources.items():
        needed = {day for day in days if day[:7] == month}
        for source in inputs:
            path = Path(source["path"])
            if _sha256(path) != source["sha256"]:
                raise ValueError("Public source checksum mismatch")
            for chunk in pd.read_csv(path, chunksize=100_000):
                dates = chunk["valid"].astype(str).str[:10]
                chosen = chunk.loc[dates.isin(needed) & chunk["station"].astype(str).isin(catalog)]
                for day, rows in chosen.groupby(chosen["valid"].astype(str).str[:10]):
                    target = daily / f"{day}.csv"
                    rows.to_csv(target, mode="a", index=False, header=not target.exists())
                    retrievals[day].append(source["retrieved_at"])
    entries = []
    for day in sorted(days):
        path = daily / f"{day}.csv"
        if not path.exists():
            entries.append({"day": day, "status": "no_station_observations"})
            continue
        entry = import_asos(path, cache, date=day, retrieved_at=max(retrievals[day]))
        entries.append({
            "day": day, "status": "imported", "sha256": _sha256(path),
            "cache_source_id": entry.name,
        })
    provenance = {
        "schema_version": 1, "lock_sha256": _sha256(lock_dir / "lock.json"),
        "holdout_segments_unopened": int(cohorts["split"].eq("holdout").sum()),
        "catalog_sha256": catalog_hash, "station_count": len(stations),
        "selection": "One public January 2026 station nearest each one-degree cell center",
        "public_catalog_sources": january,
        "public_catalog_manifest_sha256": (
            _sha256(public_dir / "acquisition.json")
            if (public_dir / "acquisition.json").exists() else None
        ),
        "code_sha256": {
            name: _sha256(Path(__file__).resolve().parents[2] / name)
            for name in (
                "tools/physical_model/fetch_asos_month.py",
                "tools/physical_model/fetch_asos_bulk.py",
                "tools/physical_model/build_asos_development_cache.py",
                "tools/physical_model/import_asos.py",
            )
        },
        "sources": sources, "daily": entries,
        "note": "Dates were selected locally; upstream requests cover full public nationwide months.",
    }
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"Imported {sum(item['status'] == 'imported' for item in entries)} of "
          f"{len(entries)} locally required days; holdout unopened")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-dir", type=Path, required=True)
    parser.add_argument("--public-dir", type=Path, required=True)
    parser.add_argument("--batches-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    build_cache(args.lock_dir, args.public_dir, args.batches_dir, args.output_dir)


if __name__ == "__main__":
    main()
