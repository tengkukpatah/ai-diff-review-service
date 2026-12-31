# AI Diff Review Service

Review the lines added by a Git diff with a local language model or a set of repeatable rules. Submit a patch to FastAPI, then fetch the findings as JSON or replay recorded events through Server-Sent Events.

**How do you know the model is commenting on code you actually changed?** The service builds an index of added lines before calling Ollama. It discards a finding if the file path, line number or quoted code does not match that index. A matching quote makes a finding easier to check. A developer still needs to decide whether the issue is real.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB) ![FastAPI](https://img.shields.io/badge/API-FastAPI-009688) ![Ollama](https://img.shields.io/badge/Local_inference-Ollama-24292f)

[API reference](docs/API.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Example review

Suppose a patch adds one line to `example.js`.

```diff
@@ -1,1 +1,2 @@
 const original = 1;
+eval(userInput);
```

The built-in rules flag the added line. This is one object from the response's `findings` array.

```json
{
  "id": "MOCK-001:example.js:2",
  "ruleId": "MOCK-001",
  "path": "example.js",
  "line": 2,
  "severity": "critical",
  "category": "security",
  "title": "eval usage",
  "evidence": "eval(userInput);"
}
```

If the model quotes the same code but points to line 1, the service drops that finding. Line 1 is unchanged context.

## Run locally

Use Python 3.12 and Git. The default `mock` provider runs without Ollama or an API key. Choose one setup below. Keep the server on the loopback address and treat your generated token as private.

**Windows PowerShell**

```powershell
git clone https://github.com/tengkukpatah/ai-diff-review-service.git
cd ai-diff-review-service
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:API_TOKEN = [guid]::NewGuid().ToString("N")
Write-Output $env:API_TOKEN
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Linux and macOS**

```sh
git clone https://github.com/tengkukpatah/ai-diff-review-service.git
cd ai-diff-review-service
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export API_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(24))')"
echo "$API_TOKEN"
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Submit a review

1. Open [the interactive API documentation](http://127.0.0.1:8000/docs). Select **Authorize** and paste the token printed in your terminal, without the word `Bearer`.
2. Open **POST /v1/reviews**, select **Try it out**, and execute the request below.
3. Copy the returned `jobId` into **GET /v1/reviews/{job_id}**. When the status is `done`, compare the first finding with the example above.

```json
{
  "diff": "diff --git a/example.js b/example.js\n--- a/example.js\n+++ b/example.js\n@@ -1,1 +1,2 @@\n const original = 1;\n+eval(userInput);\n",
  "options": { "provider": "mock", "maxFindings": 10 }
}
```

### Try the local model

Start Ollama on the same machine and run `ollama pull llama3.2:3b`. Submit the same request with `"provider": "llm"`. Model results can vary. The service uses `http://127.0.0.1:11434` by default. Set `OLLAMA_BASE_URL` or `OLLAMA_MODEL` before starting FastAPI to change the endpoint or model.

## Architecture

```mermaid
flowchart TD
    A[Client] -->|POST diff| B[FastAPI]
    B -->|Save job| C[(SQLite)]
    B --> D[Background worker]
    D --> E[Parse added lines]
    E --> F[Built-in rules]
    E --> G[Ollama]
    G --> H[Check paths, lines and evidence]
    F --> I[Store findings and events]
    H --> I
    I --> C
    C -->|Results and events via API| A
```

## Design decisions

| Question | How the service handles it |
| --- | --- |
| What happens if a client retries? | Reusing an `Idempotency-Key` with the same request returns the original job ID. Changing the request under that key returns HTTP 409. |
| Can another request reuse a review? | A matching diff and options can reuse a completed review. The new job reports `usage.cacheHit`. |
| What if the client connects late? | The service saves events in SQLite. `GET /v1/reviews/{job_id}/stream` replays the events available when you connect. Reconnect to see later events. |
| What does `maxFindings` limit? | The worker stores the full set of findings. The results endpoint sorts them by file, line and rule ID before applying the limit. |

## Tests

In a separate PowerShell terminal at the repository root, run the tests against a fresh database. The token below matches the local test fixtures.

```powershell
$env:API_TOKEN = "super-secret-token"
$env:DATABASE_URL = "sqlite:///./test-$([guid]::NewGuid().ToString('N')).db"
.\.venv\Scripts\python.exe -m pytest -q
```

The tests cover the review API, deterministic rules, and chunk counts. The Ollama example above provides a separate manual check.

## Current limits

- The API accepts unified diffs directly. It does not fetch pull requests or post comments to GitHub.
- The reviewer sees added lines only, so it can miss issues that depend on surrounding code.
- SQLite stores submitted diffs and findings on disk. Use sample patches without sensitive data.
- FastAPI runs jobs in the application process. A server restart can interrupt unfinished work.
- `usage.chunks` estimates the number of file-aware chunks. The worker currently sends all added lines to the selected provider in one call.
