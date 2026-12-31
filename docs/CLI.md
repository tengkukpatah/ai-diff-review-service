# DiffGuard CLI

Use the CLI for a quick review in your terminal. It calls the same rule engine and model validator as the [HTTP service](API.md). It runs in one process without an API token, web server or review database.

## Install from a checkout

Use Python 3.11 or newer and Git. Open a terminal at the root of this checkout. The commands below install the CLI in an isolated environment. The installation stays linked to this checkout, so edits to the source take effect on the next run.

**Windows PowerShell**

Start in a project folder under your user profile. If you need a fresh checkout, use a regular PowerShell window and run these commands once.

```powershell
Set-Location -LiteralPath $HOME
git clone https://github.com/tengkukpatah/ai-diff-review-service.git diffguard-test
Set-Location -LiteralPath .\diffguard-test
```

If you are testing an open pull request, switch to its branch first (for example, `git switch feature/cli`). Run the following from the repository root. Check that the first line prints Python 3.11 or newer. Stop if any step fails.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\diffguard.exe review --file examples/review-demo.js
```

If the executable is missing, check the installation output above it for the first error. The installer creates `diffguard.exe` only after a successful install. If you move the checkout, create a fresh virtual environment in the new location.

**Linux or macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/diffguard review --file examples/review-demo.js
```

If you already have a project environment, reuse it and skip the first line. For the short commands below, activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. You can also call the executable by its full path from any other project. To run the API or tests as well, install `requirements.txt` in the same environment.

## Choose what to review

| Command | Lines reviewed |
| --- | --- |
| `diffguard review` or `diffguard review --staged` | Additions in the next commit, including newly staged files |
| `diffguard review --unstaged` | New edits in tracked files compared with the Git index |
| `diffguard review --branch main` | Committed additions since the common ancestor of main and HEAD |
| `diffguard review --file src/app.py` | Every line of one file, including an untracked file or a file outside Git |

Choose one source per run. Git modes cover the repository even when run in a subdirectory. They skip submodules, binary content and untracked files. If the review has no added text, check `git status --short`. A deletion by itself has no lines to review.

For example, stage one change, then keep editing the same file. The staged command checks the version you selected with `git add`. The unstaged command checks your later edits. Neither command modifies your staging area.

## Interpret the demo

The [demo](../examples/review-demo.js) deliberately uses `name == null` and leaves a `console.log` call. The first finding prompts you to decide whether to handle both null and undefined. That can be intentional in JavaScript. The second asks whether you still need the debugging output. The reviewer leaves both decisions to you.

## Local model

Start Ollama and install your preferred model, for example `ollama pull llama3.2:3b`. Run one of these commands.

```sh
diffguard review --staged --provider ollama
diffguard review --staged --model llama3.2:3b
```

The first uses the default model shown in the second. The CLI sends the selected added lines (all lines for `--file`) and file paths to `http://127.0.0.1:11434` only when explicitly requested. Use locally installed models for local inference. The CLI ignores the server's `.env` settings. A failed model request stops the review.

The input limit is 1 MiB of UTF-8 text. Git patches are grouped by file with a target of 64 KiB. A single file stays intact, so a large file can exceed the model context window.

## Reports and exit codes

```sh
diffguard review --min-severity medium
diffguard review --fail-on high --output review.json
diffguard review --output review.md
diffguard review --format json
```

Reports omit the raw evidence line. Review file paths and model-generated titles before sharing. Existing files are never overwritten. `--format text|json|markdown` overrides extension detection. The terminal shows progress on interactive stderr. Use `--no-color` or set `NO_COLOR` to disable colors.

| Exit | Meaning |
| --- | --- |
| 0 | Review completed without triggering the chosen threshold, including no changes |
| 1 | At least one finding reached the selected threshold |
| 2 | Invalid options, missing revision, unsupported input, model failure or report error |

In PowerShell, check `$LASTEXITCODE` immediately after a review. `--min-severity` filters the display, while `--fail-on` checks all findings. For example, a low finding can still trigger `--fail-on low` when only critical findings are visible.

## Optional project settings

Run `diffguard init` once inside a Git repository to create `.diffguard.toml` in the repository root.

```toml
min_severity = "low"
fail_on = "off"
```

Choose `low`, `medium`, `high` or `critical`. Only `fail_on` also accepts `off`. Command-line flags override these values. Outside Git, file mode looks in the current directory. Project settings cannot enable Ollama.
