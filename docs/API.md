# HTTP API

Start the [local server](../README.md#run-locally). The public endpoints are `GET /health` (status, version and uptime) and `GET /spec` (providers and limits). For every `/v1` request send `Authorization: Bearer <token>`. Use `Content-Type: application/json` when posting a diff.

## Review a staged change

In a Git working tree, set `API_TOKEN` to the server's token in a second terminal. Inspect the staged changes before submitting. The server saves the patch and findings to disk.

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

Poll until `done` or `failed`. A job may first be `queued` or `running`. The result includes `findings` and `usage` with `inputBytes`, `chunks` and `cacheHit`. A failed job is not a clean review.

### GET /v1/reviews/{job_id}/stream

Set `JOB_ID` to the returned identifier. Read the saved status, finding and done events in insertion order. Failure produces a status event with `status` set to `failed`.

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
