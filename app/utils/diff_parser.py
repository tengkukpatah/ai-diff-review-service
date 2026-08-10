from unidiff import PatchSet
from unidiff.errors import UnidiffParseError


class InvalidDiffError(ValueError):
    pass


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