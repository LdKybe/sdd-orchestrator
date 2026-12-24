"""Lean の道具の写しを書き直す台本(scripts/sync-installed)を、本物のプロセスで走らせる。

写し(プラグインの lean-tools/)は、渡した最上位の lean/ から書き直す。道具を直したら台本で写しを
書き直し、同じコミットに入れる。台本は sh で、app を読み込まない。
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

PLUGIN = Path(__file__).resolve().parents[2]
ROOT = PLUGIN.parents[2]
SYNC = PLUGIN / "scripts" / "sync-installed"
TOOLS = PLUGIN / "lean-tools"
# 原本が lean/ にある道具。写しはこれと同じ中身・同じ実行の権限
COPIED = [
    "check",
    "formulas",
    "OracleLib.lean",
    "lean-toolchain",
    "lake-manifest.json",
    "README.md",
]
# 写しの置き場にだけ置く物(モデルの無い lake の設定と、.lake/ を外す設定)
OWN = ["lakefile.toml", ".gitignore"]


def snapshot(base: Path) -> dict[str, tuple[bytes, bool]]:
    return {
        str(p.relative_to(base)): (p.read_bytes(), os.access(p, os.X_OK))
        for p in base.rglob("*")
        if p.is_file()
    }


def test_sync_installed_rewrites_the_lean_tools_of_the_given_root_only(tmp_path):
    """渡した最上位の lean/ から、その最上位のプラグインの lean-tools/ に写す。"""
    root = tmp_path / "repo"
    lean = root / "lean"
    lean.mkdir(parents=True)
    for name in COPIED:
        shutil.copy2(ROOT / "lean" / name, lean / name)
    (lean / "README.md").write_text("新しい説明\n", encoding="utf-8")
    tools = root / "app/plugins/kiro/lean-tools"
    tools.mkdir(parents=True)
    (tools / "README.md").write_text("古い説明\n", encoding="utf-8")
    (tools / "check").write_text("古い check\n", encoding="utf-8")
    for name in OWN:
        shutil.copy2(TOOLS / name, tools / name)
    before = snapshot(TOOLS)

    result = subprocess.run([str(SYNC), str(root)], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert sorted(snapshot(tools)) == sorted(COPIED + OWN)
    for name in COPIED:
        assert (tools / name).read_bytes() == (lean / name).read_bytes(), name
        assert os.access(tools / name, os.X_OK) == os.access(lean / name, os.X_OK), name
    for name in OWN:
        assert (tools / name).read_bytes() == (TOOLS / name).read_bytes(), name
    assert snapshot(TOOLS) == before


def test_sync_installed_skips_the_lean_tools_when_the_root_has_no_lean(tmp_path):
    before = snapshot(TOOLS)
    result = subprocess.run([str(SYNC), str(tmp_path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "lean" in result.stderr
    assert not (tmp_path / "app/plugins/kiro/lean-tools").exists()
    assert snapshot(TOOLS) == before


def test_sync_installed_defaults_to_this_repository(tmp_path):
    """引数を省くと、このリポジトリの最上位に書く(スクリプトの置き場から求める)。"""
    copy = tmp_path / "repo"
    tools = copy / "app/plugins/kiro/lean-tools"
    script = copy / "app/plugins/kiro/scripts/sync-installed"
    script.parent.mkdir(parents=True)
    shutil.copy2(SYNC, script)
    (copy / "lean").mkdir()
    for name in COPIED:
        shutil.copy2(ROOT / "lean" / name, copy / "lean" / name)

    result = subprocess.run([str(script)], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert sorted(snapshot(tools)) == sorted(COPIED)
