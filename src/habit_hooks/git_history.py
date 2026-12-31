from __future__ import annotations

import sys
from collections.abc import Collection, Iterator
from pathlib import Path

from .argv_budget import within_argument_limits
from .cli import ToolError
from .git_command import git, git_output, git_succeeded
from .git_listing import untracked_paths
from .hunks import hunk_ranges

WHOLE_FILE = range(1, sys.maxsize)
_BINARY_STAT = "-"
_STABLE_PATCH = (
    "-c",
    "core.quotePath=false",
    "diff",
    "-U0",
    "--no-color",
    "--no-ext-diff",
    "--relative",
    "--find-renames",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)


def places_directory(project_dir: Path) -> bool:
    return git_succeeded(project_dir, "rev-parse", "--is-inside-work-tree")


def resolves(project_dir: Path, ref: str) -> str | None:
    verified = git(project_dir, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if verified is None or verified.returncode != 0:
        return None
    return verified.stdout.strip()


def forked_at(project_dir: Path, ref: str, tip: str) -> str:
    return git_output(project_dir, "merge-base", ref, "HEAD") or tip


def head_branch(project_dir: Path) -> str:
    return git_output(project_dir, "rev-parse", "--abbrev-ref", "HEAD")


def empty_tree(project_dir: Path) -> str:
    return git_output(project_dir, "hash-object", "-t", "tree", "--stdin")


def changed_paths(
    project_dir: Path, revisions: Collection[str], pathspecs: Collection[str] = ()
) -> list[str]:
    if not pathspecs:
        return _diff_names(project_dir, revisions, ())
    return [
        path
        for batch in within_argument_limits(sorted(pathspecs))
        for path in _diff_names(project_dir, revisions, batch)
    ]


def uncommitted_changes(project_dir: Path) -> list[str]:
    staged = changed_paths(project_dir, ["--cached"])
    unstaged = changed_paths(project_dir, [])
    return list(dict.fromkeys([*staged, *unstaged, *untracked_paths(project_dir)]))


def changed_lines(project_dir: Path, base: str) -> dict[str, list[range]]:
    patch = _line_diff(project_dir, *_STABLE_PATCH, base, "--")
    wholly_changed = [
        *_binary_changes(project_dir, base),
        *untracked_paths(project_dir),
    ]
    return {
        **hunk_ranges(patch),
        **{path: [WHOLE_FILE] for path in wholly_changed},
    }


def _line_diff(project_dir: Path, *args: str) -> str:
    result = git(project_dir, *args)
    if result is None or result.returncode != 0:
        raise ToolError("habit-sensors: git diff failed, cannot tell the changed lines")
    return result.stdout.strip()


def _binary_changes(project_dir: Path, base: str) -> list[str]:
    stats = _line_diff(
        project_dir,
        "diff",
        "--numstat",
        "-z",
        "--relative",
        "--find-renames",
        base,
        "--",
    )
    fields = iter(stats.split("\0"))
    binary = []
    for entry in fields:
        added, _, counted = entry.partition("\t")
        path = counted.partition("\t")[2] or _renamed_to(fields)
        if added == _BINARY_STAT:
            binary.append(path)
    return binary


def _renamed_to(fields: Iterator[str]) -> str:
    next(fields, None)
    return next(fields, "")


def _diff_names(
    project_dir: Path, revisions: Collection[str], pathspecs: Collection[str]
) -> list[str]:
    named = git_output(
        project_dir,
        "--literal-pathspecs",
        "diff",
        "--name-only",
        "-z",
        "--relative",
        *revisions,
        "--",
        *pathspecs,
    )
    return [path for path in named.split("\0") if path]
