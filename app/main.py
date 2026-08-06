from fastapi import FastAPI

from app.api.health import router as health_router

from app.database.db import Base, engine

import app.models

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Diff Review Service",
    version="1.0.0"
)

app.include_router(health_router)


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "AI Diff Review Service"
    }