import time

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

AUTH_HEADERS = {
    "Authorization": "Bearer super-secret-token"
}


def make_diff(
    path="test.js",
    added_lines=None,
):
    if added_lines is None:
        added_lines = ["const value = 1;"]

    new_lines = len(added_lines) + 1

    body = [
        f"diff --git a/{path} b/{path}",
        f"--- a/{path}",
        f"+++ b/{path}",
        f"@@ -1,1 +1,{new_lines} @@",
        " const original = 1;",
    ]

    body.extend(f"+{line}" for line in added_lines)

    return "\n".join(body)


def submit(
    diff,
    key=None,
    provider="mock",
    max_findings=100,
):
    body = {
        "diff": diff,
        "options": {
            "provider": provider,
            "maxFindings": max_findings,
        },
    }

    headers = dict(AUTH_HEADERS)

    if key is not None:
        headers["Idempotency-Key"] = key

    return client.post(
        "/v1/reviews",
        json=body,
        headers=headers,
    )


def wait_for_job(job_id, timeout=10):
    deadline = time.time() + timeout

    while time.time() < deadline:
        response = client.get(
            f"/v1/reviews/{job_id}",
            headers=AUTH_HEADERS,
        )

        assert response.status_code == 200

        data = response.json()

        if data["status"] in {"done", "failed"}:
            return data

        time.sleep(0.05)

    raise AssertionError(
        f"Job {job_id} did not finish within {timeout} seconds"
    )


def test_health_is_public():
    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert data["version"] == "1.0.0"
    assert isinstance(data["uptimeSeconds"], (int, float))


def test_spec_is_public():
    response = client.get("/spec")

    assert response.status_code == 200

    data = response.json()

    assert data["specVersion"] == "1.0"
    assert data["providers"] == ["mock", "llm"]

    assert data["limits"]["maxPayloadBytes"] == 1048576
    assert data["limits"]["chunkBytes"] == 65536
    assert data["limits"]["maxConcurrentJobs"] == 4
    assert data["limits"]["rateLimitPerMinute"] == 30


def test_v1_requires_authentication():
    response = client.post(
        "/v1/reviews",
        json={
            "diff": make_diff(),
        },
    )

    assert response.status_code == 401

    assert response.json() == {
        "error": {
            "code": "unauthorized",
            "message": "Invalid or missing bearer token.",
        }
    }


def test_wrong_token_is_rejected():
    response = client.post(
        "/v1/reviews",
        json={
            "diff": make_diff(),
        },
        headers={
            "Authorization": "Bearer wrong-token"
        },
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_create_review():
    response = submit(
        make_diff(
            added_lines=[
                "eval(userInput);",
            ]
        ),
        key="pytest-create-001",
    )

    assert response.status_code == 202

    data = response.json()

    assert "jobId" in data

    # BackgroundTasks can complete extremely quickly when using
    # FastAPI TestClient. Therefore, accept any valid lifecycle state.
    assert data["status"] in {
        "queued",
        "running",
        "done",
    }

    result = wait_for_job(data["jobId"])

    assert result["status"] == "done"
    assert len(result["findings"]) == 1
    assert result["findings"][0]["ruleId"] == "MOCK-001"


def test_unknown_job_returns_404():
    response = client.get(
        "/v1/reviews/00000000-0000-0000-0000-000000000000",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404

    assert response.json()["error"]["code"] == "not_found"


def test_empty_diff_returns_422():
    response = submit(
        "",
        key="pytest-empty-001",
    )

    assert response.status_code == 422

    assert response.json()["error"]["code"] == "invalid_diff"


def test_invalid_diff_returns_422():
    response = submit(
        "this is not a unified diff",
        key="pytest-invalid-diff-001",
    )

    assert response.status_code == 422

    assert response.json()["error"]["code"] == "invalid_diff"


def test_invalid_json_returns_400():
    response = client.post(
        "/v1/reviews",
        content='{"diff": "broken"',
        headers={
            **AUTH_HEADERS,
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 400

    assert response.json()["error"]["code"] == "invalid_json"


def test_idempotency_returns_same_job():
    diff = make_diff(
        added_lines=[
            "eval(userInput);",
            "console.log(value);",
        ]
    )

    first = submit(
        diff,
        key="pytest-idempotency-001",
    )

    assert first.status_code == 202

    second = submit(
        diff,
        key="pytest-idempotency-001",
    )

    assert second.status_code == 202

    assert (
        first.json()["jobId"]
        == second.json()["jobId"]
    )

    result = wait_for_job(
        first.json()["jobId"]
    )

    assert result["status"] == "done"
    assert len(result["findings"]) == 2


def test_idempotency_conflict_returns_409():
    first_diff = make_diff(
        added_lines=[
            "eval(userInput);",
        ]
    )

    second_diff = make_diff(
        added_lines=[
            "console.log(value);",
        ]
    )

    key = "pytest-idempotency-conflict-001"

    first = submit(
        first_diff,
        key=key,
    )

    assert first.status_code == 202

    wait_for_job(first.json()["jobId"])

    second = submit(
        second_diff,
        key=key,
    )

    assert second.status_code == 409

    assert (
        second.json()["error"]["code"]
        == "idempotency_conflict"
    )


def test_cache_hit_for_identical_request():
    diff = make_diff(
        added_lines=[
            "console.log(value);",
        ]
    )

    first = submit(
        diff,
        key="pytest-cache-001",
    )

    assert first.status_code == 202

    first_result = wait_for_job(
        first.json()["jobId"]
    )

    assert first_result["status"] == "done"
    assert first_result["usage"]["cacheHit"] is False

    second = submit(
        diff,
        key="pytest-cache-002",
    )

    assert second.status_code == 202

    second_result = wait_for_job(
        second.json()["jobId"]
    )

    assert second_result["status"] == "done"
    assert second_result["usage"]["cacheHit"] is True

    assert (
        second_result["findings"]
        == first_result["findings"]
    )


def test_max_findings_limits_response():
    diff = make_diff(
        added_lines=[
            "eval(userInput);",
            "console.log(value);",
        ]
    )

    response = submit(
        diff,
        key="pytest-max-findings-001",
        max_findings=1,
    )

    assert response.status_code == 202

    result = wait_for_job(
        response.json()["jobId"]
    )

    assert result["status"] == "done"
    assert len(result["findings"]) == 1

    assert result["usage"]["inputBytes"] > 0


def test_sse_replays_completed_job():
    diff = make_diff(
        added_lines=[
            "eval(userInput);",
            "console.log(value);",
        ]
    )

    response = submit(
        diff,
        key="pytest-sse-001",
    )

    assert response.status_code == 202

    job_id = response.json()["jobId"]

    result = wait_for_job(job_id)

    assert result["status"] == "done"

    stream = client.get(
        f"/v1/reviews/{job_id}/stream",
        headers=AUTH_HEADERS,
    )

    assert stream.status_code == 200
    assert stream.headers["content-type"].startswith(
        "text/event-stream"
    )

    body = stream.text

    assert "event: status" in body
    assert "queued" in body
    assert "event: finding" in body
    assert "MOCK-001" in body
    assert "MOCK-007" in body
    assert "event: done" in body


def test_sse_unknown_job_returns_404():
    response = client.get(
        "/v1/reviews/00000000-0000-0000-0000-000000000000/stream",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404

    assert response.json()["error"]["code"] == "not_found"