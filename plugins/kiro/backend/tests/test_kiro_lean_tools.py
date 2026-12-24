"""Lean の道具を写す入口(`lean_tools.main`、bin の kiro-lean init が呼ぶ)の試験。

git の口(`lean_tools.git`)は偽物にする。本物の git での読み取りは
test_kiro_boundary_git.py が確かめる。
"""

import subprocess
import sys
from pathlib import Path

import pytest
from kiro_places import PLUGIN
from kiro_spec import files, lean_tools


@pytest.fixture
def tools(mem_dir, monkeypatch) -> Path:
    source = mem_dir / "lean-tools"
    files.make_dir(source)
    for name in lean_tools.FILES:
        files.write_text_atomic(source / name, f"{name}\n")
    monkeypatch.setenv("KIRO_LEAN_TOOLS", str(source))
    return source


def answer_git(monkeypatch, *, toplevel: Path | None) -> list[tuple[Path, tuple[str, ...]]]:
    calls: list[tuple[Path, tuple[str, ...]]] = []

    def git(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
        calls.append((directory, args))
        if toplevel is None:
            return subprocess.CompletedProcess(["git", *args], 128, "", "not a git repository")
        return subprocess.CompletedProcess(["git", *args], 0, f"{toplevel}\n", "")

    monkeypatch.setattr(lean_tools, "git", git)
    return calls


def test_init_copies_into_the_worktree_that_contains_the_current_directory(
    tools, mem_dir, monkeypatch, capsys
):
    project = mem_dir / "project"
    inner = project / "src"
    files.make_dir(inner)
    files.FILES.chdir(inner)
    calls = answer_git(monkeypatch, toplevel=project)

    assert lean_tools.main(["init"]) == 0

    assert calls == [(inner, ("rev-parse", "--show-toplevel"))]
    assert sorted(p.name for p in files.list_dir(project / "lean")) == sorted(lean_tools.FILES)
    assert capsys.readouterr().out.splitlines()[0] == "コピーした: lean/check"


def test_without_a_given_source_the_tools_of_this_plugin_are_copied(project, monkeypatch, capsys):
    monkeypatch.delenv("KIRO_LEAN_TOOLS")

    assert lean_tools.main(["init"]) == 0

    original = files.read_bytes(PLUGIN / "lean-tools" / "check")
    assert files.read_bytes(project / "lean" / "check") == original


def test_init_outside_a_worktree_is_refused(tools, mem_dir, monkeypatch, capsys):
    files.FILES.chdir(mem_dir)
    answer_git(monkeypatch, toplevel=None)

    assert lean_tools.main(["init"]) == 1

    assert not files.exists(mem_dir / "lean")
    assert capsys.readouterr().err == (
        "kiro-lean init: カレントディレクトリが git のワークツリーの中ではありません\n"
    )


@pytest.fixture
def project(tools, mem_dir, monkeypatch) -> Path:
    """カレントディレクトリで、git のワークツリーの最上位でもあるプロジェクト。"""
    root = mem_dir / "project"
    files.make_dir(root)
    files.FILES.chdir(root)
    answer_git(monkeypatch, toplevel=root)
    return root


def refused(capsys) -> str:
    """init が断って終わったときの、標準エラーの文(頭の `kiro-lean init: ` を除く)。"""
    assert lean_tools.main(["init"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err.removeprefix("kiro-lean init: ")


def test_init_makes_only_the_two_scripts_executable(project):
    assert lean_tools.main(["init"]) == 0
    modes = {name: files.stat(project / "lean" / name).mode for name in lean_tools.FILES}
    assert modes == {
        name: 0o755 if name in ("check", "formulas") else 0o644 for name in lean_tools.FILES
    }


def test_init_names_the_files_missing_from_the_source(project, tools, capsys):
    files.remove(tools / "formulas")
    files.remove(tools / "README.md")
    assert refused(capsys) == f"コピー元の {tools} に formulas・README.md がありません\n"
    assert not files.exists(project / "lean")


def test_init_refuses_a_symlink_or_a_file_at_lean(project, mem_dir, capsys):
    files.make_dir(mem_dir / "outside")
    files.make_symlink(project / "lean", mem_dir / "outside")
    assert refused(capsys) == "lean/ がシンボリックリンクなので書きません\n"
    files.remove(project / "lean")
    files.write_text_atomic(project / "lean", "ファイル\n")
    assert refused(capsys) == "lean/ がフォルダではないので書きません\n"


def test_init_tells_why_it_cannot_write(project, capsys):
    files.make_dir(project / "lean")
    files.chmod(project / "lean", 0o500)
    assert refused(capsys) == (
        f"lean/ に書けません: [Errno 13] Permission denied: '{project / 'lean' / 'check'}'\n"
    )


@pytest.mark.parametrize("args", [[], ["check"], ["init", "extra"], ["install", "extra"]])
def test_other_arguments_print_the_usage_and_return_2(project, capsys, args):
    assert lean_tools.main(args) == 2
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (
        "",
        "使い方: kiro-lean init | kiro-lean install | kiro-lean run <コマンド> …\n",
    )
    assert not files.exists(project / "lean")


def test_arguments_come_from_the_command_line_when_not_given(project, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["kiro-lean", "init"])
    assert lean_tools.main() == 0
    assert files.is_file(project / "lean" / "check")
