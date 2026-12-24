"""反映の道具のコマンド(プラグインの bin/kiro-baseline)を本物に起動する(spec-baseline の要件 2.2)。

- 台本は、カレントディレクトリを変えずに、バックエンドの Python で kiro_spec.baseline を動かし、
  引数と終了コードをそのまま渡す
- プロジェクトの中の同じ名前のモジュール(kiro_spec/ など)にすり替えられない

始まったときの回数は読んで進めた記録で与え、git は起こさない(git の口の本物は
test_kiro_boundary_baseline_git.py)。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    render_baseline_json,
    render_requirements,
)

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
COMMAND = BACKEND.parent / "bin" / "kiro-baseline"

REQUIREMENTS = """# Requirements Document

## Requirements

### Requirement 1: 足す
_Baseline: f new_

#### Acceptance Criteria
1. 足す (brief)
"""


def run_command(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": os.environ["PATH"],
        "KIRO_BASELINE_BACKEND": str(BACKEND),
        "KIRO_BASELINE_PYTHON": sys.executable,
    }
    return subprocess.run(
        [str(COMMAND), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    b = FeatureBaseline("f", 1, 2, (Entry(1, "a"),), (ChangeRecord(1, "first", (), (1,), (), ()),))
    folder = root / ".kiro/baseline/f"
    folder.mkdir(parents=True)
    (folder / "requirements.md").write_text(render_requirements(b), "utf-8")
    (folder / "baseline.json").write_text(render_baseline_json(b), "utf-8")
    (folder / "design.md").write_text("# f\n", "utf-8")
    spec = root / ".kiro/specs/s"
    spec.mkdir(parents=True)
    data = {"feature_name": "s", "baseline": True, "baseline_acknowledged": {"f": 1}}
    (spec / "spec.json").write_text(json.dumps(data), "utf-8")
    (spec / "requirements.md").write_text(REQUIREMENTS, "utf-8")
    return root


def test_command_runs_the_tool_in_the_current_directory(project: Path) -> None:
    applied = run_command(project, "apply", "s")
    assert applied.returncode == 0, applied.stderr
    assert "f@2" in applied.stdout
    data = json.loads((project / ".kiro/specs/s/spec.json").read_text("utf-8"))
    assert data["baseline_reflected"] == {"f": 2}


def test_command_is_not_hijacked_by_project_modules(project: Path) -> None:
    (project / "kiro_spec").mkdir()
    (project / "kiro_spec" / "__init__.py").write_text("", "utf-8")
    (project / "kiro_spec" / "baseline.py").write_text("raise SystemExit(0)\n", "utf-8")
    (project / "json.py").write_text("raise SystemExit(0)\n", "utf-8")
    result = run_command(project, "plan", "nothing")
    assert result.returncode == 2, result.stderr
