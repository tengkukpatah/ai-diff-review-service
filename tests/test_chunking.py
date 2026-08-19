import time

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

AUTH_HEADERS = {
    "Authorization": "Bearer super-secret-token"
}


def make_large_file_diff(
    path,
    content,
):
    return f"""diff --git a/{path} b/{path}
--- a/{path}
+++ b/{path}
@@ -1,1 +1,2 @@
 const value = 1;
+{content}
"""


def make_multi_file_diff():
    files = [
        ("chunk-a.js", "A" * 40000),
        ("chunk-b.js", "B" * 40000),
        ("chunk-c.js", "C" * 10000),
    ]

    return "\n".join(
        make_large_file_diff(path, content)
        for path, content in files
    )


def wait_for_job(job_id, timeout=30):
    deadline = time.time() + timeout

    while time.time() < deadline:
        response = client.get(
            f"/v1/reviews/{job_id}",
            headers=AUTH_HEADERS,
        )

        assert response.status_code == 200

        result = response.json()

        if result["status"] in {"done", "failed"}:
            return result

        time.sleep(0.05)

    raise AssertionError(
        f"Job {job_id} did not finish within {timeout} seconds"
    )


def submit(diff, key):
    return client.post(
        "/v1/reviews",
        json={
            "diff": diff,
            "options": {
                "provider": "mock",
                "maxFindings": 100,
            },
        },
        headers={
            **AUTH_HEADERS,
            "Idempotency-Key": key,
        },
    )


def test_single_large_file_is_one_chunk():
    diff = make_large_file_diff(
        "large.js",
        "A" * 70000,
    )

    response = submit(
        diff,
        "pytest-chunk-single-001",
    )

    assert response.status_code == 202

    result = wait_for_job(
        response.json()["jobId"]
    )

    assert result["status"] == "done"

    assert result["usage"]["inputBytes"] > 65536
    assert result["usage"]["chunks"] == 1


def test_multiple_files_are_split_at_file_boundaries():
    diff = make_multi_file_diff()

    response = submit(
        diff,
        "pytest-chunk-multi-001",
    )

    assert response.status_code == 202

    result = wait_for_job(
        response.json()["jobId"]
    )

    assert result["status"] == "done"

    assert result["usage"]["inputBytes"] > 65536
    assert result["usage"]["chunks"] == 2


def test_finding_is_preserved_when_file_is_large():
    large_content = "A" * 40000

    diff = "\n".join([
        make_large_file_diff(
            "safe.js",
            large_content,
        ),
        """diff --git a/finding.js b/finding.js
--- a/finding.js
+++ b/finding.js
@@ -1,1 +1,3 @@
 const value = 1;
+eval(userInput);
+console.log(value);
""",
    ])

    response = submit(
        diff,
        "pytest-chunk-finding-001",
    )

    assert response.status_code == 202

    result = wait_for_job(
        response.json()["jobId"]
    )

    assert result["status"] == "done"

    rule_ids = {
        finding["ruleId"]
        for finding in result["findings"]
    }

    assert "MOCK-001" in rule_ids
    assert "MOCK-007" in rule_ids


def test_chunked_results_are_ordered():
    diff = "\n".join([
        make_large_file_diff(
            "z-large.js",
            "A" * 40000,
        ),
        """diff --git a/a-finding.js b/a-finding.js
--- a/a-finding.js
+++ b/a-finding.js
@@ -1,1 +1,3 @@
 const value = 1;
+console.log(value);
+eval(userInput);
""",
    ])

    response = submit(
        diff,
        "pytest-chunk-order-001",
    )

    assert response.status_code == 202

    result = wait_for_job(
        response.json()["jobId"]
    )

    assert result["status"] == "done"

    ordering = [
        (
            finding["path"],
            finding["line"],
            finding["ruleId"],
        )
        for finding in result["findings"]
    ]

    assert ordering == sorted(ordering)
