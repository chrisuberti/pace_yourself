"""Typed contracts exposed by the Pace Yourself API."""
from __future__ import annotations

from typing import Literal
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.rider import Rider


BikeType = Literal["Road", "TT", "Gravel", "MTB"]


class CourseSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    location: str
    description: str
    distance_m: float = Field(gt=0, allow_inf_nan=False)
    elevation_gain_m: float = Field(ge=0, allow_inf_nan=False)
    elevation_source: str
    source_url: str
    research_url: str
    is_virtual: bool


class CoursePoint(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)
    distance_m: float = Field(ge=0, allow_inf_nan=False)
    elevation_m: float = Field(allow_inf_nan=False)
    gradient_pct: float = Field(allow_inf_nan=False)


class CourseDetail(CourseSummary):
    point_count: int = Field(ge=2)
    elevation_min_m: float = Field(allow_inf_nan=False)
    elevation_max_m: float = Field(allow_inf_nan=False)
    is_loop: bool
    points: list[CoursePoint] = Field(min_length=2, max_length=50_000)

    @model_validator(mode="after")
    def validate_geometry(self):
        if self.point_count != len(self.points):
            raise ValueError("Course point count does not match its geometry.")
        if self.elevation_min_m > self.elevation_max_m:
            raise ValueError("Course elevation minimum exceeds its maximum.")
        distances = [point.distance_m for point in self.points]
        if distances[0] != 0 or any(
            current < previous
            for previous, current in zip(distances, distances[1:])
        ):
            raise ValueError("Course geometry must be ordered from distance zero.")
        if distances[-1] < 2 or abs(distances[-1] - self.distance_m) > 1:
            raise ValueError("Course distance does not agree with its geometry.")
        return self


StarterCourseSummary = CourseSummary
StarterCourseDetail = CourseDetail


class CourseUploadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    csv: str = Field(min_length=1, max_length=5_000_000)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Course name is required.")
        return normalized

class ManualRiderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    height_m: float = Field(ge=1.4, le=2.2)
    weight_kg: float = Field(ge=35, le=160)
    bike_type: BikeType
    bike_mass_kg: float = Field(ge=4, le=30)
    position: str
    crr: float = Field(ge=0.0005, le=0.03)
    critical_power_w: float = Field(ge=100, le=500)
    w_prime_j: float = Field(ge=1000, le=100000)

    @field_validator("position")
    @classmethod
    def normalize_position(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Position is required.")
        return normalized

    @model_validator(mode="after")
    def validate_position_for_bike(self):
        valid_positions = Rider.BIKE_TYPE_CDA.get(self.bike_type, {})
        if self.position not in valid_positions:
            raise ValueError(
                f"{self.position} is not valid for {self.bike_type}; "
                f"choose one of: {', '.join(valid_positions)}."
            )
        return self


class ManualRiderPreview(BaseModel):
    height_m: float
    weight_kg: float
    bike_type: BikeType
    bike_mass_kg: float
    system_mass_kg: float
    position: str
    crr: float
    cda_m2: float
    critical_power_w: float
    w_prime_j: float
    watts_per_kg: float


class SessionResponse(BaseModel):
    authenticated: bool = False
    capabilities: dict[str, bool]


class SegmentationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Literal["terrain", "equal", "clustering"] = "terrain"
    flat_threshold: float = Field(default=2.0, gt=0, lt=15)
    steep_threshold: float = Field(default=6.0, gt=0, lt=30)
    min_segment_distance_m: float = Field(default=200, ge=0, le=2000)
    n_segments: int = Field(default=8, ge=2, le=30)
    max_clusters: int = Field(default=4, ge=2, le=8)
    gradient_weight: float = Field(default=0.8, ge=0, le=1)
    bearing_weight: float = Field(default=0.2, ge=0, le=1)
    smoothing_distance_m: float = Field(default=150, ge=0, le=1000)
    gradient_clip: float = Field(default=12, gt=0, le=30)

    @model_validator(mode="after")
    def validate_weights(self):
        if (
            self.method == "terrain"
            and self.steep_threshold <= self.flat_threshold
        ):
            raise ValueError("Steep threshold must exceed the flat threshold.")
        if (
            self.method == "clustering"
            and abs(self.gradient_weight + self.bearing_weight - 1) > 0.001
        ):
            raise ValueError("Gradient and bearing weights must sum to 1.")
        return self


class CourseSegmentationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course: CourseDetail
    segmentation: SegmentationInput = Field(default_factory=SegmentationInput)


class SegmentSummary(BaseModel):
    sequence: int
    segment_id: int | None = None
    occurrence: int | None = None
    terrain: str
    start_m: float
    end_m: float
    distance_m: float
    gradient_pct: float
    elevation_m: float | None = None


class SegmentationSummary(BaseModel):
    method: Literal["terrain", "equal", "clustering"]
    params: dict
    segment_count: int
    occurrence_count: int
    point_segment_ids: list[int]
    segments: list[SegmentSummary]


class OptimizationJobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_slug: str | None = Field(default=None, min_length=1, max_length=120)
    course: CourseDetail | None = None
    rider: ManualRiderInput
    segmentation: SegmentationInput = Field(default_factory=SegmentationInput)

    @model_validator(mode="after")
    def validate_course_source(self):
        if (self.course is None) == (self.course_slug is None):
            raise ValueError("Provide exactly one course detail or starter course slug.")
        return self


class StrategySummary(BaseModel):
    power_w: float | None = None
    average_power_w: float
    elapsed_seconds: float
    total_work_j: float


class ResultMoment(BaseModel):
    number: int
    label: str
    band: str
    start_m: float
    end_m: float
    power_w: float
    grade_pct: float
    advice: str
    start_index: int
    stop_index: int


class ResultPoint(BaseModel):
    distance_m: float
    elevation_m: float
    gradient_pct: float
    power_w: float
    speed_kmh: float
    w_remaining_j: float
    cumulative_time_s: float


class TimeComparisonPoint(BaseModel):
    distance_m: float
    constant_cumulative_time_s: float
    variable_cumulative_time_s: float
    variable_ahead_s: float


class RacePlanResult(BaseModel):
    result_id: str
    input_fingerprint: str
    course: CourseSummary
    course_points: list[CoursePoint]
    rider: ManualRiderPreview
    segmentation: SegmentationSummary
    recommended_strategy: Literal["constant", "variable"]
    headline: str
    comparison: str
    constant: StrategySummary
    variable: StrategySummary
    moments: list[ResultMoment]
    recommended_points: list[ResultPoint]
    time_comparison_points: list[TimeComparisonPoint] = Field(default_factory=list)


class OptimizationJob(BaseModel):
    job_id: str
    input_fingerprint: str
    status: Literal["queued", "running", "succeeded", "failed"]
    stage: str
    submitted_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    progress_available: Literal[False] = False
    result: RacePlanResult | None = None
    error: str | None = None
