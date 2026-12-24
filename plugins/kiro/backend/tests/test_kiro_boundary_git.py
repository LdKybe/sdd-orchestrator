"""kiro の git の口を、本物の git で動かす(口ごとに 1 件)。

ふだんの試験は、これらの口を偽物にする。ここでは、偽物が返す形(終了コードと出力)と、本物の口の形が
同じことを確かめる。
"""

import subprocess
from pathlib import Path

import pytest
from kiro_spec import lean_tools

pytestmark = pytest.mark.boundary


def test_lean_tools_git_reads_the_toplevel_and_returns_the_exit_code(tmp_path: Path):
    repo = tmp_path / "repo"
    inner = repo / "src"
    inner.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=30)

    found = lean_tools.git(inner, "rev-parse", "--show-toplevel")
    assert found.returncode == 0
    assert Path(found.stdout.strip()) == repo.resolve()

    # ワークツリーの外では、例外にせず、0 でない終了コードを返す
    outside = tmp_path / "outside"
    outside.mkdir()
    missing = lean_tools.git(outside, "rev-parse", "--show-toplevel")
    assert missing.returncode != 0
