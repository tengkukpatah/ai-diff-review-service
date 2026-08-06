from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id")
    )

    path: Mapped[str] = mapped_column(String)

    line: Mapped[int] = mapped_column(Integer)

    severity: Mapped[str] = mapped_column(String)

    rule_id: Mapped[str] = mapped_column(String)

    title: Mapped[str] = mapped_column(String)

    message: Mapped[str] = mapped_column(String)

    job = relationship("Job", back_populates="findings")