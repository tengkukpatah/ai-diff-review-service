"""Produce readable terminal output and stable, source-free reports."""

import json
import re
from pathlib import Path

import click

from app.providers.mock import MockFinding

COLORS = {"low": "cyan", "medium": "yellow", "high": "red", "critical": "bright_red"}
LEVELS = list(COLORS)


def at_least(level: str, threshold: str) -> bool:
    return LEVELS.index(level) >= LEVELS.index(threshold)


def clean(value: str) -> str:
    return "".join(c if c.isprintable() else " " for c in value)


def describe(item: MockFinding) -> dict:
    # Reports intentionally omit evidence because added lines can contain secrets.
    return {
        "path": item.path,
        "line": item.line,
        "severity": item.severity,
        "category": item.category,
        "ruleId": item.rule_id,
        "title": item.title,
    }


def markdown(value: str) -> str:
    return re.sub(r"([\\|`*_<>\[\]&])", r"\\\1", clean(value))


def render(report: dict, fmt: str, color: bool) -> str:
    if fmt == "json":
        return json.dumps(report, indent=2)
    findings = report["findings"]
    total = report["total"]
    if not report["lines"]:
        summary = "No added text lines to review."
    else:
        lines = report["lines"]
        line_word = "line" if lines == 1 else "lines"
        finding_word = "finding" if total == 1 else "findings"
        summary = f"{lines} {line_word} reviewed. Showing {len(findings)} of {total} {finding_word}."
    if report["binaryFiles"]:
        count = report["binaryFiles"]
        summary += f" Skipped {count} binary file{'s' if count != 1 else ''}."
    if report["failed"]:
        summary += f" Severity threshold reached ({report['failOn']})."
    heading = (
        f"DiffGuard | {report['source']} | {report['model'] or report['provider']}"
    )
    if fmt == "markdown":
        rows = ["# " + markdown(heading), "", summary]
        if findings:
            rows.extend(
                [
                    "",
                    "| Severity | Location | Finding | Rule |",
                    "| --- | --- | --- | --- |",
                ]
            )
        for f in findings:
            location = f"{f['path']}:{f['line']}"
            rows.append(
                f"| {f['severity']} | {markdown(location)} | {markdown(f['title'])} | {markdown(f['ruleId'])} |"
            )
    else:
        rows = [clean(heading), ""]
        for f in findings:
            level = f["severity"]
            label = level.upper().ljust(8)
            if color:
                label = click.style(label, fg=COLORS[level], bold=True)
            rows.append(
                label
                + clean(f"  {f['path']}:{f['line']}  {f['title']}  [{f['ruleId']}]")
            )
        if findings:
            rows.append("")
        rows.append(summary)
    return "\n".join(rows)


def emit(report: dict, fmt: str | None, output: Path | None, color: bool) -> None:
    if fmt is None and output:
        fmt = {".json": "json", ".md": "markdown"}.get(output.suffix.lower())
    text = render(report, fmt or "text", color and not output)
    if output is None:
        click.echo(text, color=color)
        return
    with output.open("x", encoding="utf-8") as stream:
        stream.write(text + "\n")
    click.echo(f"Saved {clean(str(output))}", err=True)
