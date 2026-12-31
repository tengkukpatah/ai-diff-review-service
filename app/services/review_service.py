import hashlib
import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.finding import Finding
from app.models.idempotency import Idempotency
from app.models.job import Job
from app.schemas.review import FindingResponse, ReviewRequest
from app.services.event_service import finish, record_event, store_finding
from app.utils.diff_parser import file_chunks, parse_diff


class IdempotencyConflictError(Exception):
    pass


def cached_identity(body_hash: str, provider: str) -> str:
    # Bump this revision when rule or prompt changes invalidate completed reviews.
    identity = ["review-v2", body_hash, settings.CHUNK_BYTES]
    if provider == "llm":
        identity.extend([settings.OLLAMA_MODEL, settings.OLLAMA_BASE_URL])
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def existing_job(db: Session, key: str, body_hash: str) -> Job | None:
    record = db.get(Idempotency, key)
    if record is None:
        return None
    if record.body_hash != body_hash:
        raise IdempotencyConflictError(
            "Idempotency key was already used with a different request."
        )
    return db.get(Job, record.job_id)


class ReviewService:
    @staticmethod
    def create_review(
        db: Session, request: ReviewRequest, idempotency_key: str | None = None
    ) -> tuple[Job, bool]:
        """Return the job and whether this caller should schedule it."""
        body = request.model_dump_json(by_alias=True, exclude_none=True)
        body_hash = hashlib.sha256(body.encode()).hexdigest()
        if idempotency_key is not None:
            previous = existing_job(db, idempotency_key, body_hash)
            if previous:
                return previous, False

        provider = request.options.provider
        cache_key = cached_identity(body_hash, provider)
        cached = db.query(Job).filter_by(diff_hash=cache_key, status="done").first()
        chunks = (
            cached.chunks
            if cached
            else sum(
                1 for _ in file_chunks(parse_diff(request.diff), settings.CHUNK_BYTES)
            )
        )
        job = Job(
            provider=provider,
            diff=request.diff,
            diff_hash=cache_key,
            max_findings=request.options.max_findings,
            input_bytes=len(request.diff.encode()),
            chunks=chunks,
            cache_hit=cached is not None,
            status="queued",
        )
        try:
            db.add(job)
            db.flush()
            if idempotency_key is not None:
                db.add(
                    Idempotency(key=idempotency_key, body_hash=body_hash, job_id=job.id)
                )
                db.flush()
            record_event(
                db,
                job.id,
                "review.created",
                {
                    "provider": provider,
                    "maxFindings": job.max_findings,
                    "cacheHit": job.cache_hit,
                },
            )
            if cached:
                rows = (
                    db.query(Finding)
                    .filter_by(job_id=cached.id)
                    .order_by(Finding.path, Finding.line, Finding.rule_id)
                    .all()
                )
                for row in rows:
                    store_finding(db, job, FindingResponse.model_validate(row))
                finish(db, job, len(rows))
            db.commit()
            return job, cached is None
        except IntegrityError:
            # A concurrent request may have won the key, even for a cache hit.
            db.rollback()
            if idempotency_key is not None:
                previous = existing_job(db, idempotency_key, body_hash)
                if previous:
                    return previous, False
            raise
