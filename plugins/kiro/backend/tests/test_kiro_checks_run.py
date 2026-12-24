"""`kiro-check run`。入口 `checks.cli.main` を、偽物の git・検査・順番待ち・時計で呼ぶ。"""

import signal

import pytest
from checks_project import SETTINGS, Project
from kiro_spec import files
from kiro_spec.checks.process import Finished, Stopped, Unstartable
from yaml_environment import without_ruamel

RAN = "kiro-check: 走らせた("


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    project = Project(mem_dir, monkeypatch)
    project.write("src/a.py", "a")
    project.write("docs/guide.md", "guide")
    return project


def check(project: Project, **keys) -> None:
    """検査 `tests` を設定に書く。範囲は src。"""
    written = {"command": ["tool"], "inputs": ["code"], **keys}
    project.settings(
        {
            "inputs": {"code": {"include": ["src/**"]}},
            "checks": {"tests": {k: v for k, v in written.items() if v is not None}},
        }
    )


# --- 走らせて、そのまま返す ----------


def test_the_output_and_the_exit_code_pass_through(project):
    project.spawn.result = Finished(7, b"\xffout", b"err\xfe\n")
    project.spawn.seconds = 290.6
    done = project.run("--", "tool", "-x", "a b", role="点検役")
    assert (done.code, done.out) == (7, b"\xffout")
    notice = f"{RAN}tool -x 'a b'、点検役、2026-12-24T10:00:00Z、291 秒、終了コード 7"
    first, last = done.err.split(b"\n", 1)
    assert first == b"err\xfe"
    assert last.decode().startswith(notice)
    assert last.count(b"\n") == 1 and last.endswith(b"\n")
    [call] = project.spawn.calls
    assert (call.command, call.cwd) == (["tool", "-x", "a b"], project.root)


def test_the_notice_starts_a_line_of_its_own(project):
    project.spawn.result = Finished(0, b"", b"no newline")
    assert project.run().err.startswith(f"no newline\n{RAN}".encode())
    project.spawn.result = Finished(0, b"", b"")
    assert project.run("--fresh", "--", "tool").err.startswith(RAN.encode())


def test_a_command_with_newlines_stays_on_one_line(project):
    done = project.run("--", "tool", "a\nb")
    assert done.err.decode().startswith(f"{RAN}tool 'a b'、")


def test_a_command_runs_in_the_current_folder(project):
    project.cwd = project.root / "src"
    project.run("--", "tool", "{root}")
    [call] = project.spawn.calls
    assert (call.command, call.cwd) == (["tool", "{root}"], project.root / "src")


def test_a_named_check_runs_as_written(project, monkeypatch):
    monkeypatch.setenv("OUTER", "1")
    check(project, command=["tool", "{root}/x"], cwd="{root}/src", env={"MODE": "{root}", "A": ""})
    project.cwd = project.root / "docs"
    done = project.run("tests", "--", "-k", "{root}")
    assert done.notice.startswith(f"{RAN}tests、実装者、")
    [call] = project.spawn.calls
    root = str(project.root)
    assert call.command == ["tool", f"{root}/x", "-k", "{root}"]
    assert call.cwd == project.root / "src"
    assert (call.env["MODE"], call.env["A"], call.env["OUTER"]) == (root, "", "1")


def test_a_check_without_a_folder_runs_at_the_top(project):
    check(project)
    project.cwd = project.root / "docs"
    project.run("tests")
    assert project.spawn.calls[0].cwd == project.root


def test_a_stopped_check_ends_with_the_number_of_the_signal(project):
    project.spawn.result = Stopped(signal.SIGTERM, b"half")
    done = project.run()
    assert done.code == 143
    assert done.err.startswith(f"half\n{RAN}".encode())
    assert "、終了コード 143" in done.notice


def test_a_command_runs_outside_a_git_repository(project):
    project.git.repository = False
    assert project.run().code == 0
    check(project)
    assert project.run("tests").code == 0
    assert [call.cwd for call in project.spawn.calls] == [project.root] * 2


# --- 走らせられないとき ----------


def refused(project: Project, *argv: str) -> str:
    """検査を走らせずに終わった理由。"""
    done = project.main(*argv)
    assert (done.code, done.out, project.spawn.calls) == (2, b"", [])
    text = done.err.decode()
    assert text.startswith("kiro-check: ") and text.count("\n") == 1
    return text.removeprefix("kiro-check: ").removesuffix("\n")


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        ((), "引数の誤り: the following arguments are required: command"),
        (("walk",), "引数の誤り: "),
        (("run", "--", "tool"), "引数の誤り: the following arguments are required: --role"),
        (("run", "--role", "", "--", "tool"), "引数の誤り: 役の名前が空です"),
        (("run", "--role", "a\nb", "--", "tool"), "引数の誤り: 役の名前に、改行は使えません"),
        (("run", "--role", "a"), "引数の誤り: 検査の名前か、`--` に続けてコマンドを書いてください"),
        (
            ("run", "--role", "a", "--"),
            "引数の誤り: 検査の名前か、`--` に続けてコマンドを書いてください",
        ),
        (("run", "--rol", "a", "--", "tool"), "引数の誤り: "),
        (("run", "--role", "a", "x", "y"), "引数の誤り: unrecognized arguments: y"),
        (
            ("run", "--role", "a", "--spec", "../x", "--", "tool"),
            "引数の誤り: スペックの名前が、決まった形ではありません: ../x",
        ),
        (("run", "--role", "a", "ない"), f"{SETTINGS}: 検査「ない」がありません"),
    ],
)
def test_bad_arguments_run_nothing(project, argv, reason):
    if reason.endswith(": "):  # argparse の文の全部は確かめない
        assert refused(project, *argv).startswith(reason)
    else:
        assert refused(project, *argv) == reason


def test_bad_settings_run_nothing(project):
    project.settings("version: 1\ncheck: {}\n")
    reason = f"{SETTINGS}: 知らないキーがあります: check"
    assert refused(project, "run", "--role", "a", "tests") == reason
    assert refused(project, "run", "--role", "a", "--", "tool") == reason


def test_a_folder_outside_the_work_tree_runs_nothing(project):
    check(project, cwd="../elsewhere")
    reason = f"{SETTINGS}: checks.tests.cwd が、作業フォルダの外にあります: ../elsewhere"
    assert refused(project, "run", "--role", "a", "tests") == reason


def test_without_the_yaml_package_nothing_runs(project):
    check(project)
    with without_ruamel():
        done = project.run("tests")
    assert (done.code, project.spawn.calls) == (2, [])
    assert done.notice.startswith(f"kiro-check: {SETTINGS}: YAML のパッケージ")


def test_a_check_that_cannot_start_ends_with_2(project):
    project.spawn.result = Unstartable("tool がありません")
    assert refused(project, "run", "--role", "a", "--", "tool") == (
        "検査を起動できません: tool がありません"
    )


def test_a_name_without_settings_runs_nothing(project):
    assert not files.exists(project.root / SETTINGS)
    assert refused(project, "run", "--role", "a", "tests") == (
        f"{SETTINGS}: 検査「tests」がありません"
    )
