# AI Diff Review Service

Check a Git diff with built-in rules or a local language model. Use **DiffGuard** for a quick terminal review, or submit patches to **FastAPI** for background processing, saved results and live events.

**How do you know the model is commenting on code you actually changed?** The service builds an index of added lines before calling Ollama. It discards a finding if the file path, line number or quoted code does not match that index. A matching quote makes a finding easier to check. A developer still needs to decide whether the issue is real.

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![FastAPI](https://img.shields.io/badge/API-FastAPI-009688) ![Ollama](https://img.shields.io/badge/Local_inference-Ollama-24292f)

[CLI guide](docs/CLI.md) · [Docker](docs/DOCKER.md) · [CI checks](docs/CI.md) · [Benchmark](docs/BENCHMARK.md) · [API reference](docs/API.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Try the CLI

Open PowerShell in the repository folder under your user profile. Use Python 3.11 or newer. The demo uses the built-in rules and works without an API token or Ollama.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\diffguard.exe review --file examples/review-demo.js
```

| Severity | Location | Finding |
| --- | --- | --- |
| Medium | review-demo.js, line 2 | Loose null comparison |
| Low | review-demo.js, line 3 | Console log left in |

With the environment active, run `diffguard review --staged` before your next commit. The [CLI guide](docs/CLI.md) covers Linux, macOS, branch comparisons, severity filters and report exports.

## Benchmark reviewers

Run `diffguard benchmark` to score the built-in rules on 24 synthetic Python and JavaScript examples. The rules found 9 of 13 labelled issues and raised one false alarm. The [benchmark guide](docs/BENCHMARK.md) explains the provisional labels, individual misses and timing method.

To compare an installed Ollama model with the rules, run the following command after the CLI setup above. Repeat `--model` with other installed tags to compare several models.

```powershell
.\.venv\Scripts\python.exe -m diffguard benchmark --model llama3.2:3b --output benchmark.json
```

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

## Run the API with Docker

With Docker Desktop running, open PowerShell at the repository root. The default review mode uses built-in rules.

```powershell
$env:API_TOKEN = [guid]::NewGuid().ToString("N")
docker compose up --build --wait
Invoke-RestMethod http://127.0.0.1:8000/health
```

Open [the API docs](http://127.0.0.1:8000/docs) or run `python scripts/smoke_api.py` in the same terminal. Run `docker compose down` to stop the service and keep the review history. See the [Docker guide](docs/DOCKER.md) for Bash, Ollama and data persistence.

## Run locally

For the HTTP API, use Python 3.11 or newer and Git. The default `mock` provider runs without Ollama. Set a private bearer token for the local API. The service rejects authenticated requests if API_TOKEN is unset. Choose one setup below. Keep the server on the loopback address and treat your generated token as private.

**Windows PowerShell**

```powershell
Set-Location -LiteralPath $HOME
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
python3 -m venv .venv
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
| Can another request reuse a review? | The cache matches the diff, options, rule revision and chunk size. For Ollama it also matches the configured host and model tag. The new job reports `usage.cacheHit`. |
| What if the client connects late? | The service saves events in SQLite. `GET /v1/reviews/{job_id}/stream` replays saved events and follows the job to completion. Resume with `Last-Event-ID`. |
| What does `maxFindings` limit? | The worker stores the full set of findings. The results endpoint sorts them by file, line and rule ID before applying the limit. |

## Review behavior

The built-in rules use Tree-sitter to distinguish code, comments and strings in Python and JavaScript fragments. Other file types use the JavaScript grammar as a best effort. For example, a comment explaining why to avoid `eval()` produces no eval warning. A call on the next line still does. Partial diffs can omit important context.

The Ollama path checks field types and exact source references. It also rejects some contradictory claims, such as a division-by-zero warning on a line without division or modulo. These checks cannot establish whether every diagnosis is correct.

## Tests

The [CI checks](docs/CI.md) cover the CLI, API and Docker image. Install `requirements.txt` for the full test suite. The test suite creates a temporary SQLite database and uses simulated model responses. Run `.venv/bin/python -m pytest -q` on Linux or macOS, or use PowerShell.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Current limits

- The API accepts unified diffs directly. It does not fetch pull requests or post comments to GitHub.
- The reviewer sees added lines only, so it can miss issues that depend on surrounding code.
- SQLite stores submitted diffs and findings on disk. Use sample patches without sensitive data.
- Run a single server process per database. A pool runs up to four reviews by default. On startup the server marks interrupted jobs as failed. Submit a new request with a fresh key to retry.
- The worker groups files into chunks with a target size of 64 KiB. One oversized file stays intact and can exceed the model context window.
- Cache identity uses model tags. If you replace weights under the same tag, use a fresh database or a new tag for comparisons.
