"""Bounded in-process jobs for one local frontend/API process."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import threading
from uuid import uuid4

from fastapi import HTTPException, status

from app.api.schemas import OptimizationJob, OptimizationJobInput
from app.api.services import run_optimization


_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pace-plan")
_LOCK = threading.RLock()
_JOBS: dict[str, dict] = {}
_OWNER_FINGERPRINT_TO_JOB: dict[tuple[str, str], str] = {}
_MAX_JOBS = 100
_MAX_ACTIVE_JOBS_PER_OWNER = 2


def submit_job(owner_id: str, request: OptimizationJobInput) -> OptimizationJob:
    canonical = json.dumps(
        request.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    owner_key = (owner_id, fingerprint)
    with _LOCK:
        existing_id = _OWNER_FINGERPRINT_TO_JOB.get(owner_key)
        existing = _JOBS.get(existing_id) if existing_id else None
        if existing and existing["status"] in ("queued", "running", "succeeded"):
            return OptimizationJob.model_validate(_public_job(existing))
        active_jobs = [
            job for job in _JOBS.values()
            if job["status"] in ("queued", "running")
        ]
        queued = len(active_jobs)
        owner_active = sum(job["owner_id"] == owner_id for job in active_jobs)
        if owner_active >= _MAX_ACTIVE_JOBS_PER_OWNER:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="This guest already has two plans in progress. Try again shortly.",
            )
        if queued >= 10:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="The local optimization queue is full. Try again shortly.",
            )
        job_id = str(uuid4())
        record = {
            "job_id": job_id,
            "owner_id": owner_id,
            "input_fingerprint": fingerprint,
            "status": "queued",
            "stage": "queued",
            "submitted_at": datetime.now(timezone.utc),
            "started_at": None,
            "completed_at": None,
            "result": None,
            "error": None,
        }
        _JOBS[job_id] = record
        _OWNER_FINGERPRINT_TO_JOB[owner_key] = job_id
        _trim_old_jobs_locked()
    _EXECUTOR.submit(_run_job, job_id, request)
    return OptimizationJob.model_validate(_public_job(record))


def get_job(owner_id: str, job_id: str) -> OptimizationJob:
    with _LOCK:
        record = _JOBS.get(job_id)
        if record is None or record["owner_id"] != owner_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Optimization job not found.",
            )
        return OptimizationJob.model_validate(_public_job(record))


def _run_job(job_id: str, request: OptimizationJobInput) -> None:
    _set_job(
        job_id,
        status="running",
        stage="processing course",
        started_at=datetime.now(timezone.utc),
    )
    try:
        result = run_optimization(request, lambda stage: _set_job(job_id, stage=stage))
        with _LOCK:
            fingerprint = _JOBS[job_id]["input_fingerprint"]
        result = result.model_copy(update={"input_fingerprint": fingerprint})
        _set_job(
            job_id,
            status="succeeded",
            stage="complete",
            completed_at=datetime.now(timezone.utc),
            result=result.model_dump(mode="json"),
        )
    except Exception as error:
        _set_job(
            job_id,
            status="failed",
            stage="failed",
            completed_at=datetime.now(timezone.utc),
            error=f"{type(error).__name__}: {error}",
        )


def _set_job(job_id: str, **updates) -> None:
    with _LOCK:
        record = _JOBS.get(job_id)
        if record is None:
            return
        record.update(updates)


def _public_job(record: dict) -> dict:
    return {
        "job_id": record["job_id"],
        "input_fingerprint": record["input_fingerprint"],
        "status": record["status"],
        "stage": record["stage"],
        "submitted_at": record["submitted_at"],
        "started_at": record["started_at"],
        "completed_at": record["completed_at"],
        "progress_available": False,
        "result": record["result"],
        "error": record["error"],
    }


def _trim_old_jobs_locked() -> None:
    if len(_JOBS) <= _MAX_JOBS:
        return
    removable = sorted(
        (job for job in _JOBS.values()
         if job["status"] in ("succeeded", "failed")),
        key=lambda job: job["completed_at"] or datetime.min.replace(tzinfo=timezone.utc),
    )
    while len(_JOBS) > _MAX_JOBS and removable:
        old = removable.pop(0)
        _JOBS.pop(old["job_id"], None)
        for owner_key, job_id in list(_OWNER_FINGERPRINT_TO_JOB.items()):
            if job_id == old["job_id"]:
                _OWNER_FINGERPRINT_TO_JOB.pop(owner_key, None)


def reset_jobs_for_tests() -> None:
    with _LOCK:
        _JOBS.clear()
        _OWNER_FINGERPRINT_TO_JOB.clear()
