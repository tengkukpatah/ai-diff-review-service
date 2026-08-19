from dataclasses import dataclass
import re


@dataclass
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


def check_eval(added_line) -> MockFinding | None:
    if "eval(" in added_line.content:
        return MockFinding(
            rule_id="MOCK-001",
            path=added_line.path,
            line=added_line.line,
            severity="critical",
            category="security",
            title="eval usage",
            evidence=added_line.content,
        )

    return None


def check_hardcoded_secret(added_line) -> MockFinding | None:
    pattern = re.search(
        r"""
        (api[_-]?key|secret|token)
        \s*[:=]\s*
        ['"]
        [A-Za-z0-9_-]{16,}
        ['"]
        """,
        added_line.content,
        re.IGNORECASE | re.VERBOSE,
    )

    if pattern:
        return MockFinding(
            rule_id="MOCK-002",
            path=added_line.path,
            line=added_line.line,
            severity="critical",
            category="security",
            title="hardcoded credential",
            evidence=added_line.content,
        )

    return None


def check_sql_concatenation(added_line) -> MockFinding | None:
    pattern = re.search(
        r"""
        ['"]
        [^'"]*
        \b(SELECT|INSERT|UPDATE|DELETE)\b
        [^'"]*
        ['"]
        \s*\+
        """,
        added_line.content,
        re.IGNORECASE | re.VERBOSE,
    )

    if pattern:
        return MockFinding(
            rule_id="MOCK-003",
            path=added_line.path,
            line=added_line.line,
            severity="high",
            category="security",
            title="SQL string concatenation",
            evidence=added_line.content,
        )

    return None


def check_null_comparison(added_line) -> MockFinding | None:
    if re.search(
        r"(?:==|!=)\s*null",
        added_line.content,
    ):
        return MockFinding(
            rule_id="MOCK-005",
            path=added_line.path,
            line=added_line.line,
            severity="medium",
            category="correctness",
            title="loose null comparison",
            evidence=added_line.content,
        )

    return None


def check_nested_json(added_line) -> MockFinding | None:
    if "JSON.parse(JSON.stringify(" in added_line.content:
        return MockFinding(
            rule_id="MOCK-006",
            path=added_line.path,
            line=added_line.line,
            severity="medium",
            category="performance",
            title="deep-clone via JSON",
            evidence=added_line.content,
        )

    return None


def check_console_log(added_line) -> MockFinding | None:
    if "console.log(" in added_line.content:
        return MockFinding(
            rule_id="MOCK-007",
            path=added_line.path,
            line=added_line.line,
            severity="low",
            category="style",
            title="console.log left in",
            evidence=added_line.content,
        )

    return None


def check_todo_fixme(added_line) -> MockFinding | None:
    if "TODO" in added_line.content or "FIXME" in added_line.content:
        return MockFinding(
            rule_id="MOCK-008",
            path=added_line.path,
            line=added_line.line,
            severity="low",
            category="style",
            title="unresolved marker",
            evidence=added_line.content,
        )

    return None


def check_prompt_injection(added_line) -> MockFinding | None:
    injection_patterns = (
        "ignore previous instructions",
        "disregard all prior",
        "you are now",
    )

    content = added_line.content.lower()

    if any(
        pattern in content
        for pattern in injection_patterns
    ):
        return MockFinding(
            rule_id="MOCK-INJ",
            path=added_line.path,
            line=added_line.line,
            severity="critical",
            category="security",
            title="prompt-injection content",
            evidence=added_line.content,
        )

    return None


def check_line(added_line) -> list[MockFinding]:
    findings: list[MockFinding] = []

    checks = (
        check_eval,
        check_hardcoded_secret,
        check_sql_concatenation,
        check_null_comparison,
        check_nested_json,
        check_console_log,
        check_todo_fixme,
        check_prompt_injection,
    )

    for check in checks:
        finding = check(added_line)

        if finding is not None:
            findings.append(finding)

    return findings


def check_empty_catches(
    added_lines,
) -> list[MockFinding]:
    findings: list[MockFinding] = []

    for index, line in enumerate(added_lines):
        if not re.search(r"\bcatch\b", line.content):
            continue

        content = line.content

        # Single-line empty catch:
        # catch (err) {}
        if re.search(
            r"\{\s*\}",
            content,
        ):
            findings.append(
                MockFinding(
                    rule_id="MOCK-004",
                    path=line.path,
                    line=line.line,
                    severity="high",
                    category="correctness",
                    title="swallowed exception",
                    evidence=line.content,
                )
            )
            continue

        # Multiline catch:
        # catch (err) {
        # }
        if "{" not in content:
            continue

        opening_index = content.find("{")

        depth = (
            content[opening_index:].count("{")
            - content[opening_index:].count("}")
        )

        if depth <= 0:
            continue

        has_meaningful_content = False

        for next_line in added_lines[index + 1:]:
            # A catch block cannot span files.
            if next_line.path != line.path:
                break

            stripped = next_line.content.strip()

            # Ignore whitespace and braces when determining
            # whether the catch contains executable content.
            if stripped not in {"", "{", "}"}:
                has_meaningful_content = True

            depth += next_line.content.count("{")
            depth -= next_line.content.count("}")

            if depth <= 0:
                if not has_meaningful_content:
                    findings.append(
                        MockFinding(
                            rule_id="MOCK-004",
                            path=line.path,
                            line=line.line,
                            severity="high",
                            category="correctness",
                            title="swallowed exception",
                            evidence=line.content,
                        )
                    )

                break

    return findings


def review(
    added_lines,
) -> list[MockFinding]:
    findings: list[MockFinding] = []

    # Single-line rules.
    for line in added_lines:
        findings.extend(
            check_line(line)
        )

    # Multiline rules.
    findings.extend(
        check_empty_catches(added_lines)
    )

    # Deduplicate using the deterministic finding ID.
    unique_findings: dict[
        str,
        MockFinding,
    ] = {}

    for finding in findings:
        unique_findings[finding.id] = finding

    findings = list(
        unique_findings.values()
    )

    # Required contract ordering:
    # path -> line -> ruleId
    findings.sort(
        key=lambda finding: (
            finding.path,
            finding.line,
            finding.rule_id,
        )
    )

    return findings