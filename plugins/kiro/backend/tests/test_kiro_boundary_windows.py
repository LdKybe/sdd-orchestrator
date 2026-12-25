"""Windows で落ちない・素通りしないこと。Linux の上で、Windows に無い物を消して確かめる。

- `kiro_spec.files`: fcntl の無い状態で読み込み直し、msvcrt は本物の flock で動く偽物にする。
- フックと bin/ のコマンド: 本物のプロセスで起こし、PATH に偽物の python を置く。

本物の Windows では確かめていない。
"""

import errno
import fcntl
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
from kiro_spec import files, processes

from tests import files_contract

pytestmark = pytest.mark.boundary

PLUGIN = Path(__file__).resolve().parents[2]
IMAGE_PYTHON = "/opt/app/backend/.venv/bin/python"
MISSING = ("O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC", "fchmod", "killpg")


# --- ファイルの口 ---


class Msvcrt(types.ModuleType):
    """msvcrt の偽物。本物と同じく、待つ錠は決まった回数で諦めて EDEADLK、待たない錠は EACCES。"""

    LK_LOCK, LK_NBLCK = 1, 2

    def __init__(self):
        super().__init__("msvcrt")
        self.give_up = 0  # 待つ錠が諦める回数
        self.modes: list[int] = []

    def locking(self, fd: int, mode: int, size: int) -> None:
        assert size == 1
        self.modes.append(mode)
        if mode == self.LK_LOCK and self.give_up:
            self.give_up -= 1
            raise OSError(errno.EDEADLK, "諦めた")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (fcntl.LOCK_NB if mode == self.LK_NBLCK else 0))
        except BlockingIOError as error:
            raise PermissionError(errno.EACCES, "取れない") from error


@pytest.fixture
def msvcrt() -> Msvcrt:
    return Msvcrt()


@pytest.fixture
def windows(monkeypatch, tmp_path, msvcrt):
    """Windows のように、fcntl と os の一部が無く、フォルダを開けない状態で読み込んだ files。"""
    monkeypatch.setitem(sys.modules, "fcntl", None)
    monkeypatch.setitem(sys.modules, "msvcrt", msvcrt)
    for name in MISSING:
        monkeypatch.delattr(os, name)
    monkeypatch.setattr(shutil, "_use_fd_functions", False)  # Windows の rmtree の道
    real_open = os.open

    def no_folders(path, flags, *args, **kwargs):
        if os.path.isdir(path):
            raise PermissionError(errno.EACCES, "フォルダは開けない", str(path))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", no_folders)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    spec = importlib.util.spec_from_file_location("files_on_windows", files.__file__)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("check", files_contract.PORTABLE, ids=lambda f: f.__name__)
def test_files_keep_the_contract(windows, monkeypatch, tmp_path, check):
    fs = windows.OsFiles()
    monkeypatch.setattr(windows, "FILES", fs)

    def failing(fd: int, path: Path) -> None:
        raise OSError("確定できない")

    check(
        files_contract.Subject(
            fs=fs,
            module=windows,
            root=tmp_path / "root",
            fail_sync=lambda: setattr(fs, "sync", failing),
            chdir=monkeypatch.chdir,
        )
    )


def test_a_file_is_written_durably_with_a_mode(windows, tmp_path):
    path = tmp_path / "a.json"
    windows.write_atomic(path, b"a\nb", mode=0o600, durable=True)
    assert (path.read_bytes(), path.stat().st_mode & 0o777) == (b"a\nb", 0o600)
    made = windows.make_temp_file("x", b"secret")
    assert made.read_bytes() == b"secret"


def test_a_link_is_not_read_as_a_regular_file(windows, tmp_path):
    (tmp_path / "real").write_bytes(b"x")
    (tmp_path / "link").symlink_to(tmp_path / "real")
    assert windows.read_regular(tmp_path / "real", limit=5) == b"x"
    with pytest.raises(OSError) as caught:
        windows.read_regular(tmp_path / "link", limit=5)
    assert caught.value.errno == errno.ELOOP


def test_a_folder_is_locked_between_processes(windows, tmp_path):
    # 別の OsFiles は、スレッドの錠を共有しないので、別のプロセスの代わりになる
    folder, other = tmp_path / "folder", tmp_path / "other"
    folder.mkdir()
    other.mkdir()
    first, second = windows.OsFiles(), windows.OsFiles()

    class Busy(Exception):
        pass

    def busy() -> None:
        raise Busy

    with first.lock(folder) as held:
        assert held is None  # 番号を子に引き継げない(subprocess の pass_fds が使えない)
        with pytest.raises(Busy), second.lock_polling(folder, busy):
            pass
        with second.lock_polling(other, busy) as free:
            assert free is None
    with second.lock_polling(folder, busy):
        pass
    assert list(folder.iterdir()) == []


def test_waiting_for_a_lock_goes_on_after_msvcrt_gives_up(windows, msvcrt, tmp_path):
    msvcrt.give_up = 2
    with windows.lock(tmp_path):
        pass
    assert msvcrt.modes == [msvcrt.LK_LOCK] * 3


def test_other_lock_errors_are_raised(windows, msvcrt, monkeypatch, tmp_path):
    def broken(fd, mode, size):
        raise OSError(errno.EBADF, "壊れた")

    monkeypatch.setattr(msvcrt, "locking", broken)
    with pytest.raises(OSError, match="壊れた"), windows.lock(tmp_path):
        pass
    with pytest.raises(OSError, match="壊れた"), windows.lock_polling(tmp_path, lambda: None):
        pass


def test_a_missing_place_cannot_be_locked(windows, tmp_path):
    with pytest.raises(FileNotFoundError), windows.lock(tmp_path / "none"):
        pass


# --- プロセスの停止 ---


def test_a_stuck_command_is_stopped_with_its_children(monkeypatch):
    ran, killed = [], []
    monkeypatch.delattr(os, "killpg")
    monkeypatch.setattr(subprocess, "run", lambda command, **options: ran.append(command))
    process = types.SimpleNamespace(pid=42, kill=lambda: killed.append(42))
    processes.kill_tree(process)
    assert ran == [["taskkill", "/T", "/F", "/PID", "42"]]
    assert killed == [42]


def test_the_command_itself_is_stopped_without_taskkill(monkeypatch):
    killed = []

    def missing(command, **options):
        raise FileNotFoundError(command[0])

    monkeypatch.delattr(os, "killpg")
    monkeypatch.setattr(subprocess, "run", missing)
    processes.kill_tree(types.SimpleNamespace(pid=42, kill=lambda: killed.append(42)))
    assert killed == [42]


# --- python の探し方 ---


def script(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{text}\n", "utf-8")
    path.chmod(0o755)
    return path


def recorder(path: Path, name: str, log: Path) -> Path:
    """起こされるたびに log に 1 行足し、自分の名前と引数を出して 0 で終わる偽物。"""
    return script(path, f'echo {name} >> "{log}"\nprintf "%s|" {name} "$@"')


@pytest.fixture
def installed(tmp_path) -> Path:
    """イメージの python の無い所に入れたプラグイン。"""
    root = tmp_path / "installed" / "kiro"
    for name in ("bin", "libexec"):
        shutil.copytree(PLUGIN / name, root / name)
    for path in (root / "bin" / "kiro-guard", root / "libexec" / "run-python"):
        text = path.read_text("utf-8")
        assert IMAGE_PYTHON in text
        path.write_text(text.replace(IMAGE_PYTHON, str(tmp_path / "image")), "utf-8")
    (root / "backend").symlink_to(PLUGIN / "backend")
    return root


@pytest.fixture
def tools(tmp_path) -> Path:
    folder = tmp_path / "tools"
    folder.mkdir()
    for name in ("bash", "readlink"):
        (folder / name).symlink_to(shutil.which(name))
    return folder


@pytest.fixture
def store(tmp_path) -> Path:
    """Windows の Store の偽の python(起動すると、何もせずに失敗する)の場所。"""
    folder = tmp_path / "Microsoft" / "WindowsApps"
    for name in ("python3", "python"):
        script(folder / name, "echo 'Python was not found' >&2\nexit 49")
    return folder


def start(command: Path, *args: str, path: list[Path], **env) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(command), *args],
        env={"PATH": os.pathsep.join(map(str, path)), **env},
        input="{}",
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )


def test_the_guard_searches_python_in_order(installed, tools, tmp_path):
    guard, log = installed / "bin" / "kiro-guard", tmp_path / "log"
    done = start(guard, "hook", path=[tools])
    assert (done.returncode, "python が見つかりません" in done.stderr) == (2, True)
    file = f"{installed}/bin/../backend/kiro_spec/guard.py"
    recorder(tools / "uv", "uv", log)
    done = start(guard, "hook", path=[tools])
    assert (done.returncode, done.stdout) == (
        0,
        f"uv|run|--quiet|--no-project|--python|>=3.11|python|-I|-X|utf8|{file}|hook|",
    )
    for name in ("python", "python3"):
        recorder(tools / name, name, log)
        done = start(guard, "hook", path=[tools])
        assert (done.returncode, done.stdout) == (0, f"{name}|-I|-X|utf8|{file}|hook|")
    recorder(tmp_path / "image", "image", log)
    assert start(guard, "hook", path=[tools]).stdout.startswith("image|")
    # 1 回の呼び出しで、python を起こすのは 1 回だけ
    assert log.read_text("utf-8").split() == ["uv", "python", "python3", "image"]


def test_the_guard_passes_over_the_store_python(installed, tools, store, tmp_path):
    guard, log = installed / "bin" / "kiro-guard", tmp_path / "log"
    done = start(guard, "hook", path=[store, tools])
    assert (done.returncode, "python が見つかりません" in done.stderr) == (2, True)
    recorder(tools / "python", "python", log)
    assert start(guard, "hook", path=[store, tools]).stdout.startswith("python|-I|")
    # Store から本当に入れた python は使う
    recorder(store / "python3", "store", log)
    assert start(guard, "hook", path=[store, tools]).stdout.startswith("store|-I|")


def test_the_guard_judges_with_a_python_after_the_store_one(installed, tools, store):
    script(tools / "python", f'exec "{sys.executable}" "$@"')
    done = start(installed / "bin" / "kiro-guard", "hook", path=[store, tools])
    assert done.returncode == 2
    assert "tool_name がありません" in done.stderr or "session_id がありません" in done.stderr


def test_commands_pass_over_the_store_python(installed, tools, store, tmp_path):
    command, log = installed / "bin" / "qa-check", tmp_path / "log"
    done = start(command, path=[store, tools])
    assert (done.returncode, "python が見つかりません" in done.stderr) == (2, True)
    recorder(tools / "python", "python", log)
    done = start(command, "x", path=[store, tools])
    assert done.stdout == "python|-P|-m|kiro_spec.qa_check|x|"
    recorder(tools / "python3", "python3", log)
    assert start(command, path=[store, tools]).stdout.startswith("python3|")


@pytest.mark.parametrize("command", ["qa-check", "kiro-behavior"])
def test_commands_read_and_write_utf8_on_windows(installed, tools, tmp_path, command):
    recorder(tools / "python3", "python3", tmp_path / "log")
    done = start(installed / "bin" / command, path=[tools], OSTYPE="msys")
    assert done.stdout.startswith("python3|-X|utf8|-P|")


# --- フックの絞り込み ---

FOLDER = r"E:\work\app\.kiro\specs\demo"


@pytest.mark.parametrize(
    ("hook", "command", "name", "checked"),
    [
        ("qa-check", "qa-check", r"qa\Q-01.yaml", True),
        ("requirements-check", "requirements-check", "requirements.md", True),
        ("wording-check", "kiro-wording", "design.md", True),
        ("wording-check", "kiro-wording", r"qa\Q-01.yaml", True),
        ("behavior-check", "kiro-behavior", "spec.json", True),
        ("qa-check", "qa-check", r"notes\Q-01.yaml", False),
        ("requirements-check", "requirements-check", "design.md", False),
        ("wording-check", "kiro-wording", "a.txt", False),
    ],
)
def test_a_windows_path_reaches_the_check(tmp_path, hook, command, name, checked):
    root = tmp_path / "kiro"
    shutil.copytree(PLUGIN / "hooks", root / "hooks")
    script(root / "bin" / command, "echo checked >&2\nexit 2")
    data = {"tool_name": "Write", "tool_input": {"file_path": f"{FOLDER}\\{name}"}}
    done = subprocess.run(
        [str(root / "hooks" / hook)],
        input=json.dumps(data),
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (done.returncode, done.stderr) == ((2, "checked\n") if checked else (0, ""))


# --- 改行 ---


def test_scripts_are_checked_out_with_lf():
    scripts = ["bin/kiro-guard", "libexec/run-python", "libexec/find-python", "hooks/qa-check"]
    done = subprocess.run(
        ["git", "check-attr", "eol", *scripts],
        cwd=PLUGIN,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert done.stdout.splitlines() == [f"{name}: eol: lf" for name in scripts]
