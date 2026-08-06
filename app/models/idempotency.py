from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.db import Base


class Idempotency(Base):
    __tablename__ = "idempotency"

    key: Mapped[str] = mapped_column(
        String,
        primary_key=True
    )

    body_hash: Mapped[str] = mapped_column(
        String
    )

    job_id: Mapped[str] = mapped_column(
        String
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )