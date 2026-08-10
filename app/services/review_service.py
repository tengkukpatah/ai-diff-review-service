from sqlalchemy.orm import Session

from app.models.job import Job
from app.schemas.review import ReviewRequest
from app.utils.diff_parser import parse_diff


class ReviewService:

    @staticmethod
    def create_review(
        db: Session,
        request: ReviewRequest,
    ) -> Job:

        # Validate that the submitted content
        # is actually a unified diff.
        parse_diff(request.diff)

        job = Job(
            provider=request.options.provider,
            max_findings=request.options.max_findings,
            input_bytes=len(request.diff.encode("utf-8")),
            chunks=1,
            diff_hash="pending",
            status="queued",
        )

        db.add(job)
        db.commit()
        db.refresh(job)

        return job