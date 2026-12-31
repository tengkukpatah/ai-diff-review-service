"""Read changes without modifying the user's work tree or index."""

import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.utils.diff_parser import AddedLine, file_chunks, get_added_lines, parse_diff

MAX_BYTES = 1024 * 1024
CHUNK_BYTES = 64 * 1024


@dataclass
class Changes:
    label: str
    groups: list[list[AddedLine]]
    binary_files: int = 0


def git(*args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-c", "core.quotePath=false", *args],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ValueError("Install Git or use --file for a local source file.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Git took longer than 30 seconds.") from exc
    if result.returncode:
        raise ValueError("Git could not read this revision or working tree.")
    return result.stdout


def root() -> Path:
    try:
        return Path(git("rev-parse", "--show-toplevel").decode().rstrip("\r\n"))
    except ValueError as exc:
        raise ValueError(
            "Run inside a Git project with Git installed, or use --file PATH."
        ) from exc


def decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError(
            "Input exceeds 1 MiB. Review a smaller change or a single file."
        )
    if b"\x00" in data:
        raise ValueError("Cannot review binary input. Choose a UTF-8 text file.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The review input must be UTF-8 text.") from exc


def single_file(path: Path) -> Changes:
    if not path.is_file():
        raise ValueError("Choose a regular source file.")
    with path.open("rb") as stream:
        text = decode(stream.read(MAX_BYTES + 1))
    lines = [
        AddedLine(path.as_posix(), i, line)
        for i, line in enumerate(text.splitlines(), 1)
    ]
    return Changes(f"file {path}", [lines] if lines else [])


def changes(*, branch: str | None, unstaged: bool) -> Changes:
    args = [
        "diff",
        "--patch",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--no-relative",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--ignore-submodules=all",
    ]
    if branch is not None:
        try:
            commit = (
                git("rev-parse", "--verify", "--end-of-options", f"{branch}^{{commit}}")
                .decode()
                .strip()
            )
        except ValueError as exc:
            raise ValueError(
                "Unknown base revision. Check the name with git branch -a."
            ) from exc
        args.append(f"{commit}...HEAD")
        label = f"{branch}...HEAD"
    else:
        if git(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--name-only",
            "--diff-filter=U",
            "--",
        ):
            raise ValueError(
                "Resolve the Git merge conflicts before reviewing changes."
            )
        if not unstaged:
            args.append("--cached")
        label = "unstaged" if unstaged else "staged"
    diff = decode(git(*args, "--"))
    if not diff:
        return Changes(label, [])
    patch = parse_diff(diff)
    groups = [get_added_lines(files) for files in file_chunks(patch, CHUNK_BYTES)]
    return Changes(
        label,
        [group for group in groups if group],
        sum(bool(f.is_binary_file) for f in patch),
    )
