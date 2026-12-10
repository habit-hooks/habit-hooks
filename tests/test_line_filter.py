from __future__ import annotations

from habit_hooks.changed_lines_filter import kept
from habit_hooks.git_history import WHOLE_FILE
from line_issues import LINE_FIVE, at, finding


def _issues(findings: list[dict]) -> list[dict]:
    return [issue for finding in findings for issue in finding["issues"]]


def test_an_issue_on_a_changed_line_is_kept() -> None:
    on_five = at(line=5)
    assert _issues(kept([finding(on_five)], LINE_FIVE)[0]) == [on_five]


def test_an_issue_on_an_unchanged_line_is_left_out() -> None:
    assert kept([finding(at(line=2), at(line=5))], LINE_FIVE) == (
        [finding(at(line=5))],
        1,
    )


def test_a_range_overlapping_a_change_keeps_the_whole_clone() -> None:
    clone = finding(
        at(startLine=3, endLine=7),
        at("src/b.py", startLine=10, endLine=14),
        smell="duplicated-code",
    )
    assert kept([clone], LINE_FIVE) == ([clone], 0)


def test_a_range_beside_a_change_is_left_out() -> None:
    clone = finding(
        at(startLine=6, endLine=9),
        at("src/b.py", startLine=1, endLine=4),
        smell="duplicated-code",
    )
    assert kept([clone], LINE_FIVE) == ([], 2)


def test_a_file_level_issue_is_kept_when_its_file_changed() -> None:
    oversized = at()
    assert _issues(kept([finding(oversized)], LINE_FIVE)[0]) == [oversized]


def test_a_file_level_issue_in_a_new_file_is_kept() -> None:
    oversized = at("src/new.py")
    new_file = {"src/new.py": [WHOLE_FILE]}
    assert _issues(kept([finding(oversized)], new_file)[0]) == [oversized]


def test_a_file_level_issue_in_an_untouched_file_is_left_out() -> None:
    assert kept([finding(at("src/b.py"))], LINE_FIVE) == ([], 1)


def test_a_null_line_is_file_level() -> None:
    whole_file_lint = at(line=None)
    assert _issues(kept([finding(whole_file_lint)], LINE_FIVE)[0]) == [whole_file_lint]


def test_an_issue_without_a_file_is_kept() -> None:
    unplaced = at(None, line=2)
    assert kept([finding(unplaced)], {}) == ([finding(unplaced)], 0)


def test_an_issue_without_details_is_kept() -> None:
    bare = {"key": "module-name"}
    assert kept([finding(bare)], {}) == ([finding(bare)], 0)


def test_a_function_issue_on_an_unchanged_first_line_is_left_out() -> None:
    long_function = at(line=1, content="def long_function():")
    assert kept([finding(long_function)], LINE_FIVE) == ([], 1)


def test_a_finding_keeps_only_its_kept_issues() -> None:
    mixed = {**finding(at(line=2), at(line=5)), "language": "python"}
    assert kept([mixed], LINE_FIVE)[0] == [
        {**finding(at(line=5)), "language": "python"}
    ]


def test_a_finding_with_no_issue_left_is_dropped() -> None:
    assert kept([finding(at(line=2)), finding(at(line=5))], LINE_FIVE)[0] == [
        finding(at(line=5))
    ]


def test_a_finding_with_no_issues_at_all_stays() -> None:
    assert kept([finding()], LINE_FIVE) == ([finding()], 0)
