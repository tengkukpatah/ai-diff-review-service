# Contributing

Follow the [local setup](README.md#run-locally) with Python 3.12. Create a branch for one change. Include a minimal patch that reproduces the issue and a regression test under `tests/`. Use synthetic examples and omit tokens, personal data, proprietary diffs and local databases.

## Verify a change

Follow the [test instructions](README.md#tests) in a separate terminal. On Linux or macOS, use a disposable database.

```sh
work=$(mktemp -d)
API_TOKEN=super-secret-token DATABASE_URL="sqlite:///$work/review.db" .venv/bin/python -m pytest -q
```

Mock Ollama HTTP responses in automated tests so contributors can run them offline. For changes to model behavior, also describe any manual checks, model tag and observed limitations.

Include the user-visible behavior, test results and any configuration changes in the pull request. Update the API reference and changelog when behavior changes.
