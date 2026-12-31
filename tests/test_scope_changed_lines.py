from __future__ import annotations

from pathlib import Path

import pytest

from git_repo import commit_file, git, repository_with_committed_file
from habit_hooks import git_history
from habit_hooks.config import Config, ScopeDefaults
from scope_probe import scope

_PY_SOURCE = ["**/*.py"]
_LINE_MODE = ScopeDefaults(lines="changed")


def _lines(*body: str) -> str:
    return "".join(f"{line}\n" for line in body)


def _history_with_a_later_edit(project_dir: Path) -> tuple[Path, str]:
    edited = repository_with_committed_file(project_dir)
    commit_file(edited, _lines("a", "b", "c"))
    base = git_history.resolves(project_dir, "HEAD")
    commit_file(edited, _lines("a", "B", "c"))
    edited.write_text(_lines("new", "a", "B", "c"), encoding="utf-8")
    return edited, base


def _working_tree_lines() -> dict[str, list[range]]:
    return {"src.py": [range(1, 2), range(3, 4)]}


def test_since_carries_working_tree_lines(tmp_path: Path) -> None:
    _, base = _history_with_a_later_edit(tmp_path)
    scoped = scope(["--since", base, "--changed-lines"], tmp_path, Config(files=_PY_SOURCE))
    assert scoped.lines == _working_tree_lines()


def test_last_carries_working_tree_lines(tmp_path: Path) -> None:
    _history_with_a_later_edit(tmp_path)
    scoped = scope(["--last", "1", "--changed-lines"], tmp_path, Config(files=_PY_SOURCE))
    assert scoped.lines == _working_tree_lines()


def test_last_beyond_the_history_counts_every_line(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    scoped = scope(["--last", "5", "--changed-lines"], tmp_path, Config(files=_PY_SOURCE))
    assert scoped.lines == {"src.py": [range(1, 2)]}


def test_branch_carries_lines_since_the_fork_point(tmp_path: Path) -> None:
    edited = repository_with_committed_file(tmp_path)
    commit_file(edited, _lines("a", "b", "c", "d", "e"))
    git(tmp_path, "checkout", "-q", "-b", "feature")
    commit_file(edited, _lines("a", "b", "c", "d", "E"))
    scoped = scope(["--branch", "--changed-lines"], tmp_path, Config(files=_PY_SOURCE))
    assert scoped.lines == {"src.py": [range(5, 6)]}


def test_changed_only_carries_uncommitted_lines(tmp_path: Path) -> None:
    edited, _ = _history_with_a_later_edit(tmp_path)
    config = Config(files=_PY_SOURCE, scope=ScopeDefaults(changedOnly=True, lines="changed"))
    assert scope([], tmp_path, config).lines == {"src.py": [range(1, 2)]}


def test_changed_only_before_the_first_commit_counts_every_line(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main", ".")
    (tmp_path / "fresh.py").write_text(_lines("a"), encoding="utf-8")
    config = Config(files=_PY_SOURCE, scope=ScopeDefaults(changedOnly=True, lines="changed"))
    assert scope([], tmp_path, config).lines == {"fresh.py": [git_history.WHOLE_FILE]}


def test_auto_branch_off_main_carries_lines(tmp_path: Path) -> None:
    edited = repository_with_committed_file(tmp_path)
    git(tmp_path, "checkout", "-q", "-b", "feature")
    commit_file(edited, _lines("VALUES = [2]"))
    config = Config(
        files=_PY_SOURCE, scope=ScopeDefaults(autoBranchOffMain=True, lines="changed")
    )
    assert scope([], tmp_path, config).lines == {"src.py": [range(1, 2)]}


@pytest.mark.parametrize("mode", [["--all"], ["--file", "src.py"]])
def test_changed_lines_with_every_file_or_named_files_is_refused(
    tmp_path: Path, mode: list[str]
) -> None:
    repository_with_committed_file(tmp_path)
    with pytest.raises(SystemExit) as refusal:
        scope([*mode, "--changed-lines"], tmp_path, Config(files=_PY_SOURCE))
    assert refusal.value.code != 0
    assert "--changed-lines" in str(refusal.value)
    assert mode[0] in str(refusal.value)


@pytest.mark.parametrize("mode", [["--all"], ["--file", "src.py"]])
def test_configured_changed_lines_leaves_every_file_or_named_files_unfiltered(
    tmp_path: Path, mode: list[str]
) -> None:
    repository_with_committed_file(tmp_path)
    assert scope(mode, tmp_path, Config(files=_PY_SOURCE, scope=_LINE_MODE)).lines is None


def test_configured_changed_lines_on_main_branch_is_unfiltered(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    config = Config(
        files=_PY_SOURCE, scope=ScopeDefaults(autoBranchOffMain=True, lines="changed")
    )
    assert scope([], tmp_path, config).lines is None


def test_configured_changed_lines_outside_git_is_unfiltered(tmp_path: Path) -> None:
    (tmp_path / "src.py").write_text("x = 1\n", encoding="utf-8")
    assert scope([], tmp_path, Config(files=_PY_SOURCE, scope=_LINE_MODE)).lines is None


def test_a_git_scope_without_the_line_mode_carries_no_lines(tmp_path: Path) -> None:
    _history_with_a_later_edit(tmp_path)
    assert scope(["--last", "1"], tmp_path, Config(files=_PY_SOURCE)).lines is None
