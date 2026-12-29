"""Download public calendar-month ASOS batches using a fixed nationwide catalog."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.physical_model.fetch_asos_month import STATES, URL, daily_query
from tools.physical_model.grade_cohorts import _outside_repo, _sha256


def public_month_entries(source: Path) -> dict[str, dict]:
    """Verify all 31 public nationwide January days, including acquisition receipts."""
    manifest_path = source / "acquisition.json"
    entries = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        expected_parameters = daily_query(pd.Timestamp("2026-01-01", tz="UTC"))
        for field in ("network", "sts", "ets"):
            expected_parameters.pop(field)
        if (
            manifest["calendar_month_utc"] != "2026-01"
            or manifest["network"] != [f"{state}_ASOS" for state in STATES]
            or manifest["url"] != URL
            or manifest["parameters"] != expected_parameters
        ):
            raise ValueError("Catalog requires public January 2026 nationwide input")
        for item in manifest["entries"]:
            day = item["file"][:10]
            if item["file"] != f"{day}.csv" or day in entries:
                raise ValueError("Invalid or duplicate public catalog day")
            entries[day] = {
                "path": str(source / item["file"]), "sha256": item["sha256"],
                "retrieved_at": item["retrieved_at"],
            }
    else:
        for day in pd.date_range("2026-01-01", "2026-01-31", tz="UTC"):
            key = day.strftime("%Y-%m-%d")
            directory = source / key
            receipt = json.loads((directory / "receipt.json").read_text())
            if receipt["url"] != URL or receipt["query"] != daily_query(day):
                raise ValueError("Public catalog request mismatch")
            entries[key] = {
                "path": str(directory / "response.csv"), "sha256": receipt["sha256"],
                "retrieved_at": receipt["retrieved_at"],
                "receipt_sha256": _sha256(directory / "receipt.json"),
            }
    expected = {day.strftime("%Y-%m-%d") for day in pd.date_range("2026-01-01", "2026-01-31")}
    if set(entries) != expected:
        raise ValueError("Catalog requires all 31 public January 2026 days")
    for entry in entries.values():
        if _sha256(Path(entry["path"])) != entry["sha256"]:
            raise ValueError("Public catalog checksum mismatch")
    return entries


def public_catalog(source: Path) -> list[str]:
    """Select one public station nearest each one-degree cell's center."""
    entries = public_month_entries(source)
    frames = []
    for entry in entries.values():
        frames.append(pd.read_csv(entry["path"], usecols=["station", "lat", "lon"]))
    data = pd.concat(frames, ignore_index=True).dropna()
    data["station"] = data["station"].astype(str)
    if not data["station"].str.fullmatch(r"[A-Z0-9]{3,4}").all():
        raise ValueError("Invalid public station identifier")
    data = data.groupby("station", as_index=False)[["lat", "lon"]].median()
    if (
        not np.isfinite(data[["lat", "lon"]].to_numpy()).all()
        or not data["lat"].between(-90, 90).all()
        or not data["lon"].between(-180, 180).all()
    ):
        raise ValueError("Invalid public station coordinates")
    data["lat_cell"] = np.floor(data["lat"])
    data["lon_cell"] = np.floor(data["lon"])
    data["offset"] = np.hypot(
        (data["lon"] - data["lon_cell"] - 0.5) * np.cos(np.radians(data["lat"])),
        data["lat"] - data["lat_cell"] - 0.5,
    )
    chosen = data.sort_values(["lat_cell", "lon_cell", "offset", "station"]).drop_duplicates(
        ["lat_cell", "lon_cell"])
    return sorted(chosen["station"].tolist())


def batch_query(month: str, stations: list[str]) -> dict[str, str]:
    start = pd.Timestamp(f"{month}-01", tz="UTC")
    if start.strftime("%Y-%m") != month or not stations:
        raise ValueError("Expected YYYY-MM and a nonempty public station catalog")
    return {
        "network": ",".join(f"{state}_ASOS" for state in STATES),
        "station": ",".join(stations),
        "sts": start.strftime("%Y-%m-%dT00:00:00Z"),
        "ets": (start + pd.DateOffset(months=1)).strftime("%Y-%m-%dT00:00:00Z"),
        "data": "tmpf,dwpf,relh,drct,sknt,p01i,mslp,gust",
        "report_type": "3", "tz": "Etc/UTC", "latlon": "yes", "elev": "yes",
        "format": "onlycomma",
    }


def fetch_month(month: str, output: Path, stations: list[str], catalog_hash: str) -> None:
    """Download sequential full-month public station batches with immutable receipts."""
    batch_query(month, stations)
    output = _outside_repo(output)
    output.mkdir(parents=True, exist_ok=True)
    for offset in range(0, len(stations), 500):
        target = output / month / f"batch-{offset // 500:03d}"
        query = batch_query(month, stations[offset:offset + 500])
        if target.exists():
            receipt = json.loads((target / "receipt.json").read_text())
            if (
                receipt["query"] != query or receipt["catalog_sha256"] != catalog_hash
                or _sha256(target / "response.csv") != receipt["sha256"]
            ):
                raise ValueError("Existing public station batch is corrupt or mismatched")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        time.sleep(2)
        with urlopen(f"{URL}?{urlencode(query)}", timeout=300) as response:
            data = response.read()
        reader = csv.reader(io.StringIO(data.decode("utf-8")))
        if not {"station", "valid", "lat", "lon", "tmpf", "drct", "sknt"}.issubset(
            next(reader, [])
        ) or not next(reader, None):
            raise ValueError("Public station response is empty or not the expected CSV")
        with tempfile.TemporaryDirectory(prefix=".download-", dir=target.parent) as temporary:
            staging = Path(temporary)
            (staging / "response.csv").write_bytes(data)
            receipt = {
                "provider": "Iowa Environmental Mesonet", "url": URL, "query": query,
                "catalog_sha256": catalog_hash,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "sha256": _sha256(staging / "response.csv"),
            }
            (staging / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
            os.rename(staging, target)
        print(f"Downloaded public month batch {month}/{offset // 500}", flush=True)


def catalog_digest(stations: list[str]) -> str:
    return hashlib.sha256(json.dumps(stations, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--month", action="append", required=True)
    args = parser.parse_args()
    stations = public_catalog(args.public_dir)
    digest = catalog_digest(stations)
    for month in sorted(set(args.month)):
        fetch_month(month, args.output_dir, stations, digest)


if __name__ == "__main__":
    main()
