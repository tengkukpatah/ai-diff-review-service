import json

from sqlalchemy.orm import Session

from app.models.event import Event


def record_event(
    db: Session,
    job_id: str,
    event_type: str,
    payload: dict | None = None,
) -> Event:
    event = Event(
        job_id=job_id,
        event_type=event_type,
        payload=json.dumps(payload or {}),
    )

    db.add(event)

    return event