from uuid import uuid4

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    finding_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id"),
        index=True,
        nullable=False,
    )

    rule_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    path: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    evidence: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    job = relationship(
        "Job",
        back_populates="findings",
    )

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "finding_id",
            name="uq_finding_job_id",
        ),
    )