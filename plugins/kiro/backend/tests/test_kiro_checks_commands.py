"""kiro-check の一覧(list)、片付け(prune)、狭めた変更(narrowed)。"""

import pytest
from checks_project import Project
from kiro_spec import files
from kiro_spec.checks.process import Finished


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    project = Project(mem_dir, monkeypatch)
    project.write("src/a.py")
    return project


def lines(project: Project, *argv: str) -> list[str]:
    """うまく終わったコマンドの、標準出力の行。"""
    done = project.main(*argv)
    assert (done.code, done.err) == (0, b"")
    return done.out.decode().splitlines()


def refused(project: Project, *argv: str) -> str:
    """終了コード 2 で終わった理由。"""
    done = project.main(*argv)
    assert (done.code, done.out) == (2, b"")
    text = done.err.decode()
    assert text.startswith("kiro-check: ") and text.count("\n") == 1
    return text.removeprefix("kiro-check: ").removesuffix("\n")


# --- list ----------


def test_the_list_counts_runs_and_reuses_of_one_spec(project):
    project.check()
    project.spawn.seconds = 100.4
    project.run("--spec", "a", "tests")
    project.clock.advance(60)
    project.run("--spec", "a", "tests", role="点検者")
    project.run("--spec", "b", "tests")
    project.run("tests")
    project.spawn.seconds = 3
    project.spawn.result = Finished(1, b"", b"")
    project.run("--spec", "a", "--", "tool", "x")
    project.spawn.seconds = 2.2
    project.spawn.during = lambda: project.write("src/a.py", "変えた")
    project.run("--spec", "a", "--fresh", "tests")
    project.spawn.result = Finished(2, b"", b"")
    project.run("--spec", "a", "--fresh", "tests")

    numbers = [launch["record"] for launch in project.usage("a")]
    assert lines(project, "list", "--spec", "a") == [
        "tests: 走らせた 3 回(105 秒)、記録で省いた 1 回(100 秒)",
        "tool x: 走らせた 1 回(3 秒)、記録で省いた 0 回(0 秒)",
        "全体: 走らせた 4 回(108 秒)、記録で省いた 1 回(100 秒)",
        "",
        "2026-12-24T10:00:00Z 実装者: 走らせた(tests、実装者、2026-12-24T10:00:00Z、100 秒、"
        f"終了コード 0、記録 {numbers[0]})",
        "2026-12-24T10:02:40Z 点検者: 記録の結果(tests、記録を作った役 実装者、"
        f"2026-12-24T10:00:00Z、100 秒、終了コード 0、記録 {numbers[0]})",
        "2026-12-24T10:02:40Z 実装者: 走らせた(tool x、実装者、2026-12-24T10:02:40Z、3 秒、"
        f"終了コード 1、記録 {numbers[2]})",
        "2026-12-24T10:02:43Z 実装者: 走らせた(tests、実装者、2026-12-24T10:02:43Z、2 秒、"
        "終了コード 1、記録なし)",
        "2026-12-24T10:02:45Z 実装者: 走らせた(tests、実装者、2026-12-24T10:02:45Z、2 秒、"
        f"終了コード 2、記録 {numbers[4]}、次は使わない)",
    ]


def test_launches_are_listed_in_the_order_they_started(project):
    """控えは、終わった順に書かれる。"""
    project.spawn.during = lambda: None
    outer = project.spawn

    def inside() -> None:
        outer.during = lambda: None
        project.run("--spec", "a", "--", "tool", "short")

    outer.during = inside
    project.run("--spec", "a", "--", "tool", "long")
    found = [
        line.split("(")[1].split("、")[0] for line in lines(project, "list", "--spec", "a")[4:]
    ]
    assert found == ["tool long", "tool short"]


def test_a_word_that_is_not_utf8_is_listed(project):
    """引数の、UTF-8 にできないバイト。"""
    assert project.run("--spec", "a", "--", "tool", "\udcff").code == 0
    assert lines(project, "list", "--spec", "a")[0].startswith("tool '\\udcff': 走らせた 1 回")


def test_a_spec_without_launches(project):
    assert lines(project, "list", "--spec", "a") == ["スペック a の起動の控えはありません"]


def test_broken_lines_of_the_usage_are_skipped(project):
    project.run("--spec", "a", "--", "tool")
    path = project.common / "kiro/records/usage/a.jsonl"
    good = files.read_text(path)
    newer = good.replace('"version": 1', '"version": 2')
    short = '{"version": 1, "time": 1}\n'
    wrong = good.replace('"seconds": 5', '"seconds": "x"')
    broken = f"{newer}{short}{wrong}[1]\n{{\n{good}".encode()
    files.write_atomic(path, broken + b"\xff\n" + good[:20].encode())
    assert lines(project, "list", "--spec", "a")[0] == (
        "tool: 走らせた 1 回(5 秒)、記録で省いた 0 回(0 秒)"
    )


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["list"], "引数の誤り: the following arguments are required: --spec"),
        (
            ["list", "--spec", "../a"],
            "引数の誤り: スペックの名前が、決まった形ではありません: ../a",
        ),
    ],
)
def test_list_arguments(project, argv, reason):
    assert refused(project, *argv) == reason


def test_the_list_outside_a_repository(project):
    project.git.repository = False
    assert refused(project, "list", "--spec", "a") == "git のリポジトリではありません"


def test_the_list_that_cannot_be_read(project):
    files.make_dir(project.common / "kiro/records/usage/a.jsonl")
    reason = "起動の控えを読めません(IsADirectoryError)"
    assert refused(project, "list", "--spec", "a") == reason
