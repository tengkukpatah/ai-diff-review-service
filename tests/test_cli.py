"""Real Git integration checks and offline model response fixtures."""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from click.testing import CliRunner

from diffguard.cli import main


def git(*args):
    return subprocess.check_output(["git", *args], text=True)


def invoke(*args, code=0):
    result = CliRunner().invoke(main, list(args))
    assert result.exit_code == code, (result.output, result.exception)
    return result


def report(*args, code=0):
    res = invoke("review", *args, "--format", "json", code=code)
    return json.loads(res.stdout)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Test")
    git("config", "commit.gpgsign", "false")
    git("config", "core.autocrlf", "false")
    path = Path("demo file.js")
    path.write_text("const x = 1;\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "base")
    return path


def test_staged_vs_worktree_and_subdirectories(repo, monkeypatch):
    repo.write_text("const x = 1;\neval(x);\n")
    git("add", ".")
    repo.write_text("const x = 1;\neval(x);\nconsole.log(x);\n")
    Path("untracked.py").write_text("eval(x)\n")
    before = git("status", "--porcelain")
    Path("sub").mkdir()
    monkeypatch.chdir("sub")
    assert report() == report("--staged")
    staged = report()
    assert staged["lines"] == 1 and staged["total"] == 1
    assert staged["findings"][0]["path"] == "demo file.js"
    assert staged["findings"][0]["line"] == 2
    assert report("--unstaged")["findings"][0]["line"] == 3
    assert git("status", "--porcelain") == before


def test_branch_ignores_pending_edits(repo):
    git("switch", "-qc", "topic")
    repo.write_text("console.log(1);\n")
    git("commit", "-qam", "one change")
    repo.write_text("eval(x);\n")
    git("add", ".")
    assert report("--branch", "main")["findings"][0]["ruleId"] == "MOCK-007"
    invoke("review", "--branch", "missing", code=2)
    invoke("review", "--branch=--help", code=2)


def test_no_changes_deletions_and_binary_files(repo):
    assert report()["lines"] == 0
    repo.unlink()
    Path("blob.dat").write_bytes(b"\x00\x01")
    git("add", "-A")
    data = report()
    assert data["lines"] == 0 and data["binaryFiles"] == 1
    assert "No added text" in invoke("review").stdout


def test_staged_new_file_without_first_commit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    Path("café.py").write_text("eval(x)", encoding="utf-8")
    git("add", ".")
    item = report()["findings"][0]
    assert item["path"] == "café.py" and item["line"] == 1


def test_file_without_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    invoke("review", code=2)
    Path("app.py").write_bytes(b"# first\r\neval(user_input)\r\n")
    data = report("--file", "app.py")
    assert data["lines"] == 2
    assert data["findings"][0]["line"] == 2
    assert not Path("review.db").exists()
    invoke("review", "--file", "app.py", "--staged", code=2)


def test_config_filter_and_exit_codes(repo):
    invoke("init")
    config = Path(".diffguard.toml")
    config.write_text('min_severity = "medium"\nfail_on = "critical"\n')
    invoke("init", code=2)
    repo.write_text("console.log(x);\neval(x);\n")
    data = report("--unstaged", code=1)
    assert data["total"] == 2
    assert [f["severity"] for f in data["findings"]] == ["critical"]
    overridden = report("--unstaged", "--min-severity", "low", "--fail-on", "off")
    assert len(overridden["findings"]) == 2
    assert not overridden["failed"]
    repo.write_text("console.log(x);\n")
    assert report("--unstaged", "--fail-on", "low", code=1)["findings"] == []


@pytest.mark.parametrize(
    "config", ["bad =", 'provider="ollama"', 'min_severity="severe"']
)
def test_invalid_config(repo, config):
    Path(".diffguard.toml").write_text(config)
    assert ".diffguard.toml" in invoke("review", code=2).stderr


def test_reports_are_new_files_and_exclude_source(repo):
    repo.write_text("eval(userInput);\n")
    args = ["review", "--file", str(repo)]
    invoke(*args, "--output", "results.json", "--fail-on", "high", code=1)
    path = Path("results.json")
    text = path.read_text()
    assert json.loads(text)["failed"] and "userInput" not in text
    invoke(*args, "--output", str(path), code=2)
    assert path.read_text() == text
    invoke(*args, "--output", "results.md")
    md = Path("results.md").read_text()
    assert md.startswith("# ") and "critical" in md and "userInput" not in md
    assert "\x1b" not in invoke(*args, "--no-color").stdout


@pytest.mark.parametrize(
    "body",
    [b"\x00", b"\xff", b"x" * (1024 * 1024 + 1)],
    ids=["binary", "encoding", "oversize"],
)
def test_bad_file_inputs(repo, body):
    repo.write_bytes(body)
    invoke("review", "--file", str(repo), code=2)


def test_ollama_is_explicit_and_local(repo):
    repo.write_text("eval(userInput);\n")
    Path(".env").write_text("OLLAMA_BASE_URL=https://example.invalid\n")
    reply = httpx.Response(
        200,
        request=httpx.Request("POST", "http://localhost/"),
        json={"message": {"content": '{"findings":[]}'}},
    )
    with patch("app.providers.llm.httpx.post", return_value=reply) as post:
        assert report("--unstaged")["total"] == 1
        post.assert_not_called()
        data = report("--unstaged", "--model", "example:3b")
        assert data["model"] == "example:3b" and data["provider"] == "ollama"
        assert post.call_args.args[0] == "http://127.0.0.1:11434/api/chat"
        assert post.call_args.kwargs["json"]["model"] == "example:3b"
        assert report("--unstaged", "--provider", "ollama")["model"] == "llama3.2:3b"
        invoke("review", "--model", "m", "--provider", "rules", code=2)
        post.side_effect = httpx.ConnectError("no server")
        result = invoke(
            "review", "--unstaged", "--provider", "ollama", "--output", "r.json", code=2
        )
        assert "ollama list" in result.stderr and not Path("r.json").exists()


def test_demo_and_severity_threshold():
    demo = Path(__file__).resolve().parents[1] / "examples" / "review-demo.js"
    result = report("--file", str(demo), "--fail-on", "medium", code=1)
    assert [(f["line"], f["severity"]) for f in result["findings"]] == [
        (2, "medium"),
        (3, "low"),
    ]


def test_unmerged_changes_are_not_silently_reported_as_clean(repo):
    git("switch", "-qc", "topic")
    repo.write_text("const x = 2;\n")
    git("commit", "-qam", "topic")
    git("switch", "-q", "main")
    repo.write_text("const x = 3;\n")
    git("commit", "-qam", "main")
    with pytest.raises(subprocess.CalledProcessError):
        git("merge", "topic")
    assert "conflicts" in invoke("review", "--staged", code=2).stderr
