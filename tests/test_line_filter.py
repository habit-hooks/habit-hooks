from __future__ import annotations

import json
from pathlib import Path

import pytest

from habit_hooks import sensors
from habit_hooks.catalogue import INCOMPLETE_RUN
from habit_hooks.changed_lines_filter import kept
from habit_hooks.git_history import WHOLE_FILE
from habit_hooks.scope import Scope
from habit_hooks.sensors.model import Run

_LINE_FIVE = {"src/a.py": [range(5, 6)]}


def _at(file: str | None = "src/a.py", **location: object) -> dict:
    details = {"message": "smelly", **location}
    if file is not None:
        details["file"] = file
    return {"key": f"{file}:{location}", "details": details}


def _finding(*issues: dict, smell: str = "long-method") -> dict:
    return {"smell": smell, "details": {}, "issues": list(issues)}


def _issues(findings: list[dict]) -> list[dict]:
    return [issue for finding in findings for issue in finding["issues"]]


def test_an_issue_on_a_changed_line_is_kept() -> None:
    on_five = _at(line=5)
    assert _issues(kept([_finding(on_five)], _LINE_FIVE)[0]) == [on_five]


def test_an_issue_on_an_unchanged_line_is_left_out() -> None:
    assert kept([_finding(_at(line=2), _at(line=5))], _LINE_FIVE) == (
        [_finding(_at(line=5))],
        1,
    )


def test_a_range_overlapping_a_change_keeps_the_whole_clone() -> None:
    clone = _finding(
        _at(startLine=3, endLine=7),
        _at("src/b.py", startLine=10, endLine=14),
        smell="duplicated-code",
    )
    assert kept([clone], _LINE_FIVE) == ([clone], 0)


def test_a_range_beside_a_change_is_left_out() -> None:
    clone = _finding(
        _at(startLine=6, endLine=9),
        _at("src/b.py", startLine=1, endLine=4),
        smell="duplicated-code",
    )
    assert kept([clone], _LINE_FIVE) == ([], 2)


def test_a_file_level_issue_is_kept_when_its_file_changed() -> None:
    oversized = _at()
    assert _issues(kept([_finding(oversized)], _LINE_FIVE)[0]) == [oversized]


def test_a_file_level_issue_in_a_new_file_is_kept() -> None:
    oversized = _at("src/new.py")
    new_file = {"src/new.py": [WHOLE_FILE]}
    assert _issues(kept([_finding(oversized)], new_file)[0]) == [oversized]


def test_a_file_level_issue_in_an_untouched_file_is_left_out() -> None:
    assert kept([_finding(_at("src/b.py"))], _LINE_FIVE) == ([], 1)


def test_a_null_line_is_file_level() -> None:
    whole_file_lint = _at(line=None)
    assert _issues(kept([_finding(whole_file_lint)], _LINE_FIVE)[0]) == [whole_file_lint]


def test_an_issue_without_a_file_is_kept() -> None:
    unplaced = _at(None, line=2)
    assert kept([_finding(unplaced)], {}) == ([_finding(unplaced)], 0)


def test_an_issue_without_details_is_kept() -> None:
    bare = {"key": "module-name"}
    assert kept([_finding(bare)], {}) == ([_finding(bare)], 0)


def test_a_function_issue_on_an_unchanged_first_line_is_left_out() -> None:
    long_function = _at(line=1, content="def long_function():")
    assert kept([_finding(long_function)], _LINE_FIVE) == ([], 1)


def test_a_finding_keeps_only_its_kept_issues() -> None:
    finding = {**_finding(_at(line=2), _at(line=5)), "language": "python"}
    assert kept([finding], _LINE_FIVE)[0] == [
        {**_finding(_at(line=5)), "language": "python"}
    ]


def test_a_finding_with_no_issue_left_is_dropped() -> None:
    assert kept([_finding(_at(line=2)), _finding(_at(line=5))], _LINE_FIVE)[0] == [
        _finding(_at(line=5))
    ]


def test_a_finding_with_no_issues_at_all_stays() -> None:
    assert kept([_finding()], _LINE_FIVE) == ([_finding()], 0)


def _sensed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sensors, "resolve_scope", lambda *_: Scope(["src/a.py"], lines=_LINE_FIVE)
    )
    monkeypatch.setattr(sensors, "run_sensors", lambda *_: run)


def test_an_incomplete_run_is_never_filtered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failure = "habit-sensors: sensor 'probe' failed: boom"
    _sensed(monkeypatch, tmp_path, Run([_finding(_at(line=2))], [failure]))

    assert sensors.main(["--branch", "--changed-lines"]) == 1
    emitted = json.loads(capsys.readouterr().out)
    assert [finding["smell"] for finding in emitted] == [INCOMPLETE_RUN]
    assert emitted[0]["issues"][0]["details"]["content"] == failure



def test_only_issues_on_changed_lines_reach_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _sensed(monkeypatch, tmp_path, Run([_finding(_at(line=2), _at(line=5))]))

    assert sensors.main(["--branch", "--changed-lines"]) == 0
    assert json.loads(capsys.readouterr().out) == [_finding(_at(line=5))]


def test_without_lines_every_issue_reaches_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    every = [_finding(_at(line=2), _at(line=5))]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sensors, "resolve_scope", lambda *_: Scope(["src/a.py"]))
    monkeypatch.setattr(sensors, "run_sensors", lambda *_: Run(list(every)))

    assert sensors.main(["--all"]) == 0
    assert json.loads(capsys.readouterr().out) == every
