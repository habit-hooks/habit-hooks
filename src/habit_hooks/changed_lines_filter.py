
from __future__ import annotations

ChangedLines = dict[str, list[range]]


def kept(findings: list[dict], lines: ChangedLines) -> tuple[list[dict], int]:
    survivors = []
    left_out = 0
    for finding in findings:
        issues = finding.get("issues") or []
        staying = _staying(issues, lines)
        left_out += len(issues) - len(staying)
        if staying or not issues:
            survivors.append({**finding, "issues": staying})
    return survivors, left_out


def _staying(issues: list[dict], lines: ChangedLines) -> list[dict]:
    if any(_spanned(issue) and _on_a_changed_line(issue, lines) for issue in issues):
        return issues
    return [issue for issue in issues if _on_a_changed_line(issue, lines)]


def _on_a_changed_line(issue: dict, lines: ChangedLines) -> bool:
    details = _details(issue)
    file = details.get("file")
    if not isinstance(file, str):
        return True
    changed = lines.get(file, [])
    reported = _spanned(issue) or _single_line(details)
    if reported is None:
        return bool(changed)
    return any(_overlap(reported, done) for done in changed)


def _overlap(one: range, other: range) -> bool:
    return one.start < other.stop and other.start < one.stop


def _spanned(issue: dict) -> range | None:
    details = _details(issue)
    start = _line_number(details.get("startLine"))
    end = _line_number(details.get("endLine"))
    if start is None or end is None:
        return None
    return range(start, end + 1)


def _single_line(details: dict) -> range | None:
    line = _line_number(details.get("line"))
    return None if line is None else range(line, line + 1)


def _details(issue: dict) -> dict:
    details = issue.get("details")
    return details if isinstance(details, dict) else {}


def _line_number(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None
