"""Inspect contiguous runs of added lines without inventing context between hunks."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

import tree_sitter_javascript
import tree_sitter_python
from tree_sitter import Language, Parser

from app.utils.diff_parser import AddedLine

JAVASCRIPT = Language(tree_sitter_javascript.language())
PYTHON = Language(tree_sitter_python.language())


@dataclass(frozen=True)
class Source:
    code: str
    with_strings: str
    comments: str


def _inspect(lines: Sequence[AddedLine]) -> Iterator[Source]:
    # Use JavaScript as a best-effort fallback for other patch fragments.
    language = (
        PYTHON if PurePosixPath(lines[0].path).suffix in {".py", ".pyi"} else JAVASCRIPT
    )
    raw = "\n".join(line.content for line in lines).encode()
    tree = Parser(language).parse(raw)
    code = bytearray(raw)
    with_strings = bytearray(raw)
    comments = bytearray(raw.translate(BLANK))

    # Tree-sitter offsets are bytes. Preserve newlines as well as original evidence.
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in {"comment", "string", "regex", "string_fragment"}:
            span = slice(node.start_byte, node.end_byte)
            blank = raw[span].translate(BLANK)
            code[span] = blank
            if node.type == "comment":
                comments[span] = raw[span]
                with_strings[span] = blank
        else:
            stack.extend(node.children)

    for fields in zip(
        *(view.decode().split("\n") for view in (code, with_strings, comments)),
        strict=True,
    ):
        yield Source(*fields)


BLANK = bytes(10 if i == 10 else 32 for i in range(256))


def inspect_lines(lines: Sequence[AddedLine]) -> Iterator[Source]:
    block = []
    for line in lines:
        if block and (line.path != block[-1].path or line.line != block[-1].line + 1):
            yield from _inspect(block)
            block = []
        block.append(line)
    if block:
        yield from _inspect(block)
