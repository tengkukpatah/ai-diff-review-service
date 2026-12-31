"""Repeatable rules for common patterns in added lines."""

import re
from dataclasses import dataclass

from app.providers.syntax import inspect_lines


@dataclass(frozen=True)
class MockFinding:
    rule_id: str
    path: str
    line: int
    severity: str
    category: str
    title: str
    evidence: str

    @property
    def id(self) -> str:
        return f"{self.rule_id}:{self.path}:{self.line}"


EVAL = re.compile(r"\beval\s*\(")
NULL = re.compile(r"(?<![=!])(?:==|!=)\s*null\b")
CONSOLE = re.compile(r"\bconsole\s*\.\s*log\s*\(")
CLONE = re.compile(r"\bJSON\.parse\s*\(\s*JSON\.stringify\s*\(")
CREDENTIAL = re.compile(
    r"""\b(?:api[_-]?key|secret|token)\s*[:=]\s*['"][A-Za-z0-9_-]{16,}['"]""",
    re.IGNORECASE,
)
SQL = re.compile(
    r"""['"][^'"]*\b(?:SELECT|INSERT|UPDATE|DELETE)\b[^'"]*['"]\s*\+""", re.IGNORECASE
)
CATCH = re.compile(r"\bcatch\s*(?:\([^)]*\)\s*)?\{")
INJECTION = re.compile(
    r"ignore previous instructions|disregard all prior|you are now", re.IGNORECASE
)


def review(added_lines) -> list[MockFinding]:
    findings = {}

    def add(line, rule, severity, category, title):
        item = MockFinding(
            rule, line.path, line.line, severity, category, title, line.content
        )
        findings[item.id] = item

    pending = None
    previous = None
    for line, source in zip(added_lines, inspect_lines(added_lines), strict=True):
        code = source.code
        if EVAL.search(code):
            add(line, "MOCK-001", "critical", "security", "eval usage")
        if CREDENTIAL.search(source.with_strings):
            add(line, "MOCK-002", "critical", "security", "hardcoded credential")
        if SQL.search(source.with_strings):
            add(line, "MOCK-003", "high", "security", "SQL string concatenation")
        # Only the braces belonging to catch count. A gap can hide a handler.
        if previous and (previous.path != line.path or previous.line + 1 != line.line):
            pending = None
        if pending and code.strip():
            if code.lstrip().startswith("}"):
                add(pending, "MOCK-004", "high", "correctness", "swallowed exception")
            pending = None
        for match in CATCH.finditer(code):
            tail = code[match.end() :].lstrip()
            if tail.startswith("}"):
                add(line, "MOCK-004", "high", "correctness", "swallowed exception")
            elif not tail:
                pending = line
        previous = line
        if NULL.search(code):
            add(line, "MOCK-005", "medium", "correctness", "loose null comparison")
        if CLONE.search(code):
            add(line, "MOCK-006", "medium", "performance", "deep-clone via JSON")
        if CONSOLE.search(code):
            add(line, "MOCK-007", "low", "style", "console.log left in")
        if "TODO" in source.comments or "FIXME" in source.comments:
            add(line, "MOCK-008", "low", "style", "unresolved marker")
        if INJECTION.search(line.content):
            add(line, "MOCK-INJ", "critical", "security", "prompt-injection content")
    return sorted(findings.values(), key=lambda f: (f.path, f.line, f.rule_id))
