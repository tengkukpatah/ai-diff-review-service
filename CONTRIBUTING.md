# Contributing

Follow the [local setup](README.md#run-locally) with Python 3.11 or newer. Create a branch for one change. Include a minimal patch that reproduces the issue and a regression test under `tests/`. Use synthetic examples and omit tokens, personal data, proprietary diffs and local databases.

For CLI development, install the checkout with `python -m pip install -e .` in your project environment. Run the [demo](docs/CLI.md#interpret-the-demo) and compare the output with the README. CLI integration tests use temporary Git repositories.

## Verify a change

Use the [CI commands](docs/CI.md#reproduce-the-checks-locally) to check lint and coverage. Run the [test suite](README.md#tests) in a separate terminal. The suite overrides the token and database settings and uses a temporary SQLite database.

Mock Ollama HTTP responses in automated tests so contributors can run them offline. For changes to model behavior, also describe any manual checks, model tag and observed limitations.

Include the user-visible behavior, test results and any configuration changes in the pull request. Update the API reference and changelog when behavior changes.
