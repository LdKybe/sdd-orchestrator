"""YAML のパッケージの用意(yaml_packages.ensure)。

`uv` などの起動は偽物の `run` に、ファイルは mem_dir にする。`ruamel` の無い環境は、読み込みの道を
差し替えて作る(yaml_environment)。本物の uv でのインストールは
test_kiro_boundary_yaml_packages.py が確かめる。
"""

import io
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from kiro_spec import files, qa_check, qa_yaml, yaml_packages
from kiro_spec.quality import cli as quality_cli
from kiro_spec.quality import diff
from kiro_spec.wording import cli as wording_cli
from yaml_environment import (
    INSTALLED,
    Clock,
    hold_locks_as,
    install,
    loaded,
    signal_when_waiting,
    without_ruamel,
)

NAMES = "ruamel.yaml と ruamel.yaml.clib"


@pytest.fixture
def tools(mem_dir, monkeypatch) -> Path:
    """`ruamel` を読み込めない環境。kiro がインストールする物の置き場を返す。"""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(mem_dir / "claude"))
    with without_ruamel():
        yield mem_dir / "claude" / "kiro" / "tools" / "python"


class Uv:
    """偽物の `run`。uv ならインストール先にファイルを置く。`fail` は失敗させる起動と結果。"""

    def __init__(self, **fail: object):
        self.fail = fail
        self.calls: list[list[str]] = []
        self.timeouts: list[float] = []

    def __call__(self, command, *, timeout, **options):
        self.calls.append(command)
        self.timeouts.append(timeout)
        kind = "uv" if command[0] == "uv" else "check"
        if kind == "uv":
            install(Path(command[command.index("--target") + 1]))
        result = self.fail.get(kind)
        if isinstance(result, BaseException):
            raise result
        return result or subprocess.CompletedProcess(command, 0, "", "")

    @property
    def installs(self) -> int:
        return sum(command[0] == "uv" for command in self.calls)


def left(tools: Path) -> list[str]:
    return [path.name for path in files.list_dir(tools)] if files.exists(tools) else []


def unavailable(run) -> str:
    with pytest.raises(yaml_packages.PackagesUnavailable) as caught:
        yaml_packages.ensure(run=run)
    return str(caught.value)


def test_nothing_is_started_when_ruamel_can_be_loaded(mem_dir, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(mem_dir / "claude"))
    uv = Uv()

    assert yaml_packages.ensure(run=uv) is None

    assert uv.calls == []
    assert not files.exists(mem_dir / "claude")


def test_missing_packages_are_installed_from_the_pinned_list(tools, capsys):
    uv = Uv()

    yaml_packages.ensure(run=uv)

    [name] = left(tools)
    version, _, digest = name.partition("-")
    assert version == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert len(digest) == 12
    stage = tools / f".{name}.part"
    listed = Path(yaml_packages.__file__).with_name("yaml-requirements.txt")
    install, check = uv.calls
    assert install == [
        "uv",
        "pip",
        "install",
        "--quiet",
        "--no-deps",
        "--only-binary",
        ":all:",
        "--require-hashes",
        "--python",
        sys.executable,
        "--target",
        str(stage),
        "--requirements",
        str(listed),
    ]
    # 名前を変える前に、C で書かれた読み取りも読み込めることを、別のプロセスで確かめる
    assert check[:3] == [sys.executable, "-I", "-c"]
    assert "from _ruamel_yaml import CParser" in check[3]
    assert check[4:] == [str(stage)]
    assert uv.timeouts == [15, 15]
    assert sys.path[0] == str(tools / name)
    assert qa_yaml.load("a: 1\n") == {"a": 1}
    assert capsys.readouterr().err.splitlines() == [
        f"YAML のパッケージ({NAMES})を {tools / name} にインストールします",
        f"YAML のパッケージ({NAMES})をインストールしました",
    ]


def test_another_process_loads_what_is_installed_without_uv(tools, capsys):
    before = list(sys.path)
    yaml_packages.ensure(run=Uv())
    capsys.readouterr()
    # 次に起動したプロセスと同じに、読み込んだ物と、読み込む場所を元に戻す
    sys.path[:] = before
    for name in loaded():
        del sys.modules[name]
    uv = Uv()

    yaml_packages.ensure(run=uv)

    assert uv.calls == []
    assert qa_yaml.load("a: 1\n") == {"a": 1}
    assert capsys.readouterr().err == ""


def failed(code: int, stderr: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, "", stderr)


@pytest.mark.parametrize(
    ("fail", "reason"),
    [
        ({"uv": failed(1, "Hash mismatch\n  for ruamel\n")}, "Hash mismatch for ruamel"),
        ({"check": failed(1, "No module named '_ruamel_yaml'\n")}, "No module named"),
        ({"uv": subprocess.TimeoutExpired("uv", 15)}, ": uv が 15 秒以内に終わりませんでした"),
        ({"uv": FileNotFoundError(2, "No such file or directory", "uv")}, "'uv'"),
    ],
    ids=["hash", "c-extension", "timeout", "no-uv"],
)
def test_a_failure_names_the_packages_and_leaves_nothing(tools, fail, reason):
    before = list(sys.path)

    message = unavailable(Uv(**fail))

    assert message.startswith(f"YAML のパッケージ({NAMES})をインストールできませんでした: ")
    assert reason in message
    assert left(tools) == []
    assert sys.path == before


def test_a_long_reason_keeps_only_its_end(tools):
    message = unavailable(Uv(uv=failed(2, "x" * 600 + "おわり")))

    assert message.partition(": ")[2] == "x" * 497 + "おわり"


def test_the_next_use_tries_again(tools):
    unavailable(Uv(uv=failed(1, "offline")))
    uv = Uv()

    yaml_packages.ensure(run=uv)

    assert uv.installs == 1
    assert qa_yaml.load("a: 1\n") == {"a": 1}


def test_an_install_that_cannot_be_loaded_is_an_error_and_is_replaced_next_time(tools):
    class Empty(Uv):
        def __call__(self, command, **options):
            result = super().__call__(command, **options)
            if command[0] == "uv":
                target = Path(command[command.index("--target") + 1])
                files.remove(target / INSTALLED)
                files.write_text_atomic(target / "broken", "")
            return result

    before = list(sys.path)
    assert unavailable(Empty()).endswith("できませんでした: インストールした物を読み込めません")
    assert sys.path == before

    yaml_packages.ensure(run=Uv())

    [name] = left(tools)
    assert [path.name for path in files.list_dir(tools / name)] == [INSTALLED]


def test_a_half_written_install_of_a_stopped_process_is_not_used(tools):
    class Stopped(Uv):
        def __call__(self, command, **options):
            super().__call__(command, **options)
            self.stage = Path(command[command.index("--target") + 1])
            return failed(1, "")

    stopped = Stopped()
    unavailable(stopped)
    # 片づける前にプロセスごと止まったときの残り
    files.make_dir(stopped.stage)
    files.write_text_atomic(stopped.stage / "half", "")

    yaml_packages.ensure(run=Uv())

    [name] = left(tools)
    assert not name.startswith(".")
    assert [path.name for path in files.list_dir(tools / name)] == [INSTALLED]


def test_the_folder_cannot_be_written(tools):
    files.make_dir(tools.parent.parent)
    files.write_text_atomic(tools.parent, "フォルダではない")

    message = unavailable(Uv())

    assert message.startswith(f"YAML のパッケージ({NAMES})をインストールできませんでした: ")


def waiting_for(seconds: float) -> str:
    return (
        "ほかのインストールが終わるのを待っています"
        f"(YAML のパッケージ({NAMES}) のため。最長 {seconds} 秒)"
    )


def test_waiting_for_another_install_is_shown_once(tools, monkeypatch, capsys):
    clock = Clock(monkeypatch)
    files.FILES.lock_polling.busy = 3
    uv = Uv()

    yaml_packages.ensure(run=uv)

    # 待つ上限は、1 回のインストールの打ち切りの時間の合計
    first, *rest = capsys.readouterr().err.splitlines()
    assert first == waiting_for(sum(uv.timeouts))
    assert len(rest) == 2  # インストールの始まりと終わり
    assert clock.sleeps == [0.2] * 3
    assert uv.installs == 1


def test_waiting_ends_at_the_limit_and_the_next_use_tries_again(tools, monkeypatch, capsys):
    clock = Clock(monkeypatch)
    began = clock.now
    files.FILES.lock_polling.busy = 1000
    uv = Uv()

    message = unavailable(uv)

    assert message == (
        f"YAML のパッケージ({NAMES})をインストールできませんでした: "
        "ほかのインストールが 30 秒以内に終わりませんでした。"
        f"{tools} をロックしているインストールのプロセスを確かめ、"
        "終わらせてから、やり直してください"
    )
    assert 30 <= clock.now - began < 30.3
    assert uv.calls == []
    assert capsys.readouterr().err.splitlines() == [waiting_for(30)]

    files.FILES.lock_polling.busy = 0
    yaml_packages.ensure(run=uv)
    assert uv.installs == 1


def test_two_threads_install_once(tools, monkeypatch, capsys):
    entered, go = threading.Event(), threading.Event()
    waiting = signal_when_waiting(monkeypatch, go)

    class Slow(Uv):
        def __call__(self, command, **options):
            entered.set()
            assert go.wait(10)
            return super().__call__(command, **options)

    uv = Slow()
    errors: list[BaseException] = []

    def use() -> None:
        try:
            yaml_packages.ensure(run=uv)
        except BaseException as error:  # noqa: BLE001 - 別のスレッドの失敗を、下で確かめる
            errors.append(error)

    threads = [threading.Thread(target=use) for _ in range(2)]
    threads[0].start()
    assert entered.wait(10)
    threads[1].start()
    assert waiting.wait(10)  # 2 つ目は、1 つ目が終わるのを待つ
    go.set()
    for thread in threads:
        thread.join(10)

    assert errors == []
    assert uv.installs == 1
    assert capsys.readouterr().err.splitlines().count(waiting_for(30)) == 1


class Process:
    """偽物の `subprocess.Popen`。`stuck` なら、止められるまで終わらない。"""

    pid = 4321

    def __init__(self, command, *, stuck: bool = False, **options):
        self.command, self.options, self.stuck = command, options, stuck
        self.returncode = 1
        self.waits: list[float | None] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def communicate(self, timeout=None):
        self.waits.append(timeout)
        if self.stuck:
            raise subprocess.TimeoutExpired(self.command, timeout)
        return "", "offline"


@pytest.fixture
def processes(monkeypatch):
    """プロセスの起動と停止を偽物にする。(起動した物, 止めた物)を返す。"""
    started: list[Process] = []
    stopped: list[tuple[int, int]] = []

    def use(*, stuck: bool):
        def popen(command, **options):
            started.append(Process(command, stuck=stuck, **options))
            return started[-1]

        monkeypatch.setattr(subprocess, "Popen", popen)
        monkeypatch.setattr(os, "killpg", lambda pid, sig: stopped.append((pid, sig)))
        return started, stopped

    return use


def test_an_install_is_started_in_its_own_group(tools, processes):
    started, stopped = processes(stuck=False)

    with pytest.raises(yaml_packages.PackagesUnavailable, match="offline"):
        yaml_packages.ensure()

    [process] = started
    assert process.command[0] == "uv"
    assert process.waits == [15]
    assert process.options == {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "env": None,
        "start_new_session": True,
        "pass_fds": (),
    }
    assert stopped == []


def test_an_install_holds_the_lock_until_its_own_end(tools, processes, monkeypatch):
    started, _ = processes(stuck=False)
    hold_locks_as(monkeypatch, 7)

    with pytest.raises(yaml_packages.PackagesUnavailable, match="offline"):
        yaml_packages.ensure()

    assert started[0].options["pass_fds"] == (7,)


def test_a_stuck_install_is_stopped_with_its_children(tools, processes):
    _, stopped = processes(stuck=True)

    with pytest.raises(yaml_packages.PackagesUnavailable, match="15 秒以内に終わりませんでした"):
        yaml_packages.ensure()

    assert stopped == [(Process.pid, signal.SIGKILL)]


# --- コマンドとフック ---------------------------------------------------------------------------


@pytest.fixture
def project(tools, mem_dir, processes, monkeypatch) -> Path:
    """QA の記録と設定のあるプロジェクト。パッケージはインストールできない。"""
    root = mem_dir / "project"
    qa = root / ".kiro" / "specs" / "demo" / "qa"
    files.make_dir(qa)
    files.make_dir(root / ".kiro" / "settings")
    files.write_text_atomic(qa / "interview.yaml", "version: 1\n")
    files.write_text_atomic(qa / "Q-01.yaml", "version: 1\n")
    files.write_text_atomic(root / ".kiro" / "settings" / "wording.yaml", "version: 1\n")
    files.write_text_atomic(root / ".kiro" / "settings" / "quality.yaml", "version: 1\n")
    files.write_text_atomic(qa.parent / "spec.json", '{"wording_review": true}')
    files.write_text_atomic(qa.parent / "requirements.md", "# 要件\n")
    files.FILES.chdir(root)
    processes(stuck=False)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    return root


NOT_CHECKED = f"検査できませんでした。YAML のパッケージ({NAMES})をインストールできませんでした"


@pytest.mark.parametrize(
    "args",
    [["demo"], ["--check-only"], ["lint", ".kiro/specs/demo/qa/Q-01.yaml"]],
    ids=["check", "check-only", "lint"],
)
def test_qa_check_says_it_could_not_check(project, capsys, args):
    assert qa_check.main(args) == 2

    shown = capsys.readouterr()
    assert NOT_CHECKED in shown.err
    assert shown.out == ""


def hook_input(project: Path, name: str) -> str:
    path = str(project / ".kiro" / "specs" / "demo" / name)
    return json.dumps({"cwd": str(project), "tool_input": {"file_path": path}})


def test_qa_check_hook_says_it_could_not_check(project, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(hook_input(project, "qa/Q-01.yaml")))

    assert qa_check.main(["hook"]) == 2

    assert NOT_CHECKED in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [["lint", ".kiro/specs/demo/requirements.md"], ["status", "demo"]],
    ids=["lint", "status"],
)
def test_wording_says_it_could_not_check(project, capsys, args):
    assert wording_cli.main(args) == 2

    assert NOT_CHECKED in capsys.readouterr().err


def test_wording_hook_says_it_could_not_check(project, capsys):
    stdin = io.StringIO(hook_input(project, "requirements.md"))

    assert wording_cli.main(["hook"], stdin, environ={}) == 2

    err = capsys.readouterr().err
    assert "検査できませんでした" in err
    assert f"YAML のパッケージ({NAMES})をインストールできませんでした" in err
    assert "予期しない誤り" not in err


def test_quality_says_it_could_not_check(project, capsys, monkeypatch):
    # git の起動の偽物
    monkeypatch.setattr(
        diff.subprocess,
        "run",
        lambda command, **options: subprocess.CompletedProcess(command, 0, "a" * 40 + "\n", ""),
    )

    assert quality_cli.main(["check", "--phase", "task", "--base", "HEAD"]) == 2

    shown = capsys.readouterr()
    assert json.loads(shown.out)["error"].startswith(NOT_CHECKED)
