import hashlib

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.finding import Finding
from app.models.idempotency import Idempotency
from app.models.job import Job
from app.schemas.review import ReviewRequest
from app.services.event_service import record_event
from app.utils.diff_parser import parse_diff


MAX_CHUNK_BYTES = 64 * 1024


def calculate_chunks(diff: str) -> int:
    """
    Calculate the number of processing chunks.

    Chunks are split only at file boundaries.

    If adding another file would exceed the maximum chunk size,
    a new chunk is started.

    A single file larger than MAX_CHUNK_BYTES remains one chunk.
    """

    patch = parse_diff(diff)

    if len(patch) == 0:
        return 0

    chunks = 0
    current_size = 0
    has_file = False

    for patched_file in patch:
        file_size = len(
            str(patched_file).encode("utf-8")
        )

        # Start a new chunk when adding this file would
        # exceed the maximum chunk size.
        #
        # Do not split an individual file.
        if has_file and (
            current_size + file_size > MAX_CHUNK_BYTES
        ):
            chunks += 1
            current_size = 0
            has_file = False

        current_size += file_size
        has_file = True

    # Count the final chunk.
    if has_file:
        chunks += 1

    return chunks


class IdempotencyConflictError(Exception):
    pass


class ReviewService:

    @staticmethod
    def create_review(
        db: Session,
        request: ReviewRequest,
        idempotency_key: str | None = None,
    ) -> Job:

        # ---------------------------------------------------------
        # Calculate request body hash
        # ---------------------------------------------------------
        #
        # The cache/idempotency identity includes:
        #   - diff
        #   - provider
        #   - maxFindings
        #
        # Using the Pydantic model with aliases ensures the request
        # representation is deterministic.
        #

        body_hash = hashlib.sha256(
            request.model_dump_json(
                by_alias=True,
                exclude_none=True,
            ).encode("utf-8")
        ).hexdigest()

        # ---------------------------------------------------------
        # Idempotency check
        # ---------------------------------------------------------

        if idempotency_key is not None:
            existing = db.get(
                Idempotency,
                idempotency_key,
            )

            if existing is not None:

                # Same key + different body = conflict.
                if existing.body_hash != body_hash:
                    raise IdempotencyConflictError(
                        "Idempotency key was already used "
                        "with a different request."
                    )

                # Same key + same body = return original job.
                existing_job = db.get(
                    Job,
                    existing.job_id,
                )

                if existing_job is not None:
                    return existing_job

        # ---------------------------------------------------------
        # Validate diff
        # ---------------------------------------------------------

        parse_diff(request.diff)

        # ---------------------------------------------------------
        # Calculate chunks
        # ---------------------------------------------------------

        chunks = calculate_chunks(
            request.diff
        )

        # ---------------------------------------------------------
        # Cache lookup
        # ---------------------------------------------------------
        #
        # Cache is based on the complete {diff, options} body.
        #
        # Only completed jobs are valid cache sources.
        #

        cached_job = (
            db.query(Job)
            .filter(
                Job.diff_hash == body_hash,
                Job.status == "done",
            )
            .order_by(
                Job.created_at.desc(),
            )
            .first()
        )

        if cached_job is not None:

            # -----------------------------------------------------
            # Create a new job for the cached request.
            # -----------------------------------------------------

            cache_job = Job(
                provider=request.options.provider,
                diff=request.diff,
                diff_hash=body_hash,
                max_findings=request.options.max_findings,
                input_bytes=len(
                    request.diff.encode("utf-8")
                ),
                chunks=cached_job.chunks,
                cache_hit=True,
                status="done",
                completed_at=cached_job.completed_at,
            )

            db.add(cache_job)
            db.flush()

            # -----------------------------------------------------
            # Copy the COMPLETE finding set.
            # -----------------------------------------------------
            #
            # maxFindings is NOT applied here.
            #
            # The full scan is retained so:
            #   - usage remains accurate
            #   - SSE can replay the complete scan
            #   - changing maxFindings does not corrupt the cache
            #

            cached_findings = (
                db.query(Finding)
                .filter(
                    Finding.job_id == cached_job.id,
                )
                .order_by(
                    Finding.path,
                    Finding.line,
                    Finding.rule_id,
                )
                .all()
            )

            for finding in cached_findings:

                cached_finding = Finding(
                    finding_id=finding.finding_id,
                    job_id=cache_job.id,
                    rule_id=finding.rule_id,
                    path=finding.path,
                    line=finding.line,
                    severity=finding.severity,
                    category=finding.category,
                    title=finding.title,
                    evidence=finding.evidence,
                )

                db.add(cached_finding)

            # -----------------------------------------------------
            # Record cache creation event FIRST.
            # -----------------------------------------------------
            #
            # Cached jobs are already complete, so they do not
            # emit a running event.
            #
            # The public SSE replay should begin with queued,
            # followed by findings, then done.
            #

            record_event(
                db=db,
                job_id=cache_job.id,
                event_type="review.created",
                payload={
                    "provider": request.options.provider,
                    "maxFindings": request.options.max_findings,
                    "cacheHit": True,
                },
            )

            # -----------------------------------------------------
            # Copy finding events for SSE replay.
            # -----------------------------------------------------

            for finding in cached_findings:

                record_event(
                    db=db,
                    job_id=cache_job.id,
                    event_type="finding",
                    payload={
                        "id": finding.finding_id,
                        "ruleId": finding.rule_id,
                        "path": finding.path,
                        "line": finding.line,
                        "severity": finding.severity,
                        "category": finding.category,
                        "title": finding.title,
                        "evidence": finding.evidence,
                    },
                )

            # -----------------------------------------------------
            # Record cache completion event ONCE.
            # -----------------------------------------------------

            record_event(
                db=db,
                job_id=cache_job.id,
                event_type="review.completed",
                payload={
                    "total": len(cached_findings),
                    "usage": {
                        "inputBytes": cache_job.input_bytes,
                        "chunks": cache_job.chunks,
                        "cacheHit": True,
                    },
                },
            )

            # -----------------------------------------------------
            # Store idempotency record
            # -----------------------------------------------------

            if idempotency_key is not None:

                idempotency = Idempotency(
                    key=idempotency_key,
                    body_hash=body_hash,
                    job_id=cache_job.id,
                )

                db.add(idempotency)

            db.commit()
            db.refresh(cache_job)

            return cache_job

        # ---------------------------------------------------------
        # Create normal review job
        # ---------------------------------------------------------

        job = Job(
            provider=request.options.provider,
            diff=request.diff,
            max_findings=request.options.max_findings,
            input_bytes=len(
                request.diff.encode("utf-8")
            ),
            chunks=chunks,
            cache_hit=False,
            diff_hash=body_hash,
            status="queued",
        )

        db.add(job)

        # Flush so SQLAlchemy generates the Job ID.
        db.flush()

        # ---------------------------------------------------------
        # Record creation event
        # ---------------------------------------------------------

        record_event(
            db=db,
            job_id=job.id,
            event_type="review.created",
            payload={
                "provider": request.options.provider,
                "maxFindings": request.options.max_findings,
                "cacheHit": False,
            },
        )

        # ---------------------------------------------------------
        # No idempotency key
        # ---------------------------------------------------------

        if idempotency_key is None:

            db.commit()
            db.refresh(job)

            return job

        # ---------------------------------------------------------
        # Create idempotency record
        # ---------------------------------------------------------

        try:

            idempotency = Idempotency(
                key=idempotency_key,
                body_hash=body_hash,
                job_id=job.id,
            )

            db.add(idempotency)

            db.commit()
            db.refresh(job)

            return job

        except IntegrityError:

            # Another request may have inserted the same
            # idempotency key concurrently.
            db.rollback()

            existing = db.get(
                Idempotency,
                idempotency_key,
            )

            if existing is None:
                raise

            # Same key + different body.
            if existing.body_hash != body_hash:
                raise IdempotencyConflictError(
                    "Idempotency key was already used "
                    "with a different request."
                )

            # Same key + same body.
            existing_job = db.get(
                Job,
                existing.job_id,
            )

            if existing_job is None:
                raise

            return existing_job