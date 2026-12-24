"""kiro-check の本物の試験: git、子プロセス、ロック、ファイル。

ふだんのテスト(test_kiro_checks_*.py)が使う偽物の、本物の形を確かめる。
"""

import contextlib
import os
import signal
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from checks_project import Project
from kiro_spec import files
from kiro_spec.checks import cli
from kiro_spec.checks.inputs import system_git, system_probe
from kiro_spec.checks.parts import Parts, Unknown, open_parts
from kiro_spec.checks.process import system_spawn

pytestmark = pytest.mark.boundary

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}
SETTINGS = """\
version: 1
inputs:
  code: {include: ['src/**']}
"""


class Repo:
    """本物の git のリポジトリ。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write(".kiro/settings/checks.yaml", SETTINGS)
        self.write(".gitignore", "ignored\n")
        self.write("src/a.py", "a")
        self.commit()

    def git(self, *args: str) -> str:
        env = {**os.environ, **_GIT_ENV}
        done = subprocess.run(
            ["git", *args], cwd=self.root, env=env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, path: str, text: str) -> None:
        place = self.root / path
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(text, encoding="utf-8")

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "変更")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Repo:
    repo = Repo(files.resolve(tmp_path) / "repo")
    monkeypatch.chdir(repo.root)  # 場所を間違えても、本物のリポジトリに記録を書かない
    return repo


def opened(root: Path) -> Parts:
    parts = open_parts(root)
    assert isinstance(parts, Parts)
    return parts


# --- 本物の git ----------


def test_uncommitted_content_counts_and_committing_it_changes_nothing(repo):
    parts = opened(repo.root)
    first = parts.fingerprint(["code"])
    assert isinstance(first, str)

    repo.write("src/日本語 の名前.py", "まだ管理に無い")
    repo.write("src/ignored", "無視している")
    added = parts.fingerprint(["code"])
    repo.git("add", "src")
    assert parts.fingerprint(["code"]) == added != first
    repo.commit()
    assert parts.fingerprint(["code"]) == added

    (repo.root / "src/a.py").chmod(0o755)
    executable = parts.fingerprint(["code"])
    assert executable != added
    (repo.root / "src/a.py").unlink()
    (repo.root / "src/a.py").symlink_to("行き先")
    assert parts.fingerprint(["code"]) not in (added, executable)
    (repo.root / "src/a.py").unlink()
    removed = parts.fingerprint(["code"])
    repo.commit()
    assert parts.fingerprint(["code"]) == removed


def test_commits_count_by_their_content(repo):
    parts = opened(repo.root)
    first = repo.git("rev-parse", "HEAD")
    repo.write("docs/guide.md", "書類だけ")
    docs = repo.commit()
    repo.write("src/a.py", "変えた")
    code = repo.commit()
    of = [parts.fingerprint(["code"], [name]) for name in (first, docs, code, "main")]
    assert of[0] == of[1] != of[2] == of[3]
    assert parts.fingerprint(["code"], ["ない"]) == Unknown("コミット「ない」がありません")


def test_another_repository_in_the_range_is_unknown(repo):
    Repo(repo.root / "src" / "other")
    reason = Unknown("入力の範囲の中に、別の git のリポジトリがあります: src/other")
    parts = opened(repo.root)
    assert parts.fingerprint(["code"]) == reason
    repo.git("add", "src/other")  # サブモジュールと同じ形で管理に入る
    assert parts.fingerprint(["code"]) == reason
    repo.commit()
    assert parts.fingerprint(["code"], ["HEAD"]) == reason


def test_a_folder_without_git_is_unknown(tmp_path, monkeypatch):
    (tmp_path / "plain").mkdir()
    reason = Unknown("git のリポジトリではありません")
    assert open_parts(tmp_path / "plain") == reason
    monkeypatch.setenv("PATH", str(tmp_path))  # git が無い
    assert open_parts(tmp_path / "plain") == reason


# --- 本物の置き場 ----------


def test_records_are_shared_by_work_trees_and_outlive_them(repo, tmp_path):
    other = tmp_path / "other"
    repo.git("worktree", "add", "-q", str(other))
    parts = opened(files.resolve(other))
    key = parts.key({"n": 1})
    assert parts.save("checks", key, {"n": 1}) is None
    assert opened(repo.root).load("checks", key) == [{"n": 1}]
    [record] = (repo.root / ".git/kiro/records/areas/checks" / key).iterdir()
    assert record.stat().st_mode & 0o777 == 0o600

    repo.git("worktree", "remove", "--force", str(other))
    repo.git("gc", "-q")
    assert opened(repo.root).load("checks", key) == [{"n": 1}]
    assert repo.git("status", "--porcelain") == ""


def test_every_spelling_of_a_link_counts(repo):
    parts = opened(repo.root)
    link = repo.root / "src/link"
    found = []
    for target in ("a.py", "./a.py", "a.py/", "x//y", "x/y"):
        link.unlink(missing_ok=True)
        os.symlink(target, link)
        found.append(parts.fingerprint(["code"]))
    assert len(set(found)) == 5


@pytest.mark.parametrize("mode", [0o000, 0o444])
@pytest.mark.parametrize("tracked", [True, False])
def test_an_unreadable_folder_is_unknown(repo, tracked, mode):
    parts = opened(repo.root)
    repo.write("src/shut/b.py", "b")
    if tracked:
        repo.commit()
    folder = repo.root / "src/shut"
    folder.chmod(mode)
    try:
        assert isinstance(parts.fingerprint(["code"]), Unknown)
    finally:
        folder.chmod(0o755)


def test_a_pipe_in_the_place_of_a_file_is_unknown(repo):
    (repo.root / "src/a.py").unlink()
    os.mkfifo(repo.root / "src/a.py")
    assert opened(repo.root).fingerprint(["code"]) == Unknown(
        "src/a.py は、ファイルでもリンクでもありません"
    )


# --- 本物の子プロセス ----------


@pytest.fixture
def project(repo, tmp_path, monkeypatch) -> Project:
    """本物の git と子プロセスを使う `Project`。順番待ちと時計は偽物。"""
    path = os.environ["PATH"]
    project = Project(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", path)
    project.root = project.cwd = repo.root
    project.common = repo.root / ".git"
    project.deps = replace(project.deps, git=system_git, probe=system_probe, spawn=system_spawn)
    project.turns.lock = None
    return project


def shell(project: Project, script: str, *words: str):
    return project.run("--fresh", "--", "bash", "-c", script, *words)


def test_output_and_exit_code_come_back_byte_for_byte(project):
    script = (
        "import os, sys\n"
        "data = bytes(range(256)) * 4096\n"
        "os.write(1, b'first'); os.write(2, b'warn')\n"
        "sys.stdout.buffer.write(data); sys.stdout.flush()\n"
        "sys.stderr.buffer.write(data[::-1]); sys.stderr.flush()\n"
        "sys.exit(0 if os.getpgrp() == os.getpid() else 9)\n"
    )
    data = bytes(range(256)) * 4096
    done = project.run("--", sys.executable, "-c", script)
    assert (done.code, done.out) == (0, b"first" + data)
    err, _, notice = done.err.rpartition(b"\nkiro-check: ")
    assert err == b"warn" + data[::-1]
    assert notice.decode().startswith("走らせた(")

    again = project.run("--", sys.executable, "-c", script)
    assert (again.code, again.out) == (0, done.out)
    assert again.err.startswith(err)
    assert "記録の結果(" in again.notice

    assert shell(project, "exit 7").code == 7
    assert shell(project, "kill -KILL $$").code == 137


def test_the_check_reads_the_input_and_the_lock_of_the_caller(project, tmp_path, monkeypatch):
    lock = os.open(tmp_path / "lock", os.O_RDONLY | os.O_CREAT)
    project.turns.lock = lock
    (tmp_path / "in").write_text("typed\n")
    saved, given = os.dup(0), os.open(tmp_path / "in", os.O_RDONLY)
    os.dup2(given, 0)
    try:
        done = shell(project, "read line; echo $line; readlink /proc/$$/fd/$0", str(lock))
    finally:
        os.dup2(saved, 0)
        for fd in (saved, given, lock):
            os.close(fd)
    assert done.out.decode().splitlines() == ["typed", str(tmp_path / "lock")]


def test_a_process_left_behind_is_not_waited_for(project, tmp_path):
    held = tmp_path / "held"
    os.mkfifo(held)
    # 裏に残るプロセスは、出力を開いたまま、合図を待つ
    done = shell(project, 'exec 3<>"$0"; (read x <&3; echo late) & echo now', str(held))
    assert (done.code, done.out) == (0, b"now\n")
    held.write_text("go\n")


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_signal_reaches_the_whole_check_and_leaves_no_record(project, tmp_path, number):
    held = tmp_path / "held"
    os.mkfifo(held)
    before = signal.getsignal(number)
    # 検査の中の bash は、始まったら kiro-check(このテストのプロセス)にシグナルを送る。中の bash も
    # 親の bash も、シグナルを受けるまで終わらない
    inner = f"trap 'echo inner; exit 0' {number}; kill -{number} \\$0; read x <&3"
    script = f"""exec 3<>"$0"; trap 'echo outer; exit 0' {number}
        bash -c "{inner}" $PPID; echo missed"""
    done = shell(project, script, str(held))
    assert done.code == 128 + number
    assert done.out.split() == [b"inner", b"outer"]
    assert "、記録なし: 途中で止まった" in done.notice
    assert project.records() == []
    assert signal.getsignal(number) is before


def test_an_ignored_signal_stays_ignored(project):
    before = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        assert shell(project, "kill -HUP $PPID; echo done").code == 0
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, before)


def test_the_check_runs_to_the_end_when_nobody_reads(project, tmp_path):
    readers, writers = zip(os.pipe(), os.pipe(), strict=True)
    for fd in readers:
        os.close(fd)
    words = ["run", "--role", "a", "--", "bash", "-c", 'echo out; echo err >&2; echo end > "$0"']
    with open(writers[0], "w") as out, open(writers[1], "w") as err:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            assert cli.main([*words, str(tmp_path / "end")], project.deps) == 0
    assert (tmp_path / "end").read_text() == "end\n"
    [record] = project.records()
    assert record["code"] == 0
    again = project.run("--", *words[4:], str(tmp_path / "end"))
    assert (again.out, again.err.splitlines()[0]) == (b"out\n", b"err")


def test_a_command_that_cannot_start_ends_with_2(project):
    (project.root / "tool").write_text("not a program")
    (project.root / "tool").chmod(0o755)
    done = project.run("--", "./tool")
    assert done.code == 2
    assert done.err.decode() == (
        "kiro-check: 検査を起動できません: [Errno 8] Exec format error: './tool'\n"
    )
    done = project.run("--", "bash", "\0")
    assert (done.code, done.notice) == (
        2,
        "kiro-check: 検査を起動できません: embedded null byte",
    )


def test_version_commands_are_really_started(project):
    script = "echo out; echo err >&2; pwd; cat; exit $0"
    project.check(command=["bash", "-c", "true"], versions=[["bash", "-c", script, "0"]])
    project.run("tests")
    [record] = project.records()
    assert record["tools"][3] == [f"out\nerr\n{project.root}\n"]
    project.check(command=["bash", "-c", "true"], versions=[["bash", "-c", script, "4"]])
    assert "終了コード 4 で終わりました" in project.run("tests").notice
    project.check(command=["bash", "-c", "true"], versions=[["ない"]])
    assert "`'ない'` が、終了コード 127 で終わりました" in project.run("tests").notice
