from __future__ import annotations

from pathlib import Path

import pytest
from git_repo import commit_file, git, repository_with_committed_file
from habit_hooks import git_history, hunks
from habit_hooks.cli import ToolError


def test_hunk_headers_parse_into_ranges() -> None:
    patch = "\n".join(
        [
            "+++ b/src/a.py",
            "@@ -1,0 +2,3 @@",
            "+one",
            "+two",
            "+three",
            "@@ -9 +12 @@",
            "-old",
            "+new",
            "@@ -20,2 +24,0 @@",
            "-gone",
            "-also gone",
        ]
    )
    assert hunks.hunk_ranges(patch) == {"src/a.py": [range(2, 5), range(12, 13)]}


def test_a_body_line_that_looks_like_a_header_is_not_one() -> None:
    patch = "\n".join(
        [
            "+++ b/src/a.py",
            "@@ -0,0 +1,2 @@",
            "+++ b/elsewhere.py",
            "+@@ -1 +40 @@",
            "\\ No newline at end of file",
        ]
    )
    assert hunks.hunk_ranges(patch) == {"src/a.py": [range(1, 3)]}


def test_a_deleted_file_marks_nothing() -> None:
    patch = "\n".join(["+++ /dev/null", "@@ -1,2 +0,0 @@", "-a", "-b"])
    assert hunks.hunk_ranges(patch) == {}


def test_a_quoted_header_is_unquoted() -> None:
    patch = "\n".join(['+++ "b/tab\\there.py"', "@@ -0,0 +1 @@", "+x"])
    assert hunks.hunk_ranges(patch) == {"tab\there.py": [range(1, 2)]}


def _lines(*body: str) -> str:
    return "".join(f"{line}\n" for line in body)


def test_changed_lines_unite_committed_staged_and_unstaged_work(
    tmp_path: Path,
) -> None:
    edited = repository_with_committed_file(tmp_path)
    commit_file(edited, _lines("a", "b", "c", "d", "e", "f"))
    base = git_history.resolves(tmp_path, "HEAD")
    commit_file(edited, _lines("A", "b", "c", "d", "e", "f"))
    edited.write_text(_lines("A", "b", "C", "d", "e", "f"), encoding="utf-8")
    git(tmp_path, "add", "src.py")
    edited.write_text(_lines("A", "b", "C", "d", "E", "f"), encoding="utf-8")
    assert git_history.changed_lines(tmp_path, base) == {
        "src.py": [range(1, 2), range(3, 4), range(5, 6)]
    }


def test_an_untracked_file_is_wholly_changed(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    (tmp_path / "fresh.py").write_text(_lines("a", "b"), encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text(_lines("a"), encoding="utf-8")
    changed = git_history.changed_lines(tmp_path, "HEAD")
    assert changed["fresh.py"] == [git_history.WHOLE_FILE]
    assert "ignored.py" not in changed


def test_a_renamed_file_counts_only_its_edits(tmp_path: Path) -> None:
    edited = repository_with_committed_file(tmp_path)
    commit_file(edited, _lines("a", "b", "c", "d", "e", "f"))
    git(tmp_path, "mv", "src.py", "moved.py")
    (tmp_path / "moved.py").write_text(
        _lines("a", "b", "c", "D", "e", "f"), encoding="utf-8"
    )
    assert git_history.changed_lines(tmp_path, "HEAD") == {"moved.py": [range(4, 5)]}


def test_a_non_ascii_path_keeps_its_name(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    accented = tmp_path / "café one.py"
    commit_file(accented, _lines("a", "b"))
    accented.write_text(_lines("a", "B"), encoding="utf-8")
    assert git_history.changed_lines(tmp_path, "HEAD") == {"café one.py": [range(2, 3)]}


def test_a_project_below_the_root_gets_relative_paths(tmp_path: Path) -> None:
    edited = repository_with_committed_file(tmp_path)
    project = tmp_path / "app"
    project.mkdir()
    nested = project / "nested.py"
    commit_file(nested, _lines("a", "b"))
    nested.write_text(_lines("a", "B"), encoding="utf-8")
    edited.write_text(_lines("outside"), encoding="utf-8")
    assert git_history.changed_lines(project, "HEAD") == {"nested.py": [range(2, 3)]}


def test_a_binary_change_is_whole(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    image = tmp_path / "image.bin"
    image.write_bytes(b"\x00\x01")
    git(tmp_path, "add", "image.bin")
    git(tmp_path, "commit", "-q", "-m", "image")
    image.write_bytes(b"\x00\x02")
    assert git_history.changed_lines(tmp_path, "HEAD") == {
        "image.bin": [git_history.WHOLE_FILE]
    }


def test_user_diff_settings_do_not_change_the_lines(tmp_path: Path) -> None:
    edited = repository_with_committed_file(tmp_path)
    git(tmp_path, "config", "diff.noprefix", "true")
    git(tmp_path, "config", "diff.mnemonicPrefix", "true")
    git(tmp_path, "config", "color.diff", "always")
    edited.write_text(_lines("VALUES = [2]"), encoding="utf-8")
    assert git_history.changed_lines(tmp_path, "HEAD") == {"src.py": [range(1, 2)]}


def test_a_renamed_binary_with_edits_is_whole_under_its_new_name(
    tmp_path: Path,
) -> None:
    repository_with_committed_file(tmp_path)
    image = tmp_path / "image.bin"
    image.write_bytes(bytes(range(256)) * 8)
    git(tmp_path, "add", "image.bin")
    git(tmp_path, "commit", "-q", "-m", "image")
    git(tmp_path, "mv", "image.bin", "moved.bin")
    (tmp_path / "moved.bin").write_bytes(bytes(range(256)) * 8 + b"\x00")
    assert git_history.changed_lines(tmp_path, "HEAD") == {
        "moved.bin": [git_history.WHOLE_FILE]
    }


def test_a_failing_diff_fails_the_run(tmp_path: Path) -> None:
    repository_with_committed_file(tmp_path)
    with pytest.raises(ToolError):
        git_history.changed_lines(tmp_path, "no-such-revision")
