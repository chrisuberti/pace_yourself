"""Import a public IEM ASOS daily CSV into the local immutable weather cache."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.weather import meteorological_wind
from tools.physical_model.grade_cohorts import _outside_repo, _sha256


def import_asos(response: Path, cache_dir: Path, *, date: str, retrieved_at: str) -> Path:
    """Keep raw observations and explicit gaps; never infer missing wind."""
    cache_dir = _outside_repo(cache_dir)
    day = pd.Timestamp(date)
    retrieved = pd.Timestamp(retrieved_at)
    if pd.isna(day) or day.tzinfo is not None or day != day.normalize():
        raise ValueError("ASOS date must be a calendar date")
    if pd.isna(retrieved) or retrieved.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone")
    raw_hash = _sha256(response)
    source_id = hashlib.sha256(f"iem-asos-v1:{date}:{raw_hash}".encode()).hexdigest()
    target = cache_dir / source_id
    if target.exists():
        metadata = json.loads((target / "metadata.json").read_text())
        for name, digest in metadata["files"].items():
            if _sha256(target / name) != digest:
                raise ValueError(f"Cached weather checksum mismatch: {name}")
        return target
    raw = pd.read_csv(response, na_values=["M", "T"])
    columns = ["station", "valid", "lat", "lon", "elevation", "tmpf", "dwpf",
               "relh", "drct", "sknt", "p01i", "mslp", "gust"]
    missing = sorted(set(columns).difference(raw.columns))
    if missing or raw.empty:
        raise ValueError(f"ASOS CSV empty or missing fields: {missing}")
    times = pd.to_datetime(raw["valid"], utc=True, errors="raise")
    start = day.tz_localize("UTC")
    if times.isna().any() or ((times < start) | (times >= start + pd.Timedelta(days=1))).any():
        raise ValueError("ASOS CSV timestamps do not match the requested UTC day")
    for column in columns[2:]:
        raw[column] = pd.to_numeric(raw[column], errors="raise")
    valid_location = (
        raw["station"].notna() & raw["lat"].between(-90, 90)
        & raw["lon"].between(-180, 180)
    )
    if not valid_location.all():
        raise ValueError("ASOS station metadata is invalid")
    duplicate = pd.DataFrame({
        "latitude": raw["lat"], "longitude": raw["lon"], "timestamp": times,
    }).duplicated(keep=False)
    # Conflicting station/timestamp observations are excluded, never arbitrarily selected.
    dropped_duplicates = int(duplicate.sum())
    raw = raw.loc[~duplicate].copy()
    times = times.loc[~duplicate]
    temperature = (raw["tmpf"] - 32) * 5 / 9
    humidity = raw["relh"].where(raw["relh"].between(0, 100))
    dewpoint = (raw["dwpf"] - 32) * 5 / 9
    derive_humidity = (
        humidity.isna() & temperature.between(-99, 99)
        & dewpoint.between(-99, 99) & dewpoint.le(temperature)
    )
    humidity.loc[derive_humidity] = 100 * np.exp(
        17.67 * dewpoint.loc[derive_humidity] / (dewpoint.loc[derive_humidity] + 243.5)
        - 17.67 * temperature.loc[derive_humidity] / (temperature.loc[derive_humidity] + 243.5))
    speed = raw["sknt"].where(raw["sknt"].ge(0)) * 0.5144444444444445
    direction = raw["drct"].where(raw["drct"].between(0, 360))
    direction = direction.mask(speed.eq(0) & direction.isna(), 0)
    valid_wind = speed.notna() & direction.notna()
    east = pd.Series(np.nan, index=raw.index)
    north = pd.Series(np.nan, index=raw.index)
    east.loc[valid_wind], north.loc[valid_wind] = meteorological_wind(
        speed.loc[valid_wind].to_numpy(), direction.loc[valid_wind].to_numpy())
    normalized = pd.DataFrame({
        "timestamp": times, "latitude": raw["lat"], "longitude": raw["lon"],
        "station": raw["station"], "source_id": source_id,
        "wind_east_mps": east, "wind_north_mps": north,
        "gust_mps": raw["gust"].where(raw["gust"].ge(0)) * 0.5144444444444445,
        "temperature_c": temperature.where(temperature.between(-99, 99)),
        "relative_humidity_percent": humidity,
        "surface_pressure_pa": np.nan,
        "sea_level_pressure_pa": raw["mslp"].where(raw["mslp"].between(800, 1100)) * 100,
        # IEM precipitation windows vary by station and are not ERA5 hourly totals.
        "precipitation_mm": np.nan,
    })
    if normalized.empty or not valid_wind.any():
        raise ValueError("ASOS CSV has no usable wind observations")
    metadata = {
        "schema_version": 1, "provider": "Iowa Environmental Mesonet",
        "model": "ASOS routine station observations", "source_id": source_id,
        "retrieved_at": retrieved.isoformat(), "utc_date": date,
        "source_time_start": times.min().isoformat(), "source_time_end": times.max().isoformat(),
        "station_count": int(raw["station"].nunique()), "observations": len(raw),
        "ambiguous_coordinate_timestamp_rows_dropped": dropped_duplicates,
        "relative_humidity_from_dewpoint_observations": int(derive_humidity.sum()),
        "attribution": "Iowa Environmental Mesonet, Iowa State University; US ASOS observations",
        "provider_docs": "https://mesonet.agron.iastate.edu/request/download.phtml",
        "terms": "https://mesonet.agron.iastate.edu/api/",
        "note": "User-supplied routine observations; humidity derived from temperature "
                "and dew point where reported RH is missing. Precipitation omitted due "
                "to varying accumulation windows. Sea-level pressure is not surface pressure.",
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".import-", dir=cache_dir) as temporary:
        staging = Path(temporary)
        (staging / "response.csv").write_bytes(response.read_bytes())
        normalized.to_csv(staging / "hourly.csv", index=False)
        metadata["files"] = {
            name: _sha256(staging / name) for name in ("response.csv", "hourly.csv")
        }
        (staging / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
        os.rename(staging, target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--response", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--retrieved-at", required=True)
    args = parser.parse_args()
    print(import_asos(args.response, args.cache_dir, date=args.date, retrieved_at=args.retrieved_at))


if __name__ == "__main__":
    main()
