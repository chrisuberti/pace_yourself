"""Offline paired route/line-plot reports; never request remote map tiles."""

from __future__ import annotations

from html import escape
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from app.helpers import mps_to_kph, mps_to_mph
from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    preprocess_activity_grade,
    replay_recorded_power_dynamic,
    replay_recorded_power_steady_state,
)
from tools.physical_model.evaluate_activity_streams import _load_streams


def select_representatives(results: pd.DataFrame) -> list[tuple[str, pd.Series]]:
    """Select baseline improvement quartiles, plus failures/context, not best wins."""
    baseline = results.loc[results["variant"].eq("raw")]
    keys = ["cohort", "activity_id", "segment_number"]
    comparison = baseline.loc[baseline["model"].eq("dynamic")].merge(
        baseline.loc[baseline["model"].eq("steady")][keys + ["powered_speed_mae_mps"]],
        on=keys, suffixes=("", "_steady"), validate="one_to_one",
    )
    comparison["baseline_improvement"] = (
        1 - comparison["powered_speed_mae_mps"] / comparison["powered_speed_mae_mps_steady"]
    )
    selection = []
    for cohort, group in comparison.groupby("cohort"):
        ranked = group.sort_values(["baseline_improvement"] + keys, kind="stable")
        for label, quantile in (("lower-quartile", 0.25), ("median", 0.5),
                                ("upper-quartile", 0.75)):
            selection.append((
                f"{cohort}-{label}",
                ranked.iloc[round((len(ranked) - 1) * quantile)],
            ))
        candidate = results.loc[
            results["cohort"].eq(cohort) & results["variant"].eq("40m")
            & results["model"].eq("dynamic")
        ]
        failures = group.merge(
            candidate[keys + ["speed_mae_mps"]], on=keys,
            suffixes=("", "_candidate"), validate="one_to_one",
        )
        failures["regression"] = (
            failures["speed_mae_mps_candidate"] - failures["speed_mae_mps"])
        worst = failures.sort_values(
            ["regression"] + keys, ascending=[False, True, True, True]).iloc[0]
        label = "regression" if worst["regression"] > 0 else "worst-case-no-regression"
        selection.append((f"{cohort}-{label}", worst))
    for label, mask in (
        ("adverse-weather", comparison["weather_cohort"].eq("adverse")),
        ("mixed-or-unknown-surface", comparison["surface_cohort"].isin(["mixed", "unknown"])),
    ):
        subset = comparison.loc[mask].sort_values(keys)
        if not subset.empty:
            selection.append((label, subset.iloc[0]))
    return selection


def overlay_elevation(speed_axis, distance_km, elevation_m):
    """Draw the terrain behind the speed traces without sharing their vertical scale."""
    terrain = speed_axis.twinx()
    color = "#9cabb8"
    terrain.set_ylabel("Elevation (m)", color=color)
    terrain.tick_params(axis="y", colors=color)
    terrain.grid(False)
    terrain.plot(distance_km, elevation_m, color=color, linewidth=1, linestyle="--")
    if np.isfinite(elevation_m).any():
        terrain.fill_between(distance_km, np.nanmin(elevation_m), elevation_m, color=color, alpha=0.16)
    speed_axis.set_zorder(terrain.get_zorder() + 1)
    speed_axis.patch.set_visible(False)


def build_segment_figure(
    full: pd.DataFrame, member: pd.Series, optimizer: CourseOptimizer, label: str,
    *,
    include_weather: bool = False,
    wind_height_note: str | None = None,
    comparison_optimizer: CourseOptimizer | None = None,
) -> plt.Figure:
    start, end = int(member["start_index"]), int(member["end_index"])
    corrected = preprocess_activity_grade(full, window_m=40)
    chunk = full.iloc[start:end + 1].reset_index(drop=True)
    fixed = corrected.iloc[start:end + 1].reset_index(drop=True)
    fixed["grade_smooth"] = fixed["grade_corrected_percent"]
    steady, steady_summary = replay_recorded_power_steady_state(optimizer, chunk)
    dynamic, dynamic_summary = replay_recorded_power_dynamic(optimizer, chunk)
    candidate, candidate_summary = replay_recorded_power_dynamic(optimizer, fixed)
    weather_replay = None
    weather_summary = None
    comparison_replay = None
    if comparison_optimizer is not None and not include_weather:
        raise ValueError("A comparison optimizer requires weather replay")
    if include_weather:
        weather_replay, weather_summary = replay_recorded_power_dynamic(
            optimizer, fixed, use_weather=True)
        if comparison_optimizer is not None:
            comparison_replay, _ = replay_recorded_power_dynamic(
                comparison_optimizer, fixed, use_weather=True)
        matched_zero = fixed.copy()
        available = np.isfinite(
            matched_zero[["wind_tailwind_mps", "air_density_kg_m3"]]).all(axis=1)
        matched_zero["wind_tailwind_mps"] = np.where(available, 0.0, np.nan)
        matched_zero["air_density_kg_m3"] = np.where(available, 1.225, np.nan)
        candidate, candidate_summary = replay_recorded_power_dynamic(
            optimizer, matched_zero, use_weather=True)
    with plt.style.context("dark_background"):
        rows = 5 if include_weather else 4
        figure = plt.figure(figsize=(21, 14 if include_weather else 12), layout="constrained")
        figure.get_layout_engine().set(w_pad=0.15, h_pad=0.15, wspace=0.08, hspace=0.06)
        grid = figure.add_gridspec(rows, 3, width_ratios=(1.7, 1, 0.65))
        axes = [figure.add_subplot(grid[0, 0])]
        axes.extend(figure.add_subplot(grid[i, 0], sharex=axes[0]) for i in range(1, rows))
        route = figure.add_subplot(grid[:, 1])
        overview = figure.add_subplot(grid[:2, 2])
        information = figure.add_subplot(grid[2:, 2])
        information.set_axis_off()
        distance = (chunk["distance"] - chunk["distance"].iloc[0]) / 1000
        identity = "#38d9e6"
        display_speed = mps_to_mph if include_weather else mps_to_kph
        axes[0].plot(distance, display_speed(chunk["velocity_smooth"]), color="white", label="Recorded")
        for replay, name, color in (
            (steady, "Steady/raw grade", "#ffa657"),
            (dynamic, "Momentum/raw grade", "#d2a8ff"),
            (candidate, "Momentum/40 m matched" if include_weather else "Momentum/40 m grade", identity),
        ):
            axes[0].plot(distance, display_speed(replay["predicted_speed"]), label=name, color=color)
        axes[0].set_ylabel("Speed (mph)" if include_weather else "Speed (km/h)")
        if weather_replay is not None:
            axes[0].plot(
                distance, display_speed(weather_replay["predicted_speed"]),
                label="Momentum/40 m + weather", color="#6ee7a0")
        if comparison_replay is not None:
            axes[0].plot(
                distance, display_speed(comparison_replay["predicted_speed"]),
                label="Weather + temperature CdA", color="#ff82d2")
        axes[0].legend(fontsize=8, loc="upper left")
        overlay_elevation(axes[0], distance, chunk["altitude"])
        axes[1].step(distance, chunk["watts"], where="post", color="#ffd866")
        axes[1].set_ylabel("Power (W)")
        axes[2].plot(distance, chunk["grade_smooth"], color="#d2a8ff", label="Raw Strava")
        axes[2].plot(distance, fixed["grade_smooth"], color=identity, label="40 m corrected")
        axes[2].set_ylabel("Grade (%)")
        axes[2].legend(fontsize=8)
        for replay, name, color in (
            (steady, "Steady/raw", "#ffa657"), (dynamic, "Momentum/raw", "#d2a8ff"),
            (candidate, "Momentum/40 m", identity),
        ):
            errors = (replay["predicted_time"] - replay["delta_time"]).where(
                replay["evaluation_status"].eq("eligible"))
            axes[3].plot(distance, errors.cumsum(), color=color, label=name)
        axes[3].axhline(0, color="gray", linewidth=0.7)
        axes[3].set_ylabel("Cumulative error (s)\nmodeled intervals only")
        axes[3].set_xlabel("Distance along evaluated segment (km)")
        if weather_replay is not None:
            errors = (
                weather_replay["predicted_time"] - weather_replay["delta_time"]
            ).where(weather_replay["evaluation_status"].eq("eligible"))
            axes[3].plot(distance, errors.cumsum(), color="#6ee7a0")
            if comparison_replay is not None:
                errors = (
                    comparison_replay["predicted_time"] - comparison_replay["delta_time"]
                ).where(comparison_replay["evaluation_status"].eq("eligible"))
                axes[3].plot(distance, errors.cumsum(), color="#ff82d2")
            axes[3].set_xlabel("")
            axes[4].plot(distance, mps_to_mph(fixed["headwind_mps"]), color="#6ee7a0")
            axes[4].axhline(0, color="gray", linewidth=0.7)
            axes[4].set_ylabel("Headwind (mph)\nnegative = tailwind")
            axes[4].set_xlabel("Distance along evaluated segment (km)")
        for axis in axes:
            axis.grid(alpha=0.18)
        coordinates = np.asarray(full["latlng"].tolist(), dtype=float)
        lat, lon = coordinates[:, 0], coordinates[:, 1]
        # Also hide revisits to the private start/finish neighbourhoods.
        scale = np.cos(np.radians(np.mean(lat)))
        visible = np.ones(len(full), dtype=bool)
        for endpoint in (0, -1):
            separation = np.hypot(
                (lon - lon[endpoint]) * scale, lat - lat[endpoint]) * 111_320
            visible &= separation >= 300
        context_lon, context_lat = lon.copy(), lat.copy()
        context_lon[~visible], context_lat[~visible] = np.nan, np.nan
        route.plot(context_lon, context_lat, color="#727982", alpha=0.55,
                   linewidth=1, label="Activity (endpoints masked)")
        route.plot(lon[start:end + 1], lat[start:end + 1], color=identity,
                   linewidth=3, label=label)
        route.scatter(lon[start], lat[start], marker="o", s=85, color="#6ee7a0", label="Segment start")
        route.scatter(lon[end], lat[end], marker="X", s=85, color="#ff6b6b", label="Segment finish")
        for index in np.linspace(start, end - 1, 5).astype(int):
            following = min(index + max(1, (end - start) // 20), end)
            route.annotate("", xy=(lon[following], lat[following]),
                           xytext=(lon[index], lat[index]),
                           arrowprops={"arrowstyle": "->", "color": "white", "lw": 1.6})
        longitude_margin = max(np.ptp(lon[start:end + 1]) * 0.25, 0.003 / max(scale, 0.01))
        latitude_margin = max(np.ptp(lat[start:end + 1]) * 0.25, 0.003)
        if include_weather:
            indices = np.unique(np.linspace(0, len(chunk) - 1, 5).astype(int)[1:-1])
            east = chunk["wind_east_mps"].to_numpy(dtype=float)[indices]
            north = chunk["wind_north_mps"].to_numpy(dtype=float)[indices]
            speed = np.hypot(east, north)
            valid = np.isfinite(speed) & (speed >= 0.2)
            if valid.any():
                length = 0.14 * min(
                    (np.ptp(lon[start:end + 1]) + 2 * longitude_margin) * max(scale, 0.01),
                    np.ptp(lat[start:end + 1]) + 2 * latitude_margin,
                )
                route.quiver(
                    lon[start:end + 1][indices[valid]], lat[start:end + 1][indices[valid]],
                    length * east[valid] / speed[valid] / max(scale, 0.01),
                    length * north[valid] / speed[valid],
                    angles="xy", scale_units="xy", scale=1, pivot="mid",
                    color="#ffba67", width=0.006, zorder=5,
                    label="Wind flow (direction only)",
                )
        route.annotate("N", xy=(0.93, 0.96), xytext=(0.93, 0.88),
                       xycoords="axes fraction", ha="center",
                       arrowprops={"arrowstyle": "->", "color": "white"})
        route.set_aspect(1 / max(scale, 0.01))
        route.set_xlabel("Longitude")
        route.set_ylabel("Latitude")
        route.ticklabel_format(useOffset=False, style="plain")
        route.set_title("Evaluated segment", pad=14)
        overview.plot(context_lon, context_lat, color="#727982", linewidth=0.6)
        overview.plot(lon[start:end + 1], lat[start:end + 1], color=identity, linewidth=2)
        overview.set_aspect(1 / max(scale, 0.01))
        overview.set_title("Full activity context", fontsize=10, pad=14)
        overview.set_xticks([])
        overview.set_yticks([])
        information.legend(*route.get_legend_handles_labels(), fontsize=9,
                           loc="lower left", frameon=False)
        route.set_xlim(lon[start:end + 1].min() - longitude_margin,
                       lon[start:end + 1].max() + longitude_margin)
        route.set_ylim(lat[start:end + 1].min() - latitude_margin,
                       lat[start:end + 1].max() + latitude_margin)
        coverages = "/".join(
            f"{100 * summary['distance_coverage']:.1f}%"
            for summary in (steady_summary, dynamic_summary, candidate_summary))
        weather_note = ""
        if weather_summary is not None:
            weather_note = (
                f"Weather coverage: {100 * weather_summary['distance_coverage']:.1f}%\n"
                f"White arrows: rider\nAmber: wind flow (>= {mps_to_mph(0.2):.2f} mph)\n"
                f"{wind_height_note or 'Station/grid wind'}; no shelter model\n\n"
            )
        figure.suptitle(
            f"{label} | activity {int(member['activity_id'])}, segment {int(member['segment_number'])}",
            fontsize=14,
        )
        information.text(
            0, 0.98,
            f"Weather: {member['weather_cohort']}\nSurface: {member['surface_cohort']}\n\n"
            "Distance coverage\nsteady / momentum / 40 m:\n"
            f"{coverages}\n\n"
            f"{weather_note}"
            "Offline GPS traces\nNo basemap or tile requests\n\n"
            f"{'Braking and surface' if include_weather else 'Wind, braking and surface'}\n"
            "resistance are unmodeled.\n\n"
            "PRIVATE LOCAL RESEARCH\nExact segment GPS; do not share.",
            transform=information.transAxes, va="top", fontsize=10, linespacing=1.5,
        )
    return figure


def write_report(
    results: pd.DataFrame, archive: pd.DataFrame, optimizer: CourseOptimizer,
    output: Path,
) -> None:
    images = []
    for label, member in select_representatives(results):
        activity = archive.loc[int(member["activity_id"])]
        full = build_activity_stream_frame(_load_streams(Path(activity["raw_stream_path"])))
        figure = build_segment_figure(full, member, optimizer, label)
        filename = f"{label}.png"
        figure.savefig(output / filename, dpi=110)
        plt.close(figure)
        images.append(
            f"<h2>{escape(label)}</h2><img alt='{escape(label)}' src='{filename}'>")
    summary = pd.read_csv(output / "stratified_metrics.csv")
    comparisons = pd.read_csv(output / "window_comparisons.csv")
    candidate_gates = comparisons.loc[comparisons["variant"].eq("40m")]
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "img-src 'self' data:; style-src 'unsafe-inline'\">"
        "<title>Local grade-quality evaluation</title><style>"
        "body{background:#12161c;color:#eee;font:15px sans-serif;margin:2em}"
        "img{width:100%;max-width:1800px}td,th{padding:5px;border:1px solid #555}"
        "details{overflow-x:auto}"
        "</style></head><body><h1>Local grade-quality evaluation</h1>"
        "<p>PRIVATE: contains exact segment GPS. Do not publish or share.</p>"
        f"<p><strong>40 m candidate: {int(candidate_gates['passes_non_regression'].sum())}"
        f"/{len(candidate_gates)} development strata pass the declared non-regression gates."
        "</strong> Passing these gates is not evidence that residual course-time bias "
        "is solved, nor permission to adopt universal defaults.</p>"
        f"<p>Development cohort: {results.groupby('cohort')['segment_number'].count().div(10).to_dict()}. "
        "Holdout remains unopened. No parameter fitting or production-default changes.</p>"
        "<p>Selection: baseline powered-sample momentum-vs-steady speed-MAE improvement ranks nearest "
        "25/50/75 percentiles in each cohort, worst 40 m regression (or worst case), "
        "plus first adverse-weather and mixed/unknown-surface segments by stable keys. "
        "Repeated selections are intentional, not independent evidence.</p>"
        "<p>All windows: 20/40/75/100 m; representative candidate fixed at 40 m before "
        "evaluation. Model: mass 88.5 kg, CdA 0.32, Crr 0.004, rotational mass 1.5 kg, "
        "integration step 0.25 s; zero wind, existing altitude-density behavior. "
        "Metrics average segments within each activity, then weight activities equally "
        "within weather/surface/split strata. Coverage and failures are explicit; "
        "lower error with lower coverage is not evidence of improvement.</p>"
        "<p>Predeclared non-regression gates: speed MAE may increase by at most "
        "max(2%, 0.02 m/s); absolute time error by at most 0.5 percentage points; "
        "distance coverage may fall by at most 0.5 percentage points; failures "
        "must not increase. Sensor-stress improvement additionally requires lower "
        "speed MAE. All gates are per split/weather/surface stratum. A failure is "
        "retained, not hidden by selecting a different window.</p>"
        "<p>Confounders: wind/weather and surface are manual or unknown, GPS grouping "
        "is heuristic unless reviewed, and only one rider is represented. Unknown/mixed "
        "surfaces and adverse weather cannot establish universal paved defaults. "
        "Maps are offline GPS traces with no external tile provider; full-route "
        "start/finish neighbourhoods are masked, but evaluated segments remain exact.</p>"
        + "".join(images)
        + "<details><summary>Technical tables: window gates and activity-weighted metrics</summary>"
        + "<h2>Window comparisons and non-regression gates</h2>"
        + comparisons.to_html(index=False, float_format=lambda x: f"{x:.3f}")
        + "<h2>Activity-weighted stratified metrics</h2>"
        + summary.to_html(index=False, float_format=lambda x: f"{x:.3f}")
        + "</details></body></html>"
    )
    (output / "index.html").write_text(html)
