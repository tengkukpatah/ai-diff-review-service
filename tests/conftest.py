"""Set up an isolated database before collection imports the application."""

import os
import tempfile
from pathlib import Path

import pytest

workspace = tempfile.TemporaryDirectory()
os.environ.update(
    API_TOKEN="super-secret-token",
    DATABASE_URL=f"sqlite:///{Path(workspace.name).as_posix()}/reviews.db",
    MAX_CONCURRENT_JOBS="4",
    MAX_PAYLOAD_BYTES="1048576",
    CHUNK_BYTES="65536",
    RATE_LIMIT_PER_MINUTE="30",
    RATE_LIMIT_WINDOW_SECONDS="60",
    OLLAMA_MODEL="test-model",
    OLLAMA_BASE_URL="http://127.0.0.1:11434",
)


@pytest.fixture(autouse=True)
def isolate():
    from app.database.db import Base, engine
    from app.main import rate_limit_requests

    rate_limit_requests.clear()
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield


def pytest_sessionfinish(session, exitstatus):
    from app.database.db import engine

    engine.dispose()
    workspace.cleanup()
