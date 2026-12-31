"""Review changes from a terminal without starting the web service."""

import os
import sys
import tomllib
from pathlib import Path

import click

from app.providers import llm, mock
from app.utils.diff_parser import InvalidDiffError
from diffguard import sources
from diffguard.benchmark import benchmark
from diffguard.reports import LEVELS, at_least, describe, emit

CONFIG = ".diffguard.toml"
TEMPLATE = """# CLI options override these settings. Ollama always requires an explicit flag.
min_severity = "low"
fail_on = "off"
"""


def settings(directory: Path) -> dict:
    path = directory / CONFIG
    if not path.exists():
        return {}
    try:
        with path.open("rb") as stream:
            values = tomllib.load(stream)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid TOML in {CONFIG}.") from exc
    allowed = {"min_severity": LEVELS, "fail_on": ["off", *LEVELS]}
    for key, value in values.items():
        if key not in allowed or value not in allowed[key]:
            raise ValueError(
                f"Invalid {CONFIG} option. Check min_severity and fail_on."
            )
    return values


@click.group()
def main():
    """DiffGuard reviews source changes locally using rules or Ollama."""


main.add_command(benchmark)


@main.command()
def init():
    """Create optional review settings at the root of this Git project."""
    try:
        with (sources.root() / CONFIG).open("x", encoding="utf-8") as stream:
            stream.write(TEMPLATE)
    except FileExistsError as exc:
        raise click.UsageError(
            f"{CONFIG} already exists. Edit it to change settings."
        ) from exc
    except (OSError, ValueError) as exc:
        raise click.UsageError(str(exc)) from exc
    click.echo(f"Created {CONFIG} in the repository root.")


def scan(inputs: sources.Changes, model: str | None) -> list[mock.MockFinding]:
    unique = {}
    for i, lines in enumerate(inputs.groups, start=1):
        if sys.stderr.isatty():
            click.echo(f"Reviewing group {i} of {len(inputs.groups)}...", err=True)
        findings = llm.review(lines, model=model) if model else mock.review(lines)
        for item in findings:
            unique[item.id] = item
    return sorted(unique.values(), key=lambda f: (f.path, f.line, f.rule_id))


@main.command()
@click.option(
    "--staged", is_flag=True, help="Review changes ready to commit (default)."
)
@click.option(
    "--unstaged", is_flag=True, help="Review edits to tracked files since git add."
)
@click.option(
    "--branch",
    metavar="BASE",
    help="Review committed changes from the merge base to HEAD.",
)
@click.option(
    "--file",
    "file_path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Review every line of one UTF-8 source file.",
)
@click.option(
    "--provider",
    type=click.Choice(["rules", "ollama"]),
    help="Default is rules. Ollama calls the local server.",
)
@click.option("--model", help="Select an Ollama model and enable Ollama.")
@click.option(
    "--min-severity", type=click.Choice(LEVELS), help="Hide findings below this level."
)
@click.option(
    "--fail-on",
    type=click.Choice(["off", *LEVELS]),
    help="Exit 1 for findings at or above this level.",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json", "markdown"]),
    help="Default is text or inferred from the output suffix.",
)
@click.option(
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write a new .json, .md or text report.",
)
@click.option("--no-color", is_flag=True, help="Disable terminal colors.")
@click.pass_context
def review(
    ctx,
    staged,
    unstaged,
    branch,
    file_path,
    provider,
    model,
    min_severity,
    fail_on,
    fmt,
    output,
    no_color,
):
    """Review one source. Exit 0 on success, 1 on a threshold match, or 2 on error."""
    if sum([staged, unstaged, branch is not None, file_path is not None]) > 1:
        raise click.UsageError(
            "Choose one of --staged, --unstaged, --branch or --file."
        )
    if model is not None and (provider == "rules" or not model.strip()):
        raise click.UsageError(
            "--model requires a nonempty Ollama model name and cannot use --provider rules."
        )
    if output and output.exists():
        raise click.UsageError("Output already exists. Choose a new report path.")
    provider = provider or ("ollama" if model else "rules")
    if provider == "ollama":
        model = model or "llama3.2:3b"

    try:
        if file_path:
            try:
                directory = sources.root()
            except ValueError:
                directory = Path.cwd()
            inputs = sources.single_file(file_path)
        else:
            directory = sources.root()
            inputs = sources.changes(branch=branch, unstaged=unstaged)
        defaults = settings(directory)
        minimum = min_severity or defaults.get("min_severity", "low")
        threshold = fail_on or defaults.get("fail_on", "off")
        findings = scan(inputs, model)
        failed = threshold != "off" and any(
            at_least(f.severity, threshold) for f in findings
        )
        report = {
            "source": inputs.label,
            "provider": provider,
            "model": model,
            "lines": sum(len(group) for group in inputs.groups),
            "binaryFiles": inputs.binary_files,
            "total": len(findings),
            "minSeverity": minimum,
            "failOn": threshold,
            "failed": failed,
            "findings": [
                describe(f) for f in findings if at_least(f.severity, minimum)
            ],
        }
        color = sys.stdout.isatty() and not no_color and "NO_COLOR" not in os.environ
        emit(report, fmt, output, color)
    except llm.LLMProviderError as exc:
        raise click.UsageError(
            "Ollama review failed. Check the local server and installed model with ollama list."
        ) from exc
    except (InvalidDiffError, OSError, ValueError) as exc:
        raise click.UsageError(str(exc)) from exc
    if failed:
        ctx.exit(1)
