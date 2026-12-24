"""Lean の道具を届ける物(skill-wording-fixes の要件 3.4)。

- kiro-lean init が、プロジェクトの lean/ に無い道具だけを写し、すでにある物は変えないこと

台本(bin/kiro-lean)は起動せず、台本が呼ぶ入口(`lean_tools.main`)を直に呼ぶ。git の口
(`lean_tools.git`)は、プロジェクトの最上位を答える偽物にする。台本の本物の起動は
test_kiro_boundary_bin_lean.py、git の口の本物は test_kiro_boundary_git.py、写しを書き直す台本
(scripts/sync-installed)は test_kiro_boundary_sync_installed.py が確かめる。
"""

import subprocess
from pathlib import Path

import pytest
from kiro_spec import files, lean_tools

PLUGIN = Path(__file__).resolve().parents[2]
TOOLS = PLUGIN / "lean-tools"
ALL = sorted(lean_tools.FILES)
EXECUTABLE = ["check", "formulas"]


def _files(base: Path) -> list[str]:
    return sorted(str(p.relative_to(base)) for p in files.walk(base) if files.is_file(p))


@pytest.fixture
def project(mem_dir: Path, monkeypatch) -> Path:
    """git のワークツリーの最上位として答えるプロジェクト。カレントディレクトリにする。"""
    root = mem_dir / "project"
    files.make_dir(root)

    def git(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
        assert args == ("rev-parse", "--show-toplevel")
        return subprocess.CompletedProcess(["git", *args], 0, f"{root}\n", "")

    monkeypatch.setattr(lean_tools, "git", git)
    monkeypatch.setenv("KIRO_LEAN_TOOLS", str(TOOLS))
    files.FILES.chdir(root)
    return root


def run_init(capsys) -> tuple[int, list[str], str]:
    code = lean_tools.main(["init"])
    out = capsys.readouterr()
    return code, out.out.splitlines(), out.err


def test_init_copies_the_eight_files_into_a_project_without_tools(project, capsys):
    code, lines, err = run_init(capsys)
    assert code == 0, err
    assert _files(project / "lean") == ALL
    for name in ALL:
        assert files.read_bytes(project / "lean" / name) == files.read_bytes(TOOLS / name), name
    for name in EXECUTABLE:
        assert files.stat(project / "lean" / name).mode & 0o100, name
    assert sorted(lines) == sorted(f"コピーした: lean/{name}" for name in ALL)


def test_init_keeps_existing_files_and_lists_them_as_skipped(project, capsys):
    lakefile = project / "lean" / "lakefile.toml"
    files.make_dir(lakefile.parent)
    files.write_text_atomic(lakefile, "# モデルのある設定\n")
    code, lines, err = run_init(capsys)
    assert code == 0, err
    assert files.read_text(lakefile) == "# モデルのある設定\n"
    assert "飛ばした(すでにある): lean/lakefile.toml" in lines
    assert "コピーした: lean/lakefile.toml" not in lines
    assert _files(project / "lean") == ALL


def test_init_twice_changes_nothing_the_second_time(project, capsys):
    assert run_init(capsys)[0] == 0
    assert files.is_file(project / "lean" / "README.md")
    files.write_text_atomic(project / "lean" / "README.md", "手で直した\n")
    code, lines, err = run_init(capsys)
    assert code == 0, err
    assert files.read_text(project / "lean" / "README.md") == "手で直した\n"
    assert sorted(lines) == sorted(f"飛ばした(すでにある): lean/{name}" for name in ALL)


def test_init_refuses_when_lean_is_a_symlink(project, mem_dir, capsys):
    outside = mem_dir / "outside"
    files.make_dir(outside)
    files.make_symlink(project / "lean", outside)
    code, _, err = run_init(capsys)
    assert code == 1
    assert "シンボリックリンク" in err
    assert list(files.list_dir(outside)) == []
