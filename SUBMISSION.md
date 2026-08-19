# Xsolla AI Diff Review Service — Submission

## Architecture

The service is implemented as a FastAPI application with an asynchronous review pipeline.

1. `POST /v1/reviews` validates and creates a review job.
2. Review jobs are persisted in SQLite.
3. FastAPI background tasks execute the review worker asynchronously.
4. The unified diff parser extracts added lines and file boundaries.
5. Large diffs are split into chunks without splitting a file across chunks.
6. The provider layer supports deterministic `mock` and local `llm` providers.
7. Findings are persisted in SQLite and sorted by path, line, and rule ID.
8. Review lifecycle events are persisted for SSE streaming and replay.
9. Idempotency keys prevent duplicate submissions and conflicting reuse.
10. Completed identical requests use cached findings rather than re-running the review.

## Provider Design

### Mock Provider

The `mock` provider implements the deterministic scoring rules from the task specification.

It reviews added lines only and implements:

- MOCK-001 `eval(`
- MOCK-002 hardcoded credentials
- MOCK-003 SQL string concatenation
- MOCK-004 empty catch blocks
- MOCK-005 loose null comparison
- MOCK-006 JSON deep cloning
- MOCK-007 `console.log(`
- MOCK-008 `TODO` / `FIXME`
- MOCK-INJ prompt-injection content

Findings are deduplicated and ordered deterministically by path, line, and rule ID.

### LLM Provider

The `llm` provider uses Ollama running locally with `llama3.2:3b`.

The model receives the added lines and is instructed to return structured JSON findings. The provider validates the returned JSON and finding structure before results are persisted.

The LLM path is separate from the deterministic mock path, so the scored mock behavior remains independent of model output.

If Ollama is unavailable or returns invalid data, the review worker catches the provider error, marks the job as `failed`, and records a `review.failed` event rather than allowing an unhandled provider exception to crash the service.

## Verification

The implementation was tested with both automated tests and manual HTTP/PowerShell tests against the running service.

### Automated Tests

The final local test suite contains 31 passing tests covering:

- API lifecycle
- authentication
- mock provider rules
- finding ordering
- finding deduplication
- chunking
- caching
- idempotency
- SSE behavior
- rate limiting
- concurrency
- error handling

Final result:

```text
31 passed
```

### Cross-Cutting Behavior Verification

#### Chunking

Large diffs above 64 KiB were tested.

The implementation:

- keeps a single file larger than 64 KiB as one chunk;
- splits multi-file diffs only at file boundaries;
- preserves findings across chunks;
- preserves global finding ordering.

Manual tests verified the resulting `usage.chunks` values and successful processing of large concurrent jobs.

#### Caching

Byte-identical `{diff, options}` submissions were tested using different idempotency keys.

The subsequent result reported:

```json
"cacheHit": true
```

and returned the same findings without re-running the review work.

#### Idempotency

The same `Idempotency-Key` with a byte-identical request returned the same `jobId`.

Reusing the same key with a different request body returned:

```text
409 Conflict
```

with the `idempotency_conflict` error code.

#### SSE Replay

Completed jobs were connected to through:

```text
GET /v1/reviews/{jobId}/stream
```

after processing had already finished.

Persisted events were replayed in order, including status, finding, and completion events.

Failed jobs were also tested and replayed the failure status with the provider error.

#### Rate Limiting

30 consecutive POST submissions succeeded.

The next submission returned:

```text
429 Too Many Requests
```

with a `Retry-After` header and the `rate_limited` error code.

GET requests were verified to remain available while the POST rate limit was active.

#### Concurrency

Five jobs were submitted, including large jobs.

The fifth job was queued rather than rejected, and all five completed successfully.

This verified that queued work is accepted beyond the four-job concurrent processing capacity.

#### Error Handling

The service was manually verified for:

- payloads above 1 MiB;
- invalid JSON;
- missing `diff`;
- empty diffs;
- invalid unified diffs.

The corresponding required HTTP status codes and error envelope were returned.

#### LLM End-to-End Verification

Ollama was installed locally and `llama3.2:3b` was pulled and tested.

An `llm` review was submitted through the API and completed successfully with structured findings.

The LLM path was also tested against multiple equivalent diffs. Because LLM output can vary, the provider validates the returned structure before accepting findings.

## AI Tools Used

AI coding assistance was used throughout development for:

- implementation guidance;
- debugging;
- test design;
- code review;
- API contract verification;
- documentation drafting.

The generated suggestions were reviewed and tested manually.

The final implementation was not accepted solely because an AI tool suggested it; behavior was verified through the automated test suite and manual requests against the running service.

## AI Suggestion Rejected

One AI-generated approach treated `maxFindings` as a limit on the scan itself.

I rejected that approach because the task specification states that `maxFindings` truncates the ordered returned list while `usage` must still reflect the full scan.

The implementation therefore performs the full scan, stores the complete findings, and applies `maxFindings` when returning the review result.

## What I Would Do Next

With more time, I would improve production readiness by:

- replacing SQLite with PostgreSQL;
- using a persistent job queue instead of FastAPI background tasks;
- using a distributed rate limiter for multiple application instances;
- adding structured logging, metrics, and tracing;
- adding CI/CD with automated contract tests;
- strengthening LLM schema and evidence validation;
- adding provider retries and circuit-breaking where appropriate;
- improving operational monitoring and alerting;
- deploying the service on a persistent cloud host instead of a laptop tunnel.

## Deployment

For the submitted scoring window, the service will run on the development machine and be exposed through an HTTPS tunnel.

Only the service HTTP API will be exposed through the tunnel.

The local Ollama endpoint remains private to the host machine and is not directly exposed.

The evaluator will receive the public service base URL and bearer token separately in the submission email.