from unidiff import PatchSet
from unidiff.errors import UnidiffParseError
from dataclasses import dataclass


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
        raise InvalidDiffError(
            "The provided diff is not a valid unified diff."
        )

    return patch

def get_added_lines(patch: PatchSet) -> list[AddedLine]:
    added_lines = []

    for file in patch:
        for hunk in file:
            for line in hunk:
                if line.is_added:
                    added_lines.append(
                        AddedLine(
                            path=file.path,
                            line=line.target_line_no,
                            content=line.value.rstrip("\n"),
                        )
                    )

    return added_lines