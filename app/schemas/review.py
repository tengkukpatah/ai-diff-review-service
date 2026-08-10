from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReviewOptions(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True
    )

    provider: Literal["mock", "llm"] = "mock"

    max_findings: int = Field(
        default=100,
        ge=1,
        alias="maxFindings"
    )


class ReviewRequest(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True
    )

    diff: str

    options: ReviewOptions = Field(
        default_factory=ReviewOptions
    )


class ReviewResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True
    )

    job_id: str = Field(alias="jobId")

    status: Literal[
        "queued",
        "running",
        "done",
        "failed"
    ]