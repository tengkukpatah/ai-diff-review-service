from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    status: Mapped[str] = mapped_column(
        String,
        default="queued",
    )

    provider: Mapped[str] = mapped_column(
        String,
        default="mock",
    )

    diff: Mapped[str] = mapped_column(
        String,
    )

    diff_hash: Mapped[str] = mapped_column(
        String,
        index=True,
    )

    max_findings: Mapped[int] = mapped_column(
        Integer,
        default=100,
    )

    input_bytes: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    chunks: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    cache_hit: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    findings = relationship(
        "Finding",
        back_populates="job",
        cascade="all, delete-orphan",
    )
