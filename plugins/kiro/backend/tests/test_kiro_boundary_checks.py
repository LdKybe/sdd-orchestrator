"""kiro-check の本物の試験: git、子プロセス、ロック、ファイル。

ふだんのテスト(test_kiro_checks_*.py)が使う偽物の、本物の形を確かめる。
"""

import contextlib
import fcntl
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from checks_project import Project
from kiro_spec import files
from kiro_spec.checks import cli
from kiro_spec.checks.inputs import system_git, system_probe
from kiro_spec.checks.parts import Parts, Unknown, open_parts
from kiro_spec.checks.process import system_spawn
from kiro_spec.checks.turns import FileTurns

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
CHECK = "{command: [a], inputs: [code]}"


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
    monkeypatch.chdir(tmp_path)  # 場所を間違えても、本物のリポジトリに記録を書かない
    return Repo(files.resolve(tmp_path) / "repo")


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


@pytest.fixture
def held(tmp_path) -> Iterator[int]:
    """名前付きパイプ `held`。読む側は、このテストが終わるまで待ち続ける。"""
    os.mkfifo(tmp_path / "held")
    pipe = os.open(tmp_path / "held", os.O_RDWR)
    yield pipe
    os.close(pipe)


def test_a_process_left_behind_is_not_waited_for(project, tmp_path, held):
    # 裏に残るプロセスは、出力を開いたまま、合図を待つ
    script = '(read x < "$0"; echo late) & echo now'
    done = shell(project, script, str(tmp_path / "held"))
    assert (done.code, done.out) == (0, b"now\n")


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_signal_reaches_the_whole_check_and_leaves_no_record(
    project, tmp_path, held, number, monkeypatch
):
    def unexpected(*_: object) -> None:
        raise AssertionError("kiro-check が受けなかった")

    # 検査に渡されなかったら、テストのプロセスが終わらずに、このテストが落ちる
    original = signal.signal(number, unexpected)
    # 検査の中の bash は、始まったら kiro-check(このテストのプロセス)にシグナルを送る。中の bash も
    # 親の bash も、シグナルを受けるまで終わらない
    inner = f"trap 'echo inner; exit 0' {number}; kill -{number} \\$0; read x <&3"
    script = f"""exec 3< "$0"; printf 途中 >&2; trap 'echo outer; exit 0' {number}
        bash -c "{inner}" $PPID; echo missed"""
    try:
        done = shell(project, script, str(tmp_path / "held"))
        assert signal.getsignal(number) is unexpected
    finally:
        signal.signal(number, original)
    assert done.code == 128 + number
    assert done.err.startswith("途中\nkiro-check: ".encode())
    assert done.out.split() == [b"inner", b"outer"]
    assert "、記録なし: 途中で止まった" in done.notice
    assert project.records() == []


def test_an_ignored_signal_stays_ignored(project):
    before = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        assert shell(project, "kill -HUP $PPID; echo done").code == 0
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, before)


def test_the_check_runs_to_the_end_when_nobody_reads(project, tmp_path, monkeypatch):
    readers, writers = zip(os.pipe(), os.pipe(), strict=True)
    for fd in readers:
        os.close(fd)
    words = ["run", "--role", "a", "--", "bash", "-c", 'echo out; echo err >&2; echo end > "$0"']
    monkeypatch.chdir(project.root)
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


def test_the_check_runs_in_its_folder_with_its_environment(project, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/plugin")
    show = 'pwd; echo "$ADDED ${PYTHONPATH-none}"'
    project.check(command=["bash", "-c", show], cwd="src", env={"ADDED": "1"})
    assert project.run("tests").out.decode() == f"{project.root}/src\n1 none\n"


def test_version_commands_are_really_started(project, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/plugin")
    script = 'echo out; echo err >&2; pwd; echo "${PYTHONPATH-none}"; cat; exit $0'
    project.check(command=["bash", "-c", "true"], versions=[["bash", "-c", script, "0"]])
    project.run("tests")
    [record] = project.records()
    assert record["tools"][3] == [f"out\nerr\n{project.root}\nnone\n"]
    project.check(command=["bash", "-c", "true"], versions=[["bash", "-c", script, "4"]])
    assert "終了コード 4 で終わりました" in project.run("tests").notice
    project.check(command=["bash", "-c", "true"], versions=[["ない"]])
    assert "`'ない'` が、終了コード 127 で終わりました" in project.run("tests").notice


def test_products_that_cannot_be_reached_never_lose_the_result(project):
    """作る物の場所に、走る前から入れない、走ったあとに入れなくなった、のどちらでも。"""
    project.write(".gitignore", "out")
    script = 'mkdir -p out/k/deep; echo 1 > out/k/deep/f; chmod "$0" "$1"; echo passed'
    for product, closed in (("out/k/deep/f", "out/k"), ("out/k", "out/k/deep")):
        project.write("out/k/deep/f", "0")
        project.check(command=["bash", "-c", script, "000", closed], makes=[product])
        for _ in range(2):
            done = project.run("tests")
            assert (done.code, done.out.splitlines()[-1:]) == (0, [b"passed"])
            assert done.notice.startswith("kiro-check: 走らせた(")
            assert "次は使わない: 検査が作る物が無いか、読めない" in done.notice
        (project.root / closed).chmod(0o700)


def test_output_that_cannot_be_passed_on_is_reported(project, monkeypatch, capfd):
    monkeypatch.chdir(project.root)
    words = ["run", "--role", "a", "--fresh", "--", "bash", "-c", "echo out; echo warn >&2"]
    with open("/dev/full", "w") as full, contextlib.redirect_stdout(full):
        assert cli.main(words, project.deps) == 0
    first, second, notice = capfd.readouterr().err.splitlines()
    assert {first, second} == {
        "warn",
        "kiro-check: 検査の出力を流しきれませんでした(No space left on device)",
    }
    assert notice.startswith("kiro-check: 走らせた(")
    with open("/dev/full", "w") as full, contextlib.redirect_stderr(full):
        assert cli.main(words, project.deps) == 0
    assert capfd.readouterr().out == "out\n"


def test_the_check_runs_without_output_streams(project, monkeypatch):
    """標準出力と標準エラーを閉じて起動された。"""
    monkeypatch.chdir(project.root)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    words = ["run", "--role", "a", "--", "bash", "-c", "echo out; echo warn >&2; exit 3"]
    assert cli.main(words, project.deps) == 3


# --- 本物のロック ----------

# 始まったことを出力で知らせ、標準入力が閉じるまで終わらない検査。走った回数を $0 に残す
HELD = 'echo ran >> "$0"; echo started; cat > /dev/null; echo done'
# 同じ。標準入力が閉じて終わったあとも、裏に 1 つ残る。残った物は、$1 が閉じるまで終わらない
LEFT_BEHIND = f'(read x < "$1") & {HELD}'


@pytest.fixture
def locked(project) -> Project:
    """本物のロックも使う `Project`。時計は偽物。"""
    turns = FileTurns(project.common / "kiro/records/turns/here", project.clock)
    project.deps = replace(project.deps, turns=turns)
    return project


@pytest.fixture
def no_input() -> Iterator[None]:
    """標準入力を、閉じた物にする。"""
    saved, nothing = os.dup(0), os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    yield
    os.dup2(saved, 0)
    os.close(saved)
    os.close(nothing)


def lock_folder(project: Project) -> Path:
    return project.common / "kiro/records/turns/here"


def locks(project: Project) -> list[str]:
    return sorted(path.name.split("-")[0] for path in lock_folder(project).iterdir())


def key_of(project: Project) -> str:
    """ただ 1 つの記録の鍵。"""
    [path] = (project.common / "kiro/records/areas/checks").iterdir()
    return path.name


class Other:
    """別のプロセスで走っている kiro-check。検査の最初の出力が届いてから、返る。"""

    def __init__(self, project: Project, *command: str) -> None:
        given, self._input = os.pipe()
        self._output, out = os.pipe()
        self.pid = os.fork()
        if self.pid == 0:
            os.dup2(given, 0)
            os.dup2(out, 1)
            for fd in (given, self._input, self._output, out):
                os.close(fd)
            sys.stdout = sys.stderr = open(1, "w", closefd=False)
            os.chdir(project.root)
            try:
                cli.main(["run", "--role", "先の役", "--", *command], project.deps)
            finally:
                os._exit(0)
        os.close(given)
        os.close(out)
        assert os.read(self._output, 1), "検査が始まらない"

    def finish(self) -> None:
        """検査を終わらせ、kiro-check も終わるのを待つ。"""
        self.close_input()
        with open(self._output, "rb") as output:
            output.read()
        os.waitpid(self.pid, 0)

    def kill(self) -> None:
        """kiro-check だけを強制終了する。検査は、標準入力が閉じるまで走り続ける。"""
        os.kill(self.pid, signal.SIGKILL)
        os.waitpid(self.pid, 0)
        os.close(self._output)

    def close_input(self) -> None:
        os.close(self._input)


def once(act):
    """初めの 1 回だけ act を呼ぶ。"""
    left = [act]
    return lambda: left.pop()() if left else None


def test_a_running_check_is_waited_for_and_its_result_is_used(locked, tmp_path):
    log = tmp_path / "log"
    command = ("bash", "-c", HELD, str(log))
    other = Other(locked, *command)
    [file, _] = sorted(lock_folder(locked).iterdir(), reverse=True)
    locked.clock.asleep = once(other.finish)
    done = locked.run("--", *command)
    assert locked.clock.seconds == 0.2
    assert (done.code, done.out) == (0, b"started\ndone\n")
    assert done.notice.startswith("kiro-check: 記録の結果(")
    place = locked.common / "kiro/records/turns/here"
    assert done.err.decode().startswith(
        f"kiro-check: 同じ検査が終わるのを待っています(ロックの場所: {place})\n"
    )
    assert log.read_text() == "ran\n"
    assert locks(locked) == ["gate.lock"]
    [record] = locked.records()
    assert file.name == f"run-{key_of(locked)}-{record['run']}.lock"


def test_a_check_outlives_the_killed_launcher(locked, tmp_path, no_input):
    log = tmp_path / "log"
    command = ("bash", "-c", HELD, str(log))
    other = Other(locked, *command)
    other.kill()
    assert locks(locked) == ["gate.lock", "run"]
    seen = []

    def end() -> None:
        seen.append(log.read_text())
        other.close_input()

    locked.clock.asleep = once(end)
    done = locked.run("--", *command)
    assert seen == ["ran\n"]
    assert log.read_text() == "ran\nran\n"
    assert done.notice.startswith("kiro-check: 走らせた(")
    assert locks(locked) == ["gate.lock"]


def test_a_lock_left_by_the_same_check_is_not_waited_for(locked):
    [held] = locked.run("--", "ls", str(lock_folder(locked))).out.decode().split()[1:]
    [record] = locked.records()
    assert held == f"run-{key_of(locked)}-{record['run']}.lock"
    (lock_folder(locked) / held).write_bytes(b"")
    assert locked.run("--", "ls", str(lock_folder(locked))).notice.startswith(
        "kiro-check: 記録の結果("
    )
    assert locks(locked) == ["gate.lock"]
    assert locked.clock.seconds == 0


def test_a_lock_left_by_another_check_is_removed(locked):
    locked.run("--", "true")
    left = locked.common / "kiro/records/turns/here/run-other-1.lock"
    left.write_bytes(b"")
    locked.run("--fresh", "--", "true")
    assert locks(locked) == ["gate.lock", "run"]  # 必ず走らせる起動は、ほかの物を見ない
    assert "記録の結果(" in locked.run("--", "true").notice
    assert locks(locked) == ["gate.lock"]
    assert locked.clock.seconds == 0


def test_a_forced_run_does_not_wait(locked, tmp_path, no_input):
    log = tmp_path / "log"
    command = ("bash", "-c", HELD, str(log))
    other = Other(locked, *command)
    done = locked.run("--fresh", "--", *command)
    assert done.notice.startswith("kiro-check: 走らせた(")
    assert log.read_text() == "ran\nran\n"
    assert locked.clock.seconds == 0
    other.finish()
    assert locks(locked) == ["gate.lock"]


def test_a_launch_that_returns_a_record_is_not_waited_for(locked, tmp_path):
    log = tmp_path / "log"
    # パイプに入り切らない出力。記録を返す起動は、読むまで終わらない
    command = ("bash", "-c", 'echo ran >> "$0"; head -c 1000000 /dev/zero', str(log))
    locked.run("--", *command)
    other = Other(locked, *command)
    done = locked.run("--", *command)
    assert done.notice.startswith("kiro-check: 記録の結果(")
    assert log.read_text() == "ran\n"
    assert locked.clock.seconds == 0
    other.finish()


def test_deciding_waits_for_another_launch_that_is_deciding(locked):
    locked.run("--", "true")
    gate = os.open(locked.common / "kiro/records/turns/here/gate.lock", os.O_RDONLY)
    fcntl.flock(gate, fcntl.LOCK_EX)
    locked.clock.asleep = once(lambda: os.close(gate))
    assert "記録の結果(" in locked.run("--", "true").notice
    assert locked.clock.seconds == 0.2


def test_a_process_left_by_the_check_does_not_hold_the_lock(locked, tmp_path, held):
    log = tmp_path / "log"
    command = ("bash", "-c", LEFT_BEHIND, str(log), str(tmp_path / "held"))
    other = Other(locked, *command)

    def end() -> None:
        other.close_input()
        os.waitpid(other.pid, 0)

    locked.clock.asleep = once(end)
    assert "記録の結果(" in locked.run("--", *command).notice
    assert log.read_text() == "ran\n"


def test_a_lock_that_cannot_be_removed_is_released(locked, tmp_path, held):
    """検査が、ロックのフォルダを読むだけにして、裏に 1 つ残した。"""
    script = 'chmod 500 "$0"; (read x < "$1") &'
    command = ("bash", "-c", script, str(lock_folder(locked)), str(tmp_path / "held"))
    assert locked.run("--", *command).code == 0
    assert locks(locked) == ["gate.lock", "run"]
    lock_folder(locked).chmod(0o700)

    def waited() -> None:
        raise AssertionError("終わった検査を待っている")

    locked.clock.asleep = waited
    assert "記録の結果(" in locked.run("--", *command).notice
    assert locks(locked) == ["gate.lock"]


def test_without_a_place_for_locks_the_check_runs_at_once(locked):
    files.make_dir(locked.common / "kiro/records")
    (locked.common / "kiro/records/turns").write_text("ファイル")
    done = locked.run("--", "true")
    assert done.code == 0
    assert "順番を待たずに走らせた: ロックを使えません(NotADirectoryError)" in done.notice
    assert len(locked.records()) == 1


# --- 本物の一式 ----------


def test_the_entry_point_uses_the_real_parts(repo, capfdbinary, monkeypatch):
    monkeypatch.chdir(repo.root)
    words = ["run", "--role", "実装者", "--", "bash", "-c", "echo out"]
    before = time.time_ns()
    assert cli.main(words) == 0
    out, err = capfdbinary.readouterr()
    assert out == b"out\n"
    assert err.startswith("kiro-check: 走らせた(".encode())
    [record] = (repo.root / ".git/kiro/records/areas/checks").glob("*/*.json")
    assert before <= int(record.name.split("-")[0]) <= time.time_ns()
    [turns] = (repo.root / ".git/kiro/records/turns").iterdir()
    assert [path.name for path in turns.iterdir()] == ["gate.lock"]

    assert cli.main(words) == 0
    out, err = capfdbinary.readouterr()
    assert out == b"out\n"
    assert err.startswith("kiro-check: 記録の結果(".encode())

    # 別の作業フォルダの検査とは、順番を待ち合わない
    repo.git("worktree", "add", "-q", "../other")
    monkeypatch.chdir("../other")
    assert cli.main(words) == 0
    assert len(list(turns.parent.iterdir())) == 2


def test_settings_of_a_commit_are_compared(repo, capfd, monkeypatch):
    monkeypatch.chdir(repo.root)
    empty = repo.git(
        "commit-tree", "-m", "空", repo.git("hash-object", "-t", "tree", "-w", os.devnull)
    )
    repo.write("src/a.py", "b")
    assert cli.main(["narrowed", "--base", "HEAD"]) == 0
    assert capfd.readouterr().out == "狭めた変更はありません\n"
    repo.write(".kiro/settings/checks.yaml", f"{SETTINGS}checks: {{a: {CHECK}}}\n")
    for base in ("HEAD", empty):
        assert cli.main(["narrowed", "--base", base]) == 0
        assert capfd.readouterr().out == "a: 入力の範囲を書いた: code\n"


def test_the_entry_point_works_outside_a_repository(tmp_path, monkeypatch, capfdbinary):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["run", "--fresh", "--role", "a", "--", "true"]) == 0
    assert "記録なし: git のリポジトリではありません".encode() in capfdbinary.readouterr().err
