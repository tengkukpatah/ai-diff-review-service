import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.health import router as health_router
from app.api.reviews import router as review_router
from app.database.db import init_db
from app.core.config import settings
from app.core.exceptions import (
    http_exception_handler,
    invalid_diff_exception_handler,
    validation_exception_handler,
)
from app.utils.diff_parser import InvalidDiffError

rate_limit_requests = defaultdict(deque)
rate_limit_lock = Lock()

app = FastAPI(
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
    if (
        request.method == "POST"
        and request.url.path == "/v1/reviews"
    ):
        client_host = (
            request.client.host
            if request.client
            else "unknown"
        )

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
                    int(
                        timestamps[0]
                        + window
                        - now
                    ),
                )

                response = JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "rate_limited",
                            "message": (
                                "Rate limit exceeded. "
                                "Please retry later."
                            ),
                        }
                    },
                    headers={
                        "Retry-After": str(retry_after),
                    },
                )

                return response

            timestamps.append(now)

    return await call_next(request)

@app.middleware("http")
async def payload_size_limit_middleware(
    request: Request,
    call_next,
):
    if request.method == "POST" and request.url.path == "/v1/reviews":
        content_length = request.headers.get("content-length")

        if content_length is not None:
            try:
                content_length = int(content_length)
            except ValueError:
                content_length = None

        if (
            content_length is not None
            and content_length > settings.MAX_PAYLOAD_BYTES
        ):
            return JSONResponse(
                status_code=413,
                content={
                    "error": {
                        "code": "payload_too_large",
                        "message": (
                            "Request payload exceeds the "
                            "maximum allowed size."
                        ),
                    }
                },
            )

    return await call_next(request)


app.include_router(health_router)
app.include_router(review_router)


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "AI Diff Review Service"
    }