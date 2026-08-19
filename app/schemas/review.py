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
        alias="maxFindings",
    )


class ReviewRequest(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True
    )

    diff: str

    options: ReviewOptions = Field(
        default_factory=ReviewOptions,
    )


class ReviewResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
    )

    job_id: str = Field(alias="jobId")

    status: Literal[
        "queued",
        "running",
        "done",
        "failed",
    ]


class FindingResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True,
    )

    id: str = Field(
        validation_alias="finding_id",
        serialization_alias="id",
    )

    rule_id: str = Field(alias="ruleId")
    path: str
    line: int
    severity: str
    category: str
    title: str
    evidence: str


class ReviewUsage(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
    )

    input_bytes: int = Field(alias="inputBytes")
    chunks: int
    cache_hit: bool = Field(alias="cacheHit")


class ReviewResultResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
    )

    job_id: str = Field(alias="jobId")

    status: Literal[
        "queued",
        "running",
        "done",
        "failed",
    ]

    findings: list[FindingResponse] = Field(
        default_factory=list,
    )

    usage: ReviewUsage