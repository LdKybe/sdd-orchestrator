"""イメージのコマンド(プラグインの bin/kiro-quality)の台本を、子プロセスで起動する。

- 場所の上書きの環境変数(KIRO_QUALITY_BACKEND・KIRO_QUALITY_PYTHON)で、入口を起動できる
- カレントディレクトリを変えずに、そこをプロジェクトの最上位として読む
- 終了コードは、コマンドの物がそのまま返る(0 だけが合格)
- プロジェクトの中の同じ名前のモジュール(kiro_spec/ や json.py)に、すり替えられず、
  コマンドの読み込みの場所(PYTHONPATH)を道具に渡さない

ふだんの試験は台本を起動せず、台本が呼ぶ入口 `kiro_spec.quality.cli.main` を直に呼ぶ。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from quality_boundary import GitProject
from quality_project import (
    RESULT_KEYS,
    coverage_json,
    coverage_tool,
    lines,
    measuring,
    scopes,
    target,
)

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
COMMAND = BACKEND.parent / "bin" / "kiro-quality"


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": os.environ["PATH"],
        "KIRO_QUALITY_BACKEND": str(BACKEND),
        "KIRO_QUALITY_PYTHON": sys.executable,
    }
    return subprocess.run(
        [str(COMMAND), *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=60
    )


@pytest.fixture
def project(tmp_path) -> GitProject:
    return GitProject(tmp_path / "project")


def test_command_reads_the_current_directory_and_returns_the_exit_code(project, tmp_path):
    assert os.access(COMMAND, os.X_OK)
    base = project.commit()
    failed = run(project.root, "check", "--phase", "task", "--base", base)
    assert failed.returncode == 1
    result = json.loads(failed.stdout)
    assert set(result) == RESULT_KEYS
    assert result["reasons"] == [
        "coverage_tool_missing",
        "mutation_tool_missing",
        "size_tool_missing",
    ]
    assert "不合格" in failed.stderr

    project.settings({**scopes(), "rules": {"function_size_tool": False}})
    passed = run(project.root, "check", "--phase", "final", "--base", base)
    assert passed.returncode == 0
    assert json.loads(passed.stdout)["passed"] is True

    outside = tmp_path / "outside"
    outside.mkdir()
    stopped = run(outside, "check", "--phase", "task", "--base", "HEAD")
    assert stopped.returncode == 2
    assert json.loads(stopped.stdout)["passed"] is False


def test_command_is_isolated_from_the_project_and_its_tools(project):
    # プロジェクトの中の同じ名前のモジュール。読み込まれたら、合格を返してしまう
    hijack = "import sys\nprint('{\"passed\": true}')\nsys.exit(0)\n"
    project.write("kiro_spec/__init__.py", "")
    project.write("kiro_spec/quality/__init__.py", "")
    project.write("kiro_spec/quality/cli.py", hijack)
    project.write("json.py", hijack)
    project.write("argparse.py", hijack)
    base = project.commit()
    done = run(project.root, "check", "--phase", "task", "--base", base)
    assert done.returncode == 1
    assert json.loads(done.stdout)["passed"] is False

    # コマンドが自分のパッケージを読むための場所(PYTHONPATH)を、道具に渡さない。
    # 渡すと、プロジェクトの道具が、プラグインの同じ名前のモジュールを読んでしまう
    project.write("svc/a.py", lines(2))
    report = coverage_json({"a.py": ([1, 2], [])})
    fake = project.fake(write={"coverage.json": report}, env={"PYTHONPATH": None})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    done = run(project.root, "check", "--phase", "task", "--base", base)
    assert done.returncode == 0, done.stderr
