"""`kiro-check run`。入口 `checks.cli.main` を、偽物の git・検査・順番待ち・時計で呼ぶ。"""

import base64
import hashlib
import json
import platform
import signal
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


def test_without_the_yaml_package_nothing_runs(project):
    project.check()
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
    with pytest.raises(KeyboardInterrupt):
        project.run()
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


def test_without_a_lock_the_check_runs_and_leaves_a_record(project):
    project.turns.fails = PermissionError()
    done = project.run()
    assert "、順番を待たずに走らせた: ロックを作れません(PermissionError)" in done.notice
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

    project.check(cwd="first", command=["./tool"], inputs=None)
    project.run("tests")
    assert project.records()[1]["tools"][1] == hashlib.sha256(b"yes").hexdigest()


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
    assert not_kept(commits, "--", *command).startswith(HIDDEN)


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
        project.write("dist/app.js", text)
        project.write("out.txt", "out")

    made = []
    for text in ("1", "2", "1"):
        project.spawn.during = lambda text=text: build(text)
        project.git.ignored = ("dist", "out.txt")
        project.run("--fresh", "tests")
        made.append(project.records()[-1]["made"])
    assert made[0] == made[2] != made[1]


def test_a_successful_check_without_its_product_is_not_used(project):
    project.check(makes=["dist"])
    done = project.run("tests")
    assert done.notice.endswith("、次は使わない: 検査が作る物が無い)")


# --- 起動の控え ----------


def test_the_launches_of_a_spec_are_noted(project):
    project.run("--", "tool", "a")
    assert files.walk(project.common / "kiro/records/usage") == []
    project.run("--spec", "s", "--", "tool", "b", role="点検役")
    project.spawn.result = Stopped(signal.SIGTERM)
    project.run("--spec", "s", "--", "tool", "c")
    record = [path.stem for path in files.walk(project.common) if path.suffix == ".json"][-1]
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
