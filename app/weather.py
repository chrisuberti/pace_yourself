"""Local weather interpolation and direction-aware longitudinal wind context."""

from __future__ import annotations

import numpy as np
import pandas as pd


WEATHER_FIELDS = (
    "wind_east_mps", "wind_north_mps", "gust_mps", "temperature_c",
    "surface_pressure_pa", "relative_humidity_percent", "precipitation_mm",
    "sea_level_pressure_pa",
)


def meteorological_wind(
    speed_mps: np.ndarray, direction_from_degrees: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert clockwise-from-north wind-from bearings into east/north flow."""
    speed = np.asarray(speed_mps, dtype=float)
    direction = np.asarray(direction_from_degrees, dtype=float)
    if (
        not np.isfinite(speed).all() or not np.isfinite(direction).all()
        or (speed < 0).any() or (direction < 0).any() or (direction > 360).any()
    ):
        raise ValueError("Wind requires finite nonnegative speed and direction in [0, 360]")
    radians = np.radians(direction)
    return -speed * np.sin(radians), -speed * np.cos(radians)


def neutral_wind_height_factor(target_height_m: float, roughness_length_m: float) -> float:
    """Approximate mean-wind shear from nominal 10 m observations to target height."""
    if (
        not np.isfinite(target_height_m) or not np.isfinite(roughness_length_m)
        or roughness_length_m <= 0 or target_height_m <= roughness_length_m
        or target_height_m > 10
    ):
        raise ValueError("Wind heights require 0 < roughness < target <= 10 m")
    return float(np.log(target_height_m / roughness_length_m) / np.log(10 / roughness_length_m))


def air_density_from_weather(
    pressure_pa: np.ndarray, temperature_c: np.ndarray, humidity_percent: np.ndarray,
) -> np.ndarray:
    """Moist-air density from *surface* pressure; do not correct altitude twice."""
    pressure = np.asarray(pressure_pa, dtype=float)
    temperature = np.asarray(temperature_c, dtype=float)
    humidity = np.asarray(humidity_percent, dtype=float)
    if (
        not np.isfinite(pressure).all() or not np.isfinite(temperature).all()
        or not np.isfinite(humidity).all() or (pressure <= 0).any()
        or (temperature <= -100).any() or (temperature >= 100).any()
        or (humidity < 0).any() or (humidity > 100).any()
    ):
        raise ValueError("Invalid surface pressure, temperature or relative humidity")
    vapor_pressure = humidity / 100 * 611.2 * np.exp(
        17.67 * temperature / (temperature + 243.5))
    if (vapor_pressure >= pressure).any():
        raise ValueError("Vapor pressure must be below total surface pressure")
    kelvin = temperature + 273.15
    return (
        (pressure - vapor_pressure) / (287.05 * kelvin)
        + vapor_pressure / (461.495 * kelvin)
    )


def rider_bearing(coordinates: np.ndarray) -> np.ndarray:
    """Incoming interval bearing; missing or duplicate GPS stays unavailable."""
    coordinates = np.asarray(coordinates, dtype=float)
    if (
        coordinates.ndim != 2 or coordinates.shape[1] != 2
        or not np.isfinite(coordinates).all()
        or (np.abs(coordinates[:, 0]) > 90).any()
        or (np.abs(coordinates[:, 1]) > 180).any()
    ):
        raise ValueError("Wind projection requires valid aligned GPS coordinates")
    latitude = np.radians(coordinates[:, 0])
    longitude = np.radians(coordinates[:, 1])
    delta_lon = np.diff(longitude)
    east = np.sin(delta_lon) * np.cos(latitude[1:])
    north = (
        np.cos(latitude[:-1]) * np.sin(latitude[1:])
        - np.sin(latitude[:-1]) * np.cos(latitude[1:]) * np.cos(delta_lon)
    )
    bearing = np.r_[np.nan, np.degrees(np.arctan2(east, north)) % 360]
    bearing[1:][np.hypot(east, north) < 1e-12] = np.nan
    return bearing


def _interpolate_time(
    weather: pd.DataFrame, times: np.ndarray, maximum_gap_s: float,
) -> np.ndarray:
    source_times = pd.to_datetime(weather["timestamp"], utc=True, errors="raise")
    if source_times.isna().any():
        raise ValueError("Weather timestamps cannot be missing")
    source = source_times.astype("int64").to_numpy() / 1e9
    if len(source) < 2 or not (np.diff(source) > 0).all():
        raise ValueError("Weather timestamps must be unique, sorted and contain two hours")
    values = weather[list(WEATHER_FIELDS)].to_numpy(dtype=float)
    right = np.searchsorted(source, times, side="left").clip(1, len(source) - 1)
    left = right - 1
    gap = source[right] - source[left]
    weight = (times - source[left]) / gap
    interpolated = values[left] * (1 - weight[:, None]) + values[right] * weight[:, None]
    # Exact timestamps do not require the neighbouring hour to be present.
    exact = np.searchsorted(source, times, side="left")
    exact = exact.clip(0, len(source) - 1)
    matches = source[exact] == times
    interpolated[matches] = values[exact[matches]]
    usable = ((times >= source[0]) & (times <= source[-1]) & (gap <= maximum_gap_s)) | matches
    interpolated[~usable] = np.nan
    return interpolated


def interpolate_weather(
    samples: pd.DataFrame,
    start_date: str,
    weather: pd.DataFrame,
    *,
    maximum_time_gap_s: float = 7200,
    maximum_distance_km: float = 50,
    fallback_density: float | None = None,
    estimate_density: bool = False,
    wind_height_m: float = 2.0,
    wind_roughness_m: float = 0.03,
) -> pd.DataFrame:
    """Interpolate cached wind vectors/conditions in time then IDW in space.

    Only time-bracketing stations within the distance limit contribute.
    Precipitation remains the containing hour's accumulation, not an
    instantaneous interpolated rate. Gusts use the bracketing maximum.
    Missing wind never becomes zero wind. Density fallback must be explicit.
    """
    required = {"timestamp", "latitude", "longitude", "source_id", *WEATHER_FIELDS[:-1]}
    missing = sorted(required.difference(weather.columns))
    if missing:
        raise ValueError(f"Missing normalized weather columns: {', '.join(missing)}")
    if (
        not np.isfinite(maximum_time_gap_s) or maximum_time_gap_s <= 0
        or not np.isfinite(maximum_distance_km) or maximum_distance_km <= 0
    ):
        raise ValueError("Weather interpolation limits must be finite and positive")
    if fallback_density is not None and (
        not np.isfinite(fallback_density) or fallback_density <= 0
    ):
        raise ValueError("Fallback density must be finite and positive")
    if wind_height_m != 2.0:
        raise ValueError("Rider wind heights are fixed at 2 m; reference winds are provenance only")
    wind_factor = neutral_wind_height_factor(wind_height_m, wind_roughness_m)
    if weather.empty or weather["source_id"].isna().any():
        raise ValueError("Normalized weather requires nonempty source IDs")
    if "sea_level_pressure_pa" not in weather:
        weather = weather.assign(sea_level_pressure_pa=np.nan)
    coordinates = np.asarray(samples["latlng"].tolist(), dtype=float)
    if samples.empty:
        raise ValueError("Activity contains no samples")
    bearing = rider_bearing(coordinates)
    elapsed = pd.to_numeric(samples["time"], errors="raise").to_numpy(dtype=float)
    start = pd.Timestamp(start_date)
    if start.tzinfo is None or pd.isna(start) or not np.isfinite(elapsed).all():
        raise ValueError("Activity start must include a timezone and sample times must be finite")
    times = start.timestamp() + elapsed
    timestamps = pd.to_datetime(weather["timestamp"], utc=True, errors="raise")
    if timestamps.isna().any():
        raise ValueError("Weather timestamps cannot be missing")
    station_lat = pd.to_numeric(weather["latitude"], errors="raise")
    station_lon = pd.to_numeric(weather["longitude"], errors="raise")
    if (
        not np.isfinite(station_lat).all() or not np.isfinite(station_lon).all()
        or not station_lat.between(-90, 90).all()
        or not station_lon.between(-180, 180).all()
    ):
        raise ValueError("Invalid normalized weather station coordinates")
    weather = weather.assign(latitude=station_lat, longitude=station_lon)
    latitude_margin = maximum_distance_km / 110
    minimum_latitude = coordinates[:, 0].min()
    maximum_latitude = coordinates[:, 0].max()
    candidate = (
        timestamps.between(
            pd.Timestamp(times.min() - maximum_time_gap_s, unit="s", tz="UTC"),
            pd.Timestamp(times.max() + maximum_time_gap_s, unit="s", tz="UTC"))
        & weather["latitude"].between(
            minimum_latitude - latitude_margin, maximum_latitude + latitude_margin)
    )
    max_abs_latitude = max(abs(minimum_latitude), abs(maximum_latitude)) + latitude_margin
    if max_abs_latitude < 85 and np.ptp(coordinates[:, 1]) < 180:
        longitude_margin = maximum_distance_km / (110 * np.cos(np.radians(max_abs_latitude)))
        lon_min, lon_max = coordinates[:, 1].min(), coordinates[:, 1].max()
        if lon_min - longitude_margin >= -180 and lon_max + longitude_margin <= 180:
            candidate &= weather["longitude"].between(
                lon_min - longitude_margin, lon_max + longitude_margin)
    weather = weather.loc[candidate]
    stations = []
    spatial_weights = []
    source_ids = []
    for (latitude, longitude), station in weather.groupby(["latitude", "longitude"]):
        if (
            not np.isfinite(latitude) or not np.isfinite(longitude)
            or abs(latitude) > 90 or abs(longitude) > 180
        ):
            raise ValueError("Invalid normalized weather station coordinates")
        lat = np.radians(coordinates[:, 0])
        delta_lat = lat - np.radians(latitude)
        delta_lon = np.radians(coordinates[:, 1] - longitude)
        haversine = (
            np.sin(delta_lat / 2) ** 2
            + np.cos(lat) * np.cos(np.radians(latitude)) * np.sin(delta_lon / 2) ** 2
        )
        distance = 6371 * 2 * np.arcsin(np.sqrt(np.clip(haversine, 0, 1)))
        if (distance > maximum_distance_km).all() or len(station) < 2:
            continue
        station = station.sort_values("timestamp")
        source_time = pd.to_datetime(station["timestamp"], utc=True).astype("int64").to_numpy() / 1e9
        if times.max() < source_time[0] or times.min() > source_time[-1]:
            continue
        values = _interpolate_time(station, times, maximum_time_gap_s)
        left = np.searchsorted(source_time, times, side="left").clip(1, len(source_time) - 1) - 1
        right = left + 1
        values[:, WEATHER_FIELDS.index("gust_mps")] = np.where(
            np.isfinite(values[:, 0]),
            np.fmax(station["gust_mps"].to_numpy()[left], station["gust_mps"].to_numpy()[right]),
            np.nan,
        )
        # Provider hourly precipitation is the preceding hour's total.
        following = np.searchsorted(source_time, times, side="left").clip(0, len(source_time) - 1)
        values[:, WEATHER_FIELDS.index("precipitation_mm")] = np.where(
            np.isfinite(values[:, 0]), station["precipitation_mm"].to_numpy()[following], np.nan)
        weights = 1 / np.maximum(distance, 0.1) ** 2
        weights[(distance > maximum_distance_km) | ~np.isfinite(values[:, :2]).all(axis=1)] = 0
        stations.append(values)
        spatial_weights.append(weights)
        station_ids = station["source_id"].to_numpy(dtype=str)
        exact = np.searchsorted(source_time, times, side="left").clip(0, len(source_time) - 1)
        source_ids.append([
            station_ids[index] if source_time[index] == timestamp else
            ";".join(dict.fromkeys((station_ids[left_index], station_ids[right_index])))
            for index, timestamp, left_index, right_index in zip(exact, times, left, right)
        ])
    blended = np.full((len(samples), len(WEATHER_FIELDS)), np.nan)
    if stations:
        stacked = np.stack(stations)
        weights = np.stack(spatial_weights)[:, :, None]
        usable = np.isfinite(stacked) & (weights > 0)
        denominator = np.where(usable, weights, 0).sum(axis=0)
        blended = np.divide(
            np.where(usable, stacked * weights, 0).sum(axis=0), denominator,
            out=blended, where=denominator > 0,
        )
    result = samples.copy()
    for index, name in enumerate(WEATHER_FIELDS):
        result[name] = blended[:, index]
    result["reference_wind_east_mps"] = result["wind_east_mps"]
    result["reference_wind_north_mps"] = result["wind_north_mps"]
    result["reference_wind_speed_mps"] = np.hypot(
        result["wind_east_mps"], result["wind_north_mps"])
    result[["wind_east_mps", "wind_north_mps"]] *= wind_factor
    result["rider_bearing_degrees"] = bearing
    radians = np.radians(bearing)
    result["wind_tailwind_mps"] = (
        result["wind_east_mps"] * np.sin(radians)
        + result["wind_north_mps"] * np.cos(radians)
    )
    result["headwind_mps"] = -result["wind_tailwind_mps"]
    result["wind_speed_mps"] = np.hypot(result["wind_east_mps"], result["wind_north_mps"])
    result["wind_from_degrees"] = (
        np.degrees(np.arctan2(-result["wind_east_mps"], -result["wind_north_mps"])) % 360)
    result["relative_air_along_mps"] = (
        result["velocity_smooth"] - result["wind_tailwind_mps"])
    result["wind_crosswind_mps"] = (
        result["wind_east_mps"] * np.cos(radians)
        - result["wind_north_mps"] * np.sin(radians)
    )
    result["air_density_kg_m3"] = np.nan
    measured = np.isfinite(result[[
        "temperature_c", "surface_pressure_pa", "relative_humidity_percent",
    ]]).all(axis=1)
    result.loc[measured, "air_density_kg_m3"] = air_density_from_weather(
        result.loc[measured, "surface_pressure_pa"].to_numpy(),
        result.loc[measured, "temperature_c"].to_numpy(),
        result.loc[measured, "relative_humidity_percent"].to_numpy(),
    )
    result["density_source"] = np.where(measured, "surface_weather", "unavailable")
    if estimate_density:
        if "altitude" not in result:
            raise ValueError("Estimated density requires sample altitude")
        altitude = pd.to_numeric(result["altitude"], errors="raise").to_numpy(dtype=float)
        temperature = result["temperature_c"].to_numpy(dtype=float)
        humidity = result["relative_humidity_percent"].to_numpy(dtype=float)
        mslp = result["sea_level_pressure_pa"].to_numpy(dtype=float)
        eligible = (
            ~measured.to_numpy() & np.isfinite(altitude) & (altitude >= -500)
            & (altitude <= 6000) & np.isfinite(temperature) & np.isfinite(humidity)
        )
        pressure = np.where(np.isfinite(mslp), mslp, 101325.0)
        mean_kelvin = temperature + 273.15 + 0.00325 * altitude
        eligible &= mean_kelvin > 0
        estimated_pressure = pressure[eligible] * np.exp(
            -9.80665 * altitude[eligible] / (287.05 * mean_kelvin[eligible]))
        result.loc[eligible, "air_density_kg_m3"] = air_density_from_weather(
            estimated_pressure, temperature[eligible], humidity[eligible])
        result.loc[eligible, "density_source"] = np.where(
            np.isfinite(mslp[eligible]), "estimated_sea_level_pressure", "estimated_standard_pressure")
    if fallback_density is not None:
        missing_density = result["air_density_kg_m3"].isna()
        result.loc[missing_density, "air_density_kg_m3"] = fallback_density
        result.loc[missing_density, "density_source"] = "explicit_fixed_fallback"
    result["weather_source_ids"] = [
        ";".join(dict.fromkeys(
            source for index in range(len(source_ids))
            if spatial_weights[index][sample_index] > 0
            for source in source_ids[index][sample_index].split(";")
        ))
        for sample_index in range(len(samples))
    ]
    result["weather_status"] = np.where(
        np.isfinite(result[["wind_tailwind_mps", "air_density_kg_m3"]]).all(axis=1),
        "available", "unavailable",
    )
    result["weather_cohort_derived"] = np.select(
        [
            result["weather_status"].ne("available"),
            result["precipitation_mm"].isna(),
            result["precipitation_mm"].gt(0),
            result["gust_mps"].ge(10) | result["reference_wind_speed_mps"].ge(8),
            result["reference_wind_speed_mps"].lt(3),
        ],
        ["weather_unavailable", "precipitation_unknown", "wet", "strong_or_gusty", "calm"],
        default="moderate_wind",
    )
    result["wind_cohort_derived"] = np.select(
        [
            result["weather_status"].ne("available"),
            result["gust_mps"].ge(10) | result["reference_wind_speed_mps"].ge(8),
            result["reference_wind_speed_mps"].lt(3),
        ],
        ["wind_unavailable", "strong_or_gusty", "calm"],
        default="moderate_wind",
    )
    return result
