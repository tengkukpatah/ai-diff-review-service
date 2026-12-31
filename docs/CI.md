# Continuous integration

[GitHub Actions](https://github.com/tengkukpatah/ai-diff-review-service/actions/workflows/ci.yml) runs the [CI workflow](../.github/workflows/ci.yml) for pull requests targeting `main`, pushes to `main` and manual runs. A new commit supersedes an older run on the same branch or pull request.

| Check | What it verifies |
| --- | --- |
| Python 3.11 on Windows | Editable installation, the installed CLI command, lint checks and tests on the Windows development platform |
| Python 3.11 and 3.12 on Linux | The same checks on both supported development versions |
| Docker build and API smoke test | A clean image can submit a review, reject unauthorized reads and retrieve the stored result after container recreation |

Each Python job reports line and branch coverage for `app` and `diffguard`. Open the workflow run, select a Python job and expand **Summarize coverage**. The downloadable XML artifacts are retained for seven days. Coverage helps identify untested code. It does not measure model accuracy.

The Docker job generates a temporary token, uses the built-in provider and removes the disposable CI volume at the end. The workflow has read-only repository permissions. It does not publish images, send source code to a model or deploy a public service.

## Reproduce the checks locally

With the virtual environment active at the repository root, run the commands below. Stop on the first failure.

```sh
python -m pip install -r requirements.txt -e .
python -m pip check
diffguard review --file examples/review-demo.js --format json
python -m ruff check app diffguard scripts tests
python -m coverage run --branch --source=app,diffguard -m pytest -q
python -m coverage report --skip-covered
python -m coverage xml -o coverage.xml
```

Use the [Docker walkthrough](DOCKER.md) for the container check. The test suite uses temporary SQLite databases and simulated Ollama responses. It does not require a GitHub token, a GPU or a model download.
