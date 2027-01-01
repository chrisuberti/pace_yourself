"""FastAPI boundary for the custom Pace Yourself frontend."""
from __future__ import annotations

import os
import hashlib
import hmac
import secrets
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

_GUEST_SECRET = (
    os.getenv("GUEST_SESSION_SECRET")
    or os.getenv("TOKEN_ENCRYPTION_KEY")
    or secrets.token_bytes(32)
)
if isinstance(_GUEST_SECRET, str):
    _GUEST_SECRET = _GUEST_SECRET.encode("utf-8")


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/session", response_model=SessionResponse, tags=["session"])
def session(
    response: Response,
    guest_id: str | None = Cookie(default=None, alias="pace_guest_id"),
) -> SessionResponse:
    value = _verified_guest_id(guest_id) or str(uuid4())
    signed_cookie = _sign_guest_id(value)
    response.set_cookie(
        key="pace_guest_id",
        value=signed_cookie,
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
        starter_course_detail(slug)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Starter course not found.",
        ) from error
    try:
        return segmentation_preview(slug, segmentation)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error


@app.post(
    "/api/plans/jobs",
    response_model=OptimizationJob,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["plans"],
)
def create_optimization_job(
    request: OptimizationJobInput,
    guest_cookie: str = Cookie(default=None, alias="pace_guest_id"),
) -> OptimizationJob:
    owner = _require_guest_owner(guest_cookie, "submitting a plan")
    return submit_job(owner, request)


@app.get(
    "/api/plans/jobs/{job_id}",
    response_model=OptimizationJob,
    tags=["plans"],
)
def read_optimization_job(
    job_id: str,
    guest_cookie: str = Cookie(default=None, alias="pace_guest_id"),
) -> OptimizationJob:
    owner = _require_guest_owner(guest_cookie, "reading a plan")
    return get_job(owner, job_id)


def _sign_guest_id(guest_id: str) -> str:
    signature = hmac.new(
        _GUEST_SECRET,
        guest_id.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{guest_id}.{signature}"


def _verified_guest_id(cookie: str | None) -> str | None:
    if not cookie:
        return None
    try:
        guest_id, signature = cookie.rsplit(".", 1)
        normalized = str(UUID(guest_id))
    except ValueError:
        return None
    if not signature.isascii():
        return None
    expected = hmac.new(
        _GUEST_SECRET,
        normalized.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return normalized if hmac.compare_digest(signature, expected) else None


def _require_guest_owner(cookie: str | None, action: str) -> str:
    owner = _verified_guest_id(cookie)
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                f"Start a new frontend session before {action}."
            ),
        )
    return owner
