from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.reviews import router as review_router
from app.core.exceptions import invalid_diff_exception_handler
from app.utils.diff_parser import InvalidDiffError


app = FastAPI(
    title="AI Diff Review Service",
    version="1.0.0",
)

app.add_exception_handler(
    InvalidDiffError,
    invalid_diff_exception_handler,
)

app.include_router(health_router)
app.include_router(review_router)


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "AI Diff Review Service"
    }