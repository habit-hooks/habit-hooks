
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from . import git_history, project_scan
from .path_globs import matching
from .cli import ToolError
from .config import Config
from .config_schema import SCOPE_LINES_CHANGED
from .project_paths import project_relative
from .scope_notices import empty_scope_notices, submodule_notices

_BRANCH_BASE_SETTING = "set [scope] branchBase to a ref it has"
_BRANCH_FLAG = "pass --branch a ref it has"
_SINCE_FLAG = "pass --since a ref it has"


@dataclass
class Scope:
    files: list[str]
    notices: list[str] = field(default_factory=list)
    lines: dict[str, list[range]] | None = None


@dataclass
class _Selection:
    paths: list[str]
    base: str | None = None


def resolve_scope(args: argparse.Namespace, config: Config, project_dir: Path) -> Scope:
    _refuse_lines_without_a_base(args)
    selection = _selected(args, config, project_dir)
    placed = _placed(selection.paths, project_dir)
    files = _source_files(placed, config, project_dir)
    notices = [] if files else empty_scope_notices(args.file[-1] if args.file else None, project_dir, config)
    if args.file is None:
        notices = [*submodule_notices(placed, config, project_dir), *notices]
    lines = _changed_lines(project_dir, selection) if _line_mode(args, config) else None
    return Scope(files, notices, lines)


def _refuse_lines_without_a_base(args: argparse.Namespace) -> None:
    named = "--all" if args.all else "--file" if args.file is not None else None
    if args.changed_lines and named:
        raise ToolError(
            f"habit-sensors: --changed-lines cannot be combined with {named}; "
            "it needs a git-derived scope (--branch, --since or --last)"
        )


def _line_mode(args: argparse.Namespace, config: Config) -> bool:
    return args.changed_lines or config.scope.lines == SCOPE_LINES_CHANGED


def _changed_lines(
    project_dir: Path, selection: _Selection
) -> dict[str, list[range]] | None:
    if selection.base is None:
        return None
    return git_history.changed_lines(project_dir, selection.base)


def _selected(
    args: argparse.Namespace, config: Config, project_dir: Path
) -> _Selection:
    if args.file is not None:
        return _Selection(args.file)
    if args.branch is not None:
        base = args.branch or config.scope.branchBase
        return _changed_since(
            project_dir, base, _BRANCH_FLAG if args.branch else _BRANCH_BASE_SETTING
        )
    if args.last is not None:
        return _changed_in_last_commits(project_dir, args.last)
    if args.since is not None:
        return _changed_since(project_dir, args.since, _SINCE_FLAG)
    if args.all:
        return _Selection(_every_file(config, project_dir))
    return _configured_scope(config, project_dir)


def _configured_scope(config: Config, project_dir: Path) -> _Selection:
    if not git_history.places_directory(project_dir):
        return _Selection(_every_file(config, project_dir))
    if config.scope.changedOnly:
        return _with_work_in_progress(project_dir, [], _head_or_empty_tree(project_dir))
    on_main = git_history.head_branch(project_dir) == config.scope.mainBranch
    if config.scope.autoBranchOffMain and not on_main:
        return _changed_since(
            project_dir, config.scope.branchBase, _BRANCH_BASE_SETTING
        )
    return _Selection(_every_file(config, project_dir))


def _placed(paths: list[str], project_dir: Path) -> list[str]:
    named = (project_relative(path, project_dir) for path in paths)
    return [path for path in named if path]


def _source_files(placed: list[str], config: Config, project_dir: Path) -> list[str]:
    present = [path for path in placed if (project_dir / path).is_file()]
    return matching(present, config.files or [])


def _every_file(config: Config, project_dir: Path) -> list[str]:
    if config.files is None:
        return []
    return project_scan.files_in(project_dir)


def _with_work_in_progress(
    project_dir: Path, tracked: list[str], base: str
) -> _Selection:
    combined = [*tracked, *git_history.uncommitted_changes(project_dir)]
    return _Selection(list(dict.fromkeys(combined)), base)


def _head_or_empty_tree(project_dir: Path) -> str:
    return git_history.resolves(project_dir, "HEAD") or git_history.empty_tree(
        project_dir
    )


def _changed_since(project_dir: Path, ref: str, remedy: str) -> _Selection:
    _require_git_repo(project_dir)
    fork_point = _fork_point(project_dir, ref, remedy)
    return _with_work_in_progress(
        project_dir, git_history.changed_paths(project_dir, [fork_point]), fork_point
    )


def _fork_point(project_dir: Path, ref: str, remedy: str) -> str:
    tip = git_history.resolves(project_dir, ref)
    if tip is None:
        raise ToolError(
            f"habit-sensors: base ref {ref!r} does not resolve in this checkout "
            f"— {remedy}"
        )
    return git_history.forked_at(project_dir, ref, tip)


def _changed_in_last_commits(project_dir: Path, count: int) -> _Selection:
    _require_git_repo(project_dir)
    depth = git_history.resolves(project_dir, f"HEAD~{count}")
    since = depth or git_history.empty_tree(project_dir)
    return _with_work_in_progress(
        project_dir, git_history.changed_paths(project_dir, [since, "HEAD"]), since
    )


def _require_git_repo(project_dir: Path) -> None:
    if not git_history.places_directory(project_dir):
        raise ToolError("habit-sensors: not a git repository")
