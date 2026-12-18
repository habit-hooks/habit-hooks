from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from plugin_fixture import loader_for, write_plugin, write_project_config

from habit_hooks import sensors
from habit_hooks.scope import Scope
from habit_hooks.sensors import Execution, run_sensors

_ECHO = (
    "import json, sys\n"
    "print(json.dumps([{'smell': 's', 'details': {}, "
    "'issues': [{'key': f, 'details': {}} for f in sys.argv[1:]]}]))\n"
)


def _write_echo_plugin(project_dir: Path, name: str, config: str) -> None:
    sensor_name = f"echo-{name}"
    entry = (
        f'{{ tool = "${{python}}", name = "{sensor_name}", '
        'args = ["${dir}/echo.py", "${files}"] }'
    )
    write_plugin(
        project_dir,
        name,
        {"config.toml": f"{config}\nsensors = [{entry}]", "echo.py": _ECHO},
    )


def _keys_by_language(
    project_dir: Path, scope_files: list[str]
) -> dict[str | None, list[str]]:
    run = run_sensors(
        loader_for(project_dir),
        Execution(project_dir=project_dir, scope=Scope(files=scope_files)),
    )
    assert run.notices == []
    return {
        finding.get("language"): [issue["key"] for issue in finding["issues"]]
        for finding in run.findings
    }


def test_each_plugins_sensors_see_only_that_plugins_files(tmp_path: Path) -> None:
    write_project_config(tmp_path, 'plugins = ["alpha", "beta"]')
    _write_echo_plugin(tmp_path, "alpha", 'language = "python"\nfiles = ["**/*.py"]')
    _write_echo_plugin(tmp_path, "beta", 'language = "typescript"\nfiles = ["**/*.ts"]')

    assert _keys_by_language(tmp_path, ["a.py", "b.ts"]) == {
        "python": ["a.py"],
        "typescript": ["b.ts"],
    }


@pytest.mark.parametrize("declared", ["", "files = []"])
def test_a_plugin_without_files_sees_every_file_in_scope(
    tmp_path: Path, declared: str
) -> None:
    write_project_config(tmp_path, 'plugins = ["generic", "alpha", "beta"]')
    _write_echo_plugin(tmp_path, "generic", declared)
    _write_echo_plugin(tmp_path, "alpha", 'language = "python"\nfiles = ["**/*.py"]')
    _write_echo_plugin(tmp_path, "beta", 'language = "typescript"\nfiles = ["**/*.ts"]')

    assert _keys_by_language(tmp_path, ["a.py", "b.ts"]) == {
        None: ["a.py", "b.ts"],
        "python": ["a.py"],
        "typescript": ["b.ts"],
    }


def test_a_project_files_override_keeps_each_plugin_within_its_own_files(
    tmp_path: Path,
) -> None:
    write_project_config(tmp_path, 'plugins = ["alpha", "beta"]\nfiles = ["src/**"]')
    _write_echo_plugin(tmp_path, "alpha", 'language = "python"\nfiles = ["**/*.py"]')
    _write_echo_plugin(tmp_path, "beta", 'language = "typescript"\nfiles = ["**/*.ts"]')

    assert _keys_by_language(tmp_path, ["src/a.py", "src/b.ts"]) == {
        "python": ["src/a.py"],
        "typescript": ["src/b.ts"],
    }


def test_a_sensor_override_narrows_within_the_plugins_files(tmp_path: Path) -> None:
    write_project_config(
        tmp_path,
        'plugins = ["alpha", "beta"]\n[sensors.echo-alpha]\nfiles = ["src/**"]',
    )
    _write_echo_plugin(tmp_path, "alpha", 'language = "python"\nfiles = ["**/*.py"]')
    _write_echo_plugin(tmp_path, "beta", 'language = "typescript"\nfiles = ["**/*.ts"]')

    assert _keys_by_language(tmp_path, ["src/a.py", "other/c.py", "src/b.ts"]) == {
        "python": ["src/a.py"],
        "typescript": ["src/b.ts"],
    }


def test_a_whole_project_sensor_still_runs_when_plugin_files_are_absent(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "WHOLE_RAN"
    scoped_marker = tmp_path / "SCOPED_RAN"
    write_project_config(tmp_path, 'plugins = ["alpha", "beta"]')
    write_plugin(
        tmp_path,
        "alpha",
        {
            "config.toml": (
                'language = "python"\nfiles = ["**/*.py"]\n'
                'sensors = [{ tool = "${python}", name = "scoped", '
                'args = ["${dir}/scoped.py", "${files}"] }, '
                '{ tool = "${python}", name = "whole", args = ["${dir}/whole.py"] }]'
            ),
            "scoped.py": f'from pathlib import Path; Path({str(scoped_marker)!r}).write_text("x"); print("[]")',
            "whole.py": f'from pathlib import Path; Path({str(marker)!r}).write_text("x"); print("[]")',
        },
    )
    _write_echo_plugin(tmp_path, "beta", 'language = "typescript"\nfiles = ["**/*.ts"]')

    run = run_sensors(
        loader_for(tmp_path), Execution(project_dir=tmp_path, scope=Scope(files=["b.ts"]))
    )

    assert run.notices == []
    assert not scoped_marker.exists()
    assert marker.exists()


def test_python_sensors_never_receive_ts_files_from_real_plugins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    if shutil.which("ruff") is None:
        pytest.skip("ruff is not on PATH")
    ts_modules = (
        Path(__file__).resolve().parents[1] / "plugins" / "typescript" / "node_modules"
    )
    if not ts_modules.is_dir():
        pytest.skip("plugins/typescript/node_modules is not installed")
    write_project_config(
        tmp_path,
        'plugins = ["python", "typescript"]\n'
        "[sensors.eslint]\ndisabled = true\n"
        "[sensors.knip]\ndisabled = true\n"
        "[sensors.deptry]\ndisabled = true\n",
    )
    (tmp_path / "node_modules").symlink_to(ts_modules)
    (tmp_path / "b.ts").write_text(
        "export const x: number = 1;\nclass Foo {\n  #priv = 1;\n}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert sensors.main(["--file", "b.ts"]) == 0
    assert json.loads(capsys.readouterr().out) == []
