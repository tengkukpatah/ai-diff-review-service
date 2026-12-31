# Changelog

## Unreleased

- Added `diffguard benchmark` with 24 labelled examples, local model comparisons, timing and JSON reports.

- Added a non-root Docker image for the API, Compose with persistent SQLite storage, and a smoke test for authentication and stored reviews.
- Added GitHub Actions checks for Python on Windows and Linux, Ruff, coverage reports and Docker Compose.

- Added DiffGuard for local reviews of staged changes, unstaged edits, branch comparisons and individual files.
- Added optional project settings, severity thresholds, terminal progress and JSON or Markdown reports. The CLI uses built-in rules by default and can call local Ollama directly.

- **Configuration change** — Set `API_TOKEN` before running the server. The old default token no longer works automatically.
- Group files into real provider calls, limit concurrent jobs, and mark unfinished jobs as failed on restart.
- Follow live events and resume using `Last-Event-ID`. Enforce the body limit on streamed uploads and use one per-IP rate limiter.
- Separate model-aware caching from retry keys. Tighten model output checks, preserve exact source references and reduce spurious warnings from comments, strings and strict comparisons.
- Isolate test data from local reviews.

- Added a local walkthrough, example review, HTTP reference, configuration template and contribution guide.
- Documented the current limitations of local review jobs and how to interpret model findings.

## Initial implementation

- Added asynchronous FastAPI reviews with built-in rules and an optional Ollama provider.
- Added SQLite persistence, idempotency keys, cached findings and event replay.
