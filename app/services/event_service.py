import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.event import Event
from app.models.finding import Finding
from app.models.job import Job
from app.schemas.review import FindingResponse


def record_event(
    db: Session, job_id: str, event_type: str, payload: dict | None = None
) -> None:
    db.add(
        Event(job_id=job_id, event_type=event_type, payload=json.dumps(payload or {}))
    )


def store_finding(db: Session, job: Job, finding: FindingResponse) -> None:
    fields = finding.model_dump(exclude={"id"})
    db.add(Finding(job_id=job.id, finding_id=finding.id, **fields))
    record_event(db, job.id, "finding", finding.model_dump(by_alias=True))


def finish(db: Session, job: Job, total: int) -> None:
    job.status = "done"
    job.completed_at = datetime.now(UTC).replace(tzinfo=None)
    record_event(
        db,
        job.id,
        "review.completed",
        {
            "total": total,
            "usage": {
                "inputBytes": job.input_bytes,
                "chunks": job.chunks,
                "cacheHit": job.cache_hit,
            },
        },
    )


def fail(db: Session, job: Job, message: str) -> None:
    job.status = "failed"
    job.completed_at = datetime.now(UTC).replace(tzinfo=None)
    record_event(db, job.id, "review.failed", {"error": message})
