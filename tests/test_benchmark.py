"""Exercise the benchmark without network calls or model downloads."""

import json
from unittest.mock import patch

import httpx
import pytest
from click.testing import CliRunner

from app.providers import llm
from diffguard.benchmark import dataset, summarize
from diffguard.cli import main


def test_case_integrity():
    cases, digest = dataset()
    assert len(digest) == 64
    assert len({c["id"] for c in cases}) == len(cases) == 24
    assert sum(not c["expected"] for c in cases) == 12
    assert sum(len(c["expected"]) for c in cases) == 13
    for case in cases:
        assert case["reason"] and case["lines"] and case["path"]
        assert all("\n" not in line for line in case["lines"])
        labels = {(item["line"], item["category"]) for item in case["expected"]}
        assert len(labels) == len(case["expected"])
        for n, category in labels:
            assert 1 <= n <= len(case["lines"])
            assert category in {"security", "style", "performance", "correctness"}


def test_micro_scores_penalize_wrong_location_category_and_clean_false_alarms():
    a = ("x.py", 2, "style")
    b = ("x.py", 3, "correctness")
    result = summarize(
        [
            {"expected": [a, b], "predicted": [a, a, ("x.py", 3, "style")], "ms": 2},
            {"expected": [a], "predicted": [("y.py", 2, "style")], "ms": 1},
            {"expected": [], "predicted": [a], "ms": 8},
            {"expected": [a], "predicted": [("x.py", 1, "style")], "ms": 4},
        ]
    )
    assert result == {
        "tp": 1,
        "fp": 4,
        "fn": 3,
        "precision": 1 / 5,
        "recall": 1 / 4,
        "f1": 2 / 9,
        "medianMs": 3,
        "p95Ms": 8,
    }


def test_baseline_outside_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch.object(llm, "review", side_effect=AssertionError):
        result = CliRunner().invoke(main, ["benchmark", "--output", "report.json"])
    assert result.exit_code == 0, result.output
    report = json.loads((tmp_path / "report.json").read_text())
    (rules,) = report["results"]
    assert rules["model"] is None and len(rules["samples"]) == 24
    assert rules["summary"]["tp"] + rules["summary"]["fn"] == 13
    assert report["failedModels"] == []


def test_two_models_through_ollama_adapter(tmp_path):
    calls = []

    def respond(url, **kwargs):
        assert url == "http://127.0.0.1:11434/api/chat"
        payload = kwargs["json"]
        lines = json.loads(payload["messages"][1]["content"])
        assert all(set(line) == {"path", "line", "content"} for line in lines)
        calls.append(payload["model"])
        findings = []
        if (
            payload["model"] == "one"
            and lines[0]["path"] == "calc.py"
            and "eval" in lines[1]["content"]
        ):
            findings = [
                {
                    "ruleId": "custom",
                    "path": "calc.py",
                    "line": 2,
                    "category": "security",
                    "severity": "high",
                    "title": "Dynamic execution",
                    "evidence": lines[1]["content"],
                }
            ]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"message": {"content": json.dumps({"findings": findings})}},
        )

    output = tmp_path / "comparison.json"
    with patch.object(llm.httpx, "post", side_effect=respond):
        result = CliRunner().invoke(
            main,
            [
                "benchmark",
                "--model",
                "one",
                "--model",
                "two",
                "--repeat",
                "2",
                "--output",
                str(output),
            ],
        )
    assert result.exit_code == 0, result.output
    assert calls == ["one"] * 49 + ["two"] * 49
    rules, first, second = json.loads(output.read_text())["results"]
    assert (
        len(rules["samples"]) == len(first["samples"]) == len(second["samples"]) == 48
    )
    assert first["summary"]["tp"] == 2 and first["summary"]["fn"] == 24
    assert second["summary"]["precision"] is None
    assert second["summary"]["f1"] == 0


def test_model_failure_discards_incomplete_pass(tmp_path):
    output = tmp_path / "partial.json"
    with patch.object(llm, "review", side_effect=[[], [], llm.LLMProviderError()]):
        result = CliRunner().invoke(
            main, ["benchmark", "--model", "offline", "--output", str(output)]
        )
    assert result.exit_code == 1 and "incomplete" in result.output
    report = json.loads(output.read_text())
    assert report["failedModels"] == ["offline"]
    assert [r["model"] for r in report["results"]] == [None]


@pytest.mark.parametrize(
    "args", [["--model", " "], ["--repeat", "0"], ["--model", "one", "--model", "one"]]
)
def test_invalid_options(args):
    assert CliRunner().invoke(main, ["benchmark", *args]).exit_code == 2


def test_existing_report_preserved(tmp_path):
    output = tmp_path / "existing.json"
    output.write_text("original")
    result = CliRunner().invoke(main, ["benchmark", "--output", str(output)])
    assert result.exit_code == 2
    assert output.read_text() == "original"
