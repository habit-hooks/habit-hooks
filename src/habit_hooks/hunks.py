
from __future__ import annotations

import codecs
import re

_HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_NEW_SIDE = "+++ "
_NO_NEWLINE_MARK = "\\"


def hunk_ranges(patch: str) -> dict[str, list[range]]:
    ranges: dict[str, list[range]] = {}
    path: str | None = None
    body_left = 0
    for line in patch.split("\n"):
        if body_left:
            body_left -= not line.startswith(_NO_NEWLINE_MARK)
        elif line.startswith(_NEW_SIDE):
            path = _new_side(line.removeprefix(_NEW_SIDE))
        elif hunk := _HUNK.match(line):
            removed, start, added = _length(hunk[1]), int(hunk[2]), _length(hunk[3])
            body_left = removed + added
            if path is not None and added:
                ranges.setdefault(path, []).append(range(start, start + added))
    return ranges


def _length(count: str | None) -> int:
    return 1 if count is None else int(count)


def _new_side(name: str) -> str | None:
    if name == "/dev/null":
        return None
    return _unquoted(name.removesuffix("\t")).removeprefix("b/")


def _unquoted(name: str) -> str:
    if not name.startswith('"'):
        return name
    escaped = name[1:-1].encode("utf-8")
    return codecs.escape_decode(escaped)[0].decode("utf-8", errors="replace")
