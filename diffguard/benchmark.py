"""Compare DiffGuard providers on a fixed set of synthetic added lines."""

import hashlib
import json
from importlib.resources import files
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import click

from app.providers import llm, mock
from app.utils.diff_parser import AddedLine


def dataset():
    data = (
        files("diffguard").joinpath("benchmark_cases.json").read_text(encoding="utf-8")
    )
    cases = json.loads(data)
    canonical = json.dumps(cases, sort_keys=True).encode()
    return cases, hashlib.sha256(canonical).hexdigest()


def summarize(samples):
    tp = fp = fn = 0
    times = []
    for sample in samples:
        expected = {tuple(item) for item in sample["expected"]}
        predicted = {tuple(item) for item in sample["predicted"]}
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
        times.append(sample["ms"])
    times.sort()
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        "medianMs": median(times),
        "p95Ms": times[ceil(0.95 * len(times)) - 1],
    }


def measure(cases, model, repeat):
    def review(lines):
        return llm.review(lines, model=model) if model else mock.review(lines)

    # Load the provider once without disclosing any test case or expected label.
    review([AddedLine("warmup.py", 1, "value = 1")])
    samples = []
    for run in range(1, repeat + 1):
        for case in cases:
            path = case["path"]
            lines = [
                AddedLine(path, n, line) for n, line in enumerate(case["lines"], 1)
            ]
            start = perf_counter_ns()
            found = review(lines)
            elapsed = perf_counter_ns() - start
            samples.append(
                {
                    "case": case["id"],
                    "run": run,
                    "ms": elapsed / 1_000_000,
                    "expected": [
                        (path, item["line"], item["category"])
                        for item in case["expected"]
                    ],
                    "predicted": sorted({(f.path, f.line, f.category) for f in found}),
                }
            )
    return {"model": model, "summary": summarize(samples), "samples": samples}


def percent(value):
    return "n/a" if value is None else f"{value:.1%}"


@click.command()
@click.option(
    "--model", "models", multiple=True, help="Installed Ollama tag. Repeat to compare."
)
@click.option(
    "--repeat",
    type=click.IntRange(1, 100),
    default=1,
    show_default=True,
    help="Measured passes per reviewer.",
)
@click.option(
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Save a new JSON report with per-case measurements.",
)
def benchmark(models, repeat, output):
    """Benchmark rules and optional local Ollama models on bundled examples."""
    models = [name.strip() for name in models]
    if any(not name or not name.isprintable() for name in models) or len(
        set(models)
    ) != len(models):
        raise click.UsageError("Supply distinct, nonempty model tags.")
    if output and output.exists():
        raise click.UsageError("Output already exists. Choose a new report path.")

    cases, digest = dataset()
    results = []
    failures = []
    click.echo(
        f"{len(cases)} cases x {repeat} pass(es) per reviewer. One warm-up excluded."
    )
    click.echo(
        f"{'Reviewer':<24} {'TP':>4} {'FP':>4} {'FN':>4} {'Precision':>10} {'Recall':>8} {'F1':>8} {'Median ms':>10} {'p95 ms':>10}"
    )
    for model in [None, *models]:
        label = f"ollama/{model}" if model else "rules"
        if model:
            click.echo(f"Running {label}...", err=True)
        try:
            result = measure(cases, model, repeat)
        except llm.LLMProviderError:
            failures.append(model)
            click.echo(
                f"{label} failed. Check Ollama and the model tag. No score recorded.",
                err=True,
            )
            continue
        results.append(result)
        s = result["summary"]
        click.echo(
            f"{label:<24} {s['tp']:>4} {s['fp']:>4} {s['fn']:>4} "
            f"{percent(s['precision']):>10} {percent(s['recall']):>8} "
            f"{percent(s['f1']):>8} {s['medianMs']:>10.3f} {s['p95Ms']:>10.3f}"
        )
    if output:
        report = {
            "datasetSha256": digest,
            "cases": len(cases),
            "repeat": repeat,
            "results": results,
            "failedModels": failures,
        }
        try:
            with output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2)
                stream.write("\n")
        except OSError as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(f"Saved {output}")
    if failures:
        raise click.ClickException(
            "Benchmark incomplete. Only successful reviewers were scored."
        )
