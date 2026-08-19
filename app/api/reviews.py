import json
import time
from collections import deque

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.bearer import require_bearer_token
from app.database.db import SessionLocal, get_db
from app.models.event import Event
from app.models.finding import Finding
from app.models.job import Job
from app.schemas.review import (
    ReviewRequest,
    ReviewResponse,
    ReviewResultResponse,
    ReviewUsage,
)
from app.services.review_service import (
    IdempotencyConflictError,
    ReviewService,
)
from app.services.review_worker import process_review


router = APIRouter(
    prefix="/v1",
    tags=["Reviews"],
    dependencies=[Depends(require_bearer_token)],
)


# -------------------------------------------------------------
# Rate limiting
# -------------------------------------------------------------
#
# The task requires:
#
# - POST /v1/reviews only
# - 30 submissions per minute
# - requests beyond the limit return 429
# - Retry-After header must be included
#
# This service is currently deployed as a single process on
# the candidate's laptop, so an in-memory sliding-window limiter
# is sufficient.
#

RATE_LIMIT = 30
RATE_LIMIT_WINDOW_SECONDS = 60

_submission_times: deque[float] = deque()


def check_rate_limit() -> None:
    """
    Enforce a sliding-window rate limit for review submissions.

    The limiter is intentionally applied only to POST /reviews.
    GET endpoints are never rate limited.
    """

    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS

    # Remove timestamps outside the current 60-second window.
    while (
        _submission_times
        and _submission_times[0] <= cutoff
    ):
        _submission_times.popleft()

    if len(_submission_times) >= RATE_LIMIT:
        retry_after = max(
            1,
            int(
                _submission_times[0]
                + RATE_LIMIT_WINDOW_SECONDS
                - now
            ),
        )

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Review submission rate limit exceeded.",
            headers={
                "Retry-After": str(retry_after),
            },
        )

    _submission_times.append(now)


# -------------------------------------------------------------
# Create review
# -------------------------------------------------------------

@router.post(
    "/reviews",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ReviewResponse,
)
async def create_review(
    request: ReviewRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
    ),
):
    # Rate limiting applies only to POST /v1/reviews.
    check_rate_limit()

    try:
        job = ReviewService.create_review(
            db=db,
            request=request,
            idempotency_key=idempotency_key,
        )

    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    # New jobs require processing.
    #
    # Cached jobs are already completed.
    # Idempotent requests return the existing job and must
    # not queue another worker.
    if job.status == "queued":
        background_tasks.add_task(
            process_review,
            job.id,
        )

    return ReviewResponse(
        jobId=job.id,
        status=job.status,
    )


# -------------------------------------------------------------
# Get review result
# -------------------------------------------------------------

@router.get(
    "/reviews/{job_id}",
    response_model=ReviewResultResponse,
)
def get_review(
    job_id: str,
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review job not found",
        )

    findings = (
        db.query(Finding)
        .filter(
            Finding.job_id == job_id,
        )
        .order_by(
            Finding.path,
            Finding.line,
            Finding.rule_id,
        )
        .all()
    )

    # maxFindings limits the returned findings,
    # not the stored/full scan.
    findings = findings[:job.max_findings]

    return ReviewResultResponse(
        jobId=job.id,
        status=job.status,
        findings=findings,
        usage=ReviewUsage(
            inputBytes=job.input_bytes,
            chunks=job.chunks,
            cacheHit=job.cache_hit,
        ),
    )


# -------------------------------------------------------------
# SSE stream
# -------------------------------------------------------------

@router.get(
    "/reviews/{job_id}/stream",
)
def stream_review(
    job_id: str,
):
    db = SessionLocal()

    job = db.get(Job, job_id)

    if job is None:
        db.close()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review job not found",
        )

    def event_generator():
        try:
            events = (
                db.query(Event)
                .filter(
                    Event.job_id == job_id,
                )
                .order_by(Event.id)
                .all()
            )

            for event in events:
                payload = json.loads(
                    event.payload
                )

                # -------------------------------------------------
                # queued
                # -------------------------------------------------

                if event.event_type == "review.created":
                    yield (
                        "event: status\n"
                        'data: {"status":"queued"}\n\n'
                    )

                # -------------------------------------------------
                # running
                # -------------------------------------------------

                elif event.event_type == "review.started":
                    yield (
                        "event: status\n"
                        'data: {"status":"running"}\n\n'
                    )

                # -------------------------------------------------
                # finding
                # -------------------------------------------------

                elif event.event_type == "finding":
                    yield (
                        "event: finding\n"
                        f"data: {json.dumps(payload)}\n\n"
                    )

                # -------------------------------------------------
                # completed
                # -------------------------------------------------

                elif event.event_type == "review.completed":
                    yield (
                        "event: done\n"
                        f"data: {json.dumps(payload)}\n\n"
                    )

                # -------------------------------------------------
                # failed
                # -------------------------------------------------

                elif event.event_type == "review.failed":
                    yield (
                        "event: status\n"
                        f"data: {json.dumps({
                            'status': 'failed',
                            'error': payload.get('error'),
                        })}\n\n"
                    )

        finally:
            db.close()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )