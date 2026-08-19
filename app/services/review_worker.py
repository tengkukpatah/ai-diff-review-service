from datetime import datetime

from sqlalchemy.orm import Session

from app.database.db import SessionLocal
from app.models import job
from app.models.finding import Finding
from app.models.job import Job
from app.providers import mock
from app.providers.llm import review as llm_review
from app.services.event_service import record_event
from app.utils.diff_parser import get_added_lines, parse_diff


def process_review(job_id: str) -> None:
    db: Session = SessionLocal()

    try:
        
        job = db.get(Job, job_id)

        if job is None:
            return

        # ---------------------------------------------------------
        # Job started
        # ---------------------------------------------------------

        job.status = "running"

        record_event(
            db=db,
            job_id=job.id,
            event_type="review.started",
            payload={},
        )

        db.commit()

        # ---------------------------------------------------------
        # Parse and review
        # ---------------------------------------------------------

        patch = parse_diff(job.diff)

        added_lines = get_added_lines(patch)

        if job.provider == "mock":
            findings = mock.review(added_lines)

        elif job.provider == "llm":
            findings = llm_review(added_lines)

        else:
            raise ValueError(
                f"Unsupported provider: {job.provider}"
            )

        # Store the complete scan result.
        #
        # maxFindings is applied by the API response layer,
        # not here.
        #

        for finding in findings:
            db_finding = Finding(
                finding_id=finding.id,
                job_id=job.id,
                rule_id=finding.rule_id,
                path=finding.path,
                line=finding.line,
                severity=finding.severity,
                category=finding.category,
                title=finding.title,
                evidence=finding.evidence,
            )

            db.add(db_finding)

            # -----------------------------------------------------
            # Persist finding event for SSE.
            # -----------------------------------------------------

            record_event(
                db=db,
                job_id=job.id,
                event_type="finding",
                payload={
                    "id": finding.id,
                    "ruleId": finding.rule_id,
                    "path": finding.path,
                    "line": finding.line,
                    "severity": finding.severity,
                    "category": finding.category,
                    "title": finding.title,
                    "evidence": finding.evidence,
                },
            )

        db.commit()

        # ---------------------------------------------------------
        # Job completed
        # ---------------------------------------------------------

        job.status = "done"
        job.completed_at = datetime.utcnow()

        record_event(
            db=db,
            job_id=job.id,
            event_type="review.completed",
            payload={
                "total": len(findings),
                "usage": {
                    "inputBytes": job.input_bytes,
                    "chunks": job.chunks,
                    "cacheHit": job.cache_hit,
                },
            },
        )

        db.commit()

    except Exception as exc:
        print(f"Worker error: {exc}")

        db.rollback()

        job = db.get(Job, job_id)

        if job is not None:
            job.status = "failed"

            record_event(
                db=db,
                job_id=job.id,
                event_type="review.failed",
                payload={
                    "error": str(exc),
                },
            )

            db.commit()

    finally:
        db.close()