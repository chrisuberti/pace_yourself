"""FastAPI boundary for the custom Pace Yourself frontend."""
from __future__ import annotations

import os
import threading
from uuid import UUID, uuid4

from fastapi import Cookie, FastAPI, HTTPException, Response, status

from app.api.schemas import (
    ManualRiderInput,
    ManualRiderPreview,
    SessionResponse,
    StarterCourseDetail,
    StarterCourseSummary,
    SegmentationInput,
    SegmentationSummary,
    OptimizationJob,
    OptimizationJobInput,
)
from app.api.services import (
    manual_rider_preview,
    starter_course_catalog,
    starter_course_detail,
    segmentation_preview,
)
from app.api.jobs import get_job, submit_job


app = FastAPI(
    title="Pace Yourself API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

_GUEST_LOCK = threading.RLock()
_ISSUED_GUESTS: set[str] = set()
_MAX_GUESTS = 10_000


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/session", response_model=SessionResponse, tags=["session"])
def session(
    response: Response,
    guest_id: str | None = Cookie(default=None, alias="pace_guest_id"),
) -> SessionResponse:
    try:
        value = str(UUID(guest_id)) if guest_id else str(uuid4())
    except ValueError:
        value = str(uuid4())
    with _GUEST_LOCK:
        _ISSUED_GUESTS.add(value)
        if len(_ISSUED_GUESTS) > _MAX_GUESTS:
            for issued in _ISSUED_GUESTS:
                if issued != value:
                    _ISSUED_GUESTS.remove(issued)
                    break
    response.set_cookie(
        key="pace_guest_id",
        value=value,
        httponly=True,
        samesite="lax",
        secure=os.getenv("APP_ENV") == "production",
        max_age=60 * 60 * 24 * 7,
    )
    return SessionResponse(
        authenticated=False,
        capabilities={
            "starter_courses": True,
            "manual_rider": True,
            "optimization": True,
            "strava": False,
        },
    )


@app.get(
    "/api/courses/starter",
    response_model=list[StarterCourseSummary],
    tags=["courses"],
)
def list_starter_courses() -> list[StarterCourseSummary]:
    return starter_course_catalog()


@app.get(
    "/api/courses/starter/{slug}",
    response_model=StarterCourseDetail,
    tags=["courses"],
)
def get_starter_course(slug: str) -> StarterCourseDetail:
    try:
        return starter_course_detail(slug)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Starter course not found.",
        ) from error


@app.post(
    "/api/riders/manual/preview",
    response_model=ManualRiderPreview,
    tags=["rider"],
)
def preview_manual_rider(rider: ManualRiderInput) -> ManualRiderPreview:
    return manual_rider_preview(rider)


@app.post(
    "/api/courses/starter/{slug}/segmentation/preview",
    response_model=SegmentationSummary,
    tags=["courses"],
)
def preview_segmentation(
    slug: str,
    segmentation: SegmentationInput,
) -> SegmentationSummary:
    try:
        return segmentation_preview(slug, segmentation)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Starter course not found.",
        ) from error


@app.post(
    "/api/plans/jobs",
    response_model=OptimizationJob,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["plans"],
)
def create_optimization_job(
    request: OptimizationJobInput,
    owner_id: str = Cookie(default=None, alias="pace_guest_id"),
) -> OptimizationJob:
    if not owner_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start a frontend session before submitting a plan.",
        )
    try:
        owner = str(UUID(owner_id))
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The frontend session cookie is invalid.",
        ) from error
    _require_issued_guest(owner)
    return submit_job(owner, request)


@app.get(
    "/api/plans/jobs/{job_id}",
    response_model=OptimizationJob,
    tags=["plans"],
)
def read_optimization_job(
    job_id: str,
    owner_id: str = Cookie(default=None, alias="pace_guest_id"),
) -> OptimizationJob:
    if not owner_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start a frontend session before reading a plan.",
        )
    try:
        owner = str(UUID(owner_id))
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The frontend session cookie is invalid.",
        ) from error
    _require_issued_guest(owner)
    return get_job(owner, job_id)


def _require_issued_guest(guest_id: str) -> None:
    with _GUEST_LOCK:
        issued = guest_id in _ISSUED_GUESTS
    if not issued:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start a new frontend session before accessing a plan.",
        )
