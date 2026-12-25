"""kiro-check の一覧(list)、片付け(prune)、狭めた変更(narrowed)。"""

import pytest
from checks_project import SETTINGS, Project
from kiro_spec import files
from kiro_spec.checks.parts import open_parts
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
        (["list", "--spe", "a"], "引数の誤り: the following arguments are required: --spec"),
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


# --- prune ----------

DAY = 24 * 60 * 60


def kept(project: Project) -> list[str]:
    """置き場に残っているファイルの名前。記録は、使う側の名前だけにする。"""
    folder = project.common / "kiro/records"
    names = [path.relative_to(folder) for path in files.walk(folder) if files.is_file(path)]
    return sorted(name.parts[1] if name.parts[0] == "areas" else str(name) for name in names)


def test_only_old_records_are_removed(project):
    """検査は 5 秒かかる。記録の時刻は保存したとき、控えの時刻は始めたとき。"""
    project.check()
    files.write_atomic(project.common / "kiro/records/turns/here/run-a-1.lock", b"")
    parts = open_parts(project.root, project.git, project.clock.now)
    parts.save("measures", parts.key({"n": 1}), {"n": 1})
    project.run("--spec", "old", "tests")
    project.run("--spec", "used", "tests")
    project.clock.advance(1)
    project.run("--spec", "new", "--fresh", "tests")
    project.run("--spec", "used", "tests")
    left = ["checks", "checks", "measures", "turns/here/run-a-1.lock"]
    left += ["usage/new.jsonl", "usage/old.jsonl", "usage/used.jsonl"]
    assert kept(project) == left

    project.clock.seconds = 30 * DAY + 5
    assert lines(project, "prune") == [
        "30 日より前の、記録 1 件と、スペックの起動の控え 1 件を消しました"
    ]
    left.remove("measures")
    left.remove("usage/old.jsonl")
    assert kept(project) == left

    project.clock.seconds = 30 * DAY + 5.5
    assert lines(project, "prune", "--days", "30") == [
        "30 日より前の、記録 1 件と、スペックの起動の控え 0 件を消しました"
    ]
    left.remove("checks")
    assert kept(project) == left
    assert not project.ran("tests")

    assert lines(project, "prune", "--days", "1") == [
        "1 日より前の、記録 1 件と、スペックの起動の控え 2 件を消しました"
    ]
    assert kept(project) == ["turns/here/run-a-1.lock"]
    assert project.ran("tests")


def test_files_of_unknown_form_are_kept(project):
    records = project.common / "kiro/records"
    strange = ["areas/checks/memo", "areas/memo", "usage/memo", "usage/a.jsonl"]
    for name in strange:
        files.write_atomic(records / name, b"?")
    assert lines(project, "prune", "--days", "0") == [
        "0 日より前の、記録 0 件と、スペックの起動の控え 0 件を消しました"
    ]
    assert len(kept(project)) == len(strange)


def test_nothing_to_remove(project):
    assert lines(project, "prune") == [
        "30 日より前の、記録 0 件と、スペックの起動の控え 0 件を消しました"
    ]


def test_prune_arguments(project):
    for days in ("-1", "1.5", "x", ""):
        assert refused(project, "prune", f"--days={days}") == (
            "引数の誤り: argument --days: 0 以上の整数で書いてください"
        )
    assert refused(project, "prune", "--day", "1") == (
        "引数の誤り: unrecognized arguments: --day 1"
    )


def test_records_of_every_check_are_counted(project):
    project.run("--spec", "a", "--", "tool", "1")
    project.run("--spec", "b", "--", "tool", "2")
    project.clock.seconds = DAY + 5  # b を始めた時刻の、ちょうど 1 日あと
    assert lines(project, "prune", "--days", "1") == [
        "1 日より前の、記録 0 件と、スペックの起動の控え 1 件を消しました"
    ]
    project.clock.advance(DAY)
    assert lines(project, "prune", "--days", "1") == [
        "1 日より前の、記録 2 件と、スペックの起動の控え 1 件を消しました"
    ]


def test_records_that_cannot_be_removed(project, monkeypatch):
    project.run("--", "tool")
    project.clock.advance(DAY)

    def refuse(_: object) -> None:
        raise PermissionError

    monkeypatch.setattr(files.FILES, "remove", refuse)
    assert refused(project, "prune", "--days", "0") == "記録を消せません(PermissionError)"


# --- narrowed ----------

CODE = {"include": ["src/**", "lib/**"], "exclude": ["src/x/**"]}
FULL = {
    "command": ["tool"],
    "inputs": ["code", "docs"],
    "versions": [["a", "b c"], ["d"]],
    "commits": ["--base", "--head=HEAD"],
    "makes": ["out", "dist"],
    "no_verdict": ["bad", "worse"],
    "verdicts": [0, 1],
    "always": True,
}
NONE = ["狭めた変更はありません"]


def narrowed(project: Project, before, after) -> list[str]:
    """2 つの設定の間の、狭めた変更。設定は (範囲, 検査)。None なら、設定のファイルが無い。"""
    for state, name in ((before, "old"), (after, "new")):
        if state is None:
            files.remove(project.root / SETTINGS, missing_ok=True)
        else:
            project.settings({"inputs": state[0], "checks": state[1]})
        project.git.commit(name)
    return lines(project, "narrowed", "--base", "old")


def one(ranges=None, **changed):
    """検査 `tests` 1 つの設定。None のキーは書かない。"""
    check = {key: value for key, value in {**FULL, **changed}.items() if value is not None}
    return ({"code": CODE, "docs": {"include": ["docs/**"]}, **(ranges or {})}, {"tests": check})


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({"inputs": ["code"]}, ["範囲「docs」を外した"]),
        (
            {"ranges": {"code": {**CODE, "include": ["lib/**"]}}},
            ["範囲「code」の含める物を減らした: src/**"],
        ),
        (
            {"ranges": {"code": {**CODE, "exclude": ["src/x/**", "a", "b"]}}},
            ["範囲「code」の除く物を増やした: a、b"],
        ),
        ({"always": False}, ["always を外した"]),
        ({"always": None}, ["always を外した"]),
        ({"versions": [["d"]]}, ["versions を減らした: a 'b c'"]),
        ({"versions": None}, ["versions を減らした: a 'b c'、d"]),
        ({"commits": ["--base"]}, ["commits を減らした: --head=HEAD"]),
        ({"makes": ["dist"]}, ["makes を減らした: out"]),
        ({"no_verdict": ["worse"]}, ["no_verdict を減らした: bad"]),
        ({"verdicts": [0, 1, 2, 5]}, ["verdicts を増やした: 2、5"]),
        (
            {"inputs": ["docs"], "always": False, "verdicts": [0, 1, 3]},
            ["範囲「code」を外した", "always を外した", "verdicts を増やした: 3"],
        ),
    ],
)
def test_each_kind_of_narrowing(project, changed, expected):
    assert narrowed(project, one(), one(**changed)) == [f"tests: {text}" for text in expected]
    assert narrowed(project, one(**changed), one()) == NONE  # 広げた変更
    assert narrowed(project, one(), one()) == NONE


def test_inputs_written_for_the_first_time(project):
    assert narrowed(project, one(inputs=None), one()) == ["tests: 入力の範囲を書いた: code、docs"]
    assert narrowed(project, one(), one(inputs=None)) == NONE


def test_without_the_check_everything_was_counted(project):
    """設定も検査も無かったときは、省いた検査と同じに比べる。"""
    ranges, checks = one(inputs=["code"], verdicts=[0, 1, 2])
    expected = ["tests: 入力の範囲を書いた: code", "tests: verdicts を増やした: 2"]
    assert narrowed(project, None, (ranges, checks)) == expected
    assert narrowed(project, ({}, {}), (ranges, checks)) == expected
    # 前にあった別の検査は、消した検査として、比べた行のあとに並ぶ
    other = ({}, {"other": {"command": ["tool"]}})
    assert narrowed(project, other, (ranges, checks)) == [*expected, "other: 検査を消した"]
    # 設定のファイルごと消したときも、前にあった検査を、消した検査として出す
    assert narrowed(project, (ranges, checks), None) == ["tests: 検査を消した"]
    assert narrowed(project, None, ({}, {"tests": {"command": ["tool"]}})) == NONE


def test_a_check_that_was_removed(project):
    """always などの指定も一緒に無くなるので、前の設定に書いてあった順に、消したことを知らせる。"""
    ranges, _ = one()
    kept = {"command": ["tool"]}
    before = (ranges, {"z": FULL, "kept": kept, "a": kept})
    assert narrowed(project, before, (ranges, {"kept": kept})) == [
        "z: 検査を消した",
        "a: 検査を消した",
    ]
    assert narrowed(project, before, None) == [
        "z: 検査を消した",
        "kept: 検査を消した",
        "a: 検査を消した",
    ]


def test_a_check_that_was_renamed(project):
    """新しい名前は、前の設定に無い検査として比べ、前の名前は、消した検査として出す。"""
    ranges, checks = one()
    assert narrowed(project, one(), (ranges, {"renamed": checks["tests"]})) == [
        "renamed: 入力の範囲を書いた: code、docs",
        "tests: 検査を消した",
    ]


def test_the_settings_implied_for_kiro_quality_are_compared(project):
    """設定に書かなくても効いている物を、書いて減らした。"""
    quality = {"command": ["kiro-quality", "check"]}
    after = {**quality, "commits": ["--base"], "no_verdict": ["x"]}
    commits, no_verdict = narrowed(project, ({}, {"q": quality}), ({}, {"q": after}))
    assert commits == "q: commits を減らした: --head=HEAD"
    assert no_verdict.startswith("q: no_verdict を減らした: ")
    assert narrowed(project, ({}, {"q": after}), ({}, {"q": quality})) == [
        "q: no_verdict を減らした: x"
    ]


def test_every_check_is_compared_with_the_work_tree(project):
    ranges, checks = one()
    project.settings({"inputs": ranges, "checks": {"b": FULL, "a": FULL}})
    project.git.commit("old")
    changed = {**FULL, "always": False}
    project.settings({"inputs": ranges, "checks": {"a": changed, "b": changed}})
    assert lines(project, "narrowed", "--base", "old") == [
        "a: always を外した",
        "b: always を外した",
    ]


def test_narrowed_from_a_folder_below_the_top(project):
    project.cwd = project.root / "src"
    assert narrowed(project, one(), one(always=False)) == ["tests: always を外した"]


def test_narrowed_that_cannot_compare(project):
    for argv in ([], ["--bas", "HEAD"]):
        assert refused(project, "narrowed", *argv) == (
            "引数の誤り: the following arguments are required: --base"
        )
    assert refused(project, "narrowed", "--base", "ない") == "コミット「ない」がありません"
    project.settings("version: 2")
    project.git.commit("old")
    project.check()
    assert refused(project, "narrowed", "--base", "old") == (
        f"コミット「old」の {SETTINGS}: version は、1 を書いてください"
    )
    project.git.commit("good")
    project.settings("version: 2")
    assert refused(project, "narrowed", "--base", "good") == (
        f"{SETTINGS}: version は、1 を書いてください"
    )
    files.write_atomic(project.root / SETTINGS, b"\xff")
    project.git.commit("old")
    project.check()
    assert refused(project, "narrowed", "--base", "old") == (
        f"コミット「old」の {SETTINGS}: 読めません(UnicodeDecodeError)"
    )
    project.git.repository = False
    assert refused(project, "narrowed", "--base", "old") == "git のリポジトリではありません"
