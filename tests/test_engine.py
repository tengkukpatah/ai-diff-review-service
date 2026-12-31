import asyncio
import json
import threading
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.reviews import stream_events
from app.core.config import settings
from app.database.db import SessionLocal
from app.main import app
from app.models.job import Job
from app.providers import mock
from app.schemas.review import ReviewRequest
from app.services import review_worker
from app.services.review_service import ReviewService
from app.utils.diff_parser import AddedLine
from tests.test_api import AUTH_HEADERS, client, make_diff, submit, wait_for_job
from tests.test_chunking import make_large_file_diff


@pytest.mark.parametrize(
    "path, line",
    [
        ("demo.js", "// Never use eval(userInput);"),
        ("demo.js", 'const example = "console.log(test)";'),
        ("demo.js", "const x = user === null;"),
        ("demo.js", "if (x !== null) {}"),
        ("demo.js", "try {} catch (err) { throw err; }"),
        ("demo.js", "const text = `éval console.log(x)`;"),
        ("demo.py", 'message = "eval(x)"'),
        ("demo.py", '# api_key = "ABCDEFGHIJKLMNOP"'),
    ],
)
def test_false_positives(path, line):
    assert mock.review([AddedLine(path, 1, line)]) == []


def test_parse_contiguous_lines_and_preserve_raw_evidence():
    lines = [
        AddedLine("a.js", i, s)
        for i, s in enumerate(
            [
                "/*",
                "eval(x);",
                "*/",
                'const label = "é"; eval (x);',
                "try {} catch (e) {",
            ],
            start=1,
        )
    ]
    lines.append(AddedLine("a.js", 7, "}"))
    results = mock.review(lines)
    assert [(f.line, f.evidence) for f in results] == [(4, lines[3].content)]


def response(payload):
    return httpx.Response(
        200,
        request=httpx.Request("POST", "http://localhost/api/chat"),
        json={"message": {"content": json.dumps(payload)}},
    )


def llm_review(diff, key=None):
    res = submit(diff, key=key, provider="llm")
    assert res.status_code == 202
    return wait_for_job(res.json()["jobId"])


def test_llm_rejects_bad_references_and_contradictions():
    line = "const value = 2;"
    valid = {
        "ruleId": "LLM-001",
        "title": "Unnecessary variable",
        "path": "test.js",
        "line": 2,
        "evidence": line,
        "severity": "low",
        "category": "style",
    }
    cases = [None, {}, valid, valid]
    for i, edit in enumerate(
        [
            {"line": 1},
            {"line": "2"},
            {"line": 2.5},
            {"path": "other.js"},
            {"evidence": "x"},
            {"severity": "other"},
            {"category": "other"},
            {"title": None},
            {"title": " "},
            {"title": "Division by zero"},
            {"title": "Unsafe eval usage"},
        ]
    ):
        cases.append({**valid, "ruleId": str(i), **edit})
    with patch(
        "app.providers.llm.httpx.post", return_value=response({"findings": cases})
    ):
        result = llm_review(make_diff(added_lines=[line]))
    assert [f["ruleId"] for f in result["findings"]] == ["LLM-001"]


def test_cache_key_is_model_specific_and_retries_keep_original_job(monkeypatch):
    diff = make_diff()
    with patch(
        "app.providers.llm.httpx.post", return_value=response({"findings": []})
    ) as call:
        original = llm_review(diff, key="first")
        assert llm_review(diff)["usage"]["cacheHit"]
        monkeypatch.setattr(settings, "OLLAMA_MODEL", "different-model")
        assert llm_review(diff, key="first")["jobId"] == original["jobId"]
        assert not llm_review(diff)["usage"]["cacheHit"]
        assert call.call_count == 2
        assert call.call_args.kwargs["trust_env"] is False


def test_real_calls_per_chunk_and_global_order(monkeypatch):
    monkeypatch.setattr(settings, "CHUNK_BYTES", 50)
    diff = "".join(make_large_file_diff(name, "eval(x);") for name in ("z.js", "a.js"))
    with patch.object(mock, "review", wraps=mock.review) as call:
        result = wait_for_job(submit(diff).json()["jobId"])
    assert result["usage"]["chunks"] == call.call_count == 2
    assert [[line.path for line in args.args[0]] for args in call.call_args_list] == [
        ["z.js"],
        ["a.js"],
    ]
    assert [f["path"] for f in result["findings"]] == ["a.js", "z.js"]


def test_llm_failure_is_terminal_and_replayable():
    with patch(
        "app.providers.llm.httpx.post",
        return_value=response({"findings": "private content"}),
    ):
        result = llm_review(make_diff())
    assert result["status"] == "failed"
    stream = client.get(f"/v1/reviews/{result['jobId']}/stream", headers=AUTH_HEADERS)
    assert '"status": "failed"' in stream.text
    assert "private content" not in stream.text


def queued(diff, key=None):
    with SessionLocal() as db:
        job, schedule = ReviewService.create_review(db, ReviewRequest(diff=diff), key)
        return job.id, schedule


def test_retry_does_not_schedule_duplicate_or_repeat_finished_work():
    job_id, schedule = queued(make_diff(), "retry")
    assert schedule
    assert queued(make_diff(), "retry") == (job_id, False)
    with patch.object(mock, "review", wraps=mock.review) as review:
        review_worker.process_review(job_id)
        review_worker.process_review(job_id)
        assert review.call_count == 1


def test_sse_follows_active_job_and_resumes_after_last_event():
    job_id, _ = queued(make_diff(added_lines=["eval(x);"]))

    async def listen():
        stream = stream_events(job_id, 0)
        first = await anext(stream)
        assert "queued" in first
        pending = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.05)
        assert not pending.done()
        await asyncio.to_thread(review_worker.process_review, job_id)
        assert "running" in await pending
        rest = [event async for event in stream]
        assert "finding" in rest[0] and "done" in rest[-1]
        return rest[0].splitlines()[0].split()[-1]

    event_id = asyncio.run(asyncio.wait_for(listen(), timeout=5))
    res = client.get(
        f"/v1/reviews/{job_id}/stream",
        headers={**AUTH_HEADERS, "Last-Event-ID": event_id},
    )
    assert res.text.count("event:") == 1 and "event: done" in res.text


def test_worker_capacity_limits_running_jobs():
    ids = [queued(make_diff(path=f"case{i}.js"))[0] for i in range(5)]
    arrived = threading.Barrier(5, timeout=10)
    release = threading.Event()

    def slow_review(lines):
        if not release.is_set():
            arrived.wait()
            assert release.wait(10)
        return []

    async def run():
        work = [asyncio.create_task(review_worker.schedule_review(i)) for i in ids]
        try:
            await asyncio.to_thread(arrived.wait)
            with SessionLocal() as db:
                assert db.query(Job).filter_by(status="running").count() == 4
                assert db.query(Job).filter_by(status="queued").count() == 1
        finally:
            release.set()
            await asyncio.gather(*work)

    with patch.object(mock, "review", side_effect=slow_review):
        asyncio.run(run())
    assert all(wait_for_job(job_id)["status"] == "done" for job_id in ids)


def test_restart_finishes_abandoned_jobs():
    job_id, _ = queued(make_diff())
    with TestClient(app) as active:
        assert (
            active.get(f"/v1/reviews/{job_id}", headers=AUTH_HEADERS).json()["status"]
            == "failed"
        )


def test_single_rate_limit_and_retry_after(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1)
    assert submit(make_diff()).status_code == 202
    blocked = submit(make_diff())
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
    assert client.get("/spec").json()["limits"]["rateLimitPerMinute"] == 1
    with TestClient(app, client=("other", 123)) as other:
        assert (
            other.post(
                "/v1/reviews", headers=AUTH_HEADERS, json={"diff": make_diff()}
            ).status_code
            == 202
        )


def test_body_limit_handles_streamed_upload(monkeypatch):
    monkeypatch.setattr(settings, "MAX_PAYLOAD_BYTES", 8)
    res = client.post(
        "/v1/reviews", headers=AUTH_HEADERS, content=iter([b"12345", b"6789"])
    )
    assert res.status_code == 413


def test_unset_token_disables_reviews(monkeypatch):
    monkeypatch.setattr(settings, "API_TOKEN", "")
    assert submit(make_diff()).status_code == 401


def test_readme_quickstart():
    import re
    from pathlib import Path

    docs = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    expected, body = [
        json.loads(block)
        for block in re.findall(r"```json\n(.*?)\n```", docs, re.DOTALL)
    ]
    result = client.post("/v1/reviews", headers=AUTH_HEADERS, json=body)
    assert result.status_code == 202
    assert wait_for_job(result.json()["jobId"])["findings"] == [expected]
