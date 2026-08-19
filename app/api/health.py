import time

from fastapi import APIRouter

from app.core.config import settings


router = APIRouter(
    tags=["Health"]
)


START_TIME = time.monotonic()


@router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "version": "1.0.0",
        "uptimeSeconds": round(
            time.monotonic() - START_TIME,
            3,
        ),
    }


@router.get("/spec")
async def spec():
    return {
        "specVersion": "1.0",
        "providers": [
            "mock",
            "llm",
        ],
        "limits": {
            "maxPayloadBytes": settings.MAX_PAYLOAD_BYTES,
            "chunkBytes": 65536,
            "maxConcurrentJobs": 4,
            "rateLimitPerMinute": 30,
        },
    }