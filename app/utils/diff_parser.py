from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from unidiff import PatchSet
from unidiff.errors import UnidiffParseError
from unidiff.patch import PatchedFile


class InvalidDiffError(ValueError):
    pass


@dataclass
class AddedLine:
    path: str
    line: int
    content: str


def parse_diff(diff: str) -> PatchSet:
    if not diff.strip():
        raise InvalidDiffError("Diff must not be empty.")

    try:
        patch = PatchSet(diff)

    except (UnidiffParseError, ValueError) as exc:
        raise InvalidDiffError(
            "The provided diff is not a valid unified diff."
        ) from exc

    if len(patch) == 0:
        raise InvalidDiffError("The provided diff is not a valid unified diff.")

    return patch


def get_added_lines(patch: Iterable[PatchedFile]) -> list[AddedLine]:
    added_lines = []

    for file in patch:
        for hunk in file:
            for line in hunk:
                if line.is_added:
                    added_lines.append(
                        AddedLine(
                            path=file.path,
                            line=line.target_line_no,
                            content=line.value.rstrip("\r\n"),
                        )
                    )

    return added_lines


def file_chunks(patch: PatchSet, limit: int) -> Iterator[list[PatchedFile]]:
    """Group complete files by UTF-8 size. A large file gets its own chunk."""
    group = []
    size = 0
    for file in patch:
        nbytes = len(str(file).encode("utf-8"))
        if group and size + nbytes > limit:
            yield group
            group = []
            size = 0
        group.append(file)
        size += nbytes
    if group:
        yield group
