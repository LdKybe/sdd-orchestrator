"""`kiro-check run`。入口 `checks.cli.main` を、偽物の git・検査・順番待ち・時計で呼ぶ。"""

import base64
import hashlib
import json
import platform
import signal
import subprocess
import zlib

import pytest
from checks_project import SECOND, SETTINGS, START, Project
from kiro_places import PLUGIN
from kiro_spec import files
from kiro_spec.checks.parts import open_parts
from kiro_spec.checks.process import Finished, Stopped, Unstartable
from yaml_environment import without_ruamel

RAN = "kiro-check: 走らせた("


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    project = Project(mem_dir, monkeypatch)
    project.write("src/a.py", "a")
    project.write("docs/guide.md", "guide")
    return project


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
    project.check(command=["tool", "{root}/x"], cwd="{root}/src", env={"MODE": "{root}", "A": ""})
    project.cwd = project.root / "docs"
    done = project.run("tests", "--", "-k", "{root}")
    assert done.notice.startswith(f"{RAN}tests、実装者、")
    [call] = project.spawn.calls
    root = str(project.root)
    assert call.command == ["tool", f"{root}/x", "-k", "{root}"]
    assert call.cwd == project.root / "src"
    assert (call.env["MODE"], call.env["A"], call.env["OUTER"]) == (root, "", "1")


def test_a_check_without_a_folder_runs_at_the_top(project):
    project.check()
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
    project.check()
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
        (("--hel",), "引数の誤り: "),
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
    project.check(cwd="../elsewhere")
    reason = f"{SETTINGS}: checks.tests.cwd が、作業フォルダの外にあります: ../elsewhere"
    assert refused(project, "run", "--role", "a", "tests") == reason


def test_without_the_yaml_package_nothing_runs(project, monkeypatch):
    project.check()
    asked = []

    def offline(command, **options):
        asked.append(command[0])
        raise FileNotFoundError(2, "No such file or directory", command[0])

    monkeypatch.setattr(subprocess, "Popen", offline)
    with without_ruamel():
        done = project.run("tests")
    assert (done.code, project.spawn.calls) == (2, [])
    assert done.notice.startswith(f"kiro-check: {SETTINGS}: YAML のパッケージ")
    assert asked == ["uv"]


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


# --- 記録を残す ----------


def output(text: str) -> bytes:
    """記録の、縮めた出力の控え。"""
    return zlib.decompress(base64.b64decode(text))


def test_a_record_holds_every_item(project):
    project.check(versions=[["uv", "--version"]], cwd="src")
    project.git.commit("c1")
    project.write("src/a.py", "コミットしていない")
    project.spawn.result = Finished(1, b"\xffout", b"err\n")
    project.spawn.seconds = 1.23456
    done = project.run("tests", "--spec", "my-spec", "--", "-x", role="点検役")

    [record] = project.records()
    head = project.git(project.root, ["rev-parse", "--verify", "HEAD^{commit}"])[1].decode().strip()
    version = json.loads(files.read_text(PLUGIN / "plugin.json"))["version"]
    executable = hashlib.sha256(files.read_bytes(project.bin / "tool")).hexdigest()
    parts = open_parts(project.root, project.git)
    assert (output(record.pop("stdout")), output(record.pop("stderr"))) == (b"\xffout", b"err\n")
    assert record == {
        "check": "tests",
        "command": ["tool", "-x"],
        "cwd": "src",
        "inputs": parts.fingerprint(["code"]),
        "tools": [
            f"{platform.system()} {platform.machine()}",
            executable,
            version,
            ["1.0\n"],
        ],
        "commit": {"sha": head, "uncommitted": True},
        "run": "run-1",
        "role": "点検役",
        "spec": "my-spec",
        "started_at": "2026-12-24T10:00:00Z",
        "seconds": 1.235,
        "code": 1,
        "judged": True,
        "made": None,
    }
    assert parts.load("checks", project.key())[0]["run"] == "run-1"
    assert project.probe.calls[0][:2] == (["uv", "--version"], project.root)
    [name] = [path.stem for path in files.walk(project.common) if path.suffix == ".json"]
    assert done.notice == (
        f"{RAN}tests、点検役、2026-12-24T10:00:00Z、1 秒、終了コード 1、記録 {name})"
    )


def test_a_record_of_a_command_without_a_name(project):
    project.git.commit("c1")
    project.run("--", "tool", "a")
    [record] = project.records()
    parts = open_parts(project.root, project.git)
    assert (record["check"], record["command"], record["cwd"]) == (None, ["tool", "a"], ".")
    assert (record["spec"], record["inputs"]) == (None, parts.fingerprint(None))
    assert record["commit"]["uncommitted"] is False
    [name] = [path.stem for path in files.walk(project.common) if path.suffix == ".json"]
    assert name.startswith(f"{(START + 5) * SECOND:020}-")  # 保存した時刻


def test_the_started_time_is_cut_to_seconds(project):
    project.clock.seconds = 0.999_999_999
    assert "、2026-12-24T10:00:00Z、" in project.run().notice


def test_a_repository_without_commits_leaves_a_record(project):
    project.run()
    assert project.records()[0]["commit"] == {"sha": None, "uncommitted": True}


def test_the_lock_is_held_until_the_record_is_saved(project):
    seen = []
    project.turns.ending = lambda: seen.append(len(project.records()))
    project.run()
    assert seen == [1]
    assert project.turns.log == ["gate", "begin", "open", "end"]
    assert project.spawn.calls[0].keep == 77


def test_the_lock_is_released_when_the_command_is_interrupted(project):
    def interrupt() -> None:
        raise KeyboardInterrupt

    project.spawn.during = interrupt
    done = project.run()
    assert (done.code, done.out, done.err) == (130, b"", b"")
    assert project.turns.log[-1] == "end"
    assert project.records() == []


# --- 残さないとき ----------


def not_kept(project: Project, *argv: str) -> str:
    """検査は走ったが、記録を残さなかった理由。"""
    before = len(project.records()), len(project.spawn.calls)
    done = project.run(*argv)
    assert (len(project.records()), len(project.spawn.calls)) == (before[0], before[1] + 1)
    _, mark, reason = done.notice.partition("、記録なし: ")
    assert mark
    return reason.removesuffix(")")


CHANGED = "走っている間に入力が変わった"


def test_a_change_while_running_leaves_no_record(project):
    project.check()
    project.spawn.during = lambda: project.write("src/new.py")
    assert not_kept(project, "tests") == CHANGED
    project.spawn.during = lambda: project.write("docs/guide.md", "範囲の外")
    assert "、記録 " in project.run("tests").notice


def test_a_version_that_changes_while_running_leaves_no_record(project):
    project.check(versions=[["v"]])
    project.spawn.during = lambda: project.probe.answers.update({("v",): (0, b"2.0")})
    assert not_kept(project, "tests") == CHANGED


def test_inputs_that_become_unreadable_leave_no_record(project):
    project.check()
    project.spawn.during = lambda: project.remove("src/a.py")
    assert not_kept(project, "tests") == "入力の範囲「code」の src/** に合うファイルがありません"


def test_a_stopped_check_leaves_no_record(project):
    project.spawn.result = Stopped(signal.SIGINT)
    assert not_kept(project) == "途中で止まった"


def test_unknown_inputs_leave_no_record(project):
    project.check()
    project.remove("src/a.py")
    assert not_kept(project, "tests") == "入力の範囲「code」の src/** に合うファイルがありません"
    assert project.turns.log == []
    assert not_kept(project, "--", "missing") == "missing が見つかりません"
    project.git.repository = False
    assert not_kept(project) == "git のリポジトリではありません"


def test_a_version_command_that_fails_leaves_no_record(project):
    project.check(versions=[["ok"], ["v", "a b"]])
    project.probe.answers = {("v", "a b"): (3, b"1.0")}
    assert not_kept(project, "tests") == "版のコマンド `v 'a b'` が、終了コード 3 で終わりました"


def test_a_place_that_cannot_be_written_only_loses_the_record(project):
    files.make_dir(project.common / "kiro")
    files.chmod(project.common / "kiro", 0o500)
    project.spawn.result = Finished(3, b"out", b"")
    done = project.run("--spec", "s", "--", "tool")
    assert (done.code, done.out) == (3, b"out")
    assert done.notice.endswith(
        "、終了コード 3、記録なし: 記録を保存できません(PermissionError)"
        "、起動の控えを書けません(PermissionError))"
    )


def test_the_note_of_a_lost_record_says_it_is_not_usable(project):
    files.make_dir(project.common / "kiro/records")
    files.write_atomic(project.common / "kiro/records/areas", b"")
    assert not_kept(project, "--spec", "s", "--", "tool").startswith("記録を保存できません(")
    [launch] = project.usage("s")
    assert (launch["record"], launch["usable"]) == (None, False)
    assert launch["usable"] is False


def test_a_command_that_cannot_be_read_leaves_no_record(project):
    files.chmod(project.bin / "tool", 0o111)
    assert not_kept(project) == f"{project.bin}/tool を読めません(PermissionError)"


def test_a_folder_of_the_path_that_cannot_be_entered_is_skipped(project, monkeypatch):
    """シェルと同じに、次の場所を探す。"""
    files.make_dir(project.root / "closed")
    files.write_atomic(project.root / "closed/tool", b"closed", mode=0o755)
    files.chmod(project.root / "closed", 0)
    monkeypatch.setenv("PATH", f"{project.root}/closed:{project.bin}")
    project.check()
    project.spawn.result = Finished(1, b"out", b"")
    done = project.run("tests")
    assert (done.code, done.out) == (1, b"out")
    [record] = project.records()
    assert record["tools"][1] == hashlib.sha256(b"#!").hexdigest()


def test_a_version_that_is_not_utf8_counts(project):
    project.check(versions=[["v"]])
    project.probe.answers[("v",)] = (0, b"\xff")
    before = key_of(project, "tests")
    project.probe.answers[("v",)] = (0, b"\xfe")
    assert key_of(project, "tests") != before


def test_without_a_lock_the_check_runs_and_leaves_a_record(project):
    project.turns.fails = PermissionError()
    done = project.run()
    assert "、順番を待たずに走らせた: ロックを使えません(PermissionError)" in done.notice
    [record] = project.records()
    assert record["run"] is None
    assert project.spawn.calls[0].keep is None


# --- 判定まで進んだか ----------

UNJUDGED = "、次は使わない: 合否の判定まで進んでいない)"
QUALITY = ["--", "kiro-quality", "check", "--phase", "task", "--base", "c1"]


@pytest.mark.parametrize(
    ("keys", "result", "judged"),
    [
        ({}, Finished(0, b"", b""), True),
        ({}, Finished(1, b"", b""), True),
        ({}, Finished(2, b"", b""), False),
        ({"verdicts": [0, 2]}, Finished(2, b"", b""), True),
        ({"verdicts": [0, 2]}, Finished(1, b"", b""), False),
        ({"no_verdict": ["^no", "x{3}"]}, Finished(1, b"a\nno space\n", b""), False),
        ({"no_verdict": ["^no", "x{3}"]}, Finished(0, b"", b"\xff xxx"), False),
        ({"no_verdict": ["^no"]}, Finished(1, b"a no", b"yes"), True),
    ],
)
def test_the_exit_code_and_the_output_tell_a_verdict(project, keys, result, judged):
    project.check(**keys)
    project.spawn.result = result
    done = project.run("tests")
    assert project.records()[0]["judged"] is judged
    assert done.notice.endswith(UNJUDGED) is not judged


@pytest.mark.parametrize(
    ("line", "judged"),
    [
        ('    "coverage_tool_missing"', False),
        ('    "mutation_unreadable",', False),
        ('    "settings_invalid"', False),
        ('    "survivors",', True),
        ('    "file": "mutation_unreadable"', True),
    ],
)
def test_the_quality_check_has_its_own_pattern(project, line, judged):
    project.git.commit("c1")
    project.spawn.result = Finished(1, f"[\n{line}\n]".encode(), b"")
    project.run(*QUALITY)
    project.run("--", "tool")
    project.check(command=QUALITY[1:], commits=["--base"], no_verdict=["^nothing"])
    project.run("tests")
    assert [record["judged"] for record in project.records()] == [judged, True, True]


# --- 鍵 ----------


def key_of(project: Project, *argv: str) -> str:
    project.run("--fresh", *argv)
    return project.key()


@pytest.mark.parametrize(
    ("keys", "words"),
    [
        ({"command": ["tool", "a"]}, []),
        ({}, ["a"]),
        ({"cwd": "src"}, []),
        ({"env": {"A": "1"}}, []),
        ({"verdicts": [0]}, []),
        ({"no_verdict": ["x"]}, []),
        ({"inputs": None}, []),
        ({"versions": [["v"]]}, []),
        ({"command": ["env"]}, []),
    ],
)
def test_a_different_way_to_run_is_a_different_check(project, keys, words):
    project.check()
    before = key_of(project, "tests")
    project.check(**keys)
    assert key_of(project, "tests", "--", *words) != before


def test_arguments_are_not_joined(project):
    assert key_of(project, "--", "tool", "a b") != key_of(project, "--", "tool", "a", "b")


def test_the_root_in_the_settings_is_not_the_text_of_an_argument(project):
    project.check(command=["tool", "{root}"], inputs=None)
    assert key_of(project, "tests") != key_of(project, "--", "tool", "{root}")


def test_name_role_and_flags_do_not_change_the_check(project):
    project.check(inputs=None)
    before = key_of(project, "tests")
    project.run("--fresh", "--spec", "s", "tests", role="点検役")
    assert project.key() == before
    assert key_of(project, "--", "tool") == before
    project.git.commit("c1")
    assert key_of(project, "tests") == before


def test_the_versions_count(project):
    project.check(versions=[["v"]])
    before = key_of(project, "tests")
    project.probe.answers[("v",)] = (0, b"2.0")
    changed = key_of(project, "tests")
    assert changed != before
    project.tool("tool", b"#!new")
    assert key_of(project, "tests") not in (before, changed)


def test_the_command_is_found_as_the_shell_would(project, monkeypatch):
    files.make_dir(project.bin / "sub")
    files.write_atomic(project.root / "plain/tool", b"no", mode=0o644)
    files.write_atomic(project.root / "first/tool", b"yes", mode=0o755)
    files.make_dir(project.root / "folder/tool")
    places = [project.root / "folder", project.root / "plain", project.root / "first", project.bin]
    monkeypatch.setenv("PATH", ":".join(str(place) for place in places))
    project.run()
    assert project.records()[0]["tools"][1] == hashlib.sha256(b"yes").hexdigest()

    files.write_atomic(project.root / "first/alone", b"alone", mode=0o755)
    project.check(cwd="first", command=["./alone"], inputs=None)
    project.run("tests")
    assert project.records()[1]["tools"][1] == hashlib.sha256(b"alone").hexdigest()

    files.write_atomic(project.root / "scripts/host", b"script", mode=0o755)
    project.check(command=["scripts/host"], inputs=None)
    project.run("tests")
    assert project.records()[2]["tools"][1] == hashlib.sha256(b"script").hexdigest()


# --- 検査が読むコミット ----------


@pytest.fixture
def commits(project) -> Project:
    """c1 と docs は書類だけ、code はコードも違うコミット。"""
    project.git.commit("c1")
    project.write("docs/guide.md", "書類だけ")
    project.git.commit("docs")
    project.write("src/a.py", "コード")
    project.git.commit("code")
    return project


@pytest.mark.parametrize("form", [["--base", "{}"], ["--base={}"]])
def test_commits_are_compared_by_their_content(commits, form):
    commits.check(commits=["--base", "--head=HEAD"])

    def key(name: str) -> str:
        return key_of(commits, "tests", "--", *(word.format(name) for word in form))

    assert key("c1") == key("docs") != key("code")
    assert commits.records()[-1]["command"][-1].endswith("code")


def test_the_default_of_a_commit_option_counts(commits):
    commits.check(commits=["--base", "--head=HEAD"])
    before = key_of(commits, "tests", "--", "--base", "c1")
    commits.git.commits["HEAD"] = commits.git.commits["c1"]
    assert key_of(commits, "tests", "--", "--base", "c1") != before


def test_a_commit_option_that_is_not_given_counts_nothing(commits):
    commits.check()
    before = key_of(commits, "tests")
    commits.check(commits=["--base"])
    assert key_of(commits, "tests") == before
    assert key_of(commits, "tests", "--", "--base") != before


@pytest.mark.parametrize(
    "command",
    [
        ["kiro-quality", "check", "--base"],
        ["env", "A=1", "kiro-quality", "check", "--base"],
        ["{bin}/kiro-quality", "check", "--base"],
    ],
)
def test_the_quality_check_reads_commits_without_settings(commits, command):
    words = [word.format(bin=commits.bin) for word in command]

    def key(name: str) -> str:
        return key_of(commits, "--", *words, name)

    assert key("c1") != key("code")
    before = key("c1")
    commits.git.commits["HEAD"] = commits.git.commits["c1"]
    assert key("c1") != before


def test_the_quality_check_ignores_commits_of_documents(commits):
    commits.check(command=["kiro-quality", "check"])
    keys = [key_of(commits, "tests", "--", "--base", name) for name in ("c1", "docs", "code")]
    assert keys[0] == keys[1] != keys[2]


HIDDEN = "コミットの指定を読み取れません: "


@pytest.mark.parametrize(
    "command",
    [
        ["bash", "-c", "kiro-quality check --base c1"],
        ["kiro-quality", "check", "--bas", "c1"],
        ["kiro-quality", "check", "--b=c1"],
        ["kiro-quality", "check", "--base", "c1", "--hea", "c1"],
    ],
)
def test_commits_that_cannot_be_seen_leave_no_record(commits, command):
    word = {"bash": command[-1], "kiro-quality": command[-1 if "=" in command[-1] else -2]}
    assert not_kept(commits, "--", *command) == HIDDEN + word[command[0]]


@pytest.mark.parametrize(
    ("words", "reason"),
    [
        (["--since", "ない"], "コミット「ない」がありません"),
        (["--sin", "c1"], f"{HIDDEN}--sin"),
        (["bash", "x --since c1"], f"{HIDDEN}x --since c1"),
        (["x '--since=c1'"], f"{HIDDEN}x '--since=c1'"),
        (["-sc1"], f"{HIDDEN}-sc1"),
    ],
)
def test_a_commit_option_of_the_settings_must_be_seen(commits, words, reason):
    commits.check(commits=["--since", "-s"])
    assert not_kept(commits, "tests", "--", *words) == reason


def test_other_words_are_not_mistaken_for_commit_options(commits):
    commits.check(commits=["--since", "-s"])
    words = [
        "--",
        "-x",
        "--sinceless",
        "--other=--since",
        "a--since b",
        "-",
        "--",
        "-s=c1",
        "-s",
        "c1",
        "--since",
        "c1",
    ]
    commits.run("tests", "--", *words[1:])
    assert len(commits.records()) == 1


# --- 検査が作る物 ----------


def test_the_hash_of_what_the_check_makes_is_recorded(project):
    project.git.ignored = ("dist",)
    project.check(makes=["dist", "{root}/out.txt"])

    def build(text: str) -> None:
        project.write("dist/deep/x.js", "x")
        project.write("dist/app.js", text)
        project.write("out.txt", "out")

    made = []
    for text in ("1", "2", "1"):
        project.spawn.during = lambda text=text: build(text)
        project.git.ignored = ("dist", "out.txt")
        project.run("--fresh", "tests")
        made.append(project.records()[-1]["made"])
    assert made[0] == made[2] != made[1]


def test_a_file_the_check_makes_counts_by_its_content(project):
    project.check(makes=["out.txt"])
    project.git.ignored = ("out.txt",)
    project.write("out.txt", "1")
    assert project.ran("tests")
    assert not project.ran("tests")
    project.write("out.txt", "2")
    assert project.ran("tests")


def test_a_successful_check_without_its_product_is_not_used(project):
    project.check(makes=["dist"])
    done = project.run("tests")
    assert done.notice.endswith("、次は使わない: 検査が作る物が無いか、読めない)")


# --- 起動の控え ----------


def test_the_launches_of_a_spec_are_noted(project):
    project.run("--", "tool", "a")
    assert files.walk(project.common / "kiro/records/usage") == []
    project.run("--spec", "s", "--", "tool", "b", role="点検役")
    project.spawn.result = Stopped(signal.SIGTERM)
    project.run("--spec", "s", "--", "tool", "c")
    # フォルダの名前は鍵のハッシュなので、並びは決まらない。新しい記録は、名前の時刻で選ぶ
    record = max(path.stem for path in files.walk(project.common) if path.suffix == ".json")
    first, second = project.usage("s")
    assert first == {
        "version": 1,
        "time": (START + 5) * SECOND,
        "role": "点検役",
        "check": "tool b",
        "ran": True,
        "by": "点検役",
        "started_at": "2026-12-24T10:00:05Z",
        "seconds": 5,
        "code": 0,
        "record": record,
        "key": project.turns.begun[1].key,
        "usable": True,
    }
    assert (second["code"], second["record"], second["usable"]) == (143, None, False)
    assert second["key"] == project.key()
    [path] = files.walk(project.common / "kiro/records/usage")
    assert files.stat(path).mode == 0o600


# --- 記録の結果を使う ----------

REUSED = "kiro-check: 記録の結果("


@pytest.mark.parametrize("code", [0, 1])
def test_the_same_check_is_not_run_again_for_another_role(project, code):
    project.check()
    project.spawn.result = Finished(code, b"\xffout", b"err")
    project.spawn.seconds = 290.6
    project.run("tests", role="実装者")
    project.clock.advance(1000)
    project.spawn.result = Finished(9, b"another", b"")
    done = project.run("tests", role="点検役")
    assert len(project.spawn.calls) == 1
    assert (done.code, done.out) == (code, b"\xffout")
    [name] = [path.stem for path in files.walk(project.common) if path.suffix == ".json"]
    assert done.err.decode() == (
        f"err\n{REUSED}tests、記録を作った役 実装者、2026-12-24T10:00:00Z、291 秒、"
        f"終了コード {code}、記録 {name})\n"
    )
    assert project.turns.log == ["gate", "begin", "open", "end", "gate", "open"]


def test_the_newest_record_is_returned(project):
    for code in (0, 1, 2):  # 2 は、判定まで進んでいない
        project.spawn.result = Finished(code, b"%d" % code, b"")
        project.run("--fresh", "--", "tool")
    done = project.run()
    assert (done.code, done.out) == (1, b"1")


def test_changes_inside_the_range_run_the_check(project):
    project.check(versions=[["v"]])
    assert project.ran("tests")
    assert not project.ran("tests")
    project.write("src/a.py", "変えた")
    assert project.ran("tests")
    project.write("src/a.py", "変えた", mode=0o755)
    assert project.ran("tests")
    project.probe.answers[("v",)] = (0, b"2.0")
    assert project.ran("tests")
    assert project.ran("tests", "--", "-x")
    assert not project.ran("tests")


def test_changes_outside_the_range_do_not_run_the_check(project):
    project.check()
    project.git.commit("c1")
    project.write("src/a.py", "コミットしていない")
    assert project.ran("tests")
    project.git.commit("c2")
    project.write("docs/guide.md", "変えた")
    assert not project.ran("tests")


def test_without_a_range_every_file_runs_the_check(project):
    assert project.ran()
    assert not project.ran()
    project.write("docs/guide.md", "変えた")
    assert project.ran()


def test_a_change_back_uses_the_first_record(project):
    project.check()
    project.run("tests")
    project.write("src/a.py", "変えた")
    project.run("tests")
    project.write("src/a.py", "a")
    assert not project.ran("tests")


def test_documents_in_a_commit_do_not_run_the_quality_check(commits):
    command = ["--", "env", "A=1", "kiro-quality", "check", "--base"]
    commits.check(command=["tool"], commits=["--base"])
    for words in (command, ["tests", "--", "--base"]):
        assert commits.ran(*words, "c1")
        if words is not command:  # 範囲を書いていない検査は、書類も数える
            assert not commits.ran(*words, "docs")
        assert commits.ran(*words, "code")
        assert not commits.ran(*words, "c1")


def test_fresh_runs_even_with_a_record(project):
    project.run()
    assert project.ran("--fresh", "--", "tool")
    assert not project.ran()


def test_always_runs_even_with_a_record(project):
    project.check(always=True)
    assert project.ran("tests") and project.ran("tests")
    project.check(always=False)  # 鍵は変わらず、記録は残っている
    assert not project.ran("tests")


@pytest.mark.parametrize(
    "result",
    [Finished(2, b"", b""), Finished(1, b"", b"no space"), Stopped(signal.SIGTERM)],
)
def test_a_check_without_a_verdict_runs_again(project, result):
    project.check(no_verdict=["^no space"])
    project.spawn.result = result
    assert project.ran("tests") and project.ran("tests")


def test_a_failure_that_only_lacks_a_tool_runs_again(project):
    project.git.commit("c1")
    project.spawn.result = Finished(1, b'    "size_tool_missing"\n', b"")
    assert project.ran(*QUALITY) and project.ran(*QUALITY)


def edit_record(project: Project, **keys) -> None:
    """記録の中身を、ハッシュを合わせたまま書き換える。値が「消す」のキーは消す。"""
    [path] = [path for path in files.walk(project.common) if path.suffix == ".json"]
    record = json.loads(files.read_bytes(path))
    data = {k: v for k, v in {**record["data"], **keys}.items() if v != "消す"}
    files.remove(path)
    assert open_parts(project.root, project.git).save("checks", record["key"], data) is None


WRONG = {
    "run": [1, "消す"],
    "role": [None, "消す"],
    "started_at": [0, "消す"],
    "seconds": ["1", None, True, "消す"],
    "code": ["0", None, True, 1.0, "消す"],
    "judged": [1, None, "消す"],
    "made": [0, "消す"],
    "stdout": ["%", "aaaa", 0, "消す"],
    "stderr": ["%", "aaaa", 0, "消す"],
}


@pytest.mark.parametrize(
    ("name", "value"), [(name, value) for name, values in WRONG.items() for value in values]
)
def test_a_record_of_another_form_is_not_used(project, name, value):
    project.run()
    edit_record(project, **{name: value})
    assert project.ran()


def test_an_edited_record_of_the_right_form_is_used(project):
    project.run()
    edit_record(project, seconds=3, run=None)
    assert not project.ran()


def test_a_broken_record_is_not_used(project):
    project.run()
    [path] = [path for path in files.walk(project.common) if path.suffix == ".json"]
    files.write_atomic(path, files.read_bytes(path)[:-9])
    assert project.ran()


# --- 作った物が残っているか ----------


@pytest.fixture
def build(project) -> Project:
    """`dist` を作る検査 `tests`。"""
    project.git.ignored = ("dist",)
    project.check(makes=["dist"])
    project.spawn.during = lambda: project.write("dist/app.js", "built")
    project.run("tests")
    return project


def test_a_product_that_is_still_there_is_used(build):
    assert not build.ran("tests")


@pytest.mark.parametrize(
    "edit",
    [
        lambda p: p.write("dist/app.js", "変えた"),
        lambda p: p.write("dist/more.js", "足した"),
        lambda p: p.remove("dist/app.js"),
        lambda p: files.remove_tree(p.root / "dist"),
        lambda p: files.chmod(p.root / "dist/app.js", 0o000),
        lambda p: p.write("dist/app.js", "built", mode=0o755),
    ],
)
def test_a_product_that_is_gone_or_changed_runs_the_check(build, edit):
    edit(build)
    assert build.ran("tests")


def test_a_link_as_a_product_counts_by_its_target(build):
    def link(target: str) -> None:
        if files.is_symlink(build.root / "dist"):
            build.remove("dist")
        files.remove_tree(build.root / "dist")
        files.make_symlink(build.root / "dist", target)

    build.git.ignored = ("dist", "out")
    build.write("out/x", "x")
    build.spawn.during = lambda: link("out")
    assert build.ran("--fresh", "tests")
    assert not build.ran("tests")
    build.spawn.during = lambda: None
    build.write("out/x", "変えた")
    assert build.ran("tests")
    build.remove("out/x")
    files.remove_tree(build.root / "out")
    for target in ("out", "dist"):  # 行き先が無い。輪になっている
        link(target)
        done = build.run("--fresh", "tests")
        assert done.notice.endswith("、次は使わない: 検査が作る物が無いか、読めない)")


def test_a_failure_without_a_product_is_used_while_there_is_none(project):
    project.check(makes=["dist"])
    project.spawn.result = Finished(1, b"", b"")
    assert project.ran("tests")
    assert not project.ran("tests")
    files.make_dir(project.root / "dist")
    assert project.ran("tests")


def test_a_success_without_a_product_is_never_used(project):
    project.check(makes=["dist"])
    assert project.ran("tests") and project.ran("tests")


def test_an_unreadable_product_is_never_used(build):
    build.spawn.result = Finished(1, b"", b"")
    build.spawn.during = lambda: files.chmod(build.root / "dist/app.js", 0o000)
    assert build.ran("--fresh", "tests")
    assert build.ran("tests")


def test_starting_to_write_a_product_in_the_settings_runs_the_check(project):
    project.check()
    project.run("tests")
    project.check(makes=["src"])
    assert project.ran("tests")


# --- 記録で済ませた回の控え ----------


def test_a_launch_without_a_run_is_noted_too(project):
    project.run("--", "tool", role="実装者")
    project.clock.advance(100)
    done = project.run("--spec", "s", "--", "tool", role="点検役")
    [line] = project.usage("s")
    record = [path.stem for path in files.walk(project.common) if path.suffix == ".json"][0]
    assert line == {
        "version": 1,
        "time": (START + 105) * SECOND,
        "role": "点検役",
        "check": "tool",
        "ran": False,
        "by": "実装者",
        "started_at": "2026-12-24T10:00:00Z",
        "seconds": 5,
        "code": 0,
        "record": record,
        "key": project.key(),
        "usable": True,
    }
    assert done.notice.startswith(REUSED)

    files.chmod(project.common / "kiro/records/usage", 0o500)
    done = project.run("--spec", "t", "--", "tool")
    assert done.notice.endswith(f"、記録 {record}、起動の控えを書けません(PermissionError))")


def test_the_shared_parts_and_the_command_agree(project):
    """共有の部品のハッシュが変わったときだけ、検査が走る。"""
    project.check()
    parts = open_parts(project.root, project.git)
    project.run("tests")
    before = parts.fingerprint(["code"])
    edits = [
        ("docs/guide.md", "外"),
        ("src/a.py", "中"),
        ("src/a.py", "中"),
        ("src/b.py", "足した"),
        (SETTINGS[:-5] + ".txt", "設定の隣"),
    ]
    seen = []
    for path, text in edits:
        project.write(path, text)
        after = parts.fingerprint(["code"])
        assert project.ran("tests") is (after != before)
        seen.append(after != before)
        before = after
    assert seen == [False, True, False, True, False]


# --- 同じ検査が走っているとき ----------


def busy(project: Project, *, number: str = "other") -> None:
    """同じ検査を、ほかの起動が走らせている。前からの記録は増えない。"""
    result, project.spawn.result = project.spawn.result, Stopped(signal.SIGTERM)
    project.run("--fresh", "tests")
    project.spawn.result = result
    project.turns.runs[number] = project.key()
    project.turns.log.clear()
    project.spawn.calls.clear()


def finish(project: Project, code: int = 0, out: bytes = b"other") -> None:
    """待っている間に、ほかの起動の検査が終わって、記録を残す。"""
    result, project.spawn.result = project.spawn.result, Finished(code, out, b"")
    project.run("--fresh", "tests", role="ほかの役")
    project.spawn.result = result
    project.spawn.calls.clear()


@pytest.mark.parametrize("code", [0, 1])
def test_a_running_check_is_waited_for_and_its_result_returned(project, code):
    project.check()
    busy(project)
    project.turns.waiting = [lambda: finish(project, code)]
    done = project.run("tests")
    assert (done.code, done.out, project.spawn.calls) == (code, b"other", [])
    first, last = done.err.decode().splitlines()
    assert first == "kiro-check: 同じ検査が終わるのを待っています(ロックの場所: /turns)"
    assert last.startswith(f"{REUSED}tests、記録を作った役 ほかの役、")
    # 決める間のロックは、待つ前に放す
    assert project.turns.log[:3] == ["gate", "open", "wait"]
    assert project.turns.log[-2:] == ["gate", "open"]


def test_a_result_saved_just_before_the_wait_is_returned(project):
    project.check()
    project.run("tests", role="ほかの役")
    project.turns.runs["run-1"] = project.key()  # 記録は残したが、まだロックを放していない
    done = project.run("tests", role="点検役")
    assert done.notice.startswith(f"{REUSED}tests、記録を作った役 ほかの役、")
    assert "wait" in project.turns.log
    assert len(project.spawn.calls) == 1


def test_an_old_record_is_not_used_after_the_wait(project):
    project.check()
    project.run("tests")
    busy(project)
    done = project.run("tests")
    assert done.notice.startswith(RAN)
    assert project.turns.log == ["gate", "open", "wait", "gate", "begin", "open", "end"]


@pytest.mark.parametrize("result", [Finished(2, b"", b""), Stopped(signal.SIGKILL)])
def test_a_wait_without_a_verdict_runs_the_check(project, result):
    project.check()
    project.run("tests")
    busy(project)

    def end() -> None:
        project.spawn.result, before = result, project.spawn.result
        project.run("--fresh", "tests")
        project.spawn.result = before
        project.spawn.calls.clear()

    project.turns.waiting = [end]
    assert project.run("tests").notice.startswith(RAN)
    assert len(project.spawn.calls) == 1


def test_the_next_running_check_is_waited_for_too(project):
    project.check()
    project.run("tests")
    busy(project)
    key = project.key()
    project.turns.waiting = [
        lambda: project.turns.runs.update(third=key),
        lambda: finish(project, out=b"third"),
    ]
    done = project.run("tests")
    assert (done.out, project.spawn.calls) == (b"third", [])
    assert project.turns.log.count("wait") == 2
    assert done.err.count("待っています".encode()) == 1


def test_the_first_running_check_counts_after_the_second_wait(project):
    """1 つ目が、待ち始める直前に記録を残し、2 つ目は残さずに終わった。"""
    project.check()
    project.run("tests")
    key = project.key()
    project.turns.runs["run-1"] = key
    project.turns.waiting = [lambda: project.turns.runs.update(second=key)]
    assert project.run("tests").notice.startswith(REUSED)


def test_a_change_during_the_wait_is_decided_from_the_start(project):
    project.check()
    project.write("src/a.py", "新しい中身")
    project.run("tests")  # 待つ前からある、新しい中身の記録
    project.write("src/a.py", "a")
    busy(project)
    project.turns.waiting = [lambda: project.write("src/a.py", "新しい中身")]
    assert project.run("tests").notice.startswith(REUSED)

    project.write("src/a.py", "a")
    busy(project)
    project.turns.waiting = [lambda: project.write("src/a.py", "初めての中身")]
    assert project.run("tests").notice.startswith(RAN)


def test_a_check_of_the_changed_content_is_waited_for(project):
    project.check()
    project.write("src/a.py", "新しい中身")
    busy(project, number="new")
    new = project.turns.runs.pop("new")
    project.write("src/a.py", "a")
    busy(project)

    def change() -> None:
        project.write("src/a.py", "新しい中身")
        project.turns.runs["new"] = new

    project.turns.waiting = [change, lambda: finish(project, out=b"new")]
    done = project.run("tests")
    assert (done.out, project.spawn.calls) == (b"new", [])
    assert done.err.count("待っています".encode()) == 2


def test_inputs_that_become_unreadable_during_the_wait_run_the_check(project):
    project.check()
    busy(project)
    project.turns.waiting = [lambda: project.remove("src/a.py")]
    done = project.run("tests")
    assert "、記録なし: 入力の範囲「code」の" in done.notice
    assert len(project.spawn.calls) == 1


@pytest.mark.parametrize("forced", ["fresh", "always"])
def test_a_forced_check_does_not_wait(project, forced):
    project.check(always=forced == "always")
    busy(project)
    done = project.run(*(["--fresh"] if forced == "fresh" else []), "tests")
    assert done.notice.startswith(RAN)
    assert project.turns.log == ["gate", "begin", "open", "end"]


def test_another_check_is_not_waited_for(project):
    project.check()
    busy(project)
    assert project.run("--", "tool").notice.startswith(RAN)
    assert "wait" not in project.turns.log


def test_a_wait_that_fails_runs_the_check(project):
    project.check()
    busy(project)

    def fail() -> None:
        raise PermissionError

    project.turns.waiting = [fail]
    done = project.run("tests")
    assert "、順番を待たずに走らせた: ロックを使えません(PermissionError)" in done.notice
    assert len(project.records()) == 1


# --- 呼んだ側の環境 ----------


def envs(project: Project) -> list[dict[str, str]]:
    """検査と、版のコマンドが受け取った環境変数。"""
    project.check(versions=[["v"]])
    project.run("--fresh", "tests")
    return [project.spawn.calls[-1].env, project.probe.calls[-1][2]]


def test_the_environment_of_the_caller_is_restored(project, monkeypatch):
    """ラッパーが控えた値に戻す。uv が足した物は、検査に渡さない。"""
    monkeypatch.setenv("KIRO_CHECK_PATH", str(project.bin))
    monkeypatch.setenv("KIRO_CHECK_VIRTUAL_ENV", "/venv")
    monkeypatch.setenv("PATH", "/uv/bin")
    monkeypatch.setenv("VIRTUAL_ENV", "/uv")
    monkeypatch.setenv("PYTHONPATH", "/plugin")
    for env in envs(project):
        assert (env["PATH"], env["VIRTUAL_ENV"]) == (str(project.bin), "/venv")
        assert not {"PYTHONPATH", "KIRO_CHECK_PATH", "KIRO_CHECK_VIRTUAL_ENV"} & set(env)

    monkeypatch.delenv("KIRO_CHECK_VIRTUAL_ENV")
    for env in envs(project):
        assert "VIRTUAL_ENV" not in env


def test_a_caller_without_a_virtual_environment(project, monkeypatch):
    monkeypatch.setenv("KIRO_CHECK_PATH", str(project.bin))
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    for env in envs(project):
        assert "VIRTUAL_ENV" not in env


def test_without_the_wrapper_the_environment_is_kept(project, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", "/venv")
    for env in envs(project):
        assert (env["PATH"], env["VIRTUAL_ENV"]) == (str(project.bin), "/venv")


def test_the_settings_may_give_a_python_path(project, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/plugin")
    project.check(env={"PYTHONPATH": "lib"})
    project.run("tests")
    assert project.spawn.calls[0].env["PYTHONPATH"] == "lib"
