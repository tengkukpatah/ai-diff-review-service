import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from sqlalchemy import update

from app.core.config import settings
from app.database.db import SessionLocal
from app.models.job import Job
from app.providers import llm, mock
from app.schemas.review import FindingResponse
from app.services.event_service import fail, finish, record_event, store_finding
from app.utils.diff_parser import file_chunks, get_added_lines, parse_diff

logger = logging.getLogger(__name__)
# Keep slow model calls off the API's shared pool. Extra jobs wait in this pool's queue.
pool = ThreadPoolExecutor(
    max_workers=settings.MAX_CONCURRENT_JOBS, thread_name_prefix="review"
)


async def schedule_review(job_id: str) -> None:
    await asyncio.get_running_loop().run_in_executor(pool, process_review, job_id)


def process_review(job_id: str) -> None:
    with SessionLocal() as db:
        try:
            claimed = db.execute(
                update(Job)
                .where(Job.id == job_id, Job.status == "queued")
                .values(status="running")
            )
            if claimed.rowcount != 1:
                return
            job = db.get(Job, job_id)
            diff, provider = job.diff, job.provider
            record_event(db, job_id, "review.started")
            db.commit()
            review = {
                "mock": mock.review,
                "llm": partial(
                    llm.review,
                    model=settings.OLLAMA_MODEL,
                    base_url=settings.OLLAMA_BASE_URL,
                    timeout=settings.OLLAMA_TIMEOUT_SECONDS,
                ),
            }[provider]
            seen = set()
            for files in file_chunks(parse_diff(diff), settings.CHUNK_BYTES):
                # Release the DB connection before blocking on the model.
                for item in review(get_added_lines(files)):
                    if item.id in seen:
                        continue
                    seen.add(item.id)
                    store_finding(db, job, FindingResponse.model_validate(item))
                db.commit()
            finish(db, job, len(seen))
            db.commit()
            logger.info(
                "Review completed job=%s provider=%s findings=%d",
                job_id,
                provider,
                len(seen),
            )
        except Exception as exc:  # noqa: BLE001 - every worker failure needs a terminal event
            db.rollback()
            # Avoid exposing submitted source, model output or connection details.
            logger.error("Review failed job=%s type=%s", job_id, type(exc).__name__)
            job = db.get(Job, job_id)
            if job and job.status in {"queued", "running"}:
                message = (
                    "Model review failed."
                    if isinstance(exc, llm.LLMProviderError)
                    else "Review failed."
                )
                fail(db, job, message)
                db.commit()
