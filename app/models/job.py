from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import relationship

from app.database.db import Base


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid4())
    )

    status: Mapped[str] = mapped_column(
        String,
        default="queued"
    )

    provider: Mapped[str] = mapped_column(
        String,
        default="mock"
    )

    diff_hash: Mapped[str] = mapped_column(
        String,
        index=True
    )

    cache_hit: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    findings = relationship(
    "Finding",
    back_populates="job",
    cascade="all, delete-orphan"
)