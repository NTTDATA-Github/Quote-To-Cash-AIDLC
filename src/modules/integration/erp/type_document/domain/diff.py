"""Line-level diff for `DocumentView`/`MergedDocument` — `difflib` (stdlib) over the
document's own `content_text`, so the diff always matches exactly what the operator reads
and edits as text."""

from __future__ import annotations

import difflib
from dataclasses import dataclass


@dataclass(frozen=True)
class DiffLine:
    kind: str  # "same" | "removed" | "added"
    text: str


def diff_lines(old_text: str, new_text: str) -> list[DiffLine]:
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    out: list[DiffLine] = []
    for line in difflib.ndiff(old_lines, new_lines):
        marker, text = line[0], line[2:]
        if marker == "?":
            continue  # ndiff's intraline-hint rows, not a document line
        kind = {" ": "same", "-": "removed", "+": "added"}[marker]
        out.append(DiffLine(kind=kind, text=text))
    return out


def changed_line_numbers(old_text: str, new_text: str) -> list[int]:
    """1-based line numbers in `new_text` that differ from `old_text` (added lines only —
    a removed line has no line number in the new text to point at)."""
    numbers: list[int] = []
    line_no = 0
    for entry in diff_lines(old_text, new_text):
        if entry.kind in ("same", "added"):
            line_no += 1
        if entry.kind == "added":
            numbers.append(line_no)
    return numbers
