"""Application services used by FastAPI without Streamlit dependencies."""
from __future__ import annotations

from functools import lru_cache
from io import StringIO
import math
from uuid import uuid4

import numpy as np
import pandas as pd

from app.course import classify_gradient_band, BAND_LABELS
from app.api.schemas import (
    CourseDetail,
    CourseSummary,
    CourseUploadInput,
    ManualRiderInput,
    ManualRiderPreview,
    OptimizationJobInput,
    RacePlanResult,
    ResultMoment,
    ResultPoint,
    SegmentationInput,
    SegmentationSummary,
    TimeComparisonPoint,
    StrategySummary,
)
from app.course import Course
from app.optimization import (
    CourseOptimizer,
    W_PRIME_BUDGET_CEILING,
    create_course_segments_from_course,
)
from app.rider import Rider
from app.starter_courses import (
    STARTER_COURSES,
    build_starter_course_frame,
    get_starter_course,
)


def starter_course_catalog() -> list[CourseSummary]:
    return [
        _course_summary(starter_course_detail(starter.slug))
        for starter in STARTER_COURSES
    ]


def _course_summary(detail: CourseDetail) -> CourseSummary:
    return CourseSummary.model_validate(
        detail.model_dump(include=set(CourseSummary.model_fields)),
    )


@lru_cache(maxsize=len(STARTER_COURSES))
def starter_course_detail(slug: str) -> CourseDetail:
    starter = get_starter_course(slug)
    course = Course(build_starter_course_frame(slug))
    frame = course.df
    required = ('lat', 'lon', 'cumulative_distance', 'altitude', 'gradient')
    if not set(required).issubset(frame.columns):
        raise RuntimeError(f"Processed starter course {slug} is missing required columns.")
    points = frame.loc[:, list(required)].replace([np.inf, -np.inf], np.nan)
    if points.isna().any().any():
        raise RuntimeError(f"Processed starter course {slug} contains non-finite values.")

    return _course_detail(
        course,
        slug=starter.slug,
        name=starter.name,
        location=starter.location,
        description=starter.description,
        elevation_source=starter.elevation_source,
        source_url=starter.segment_url,
        research_url=starter.research_url,
        is_virtual=starter.is_virtual,
        elevation_gain_m=starter.elevation_gain_m,
    )


def course_detail_from_csv(upload: CourseUploadInput) -> CourseDetail:
    if len(upload.csv.encode("utf-8")) > 5_000_000:
        raise ValueError("CSV file is too large. Choose a file under 5 MB.")
    try:
        frame = pd.read_csv(StringIO(upload.csv))
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeError) as error:
        raise ValueError(
            "Could not read this CSV. Check that it is a valid comma-separated file."
        ) from error
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    if frame.columns.duplicated().any():
        raise ValueError("CSV column names must be unique.")
    frame = frame.rename(columns={
        "latitude": "lat",
        "longitude": "lon",
        "ele": "altitude",
        "elevation": "altitude",
    })
    required = {"lat", "lon", "altitude"}
    if not required.issubset(frame.columns):
        raise ValueError(
            "CSV must include latitude and longitude columns (`lat`, `lon`) "
            "and an elevation column (`altitude` or `ele`)."
        )
    if len(frame) < 2:
        raise ValueError("CSV must contain at least two course points.")
    if len(frame) > 50_000:
        raise ValueError("CSV has too many points. Limit the route to 50,000 rows.")

    frame = frame.loc[:, ["lat", "lon", "altitude"]].copy()
    for column in ("lat", "lon", "altitude"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    values = frame.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(
            "CSV latitude, longitude, and elevation values must all be numeric."
        )
    if (
        not frame["lat"].between(-90, 90).all()
        or not frame["lon"].between(-180, 180).all()
    ):
        raise ValueError("CSV latitude must be -90 to 90 and longitude -180 to 180.")
    try:
        course = Course(frame)
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Could not process this course CSV: {error}") from error
    slug = f"upload-{uuid4().hex}"
    return _course_detail(
        course,
        slug=slug,
        name=upload.name,
        location="Guest upload",
        description="Session-only course imported from CSV.",
        elevation_source="uploaded CSV",
        source_url="",
        research_url="",
        is_virtual=False,
    )


def _course_detail(
    course: Course,
    *,
    slug: str,
    name: str,
    location: str,
    description: str,
    elevation_source: str,
    source_url: str,
    research_url: str,
    is_virtual: bool,
    elevation_gain_m: float | None = None,
) -> CourseDetail:
    points = course.df.loc[
        :, ["lat", "lon", "cumulative_distance", "altitude", "gradient"]
    ].replace([np.inf, -np.inf], np.nan)
    if points.isna().any().any():
        raise ValueError("Course geometry contains non-finite values.")
    first = points.iloc[0]
    last = points.iloc[-1]
    start_to_finish_m = _gps_distance_m(
        float(first["lat"]), float(first["lon"]),
        float(last["lat"]), float(last["lon"]),
    )
    return CourseDetail(
        slug=slug,
        name=name,
        location=location,
        description=description,
        distance_m=float(last["cumulative_distance"]),
        elevation_gain_m=(
            float(course.df["height_gain"].sum())
            if elevation_gain_m is None else elevation_gain_m
        ),
        elevation_source=elevation_source,
        source_url=source_url,
        research_url=research_url,
        is_virtual=is_virtual,
        point_count=len(points),
        elevation_min_m=float(points["altitude"].min()),
        elevation_max_m=float(points["altitude"].max()),
        is_loop=start_to_finish_m < 75,
        points=[
            {
                "lat": float(row.lat),
                "lon": float(row.lon),
                "distance_m": float(row.cumulative_distance),
                "elevation_m": float(row.altitude),
                "gradient_pct": float(row.gradient),
            }
            for row in points.itertuples(index=False)
        ],
    )


def manual_rider_preview(rider: ManualRiderInput) -> ManualRiderPreview:
    base_cda = Rider.BIKE_TYPE_CDA[rider.bike_type][rider.position]
    cda = round(base_cda * rider.height_m / 1.75, 3)
    system_mass = rider.weight_kg + rider.bike_mass_kg
    return ManualRiderPreview(
        **rider.model_dump(),
        system_mass_kg=system_mass,
        cda_m2=cda,
        watts_per_kg=rider.critical_power_w / rider.weight_kg,
    )


def segmentation_preview(
    course_source: str | CourseDetail, segmentation: SegmentationInput,
) -> SegmentationSummary:
    course, method = _build_segmented_course(course_source, segmentation)
    return _serialize_segmentation(course, method, segmentation)


def run_optimization(
    request: OptimizationJobInput,
    update_stage,
) -> RacePlanResult:
    course_source: str | CourseDetail = (
        request.course
        if request.course is not None
        else request.course_slug
    )
    course, method = _build_segmented_course(course_source, request.segmentation)
    segmentation = _serialize_segmentation(course, method, request.segmentation)
    rider = manual_rider_preview(request.rider)
    update_stage("optimizing constant power")
    optimizer = CourseOptimizer(
        critical_power=rider.critical_power_w,
        w_prime=rider.w_prime_j,
        mass=rider.system_mass_kg,
        cda=rider.cda_m2,
        crr=rider.crr,
    )
    canonical_segments = create_course_segments_from_course(course)
    constant_power, _, constant_segments = optimizer.optimize_constant_power(
        canonical_segments,
        target_w_utilization=W_PRIME_BUDGET_CEILING,
    )
    constant_points, constant_time, _ = optimizer.simulate_course_detailed(
        course=course,
        course_segments=constant_segments,
        power_strategy=constant_power,
    )

    update_stage("optimizing terrain-aware pacing")
    variable_segments, _, _ = optimizer.optimize_variable_pacing(
        canonical_segments,
        target_w_utilization=W_PRIME_BUDGET_CEILING,
        baseline_power=constant_power,
    )
    if 'segment_id' in variable_segments.columns:
        power_strategy = (
            variable_segments.groupby('segment_id')['target_power'].first().to_dict()
        )
    else:
        power_strategy = {
            index: float(power)
            for index, power in enumerate(variable_segments['target_power'])
        }
    variable_points, variable_time, _ = optimizer.simulate_course_detailed(
        course=course,
        course_segments=variable_segments,
        power_strategy=power_strategy,
    )

    update_stage("building rider explanation")
    recommended = 'variable' if variable_time < constant_time - 0.5 else 'constant'
    recommended_points = (
        variable_points if recommended == 'variable' else constant_points
    )
    moments = _build_result_moments(recommended_points, rider)
    result_id = str(uuid4())
    comparison, headline = _comparison(
        recommended, constant_time, variable_time, constant_power, moments,
    )
    detail = (
        request.course
        if request.course is not None
        else starter_course_detail(request.course_slug)
    )
    return RacePlanResult(
        result_id=result_id,
        input_fingerprint="supplied-by-job",
        course=_course_summary(detail),
        course_points=detail.points,
        rider=rider,
        segmentation=segmentation,
        recommended_strategy=recommended,
        headline=headline,
        comparison=comparison,
        constant=_strategy_summary(
            constant_points, constant_time, constant_power,
        ),
        variable=_strategy_summary(
            variable_points, variable_time,
        ),
        moments=moments,
        recommended_points=_result_points(recommended_points),
        time_comparison_points=_time_comparison_points(
            constant_points, variable_points,
        ),
    )


def _build_segmented_course(
    course_source: str | CourseDetail, segmentation: SegmentationInput,
) -> tuple[Course, str]:
    if isinstance(course_source, str):
        get_starter_course(course_source)
        course = Course(build_starter_course_frame(course_source))
    else:
        course = Course(pd.DataFrame([
            {
                "lat": point.lat,
                "lon": point.lon,
                "altitude": point.elevation_m,
            }
            for point in course_source.points
        ]))
    if segmentation.method == "terrain":
        course.gradient_band_segmentation(
            flat_threshold=segmentation.flat_threshold,
            steep_threshold=segmentation.steep_threshold,
            min_segment_distance=segmentation.min_segment_distance_m,
        )
        course.enable_enhanced_segmentation()
        method = "terrain"
    elif segmentation.method == "equal":
        course.equal_segmentation(segmentation.n_segments)
        method = "equal"
    else:
        course.auto_segmentation(
            max_clusters=segmentation.max_clusters,
            gradient_weight=segmentation.gradient_weight,
            bearing_weight=segmentation.bearing_weight,
            smoothing_distance=segmentation.smoothing_distance_m,
            min_segment_distance=segmentation.min_segment_distance_m,
            gradient_clip=segmentation.gradient_clip,
        )
        course.enable_enhanced_segmentation()
        method = "clustering"
    return course, method


def _serialize_segmentation(
    course: Course, method: str, input_: SegmentationInput,
) -> SegmentationSummary:
    segments = course.course_segments.sort_values(
        'segment_sequence' if 'segment_sequence' in course.course_segments else 'segment'
    ).reset_index(drop=True)
    summaries = []
    for sequence, row in segments.iterrows():
        distance_km = float(row.get('distance_sum', row.get('distance', 0)))
        distance_m = distance_km * 1000
        if 'end_distance' in row:
            end_m = float(row['end_distance'] * 1000)
            start_m = (
                0.0
                if sequence == 0
                else float(summaries[-1]['end_m'])
            )
        else:
            start_m = float(
                segments['distance_sum'].iloc[:sequence].sum() * 1000
            )
            end_m = start_m + distance_m
        gradient_pct = float(row.get('gradient_mean', row.get('gradient', 0)))
        segment_id = (
            int(row['segment_id']) if 'segment_id' in row
            else int(row['segment']) if 'segment' in row
            else int(sequence + 1)
        )
        terrain_value = row.get('terrain')
        terrain = str(terrain_value) if pd.notna(terrain_value) else ''
        if not terrain:
            assigned = (
                course.df.loc[
                    course.df['segment'].astype(int).eq(segment_id),
                    'segment_terrain',
                ]
                if 'segment_terrain' in course.df.columns
                and 'segment' in course.df.columns
                else pd.Series(dtype=str)
            )
            terrain = (
                str(assigned.iloc[0])
                if not assigned.empty
                else classify_gradient_band(gradient_pct)
            )
        summaries.append({
            'sequence': int(sequence + 1),
            'segment_id': segment_id,
            'occurrence': int(row['segment_occurrence']) if 'segment_occurrence' in row else None,
            'terrain': terrain,
            'start_m': start_m,
            'end_m': end_m,
            'distance_m': end_m - start_m,
            'gradient_pct': gradient_pct,
            'elevation_m': (
                float(row.get('altitude_mean', row.get('altitude')))
                if pd.notna(row.get('altitude_mean', row.get('altitude'))) else None
            ),
        })
    point_segments = (
        course.df['segment'].fillna(0).astype(int).tolist()
        if 'segment' in course.df else [0] * len(course.df)
    )
    params = input_.model_dump(exclude_none=True)
    return SegmentationSummary(
        method=method,
        params=params,
        segment_count=int(segments['segment_id'].nunique())
        if 'segment_id' in segments else len(summaries),
        occurrence_count=len(summaries),
        point_segment_ids=point_segments,
        segments=summaries,
    )


def _strategy_summary(
    points: pd.DataFrame, elapsed_seconds: float, power: float | None = None,
) -> StrategySummary:
    return StrategySummary(
        power_w=float(power) if power is not None else None,
        average_power_w=float(np.average(
            points['power'], weights=points['time'],
        )),
        elapsed_seconds=float(elapsed_seconds),
        total_work_j=float((points['power'] * points['time']).sum()),
    )


def _build_result_moments(
    points: pd.DataFrame, rider: ManualRiderPreview,
) -> list[ResultMoment]:
    changes = points['power'].diff().abs().gt(0.5)
    if 'segment_index' in points:
        changes |= points['segment_index'].ne(points['segment_index'].shift())
    starts = [0, *(np.flatnonzero(changes.to_numpy()[1:]) + 1).tolist()]
    distance = points['cumulative_distance'].to_numpy(dtype=float)
    runs = []
    for start, stop in zip(starts, [*starts[1:], len(points)]):
        start_m = float(distance[start - 1]) if start else 0.0
        end_m = float(distance[stop - 1])
        if end_m <= start_m:
            continue
        weights = np.diff(np.r_[start_m, distance[start:stop]])
        power = float(np.average(points['power'].iloc[start:stop], weights=weights))
        grade_pct = float(np.average(
            points['gradient'].iloc[start:stop], weights=weights,
        ) * 100)
        band = classify_gradient_band(grade_pct)
        delta = power - rider.critical_power_w
        if abs(delta) <= 0.5:
            advice = "Hold close to critical power through this section."
        elif delta > 0:
            advice = (
                f"Ride {delta:.0f} W above CP here, then ease over the transition."
            )
        else:
            before = (
                float(points['w_remaining'].iloc[start - 1])
                if start and 'w_remaining' in points
                else float(rider.w_prime_j)
            )
            after = float(points['w_remaining'].iloc[stop - 1])
            if 'w_remaining' in points and after > before + 1:
                advice = (
                    f"Ease {abs(delta):.0f} W below CP; the simulation recovers "
                    f"{(after - before) / 1000:.1f} kJ here."
                )
            else:
                advice = f"Settle {abs(delta):.0f} W below CP and avoid surging."
        runs.append(ResultMoment(
            number=0,
            label=f"{BAND_LABELS.get(band, band)} at {start_m / 1000:.1f}-"
                  f"{end_m / 1000:.1f} km",
            band=band,
            start_m=start_m,
            end_m=end_m,
            power_w=power,
            grade_pct=grade_pct,
            advice=advice,
            start_index=start,
            stop_index=stop,
        ))
    representatives = {}
    for run in runs:
        family = 'climb' if 'climb' in run.band else 'descent' if 'descent' in run.band else 'flat'
        current = representatives.get(family)
        if current is None or (run.end_m - run.start_m) > (current.end_m - current.start_m):
            representatives[family] = run
    selected = sorted(
        sorted(
            representatives.values(),
            key=lambda run: run.end_m - run.start_m,
            reverse=True,
        )[:3],
        key=lambda run: run.start_m,
    )
    return [
        run.model_copy(update={"number": number})
        for number, run in enumerate(selected, 1)
    ]


def _comparison(
    recommended: str, constant_time: float, variable_time: float,
    constant_power: float, moments: list[ResultMoment],
) -> tuple[str, str]:
    delta = constant_time - variable_time
    if abs(delta) < 0.5:
        return (
            f"Both plans finish within 1 second of each other "
            f"({variable_time / 60:.1f} min).",
            "Keep the plan simple.",
        )
    if recommended == "variable":
        return (
            f"Terrain-aware pacing is modeled {delta:.1f} seconds faster than "
            f"the constant-power baseline.",
            (
                "Use this plan to spend the extra effort on the climbs."
                if any(moment.grade_pct > 2 and moment.power_w > constant_power
                       for moment in moments)
                else "Use the terrain-aware plan."
            ),
        )
    return (
        f"Terrain-aware pacing is {abs(delta):.1f} seconds slower here. "
        "The constant-power plan is the faster detailed simulation.",
        f"Hold a steady {constant_power:.0f} W.",
    )


def _result_points(points: pd.DataFrame) -> list[ResultPoint]:
    required = {
        'speed_kmh': 0.0,
        'w_remaining': 0.0,
        'cumulative_time': 0.0,
        'altitude': 0.0,
    }
    return [
        ResultPoint(
            distance_m=float(row.cumulative_distance),
            elevation_m=float(row.altitude) if 'altitude' in row._fields else 0,
            gradient_pct=float(row.gradient) * 100,
            power_w=float(row.power),
            speed_kmh=float(row.speed_kmh),
            w_remaining_j=float(row.w_remaining),
            cumulative_time_s=float(row.cumulative_time),
        )
        for row in points.fillna(required).itertuples(index=False)
    ]


def _time_comparison_points(
    constant_points: pd.DataFrame,
    variable_points: pd.DataFrame,
) -> list[TimeComparisonPoint]:
    """Align both detailed simulations by course distance.

    Positive `variable_ahead_s` means variable pacing has taken less elapsed
    time at that location than the constant-power plan.
    """
    constant_distance = np.asarray(
        constant_points['cumulative_distance'], dtype=float,
    )
    constant_time = np.asarray(
        constant_points['cumulative_time'], dtype=float,
    )
    variable_distance = np.asarray(
        variable_points['cumulative_distance'], dtype=float,
    )
    variable_time = np.asarray(
        variable_points['cumulative_time'], dtype=float,
    )
    if (
        len(constant_distance) == 0
        or len(variable_distance) == 0
        or not np.isfinite([*constant_distance, *constant_time,
                            *variable_distance, *variable_time]).all()
    ):
        raise ValueError("Detailed comparison times must be finite.")
    if np.any(np.diff(constant_distance) < 0) or np.any(np.diff(variable_distance) < 0):
        raise ValueError("Detailed comparison distance must be monotonic.")

    if constant_distance[0] > 0:
        constant_distance = np.r_[0.0, constant_distance]
        constant_time = np.r_[0.0, constant_time]
    if variable_distance[0] > 0:
        variable_distance = np.r_[0.0, variable_distance]
        variable_time = np.r_[0.0, variable_time]
    variable_time_aligned = np.interp(
        constant_distance,
        variable_distance,
        variable_time,
    )
    comparison = []
    for distance_m, constant_s, variable_s in zip(
        constant_distance, constant_time, variable_time_aligned,
    ):
        comparison.append(TimeComparisonPoint(
            distance_m=float(distance_m),
            constant_cumulative_time_s=float(constant_s),
            variable_cumulative_time_s=float(variable_s),
            variable_ahead_s=float(constant_s - variable_s),
        ))
    return comparison


def _gps_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    mean_latitude_rad = math.radians((lat1 + lat2) / 2)
    delta_lat_m = (lat2 - lat1) * 111_139
    delta_lon_m = (lon2 - lon1) * 111_139 * math.cos(mean_latitude_rad)
    return math.hypot(delta_lat_m, delta_lon_m)
