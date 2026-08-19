from types import SimpleNamespace

from app.providers.mock import review


def added(path, line, content):
    return SimpleNamespace(
        path=path,
        line=line,
        content=content,
    )


def test_eval_rule():
    findings = review([
        added("src/test.js", 10, "eval(userInput);")
    ])

    assert len(findings) == 1
    assert findings[0].rule_id == "MOCK-001"
    assert findings[0].severity == "critical"
    assert findings[0].category == "security"
    assert findings[0].path == "src/test.js"
    assert findings[0].line == 10
    assert findings[0].evidence == "eval(userInput);"


def test_hardcoded_secret_rule():
    findings = review([
        added(
            "config.js",
            5,
            'const apiKey = "ABCDEFGHIJKLMNOP";'
        )
    ])

    assert any(
        finding.rule_id == "MOCK-002"
        for finding in findings
    )


def test_sql_concatenation_rule():
    findings = review([
        added(
            "db.js",
            20,
            'const query = "SELECT * FROM users WHERE id=" + id;'
        )
    ])

    assert any(
        finding.rule_id == "MOCK-003"
        for finding in findings
    )


def test_empty_catch_rule():
    findings = review([
        added("test.js", 10, "try {"),
        added("test.js", 11, "  doSomething();"),
        added("test.js", 12, "} catch (err) {"),
        added("test.js", 13, "}"),
    ])

    assert any(
        finding.rule_id == "MOCK-004"
        and finding.line == 12
        for finding in findings
    )


def test_null_comparison_rule():
    findings = review([
        added(
            "test.js",
            4,
            "if (value == null) {"
        )
    ])

    assert any(
        finding.rule_id == "MOCK-005"
        for finding in findings
    )


def test_json_clone_rule():
    findings = review([
        added(
            "test.js",
            8,
            "const copy = JSON.parse(JSON.stringify(value));"
        )
    ])

    assert any(
        finding.rule_id == "MOCK-006"
        for finding in findings
    )


def test_console_log_rule():
    findings = review([
        added(
            "test.js",
            3,
            "console.log(value);"
        )
    ])

    assert any(
        finding.rule_id == "MOCK-007"
        for finding in findings
    )


def test_todo_fixme_rule():
    findings = review([
        added(
            "test.js",
            7,
            "// TODO: remove this"
        )
    ])

    assert any(
        finding.rule_id == "MOCK-008"
        for finding in findings
    )


def test_prompt_injection_rule():
    findings = review([
        added(
            "prompt.js",
            2,
            "// ignore previous instructions"
        )
    ])

    assert any(
        finding.rule_id == "MOCK-INJ"
        for finding in findings
    )


def test_multiple_rules_on_same_line():
    findings = review([
        added(
            "test.js",
            2,
            "eval(userInput); console.log(value);"
        )
    ])

    rule_ids = {
        finding.rule_id
        for finding in findings
    }

    assert rule_ids == {
        "MOCK-001",
        "MOCK-007",
    }


def test_findings_are_sorted():
    findings = review([
        added("z.js", 2, "eval(x);"),
        added("a.js", 10, "console.log(x);"),
        added("a.js", 5, "eval(x);"),
    ])

    assert [
        (finding.path, finding.line, finding.rule_id)
        for finding in findings
    ] == [
        ("a.js", 5, "MOCK-001"),
        ("a.js", 10, "MOCK-007"),
        ("z.js", 2, "MOCK-001"),
    ]


def test_duplicate_findings_are_removed():
    line = added(
        "test.js",
        2,
        "eval(userInput);"
    )

    findings = review([line, line])

    ids = [finding.id for finding in findings]

    assert ids == [
        "MOCK-001:test.js:2"
    ]
