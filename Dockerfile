FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////data/review.db

WORKDIR /srv/diffguard
COPY requirements-api.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements-api.txt \
    && python -m pip check \
    && groupadd --gid 10001 diffguard \
    && useradd --no-create-home --uid 10001 --gid diffguard diffguard \
    && install -d -o diffguard -g diffguard /data

COPY app/ ./app/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=10s --retries=5 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]

# One process owns the SQLite database and restores interrupted job state.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
