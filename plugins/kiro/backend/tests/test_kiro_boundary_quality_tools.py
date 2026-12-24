"""品質の確かめの道具を起動するつなぎ目(`quality.adapters.base.spawn_tool`)を、本物のプロセスで動かす。

ふだんの試験は、つなぎ目を偽の道具(quality_project.Fake)に替える。ここでは、道具の台本を子プロセスで
起動して、引数・環境・出力・終了コード、時間切れで止めること、起動できないことを確かめ、偽物が返す
結果と同じ形であることを並べて確かめる。時間切れは、試験の側から起こす(expired_process)。
本物の ruff と oxlint の出力の読み取りも、入口から確かめる。
"""

import signal
import sys
from pathlib import Path
from typing import Any

import pytest
from expired_process import expired
from kiro_places import WEB
from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import Launch, Unreadable
from quality_boundary import GitProject, script_tool
from quality_project import Fake, cannot_start, sizing, target, timed_out

pytestmark = pytest.mark.boundary

RUFF = Path(sys.executable).parent / "ruff"
OXLINT = WEB / "app" / "frontend" / "node_modules" / ".bin" / "oxlint"


def launch(root: Path, command: list[str], **keys: Any) -> Launch:
    tool = {
        "tool": "coverage-json",
        "command": command,
        "cwd": ".",
        "env": {},
        "report": None,
        "probe": None,
        "timeout_seconds": 60,
        **keys,
    }
    return Launch(root, tool)  # type: ignore[arg-type]


def both(tmp_path: Path, args: list[str], **spec: Any) -> tuple[Any, Any, Any]:
    """同じ動きの台本(本物のプロセス)と偽物を、同じ起動で走らせ、両方の結果と台本を返す。"""
    root = tmp_path / "repo"
    root.mkdir(exist_ok=True)
    keys = spec.pop("launch", {})
    script = script_tool(tmp_path, "tool", **spec)
    fake = Fake(script.command, spec)
    real = base.spawn_tool(launch(root, script.command, **keys), [*script.command, *args])
    faked = fake.answer(launch(root, script.command, **keys), args)
    return real, faked, script


def test_tool_gets_its_arguments_and_returns_its_output_and_exit_code(tmp_path):
    real, faked, script = both(
        tmp_path, ["run", "日本 語.py"], stdout="出力\n", stderr="誤り\n", exit=3
    )
    assert script.calls == [["run", "日本 語.py"]]
    assert (real.returncode, real.stdout, real.stderr) == (3, "出力\n", "誤り\n")
    assert (faked.returncode, faked.stdout, faked.stderr) == (3, "出力\n", "誤り\n")
    assert real.args == faked.args


def test_tool_runs_in_its_cwd_with_the_environment_of_the_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("QUALITY_INHERITED", "1")
    (tmp_path / "repo" / "svc").mkdir(parents=True)
    spec = {
        "write": {"out/report.json": "{}"},
        "env": {"QUALITY_SAMPLE": "a", "QUALITY_INHERITED": "1"},
        "launch": {"cwd": "svc", "env": {"QUALITY_SAMPLE": "a"}},
    }
    real, faked, _ = both(tmp_path, [], **spec)
    assert real.returncode == faked.returncode == 0
    assert (tmp_path / "repo" / "svc" / "out" / "report.json").exists()


def test_missing_environment_ends_with_the_marked_exit_code(tmp_path):
    real, faked, _ = both(tmp_path, [], env={"QUALITY_SAMPLE": "a"})
    assert real.returncode == faked.returncode == 97


def test_probe_with_version_ends_with_its_exit_code(tmp_path):
    real, faked, script = both(tmp_path, ["--version"], version=1)
    assert real.returncode == faked.returncode == 1
    assert script.calls == []


def test_tool_that_times_out_is_stopped(tmp_path):
    with expired([sys.executable, str(tmp_path / "tool.py")]) as seen:
        real, faked, script = both(tmp_path, ["run"], hangs=True)
        assert [process.returncode for process in seen.processes] == [-signal.SIGKILL]
    assert script.calls == [["run"]]
    assert seen.limits == [60]
    assert real == faked == timed_out([*script.command, "run"], 60)
    assert isinstance(real, Unreadable)


def test_command_that_cannot_start_is_unreadable(tmp_path):
    command = ["no-such-quality-tool", "run"]
    real = base.spawn_tool(launch(tmp_path, command), command)
    assert real == cannot_start(command)


# --- 本物の ruff と oxlint(入口から。出力の読み取りと、上限の渡し方) ----------


def violations(run: Any, name: str = "svc") -> list[tuple[str, int, str, int, int]]:
    found = run.target(name)["function_size"]["violations"]
    return [(v["function"], v["line"], v["metric"], v["value"], v["limit"]) for v in found]


@pytest.fixture
def project(tmp_path) -> GitProject:
    return GitProject(tmp_path)


def real_python(project: GitProject, limits: dict[str, int]) -> Any:
    assert RUFF.exists(), "ruff が入っていません(飛ばさずに失敗する)"
    source = (
        "def tangled(a, b, c, d, e, f):\n"
        "    if a:\n"
        "        if b:\n"
        "            if c:\n"
        "                return 1\n"
        "    x = d\n"
        "    y = e\n"
        "    return x + y + f\n"
    )
    base_commit = project.commit()
    project.write("svc/a.py", source)
    tool = {"tool": "ruff", "command": [str(RUFF)]}
    project.settings({**sizing(function_size=limits), "targets": [target(function_size=tool)]})
    project.commit()
    return project.check(base_commit)


def test_real_ruff_passes_within_the_default_limits_except_arguments(project):
    run = real_python(project, {})
    assert run.target("svc")["function_size"]["status"] == "measured"
    assert violations(run) == [("tangled", 1, "arguments", 6, 5)]


def test_real_ruff_follows_the_limits_of_the_settings(project):
    limits = {"complexity": 3, "statements": 4, "arguments": 6, "nesting": 2}
    run = real_python(project, limits)
    # 数え方は道具の物(文の数は 5、入れ子の違反の場所は、いちばん外のブロック)
    assert violations(run) == [
        ("tangled", 1, "complexity", 4, 3),
        ("tangled", 1, "statements", 5, 4),
        ("tangled", 2, "nesting", 3, 2),
    ]
    assert run.result["reasons"] == ["function_too_large"]


def real_typescript(project: GitProject, limits: dict[str, int]) -> Any:
    assert OXLINT.exists(), "oxlint が入っていません(scripts/host setup で入れる。飛ばさない)"
    source = (
        "// 全角の文字のあるコメント\n"
        "export class Box {\n"
        "  open(a: number, b: number, c: number): number {\n"
        "    const pick = (n: number): number => {\n"
        "      if (n > 0) {\n"
        "        if (n > 1) {\n"
        "          return 2\n"
        "        }\n"
        "      }\n"
        "      return 0\n"
        "    }\n"
        "    return pick(a) + b + c\n"
        "  }\n"
        "}\n"
    )
    base_commit = project.commit()
    project.write("web/box.ts", source)
    tool = {"tool": "oxlint", "command": [str(OXLINT)]}
    one = target("web", include=["**/*.ts"], function_size=tool)
    project.settings({**sizing(function_size=limits), "targets": [one]})
    project.commit()
    return project.check(base_commit)


def test_real_oxlint_passes_within_the_default_limits(project):
    run = real_typescript(project, {})
    assert run.code == 0
    assert run.target("web")["function_size"] == {"status": "measured", "violations": []}


def test_real_oxlint_measures_a_file_the_project_tells_linters_to_ignore(project):
    # プロジェクトの無視の設定に書かれたファイルでも、変えたら、はかる
    project.write("web/.eslintignore", "box.ts\n")
    run = real_typescript(project, {"arguments": 2})
    assert run.result["reasons"] == ["function_too_large"]
    assert [(v[0], v[2], v[3]) for v in violations(run, "web")] == [("open", "arguments", 3)]


def test_real_oxlint_follows_the_limits_of_the_settings(project):
    limits = {"complexity": 2, "statements": 2, "arguments": 2, "nesting": 1}
    run = real_typescript(project, limits)
    assert run.result["reasons"] == ["function_too_large"]
    assert violations(run, "web") == [
        ("open", 3, "arguments", 3, 2),
        ("(anonymous)", 4, "complexity", 3, 2),
        ("(anonymous)", 4, "statements", 4, 2),
        ("(anonymous)", 6, "nesting", 2, 1),
    ]
