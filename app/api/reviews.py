import asyncio
import json
from typing import Annotated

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
from starlette.concurrency import run_in_threadpool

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
from app.services.review_worker import schedule_review

router = APIRouter(
    prefix="/v1",
    tags=["Reviews"],
    dependencies=[Depends(require_bearer_token)],
)


@router.post(
    "/reviews",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ReviewResponse,
)
def create_review(
    request: ReviewRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db, scope="function")],
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
    ),
):

    try:
        job, schedule = ReviewService.create_review(
            db=db,
            request=request,
            idempotency_key=idempotency_key,
        )

    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    if schedule:
        background_tasks.add_task(schedule_review, job.id)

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
    db: Annotated[Session, Depends(get_db, scope="function")],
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
        .limit(job.max_findings)
        .all()
    )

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


def read_events(job_id: str, cursor: int):
    """Read a bounded page without holding a connection while the client waits."""
    with SessionLocal() as db:
        # Read status before events so we never miss a concurrent terminal commit.
        state = db.query(Job.status).filter_by(id=job_id).scalar()
        events = (
            db.query(Event)
            .filter(Event.job_id == job_id, Event.id > cursor)
            .order_by(Event.id)
            .limit(100)
            .all()
        )
        return state, events


def format_event(event: Event) -> str:
    name = "status"
    match event.event_type:
        case "review.created":
            data = {"status": "queued"}
        case "review.started":
            data = {"status": "running"}
        case "review.failed":
            data = {"status": "failed", "error": "Review failed."}
        case "finding":
            name, data = "finding", json.loads(event.payload)
        case "review.completed":
            name, data = "done", json.loads(event.payload)
        case _:
            raise ValueError("Unknown event type")
    return f"id: {event.id}\nevent: {name}\ndata: {json.dumps(data)}\n\n"


async def stream_events(job_id: str, cursor: int):
    while True:
        state, events = await run_in_threadpool(read_events, job_id, cursor)
        for event in events:
            cursor = event.id
            yield format_event(event)
            if event.event_type in {"review.completed", "review.failed"}:
                return
        if not events:
            if state not in {"queued", "running"}:
                return
            await asyncio.sleep(0.2)


@router.get("/reviews/{job_id}/stream")
def stream_review(job_id: str, last_event_id: int = Header(0, ge=0, le=2**63 - 1)):
    with SessionLocal() as db:
        if not db.query(Job.id).filter_by(id=job_id).first():
            raise HTTPException(status_code=404, detail="Review job not found")
    return StreamingResponse(
        stream_events(job_id, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
