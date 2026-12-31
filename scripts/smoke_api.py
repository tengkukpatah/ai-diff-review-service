"""Exercise the running API with a synthetic patch, then verify stored jobs by ID."""

import argparse
import json
import os
import time
from http.client import HTTPConnection
from uuid import UUID

PATCH = """diff --git a/demo.js b/demo.js
--- a/demo.js
+++ b/demo.js
@@ -1 +1,2 @@
 const x = 1;
+console.log(x);
"""


def request(path, *, token=None, body=None, expected=200):
    connection = HTTPConnection(
        "127.0.0.1", int(os.getenv("DIFFGUARD_PORT", "8000")), timeout=5
    )
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        connection.request(
            "POST" if body else "GET", path, json.dumps(body) if body else None, headers
        )
        response = connection.getresponse()
        if response.status != expected:
            raise SystemExit(
                f"{path} returned HTTP {response.status}, expected {expected}"
            )
        return json.load(response)
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify",
        type=UUID,
        help="Read a previous review after recreating the container.",
    )
    args = parser.parse_args()
    token = os.getenv("API_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set API_TOKEN in this terminal first.")
    if request("/health").get("status") != "ok":
        raise SystemExit("Health check failed.")
    job_id = args.verify
    if not job_id:
        job = request(
            "/v1/reviews",
            token=token,
            body={"diff": PATCH, "options": {"provider": "mock"}},
            expected=202,
        )
        job_id = UUID(job["jobId"])
    path = f"/v1/reviews/{job_id}"
    request(path, expected=401)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        result = request(path, token=token)
        if result["status"] == "failed":
            raise SystemExit("Review failed.")
        if result["status"] == "done":
            found = [(f["path"], f["line"], f["ruleId"]) for f in result["findings"]]
            if found != [("demo.js", 2, "MOCK-007")]:
                raise SystemExit("Unexpected findings for the smoke test.")
            print(job_id)
            return
        time.sleep(0.2)
    raise SystemExit("Timed out waiting for the review.")


if __name__ == "__main__":
    main()
