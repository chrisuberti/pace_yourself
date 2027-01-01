"""Import already-downloaded Open-Meteo responses into an immutable local cache.

No network operations are performed. Requests/locations remain local.
"""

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


PROVIDER = "open-meteo"
MODEL = "era5"
VARIABLES = {
    "wind_speed_10m": ("wind_speed_mps", "m/s"),
    "wind_direction_10m": ("wind_from_degrees", "°"),
    "wind_gusts_10m": ("gust_mps", "m/s"),
    "temperature_2m": ("temperature_c", "°C"),
    "surface_pressure": ("surface_pressure_pa", "hPa"),
    "relative_humidity_2m": ("relative_humidity_percent", "%"),
    "precipitation": ("precipitation_mm", "mm"),
}


def normalize_open_meteo(payload: dict, request: dict, source_id: str) -> pd.DataFrame:
    """Validate fixed ERA5/UTC/SI units; retain missing hours/values as gaps."""
    for key, expected in (
        ("models", MODEL), ("timezone", "UTC"), ("wind_speed_unit", "ms"),
        ("timeformat", "unixtime"),
    ):
        if request.get(key) != expected:
            raise ValueError(f"Weather request must specify {key}={expected}")
    hourly_requested = request.get("hourly", "")
    requested = set(hourly_requested.split(",") if isinstance(hourly_requested, str) else hourly_requested)
    if not set(VARIABLES).issubset(requested):
        raise ValueError("Weather request is missing required hourly variables")
    if payload.get("utc_offset_seconds") != 0:
        raise ValueError("Weather response must use UTC")
    latitude = float(payload["latitude"])
    longitude = float(payload["longitude"])
    if (
        not np.isfinite(latitude) or not np.isfinite(longitude)
        or abs(latitude) > 90 or abs(longitude) > 180
    ):
        raise ValueError("Weather response has invalid grid coordinates")
    requested_latitude = float(request["latitude"])
    requested_longitude = float(request["longitude"])
    if (
        not np.isfinite(requested_latitude) or not np.isfinite(requested_longitude)
        or abs(requested_latitude) > 90 or abs(requested_longitude) > 180
        or abs(latitude - requested_latitude) > 0.5
        or abs((longitude - requested_longitude + 180) % 360 - 180) > 0.5
    ):
        raise ValueError("Weather response grid is not near the requested location")
    hourly = payload["hourly"]
    units = payload["hourly_units"]
    if units.get("time") != "unixtime":
        raise ValueError("Weather response times must be Unix timestamps")
    timestamp = pd.to_datetime(hourly["time"], unit="s", utc=True, errors="raise")
    if timestamp.isna().any() or len(timestamp) < 2 or not (np.diff(timestamp.asi8) > 0).all():
        raise ValueError("Weather requires at least two unique increasing hourly timestamps")
    start = pd.Timestamp(request["start_date"], tz="UTC")
    finish = pd.Timestamp(request["end_date"], tz="UTC") + pd.Timedelta(days=1)
    if finish <= start or timestamp.min() < start or timestamp.max() >= finish:
        raise ValueError("Response timestamps are outside the requested dates")
    result = pd.DataFrame({
        "timestamp": timestamp,
        "latitude": latitude, "longitude": longitude, "source_id": source_id,
        "provider": PROVIDER, "model": MODEL,
        "spatial_resolution_degrees": 0.25, "temporal_resolution_s": 3600,
    })
    for provider_name, (column, unit) in VARIABLES.items():
        values = hourly.get(provider_name)
        if values is None and provider_name == "wind_gusts_10m":
            result[column] = np.nan
            continue
        if values is None or len(values) != len(timestamp):
            raise ValueError(f"Missing/misaligned weather field: {provider_name}")
        if units.get(provider_name) != unit:
            raise ValueError(f"Unexpected units for {provider_name}: {units.get(provider_name)}")
        result[column] = pd.to_numeric(pd.Series(values), errors="raise").to_numpy(dtype=float)
        if np.isinf(result[column]).any():
            raise ValueError(f"Infinite weather values: {provider_name}")
    result["surface_pressure_pa"] *= 100
    for column in ("wind_speed_mps", "gust_mps", "precipitation_mm", "surface_pressure_pa"):
        if result[column].dropna().lt(0).any():
            raise ValueError(f"Negative weather values: {column}")
    if (
        not result["relative_humidity_percent"].dropna().between(0, 100).all()
        or not result["wind_from_degrees"].dropna().between(0, 360).all()
    ):
        raise ValueError("Weather humidity or wind direction is out of bounds")
    wind_valid = result[["wind_speed_mps", "wind_from_degrees"]].notna().all(axis=1)
    result["wind_east_mps"] = np.nan
    result["wind_north_mps"] = np.nan
    east, north = meteorological_wind(
        result.loc[wind_valid, "wind_speed_mps"].to_numpy(),
        result.loc[wind_valid, "wind_from_degrees"].to_numpy(),
    )
    result.loc[wind_valid, "wind_east_mps"] = east
    result.loc[wind_valid, "wind_north_mps"] = north
    return result


def request_identity(request: dict) -> tuple[str, str]:
    """Share credential-free canonical request keys between planning and import."""
    allowed = {
        "latitude", "longitude", "start_date", "end_date", "hourly",
        "models", "timezone", "wind_speed_unit", "timeformat", "elevation",
    }
    if set(request).difference(allowed):
        raise ValueError("Unsupported request fields (credentials must not enter this cache)")
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False)
    source_id = hashlib.sha256(canonical.encode()).hexdigest()
    return canonical, source_id


def import_response(
    response_path: Path, request_path: Path, cache_dir: Path, *, retrieved_at: str,
) -> Path:
    """Import once per canonical request; never overwrite a successful response."""
    cache_dir = _outside_repo(cache_dir)
    retrieved = pd.Timestamp(retrieved_at)
    if pd.isna(retrieved) or retrieved.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone")
    request = json.loads(request_path.read_text())
    canonical, source_id = request_identity(request)
    payload = json.loads(response_path.read_bytes())
    normalized = normalize_open_meteo(payload, request, source_id)
    target = cache_dir / source_id
    digest = _sha256(response_path)
    if target.exists():
        metadata = json.loads((target / "metadata.json").read_text())
        for filename, expected in metadata["files"].items():
            if _sha256(target / filename) != expected:
                raise ValueError(f"Cached weather checksum mismatch: {filename}")
        if metadata["files"]["response.json"] != digest:
            raise FileExistsError("Successful cached response differs; refusing overwrite")
        return target
    metadata = {
        "schema_version": 1, "provider": PROVIDER, "model": MODEL,
        "retrieved_at": retrieved.isoformat(), "source_id": source_id,
        "source_time_start": normalized["timestamp"].iloc[0].isoformat(),
        "source_time_end": normalized["timestamp"].iloc[-1].isoformat(),
        "spatial_resolution_degrees": 0.25, "temporal_resolution_s": 3600,
        "source_elevation_m": payload.get("elevation"),
        "attribution": "Weather data by Open-Meteo; ERA5 by ECMWF/Copernicus, CC BY 4.0",
        "provider_docs": "https://open-meteo.com/en/docs/historical-weather-api",
        "terms": "https://open-meteo.com/en/terms",
        "note": "User-supplied response; 10m winds are not rider-height or shelter-corrected.",
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".import-", dir=cache_dir) as temporary:
        staging = Path(temporary)
        (staging / "response.json").write_bytes(response_path.read_bytes())
        (staging / "request.json").write_text(canonical + "\n")
        normalized.to_csv(staging / "hourly.csv", index=False)
        metadata["files"] = {
            filename: _sha256(staging / filename)
            for filename in ("response.json", "request.json", "hourly.csv")
        }
        (staging / "metadata.json").write_text(
            json.dumps(metadata, indent=2, allow_nan=False) + "\n")
        os.rename(staging, target)
    return target


def load_weather_cache(cache_dir: Path) -> tuple[pd.DataFrame, list[dict]]:
    metadata_paths = sorted(
        path for path in cache_dir.glob("*/metadata.json")
        if not path.parent.name.startswith("."))
    if not metadata_paths:
        raise ValueError("No complete weather responses in the local cache")
    frames, provenance = [], []
    for path in metadata_paths:
        metadata = json.loads(path.read_text())
        if metadata["schema_version"] != 1:
            raise ValueError("Unsupported weather cache schema")
        for filename, digest in metadata["files"].items():
            if _sha256(path.parent / filename) != digest:
                raise ValueError(f"Cached weather checksum mismatch: {filename}")
        frames.append(pd.read_csv(path.parent / "hourly.csv"))
        provenance.append(metadata)
    weather = pd.concat(frames, ignore_index=True)
    weather["timestamp"] = pd.to_datetime(weather["timestamp"], utc=True, errors="raise")
    return weather, provenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--response", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--retrieved-at", required=True)
    args = parser.parse_args()
    print(import_response(
        args.response, args.request, args.cache_dir, retrieved_at=args.retrieved_at))


if __name__ == "__main__":
    main()
