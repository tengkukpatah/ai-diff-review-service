# Compare DiffGuard reviewers

Use the same synthetic Python and JavaScript changes to compare the built-in rules with local Ollama models. The command runs on the host without Docker, an API token or access to your Git changes. It sends only the bundled snippets to the selected reviewers.

## Run on Windows

From the repository root, create the environment once and check the baseline.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m diffguard benchmark
```

Start Ollama and run `ollama list`. Choose installed local tags. This example assumes you already have both models. Remove either `--model` option to try just one. The rules always run first.

```powershell
.\.venv\Scripts\python.exe -m diffguard benchmark --model llama3.2:3b --model gemma3:4b --output benchmark.json
```

On Linux or macOS, use `python3 -m venv .venv` and substitute `.venv/bin/python` for the Windows interpreter. The CLI calls Ollama at `127.0.0.1:11434` through the existing review adapter. It never downloads a model. A timeout, connection failure or unusable response stops that model's run. The command continues with the other models, saves complete results, lists failed tags in `failedModels` and exits with code 1. Choose a fresh filename each time.

## Read the baseline

The first rules run on the [24 cases](../diffguard/benchmark_cases.json) found 9 of 13 labelled issues. Of the 10 findings it returned, 9 matched the labels.

| Reviewer | True positives | False positives | False negatives | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Built-in rules | 9 | 1 | 4 | 90.0% | 69.2% | 78.3% |

The one false alarm, `query-b`, concatenates two constant strings. The SQL rule flags the concatenation even though neither part comes from a caller. All four misses are correctness issues.

| Case | Missed issue |
| --- | --- |
| `ratio-a` | Division by zero |
| `history-a` | A default list persists across calls |
| `last-a` | The index equals the array length |
| `exit-a` | A second return statement is unreachable |

Use these cases to inspect whether a model catches something the rules miss and how many new false alarms it introduces. The baseline contains no live model results.

## Scoring and timing

- The 12 pairs each contain a problematic snippet and a clean counterpart. Lines start at 1. Each case includes a rationale. Debug output and unresolved work markers count as style issues under this rubric.
- Only the added lines reach the reviewer. Expected labels and explanations stay in the scorer. It compares each reviewer's validated findings against unique (path, line, category) triples within each case and pass. Duplicates count once. A wrong category produces both a false positive and a miss. The match does not establish that the explanation, severity or suggested fix is correct.
- Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is 2TP / (2TP + FP + FN). Counts are pooled across cases and passes. An undefined score appears as `n/a` or JSON `null`.
- Each reviewer gets one unmeasured warm-up followed by 24 sequential calls per pass. The median and nearest-rank 95th percentile measure elapsed time per provider call in milliseconds. For Ollama this includes local HTTP, inference and response validation. The FastAPI queue and database are outside the measurement.
- The JSON report includes a dataset hash, repeat count, per-reviewer totals and individual samples with expected and predicted triples. A null model identifies the rules. To inspect individual errors in PowerShell, use the commands below.

```powershell
$report = Get-Content .\benchmark.json -Raw | ConvertFrom-Json
$report.results | ForEach-Object { $_.model; $_.summary }
$report.results[0].samples | Where-Object { $_.case -eq "query-b" } | ConvertTo-Json -Depth 5
```

For a comparison, keep the same machine, dataset hash, code revision and power settings. Record the model IDs from `ollama list`, hardware and Ollama version. Use `--repeat 3` to check variation. Each model then receives 73 requests including warm-up. Model outputs can vary with local settings. Repeated passes reuse the same examples.

**Scope.** These are provisional synthetic labels. They have not been independently reviewed. The suite includes examples tailored to existing rules and does not represent production accuracy. Before publishing general claims, independently check the labels and test on separate held-out changes.
