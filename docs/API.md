# HTTP API

Start the [local server](../README.md#run-locally). The public endpoints are `GET /health` (status, version and uptime) and `GET /spec` (providers and limits). For every `/v1` request send `Authorization: Bearer <token>`. Use `Content-Type: application/json` when posting a diff.

## Review a staged change

In a Git working tree, set `API_TOKEN` to the server's token in a second terminal. Inspect the staged changes before submitting. The server saves the patch and findings to disk. Set a nonempty API_TOKEN before running the server.

```sh
git diff --cached --no-color --no-ext-diff --no-textconv | python3 -c 'import json,sys; print(json.dumps({"diff":sys.stdin.read()}))' |
  curl -sS -H "Authorization: Bearer $API_TOKEN" -H "Content-Type: application/json" \
    --data-binary @- http://127.0.0.1:8000/v1/reviews
```

### POST /v1/reviews

Supply a nonempty unified diff as a JSON string in `diff`. The [example request](../README.md#submit-a-review) shows the optional fields.

| Field | Default | Meaning |
| --- | --- | --- |
| `options.provider` | `mock` | Built-in rules or `llm` for Ollama |
| `options.maxFindings` | 100 | Positive limit for the GET results list |

HTTP 202 returns a `jobId` and `status`. Use the same optional `Idempotency-Key` header for retries of a single request. For a new review, omit it or use a fresh key.

### GET /v1/reviews/{job_id}

Poll until `done` or `failed`. A job may first be `queued` or `running`. The result includes `findings` and `usage` with `inputBytes`, `chunks` and `cacheHit`. Findings may appear before completion. A failed job can contain results from earlier chunks. Treat them as partial.

### GET /v1/reviews/{job_id}/stream

Set `JOB_ID` to the returned identifier. The stream replays past events in insertion order, then waits for new events until the job finishes. Send `Last-Event-ID` with the last numeric ID received to resume after it. Events include the full set of findings even when the GET results are truncated. Failure produces a status event with `status` set to `failed`.

```sh
curl -N -H "Authorization: Bearer $API_TOKEN" \
  "http://127.0.0.1:8000/v1/reviews/$JOB_ID/stream"
```

## Troubleshooting

| HTTP status | What to check |
| --- | --- |
| 400 | Verify JSON escaping, especially line breaks in the diff. |
| 401 | Check that the bearer token matches the current server. |
| 404 | Check the job ID and database. |
| 409 | Use a fresh key if you changed the body. |
| 413 | Reduce the request size. The default body limit is 1 MiB. |
| 422 | Check the diff headers, hunk sizes, provider and options. |
| 429 | Wait for the interval in the Retry-After header before submitting again. |

## Operational settings

See [the environment template](../.env.example) for defaults. Set these before starting the server.

- `MAX_CONCURRENT_JOBS` sets the size of the local worker pool. Run one Uvicorn worker per database. SQLite retains patches, findings and events until the database is removed.
- `CHUNK_BYTES` controls grouping by file. The service reviews each group separately and sorts the combined GET results by path, line and rule ID.
- `RATE_LIMIT_PER_MINUTE` sets the number of POST requests allowed per client IP over `RATE_LIMIT_WINDOW_SECONDS` (60 seconds by default). Reads are unrestricted by this limiter.
- `MAX_PAYLOAD_BYTES` applies to the entire request body, including JSON framing. `usage.inputBytes` measures only the UTF-8 diff.
- With `llm`, the service sends added lines to `OLLAMA_BASE_URL`. Keep the default loopback address for local inference. The timeout applies to each call.
