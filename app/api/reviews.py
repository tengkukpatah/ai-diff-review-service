from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.bearer import require_bearer_token
from app.database.db import get_db
from app.schemas.review import ReviewRequest, ReviewResponse
from app.services.review_service import ReviewService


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
async def create_review(
    request: ReviewRequest,
    db: Session = Depends(get_db),
):
    job = ReviewService.create_review(
        db=db,
        request=request,
    )

    return ReviewResponse(
        jobId=job.id,
        status=job.status,
    )