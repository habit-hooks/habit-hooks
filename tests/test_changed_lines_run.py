from __future__ import annotations

import json
from pathlib import Path

import pytest

from habit_hooks import sensors
from habit_hooks.catalogue import INCOMPLETE_RUN
from habit_hooks.scope import Scope
from habit_hooks.sensors.model import Run
from line_issues import LINE_FIVE, at, finding


def _sensed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sensors, "resolve_scope", lambda *_: Scope(["src/a.py"], lines=LINE_FIVE)
    )
    monkeypatch.setattr(sensors, "run_sensors", lambda *_: run)


def test_an_incomplete_run_is_never_filtered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failure = "habit-sensors: sensor 'probe' failed: boom"
    _sensed(monkeypatch, tmp_path, Run([finding(at(line=2))], [failure]))

    assert sensors.main(["--branch", "--changed-lines"]) == 1
    emitted = json.loads(capsys.readouterr().out)
    assert [finding["smell"] for finding in emitted] == [INCOMPLETE_RUN]
    assert emitted[0]["issues"][0]["details"]["content"] == failure



def test_only_issues_on_changed_lines_reach_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _sensed(monkeypatch, tmp_path, Run([finding(at(line=2), at(line=5))]))

    assert sensors.main(["--branch", "--changed-lines"]) == 0
    assert json.loads(capsys.readouterr().out) == [finding(at(line=5))]


def test_without_lines_every_issue_reaches_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    every = [finding(at(line=2), at(line=5))]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sensors, "resolve_scope", lambda *_: Scope(["src/a.py"]))
    monkeypatch.setattr(sensors, "run_sensors", lambda *_: Run(list(every)))

    assert sensors.main(["--all"]) == 0
    assert json.loads(capsys.readouterr().out) == every




def _leaving_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> pytest.CaptureResult[str]:
    _sensed(monkeypatch, tmp_path, Run([finding(at(line=2), at(line=3))]))
    assert sensors.main(["--branch", "--changed-lines"]) == 0
    return capsys.readouterr()


def test_the_left_out_count_goes_to_stderr_not_notices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    printed = _leaving_out(tmp_path, monkeypatch, capsys)
    assert json.loads(printed.out) == []
    assert printed.err.splitlines()[0] == (
        "habit-sensors: left out 2 issues on unchanged lines"
    )


def test_one_left_out_issue_is_counted_in_the_singular(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _sensed(monkeypatch, tmp_path, Run([finding(at(line=2))]))
    assert sensors.main(["--branch", "--changed-lines"]) == 0
    assert "left out 1 issue on unchanged lines\n" in capsys.readouterr().err


def test_nothing_left_out_says_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _sensed(monkeypatch, tmp_path, Run([finding(at(line=5))]))

    assert sensors.main(["--branch", "--changed-lines"]) == 0
    assert "left out" not in capsys.readouterr().err
