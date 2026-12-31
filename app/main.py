import math
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.health import router as health_router
from app.api.reviews import router as review_router
from app.core.config import settings
from app.core.exceptions import (
    http_exception_handler,
    invalid_diff_exception_handler,
    validation_exception_handler,
)
from app.database.db import SessionLocal, init_db
from app.models.job import Job
from app.services.event_service import fail
from app.utils.diff_parser import InvalidDiffError

rate_limit_requests = defaultdict(deque)
rate_limit_lock = Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # This service owns its database and runs in a single server process.
    with SessionLocal() as db:
        for job in db.query(Job).filter(Job.status.in_(["queued", "running"])):
            fail(db, job, "Review interrupted by restart.")
        db.commit()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="AI Diff Review Service",
    version="1.0.0",
)

init_db()

app.add_exception_handler(
    InvalidDiffError,
    invalid_diff_exception_handler,
)

app.add_exception_handler(
    StarletteHTTPException,
    http_exception_handler,
)

app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)


@app.middleware("http")
async def rate_limit_middleware(
    request: Request,
    call_next,
):
    if request.method == "POST" and request.url.path == "/v1/reviews":
        client_host = request.client.host if request.client else "unknown"

        now = time.monotonic()
        window = settings.RATE_LIMIT_WINDOW_SECONDS
        limit = settings.RATE_LIMIT_PER_MINUTE

        with rate_limit_lock:
            timestamps = rate_limit_requests[client_host]

            # Remove requests outside the current window.
            while timestamps and timestamps[0] <= now - window:
                timestamps.popleft()

            if len(timestamps) >= limit:
                retry_after = max(
                    1,
                    math.ceil(timestamps[0] + window - now),
                )

                response = JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "rate_limited",
                            "message": ("Rate limit exceeded. Please retry later."),
                        }
                    },
                    headers={
                        "Retry-After": str(retry_after),
                    },
                )

                return response

            timestamps.append(now)

    return await call_next(request)


class PayloadLimit:
    """Count bytes before JSON decoding, including chunked request bodies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != "/v1/reviews"
        ):
            return await self.app(scope, receive, send)
        limit = settings.MAX_PAYLOAD_BYTES
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if len(body) + len(message.get("body", b"")) > limit:
                response = JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": "Request payload exceeds the maximum allowed size.",
                        }
                    },
                )
                return await response(scope, receive, send)
            body.extend(message.get("body", b""))
            if not message.get("more_body"):
                break

        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(PayloadLimit)
app.include_router(health_router)
app.include_router(review_router)


@app.get("/", tags=["Root"])
async def root():
    return {"message": "AI Diff Review Service"}
