"""Lean の道具のコマンド(プラグインの bin/kiro-lean)を本物に起動する。

- 台本は、カレントディレクトリのプロジェクト(本物の git のワークツリー)で、バックエンドの Python の
  kiro_spec.lean_tools を動かし、引数と終了コードをそのまま渡す
- プロジェクトの中の同じ名前のモジュール(kiro_spec/ など)にすり替えられない

写し方の分かれ(すでにある物を飛ばす、シンボリックリンクを断る)は、test_kiro_bin_lean.py が入口
(`lean_tools.main`)で確かめる。
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from kiro_spec import lean_tools

pytestmark = pytest.mark.boundary

PLUGIN = Path(__file__).resolve().parents[2]
COMMAND = PLUGIN / "bin" / "kiro-lean"
BACKEND = PLUGIN / "backend"
TOOLS = PLUGIN / "lean-tools"


def run_command(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(COMMAND), *args],
        cwd=cwd,
        env={
            "PATH": os.environ["PATH"],
            "HOME": os.environ.get("HOME", "/tmp"),
            "KIRO_LEAN_BACKEND": str(BACKEND),
            "KIRO_LEAN_PYTHON": sys.executable,
            "KIRO_LEAN_TOOLS": str(TOOLS),
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_init_from_a_subfolder_copies_into_the_worktree_and_ignores_project_modules(tmp_path):
    project = tmp_path / "project"
    inner = project / "src"
    inner.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project)], check=True, timeout=30)
    # カレントディレクトリに同じ名前のモジュールがあっても、プラグインの物を動かす
    decoy = inner / "kiro_spec"
    decoy.mkdir()
    (decoy / "__init__.py").write_text("", encoding="utf-8")
    (decoy / "lean_tools.py").write_text("raise SystemExit(7)\n", encoding="utf-8")

    result = run_command(inner, "init")

    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in (project / "lean").iterdir()) == sorted(lean_tools.FILES)
    assert os.access(project / "lean" / "check", os.X_OK)
    assert sorted(result.stdout.splitlines()) == sorted(
        f"コピーした: lean/{name}" for name in lean_tools.FILES
    )


def test_exit_codes_are_passed_through(tmp_path):
    outside = run_command(tmp_path, "init")
    assert outside.returncode == 1
    assert "git" in outside.stderr
    assert not (tmp_path / "lean").exists()

    usage = run_command(tmp_path)
    assert usage.returncode == 2
    assert "使い方" in usage.stderr
