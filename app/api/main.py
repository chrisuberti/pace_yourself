"""FastAPI boundary for the custom Pace Yourself frontend."""
from __future__ import annotations

import os
import hashlib
import hmac
import secrets
from collections import defaultdict, deque
import threading
import time
from uuid import UUID, uuid4

from fastapi import Cookie, FastAPI, HTTPException, Request, Response, status

from app.api.schemas import (
    CourseSegmentationInput,
    CourseUploadInput,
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
    course_detail_from_csv,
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

_GUEST_RATE_WINDOW_SECONDS = 60
_GUEST_SESSION_LIMIT_PER_IP = 30
_GUEST_JOB_LIMIT_PER_IP = 10
_GUEST_UPLOAD_LIMIT_PER_IP = 10
_GUEST_RATE_LIMITS: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_GUEST_RATE_LIMIT_LOCK = threading.Lock()


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/session", response_model=SessionResponse, tags=["session"])
def session(
    request: Request,
    response: Response,
    guest_id: str | None = Cookie(default=None, alias="pace_guest_id"),
) -> SessionResponse:
    value = _verified_guest_id(guest_id)
    if value is None:
        _enforce_guest_rate_limit(
            request,
            "session",
            _GUEST_SESSION_LIMIT_PER_IP,
        )
        value = str(uuid4())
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
    "/api/courses/upload",
    response_model=StarterCourseDetail,
    tags=["courses"],
)
def upload_course(
    request: CourseUploadInput,
    http_request: Request,
) -> StarterCourseDetail:
    _enforce_guest_rate_limit(
        http_request,
        "upload",
        _GUEST_UPLOAD_LIMIT_PER_IP,
    )
    try:
        return course_detail_from_csv(request)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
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
    "/api/courses/segmentation/preview",
    response_model=SegmentationSummary,
    tags=["courses"],
)
def preview_course_segmentation(
    request: CourseSegmentationInput,
) -> SegmentationSummary:
    try:
        return segmentation_preview(request.course, request.segmentation)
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
    http_request: Request,
    guest_cookie: str = Cookie(default=None, alias="pace_guest_id"),
) -> OptimizationJob:
    owner = _require_guest_owner(guest_cookie, "submitting a plan")
    _enforce_guest_rate_limit(
        http_request,
        "job",
        _GUEST_JOB_LIMIT_PER_IP,
    )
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


def _enforce_guest_rate_limit(request: Request, bucket: str, limit: int) -> None:
    client_host = request.client.host if request.client else "unknown"
    key = (bucket, client_host)
    now = time.monotonic()
    cutoff = now - _GUEST_RATE_WINDOW_SECONDS
    with _GUEST_RATE_LIMIT_LOCK:
        timestamps = _GUEST_RATE_LIMITS[key]
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        if len(timestamps) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Too many guest requests from this client. "
                    "Wait a minute and try again."
                ),
                headers={"Retry-After": str(_GUEST_RATE_WINDOW_SECONDS)},
            )
        timestamps.append(now)


def reset_guest_rate_limits_for_tests() -> None:
    with _GUEST_RATE_LIMIT_LOCK:
        _GUEST_RATE_LIMITS.clear()
