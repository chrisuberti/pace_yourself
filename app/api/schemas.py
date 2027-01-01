"""Typed contracts exposed by the Pace Yourself API."""
from __future__ import annotations

from typing import Literal
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.rider import Rider


BikeType = Literal["Road", "TT", "Gravel", "MTB"]


class StarterCourseSummary(BaseModel):
    slug: str
    name: str
    location: str
    description: str
    distance_m: float
    elevation_gain_m: float
    elevation_source: str
    source_url: str
    research_url: str
    is_virtual: bool


class CoursePoint(BaseModel):
    lat: float
    lon: float
    distance_m: float = Field(ge=0)
    elevation_m: float
    gradient_pct: float


class StarterCourseDetail(StarterCourseSummary):
    point_count: int
    elevation_min_m: float
    elevation_max_m: float
    is_loop: bool
    points: list[CoursePoint]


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


RiderType = Literal["time_trialist", "sprinter", "all_rounder"]
PowerProfileSource = Literal["direct", "rider_type", "best_efforts"]


class PowerProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: PowerProfileSource
    critical_power_w: float | None = Field(default=None, ge=100, le=500)
    w_prime_j: float | None = Field(default=None, ge=1000, le=100000)
    rider_type: RiderType | None = None
    best_efforts: dict[int, float] | None = None

    @model_validator(mode="after")
    def validate_source_fields(self):
        if self.source == "direct":
            if self.critical_power_w is None or self.w_prime_j is None:
                raise ValueError(
                    "Direct entry requires critical_power_w and w_prime_j."
                )
        elif self.source == "rider_type":
            if self.rider_type is None or self.critical_power_w is None:
                raise ValueError(
                    "Rider Type estimation requires rider_type and "
                    "critical_power_w."
                )
        elif self.source == "best_efforts":
            if not self.best_efforts:
                raise ValueError("Best-effort fitting requires best_efforts.")
            if len(self.best_efforts) > 24:
                raise ValueError("Provide at most 24 best efforts.")
            for duration, power in self.best_efforts.items():
                if not 10 <= duration <= 14400:
                    raise ValueError(
                        "Best-effort durations must be between 10 seconds "
                        "and 4 hours."
                    )
                if not 0 < power <= 2000:
                    raise ValueError(
                        "Best-effort power must be between 1 and 2000 W."
                    )
        return self


class PowerDurationPoint(BaseModel):
    duration_s: float
    power_w: float


class PowerProfilePreview(BaseModel):
    source: PowerProfileSource
    critical_power_w: float
    w_prime_j: float
    efforts: list[PowerDurationPoint]
    curve: list[PowerDurationPoint]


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

    course_slug: str = Field(min_length=1, max_length=120)
    rider: ManualRiderInput
    segmentation: SegmentationInput = Field(default_factory=SegmentationInput)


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
    course: StarterCourseSummary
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
