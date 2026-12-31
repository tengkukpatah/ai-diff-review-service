import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    API_TOKEN = os.getenv("API_TOKEN", "").strip()

    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "sqlite:///./review.db",
    )

    MAX_PAYLOAD_BYTES = int(
        os.getenv(
            "MAX_PAYLOAD_BYTES",
            "1048576",
        )
    )

    CHUNK_BYTES = int(
        os.getenv(
            "CHUNK_BYTES",
            "65536",
        )
    )

    MAX_CONCURRENT_JOBS = int(
        os.getenv(
            "MAX_CONCURRENT_JOBS",
            "4",
        )
    )

    RATE_LIMIT_PER_MINUTE = int(
        os.getenv(
            "RATE_LIMIT_PER_MINUTE",
            "30",
        )
    )

    RATE_LIMIT_WINDOW_SECONDS = int(
        os.getenv(
            "RATE_LIMIT_WINDOW_SECONDS",
            "60",
        )
    )

    OLLAMA_BASE_URL = os.getenv(
        "OLLAMA_BASE_URL",
        "http://127.0.0.1:11434",
    )

    OLLAMA_MODEL = os.getenv(
        "OLLAMA_MODEL",
        "llama3.2:3b",
    )

    OLLAMA_TIMEOUT_SECONDS = int(
        os.getenv(
            "OLLAMA_TIMEOUT_SECONDS",
            "60",
        )
    )


settings = Settings()

for name in (
    "CHUNK_BYTES",
    "MAX_CONCURRENT_JOBS",
    "MAX_PAYLOAD_BYTES",
    "RATE_LIMIT_PER_MINUTE",
    "RATE_LIMIT_WINDOW_SECONDS",
    "OLLAMA_TIMEOUT_SECONDS",
):
    if getattr(settings, name) < 1:
        raise ValueError(f"{name} must be positive")
