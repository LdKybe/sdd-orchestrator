"""無ければインストールしてから Lean を使う入口(`lean_tools.main` の `install` と `run`)。

プロセスの起動(`subprocess.Popen`)と git の口は偽物に、ファイルは mem_dir にする。偽物は、本物の
コマンドが置くはずのファイルを置く。約 3.1 GB の取得は自動のテストでは行わず、実装の記録に書いた
手での確認と、kiro を外したイメージのプレビューで確かめる。
"""

import os
import platform
import signal
import subprocess
import threading
from pathlib import Path

import pytest
from kiro_spec import files, lean_tools, yaml_packages
from yaml_environment import Clock, hold_locks_as, signal_when_waiting

VERSION = "v4.36.0"
TOOLCHAIN = f"leanprover/lean4:{VERSION}"
FOLDER = f"leanprover--lean4---{VERSION}"
BWRAP = "bwrap-0.8.0-2+deb12u1"
COMMAND = ["lake", "build"]
# 取得する物の URL と、その SHA-256
ELAN_URL = (
    "https://github.com/leanprover/elan/releases/download/v4.5.0/"
    "elan-x86_64-unknown-linux-gnu.tar.gz"
)
BWRAP_URL = (
    "https://snapshot.debian.org/archive/debian/20240816T203754Z/pool/main/b/bubblewrap/"
    "bubblewrap_0.8.0-2+deb12u1_amd64.deb"
)
HASHES = {
    ELAN_URL: "797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4",
    BWRAP_URL: "3cc9134a3286ad01a323dcd924ba123eb634cefaeec82d774257e06308aeaadb",
}


class World:
    """偽物のコマンド。`fail` は、失敗させるコマンドの名前と標準エラー出力。"""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.envs: list[dict[str, str] | None] = []
        self.timeouts: list[float | None] = []
        self.passed: list[tuple[int, ...]] = []  # 引き継がせた、開いたファイルの番号
        self.fail: dict[str, str] = {}
        self.stuck = ""
        self.hashes = dict(HASHES)
        self.lean_says = "Lean (version 4.36.0, x86_64-unknown-linux-gnu, Release)\n"
        self.code = 0  # kiro-lean run が走らせるコマンドの終了コード
        self.entered, self.go = threading.Event(), threading.Event()
        self.go.set()

    def names(self) -> list[str]:
        return [Path(command[0]).name for command in self.commands]

    def start(self, command: list[str], env: dict[str, str] | None) -> tuple[int, str, str]:
        self.commands.append(command)
        self.envs.append(env)
        name = Path(command[0]).name
        self.entered.set()
        assert self.go.wait(10)
        if name in self.fail:
            return 1, "", self.fail[name]
        if name == "curl":
            put(Path(command[command.index("-o") + 1]), command[-1])
        elif name == "sha256sum":  # 偽物の curl は、URL を中身にして置く
            return 0, f"{self.hashes[files.read_text(Path(command[1]))]}  {command[1]}\n", ""
        elif name == "elan-init":
            put(Path(env["ELAN_HOME"]) / "bin" / "lake")
        elif name == "elan":
            put(Path(env["ELAN_HOME"]) / "toolchains" / folder_of(command[-1]) / "bin" / "lean")
        elif name == "lean":
            return 0, self.lean_says, ""
        elif name == "dpkg-deb":
            put(Path(command[-1]) / "usr" / "bin" / "bwrap")
        elif command == COMMAND:
            return self.code, "", ""
        return 0, "", ""


def put(path: Path, text: str = "") -> None:
    files.make_dir(path.parent)
    files.write_text_atomic(path, text)


def folder_of(toolchain: str) -> str:
    return toolchain.replace("/", "--").replace(":", "---")


@pytest.fixture
def world(monkeypatch) -> World:
    made = World()

    class Popen:
        pid = 4321

        def __init__(self, command, *, env=None, **options):
            self.args, self.options = command, options
            made.passed.append(options.get("pass_fds", ()))
            self.returncode, self.stdout, self.stderr = made.start(command, env)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def communicate(self, input=None, timeout=None):
            made.timeouts.append(timeout)
            if made.stuck == Path(self.args[0]).name:
                raise subprocess.TimeoutExpired(self.args, timeout)
            return self.stdout, self.stderr

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", Popen)
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    return made


@pytest.fixture
def home(world, mem_dir, monkeypatch) -> Path:
    """Lean も bubblewrap も無い環境の、ホームのフォルダ。"""
    home, project = mem_dir / "home", mem_dir / "project"
    put(mem_dir / "bin" / "curl")
    files.make_dir(project)
    files.FILES.chdir(project)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(mem_dir / "bin"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    monkeypatch.setenv("KIRO_LEAN_TOOLS", str(mem_dir / "lean-tools"))
    monkeypatch.delenv("ELAN_HOME", raising=False)
    put(mem_dir / "lean-tools" / "lean-toolchain", f"{TOOLCHAIN}\n")

    def git(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
        assert args == ("rev-parse", "--show-toplevel")
        inside = directory.is_relative_to(project)
        return subprocess.CompletedProcess(["git"], 0 if inside else 128, f"{project}\n", "")

    monkeypatch.setattr(lean_tools, "git", git)
    return home


@pytest.fixture
def tools(home) -> Path:
    return home / ".claude" / "kiro" / "tools"


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in files.list_dir(folder)) if files.exists(folder) else []


def have_lean(elan: Path, toolchain: str = TOOLCHAIN) -> None:
    put(elan / "bin" / "lake")
    put(elan / "toolchains" / folder_of(toolchain) / "bin" / "lean")


# --- 使える物があるとき -----------------------------------------------------------------------


@pytest.mark.parametrize("place", ["given", "home", "tools"])
def test_run_uses_the_lean_that_is_there(world, home, tools, mem_dir, monkeypatch, capsys, place):
    elan = {"given": mem_dir / "opt", "home": home / ".elan", "tools": tools / "elan"}[place]
    if place == "given":
        monkeypatch.setenv("ELAN_HOME", str(elan))
        have_lean(home / ".elan")  # 環境変数の場所を先に使う
    have_lean(elan)
    if place == "home":
        have_lean(tools / "elan")  # 利用者が入れた物を先に使う
    put(mem_dir / "bin" / "bwrap")
    world.code = 5

    assert lean_tools.main(["run", *COMMAND]) == 5

    assert world.commands == [COMMAND]
    [env] = world.envs
    assert env["PATH"] == f"{elan / 'bin'}:{mem_dir / 'bin'}"
    assert env["ELAN_HOME"] == str(elan)
    assert env["HOME"] == str(home)
    assert env["KIRO_LEAN_RUN"] == "1"
    assert capsys.readouterr().err == ""


def test_install_only_checks_when_everything_is_there(world, home, mem_dir):
    have_lean(home / ".elan")
    put(mem_dir / "bin" / "bwrap")

    assert lean_tools.main(["install"]) == 0

    assert world.commands == []


def test_the_exit_code_of_a_command_stopped_by_a_signal(world, home, mem_dir):
    have_lean(home / ".elan")
    put(mem_dir / "bin" / "bwrap")
    world.code = -signal.SIGTERM

    assert lean_tools.main(["run", *COMMAND]) == 128 + signal.SIGTERM


def test_a_command_that_does_not_exist(world, home, mem_dir, monkeypatch, capsys):
    have_lean(home / ".elan")
    put(mem_dir / "bin" / "bwrap")

    def missing(command, **options):
        raise FileNotFoundError(2, "No such file or directory", command[0])

    monkeypatch.setattr(subprocess, "Popen", missing)

    assert lean_tools.main(["run", "nothing"]) == 127

    err = capsys.readouterr().err
    assert err.startswith("kiro-lean run: ") and "nothing" in err


def test_every_place_of_the_path_is_searched_and_kept(world, home, mem_dir, monkeypatch):
    have_lean(home / ".elan")
    put(mem_dir / "second" / "bwrap")
    monkeypatch.setenv("PATH", f"{mem_dir / 'bin'}:{mem_dir / 'second'}")

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert world.commands == [COMMAND]
    kept = f"{home / '.elan' / 'bin'}:{mem_dir / 'bin'}:{mem_dir / 'second'}"
    assert world.envs[-1]["PATH"] == kept


def test_without_a_path_only_the_installed_places_are_given(world, home, tools, monkeypatch):
    have_lean(home / ".elan")
    monkeypatch.delenv("PATH")

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert world.envs[-1]["PATH"] == f"{home / '.elan' / 'bin'}:{tools / BWRAP}"


def test_without_a_config_folder_the_storage_is_in_the_home(world, home, tools, monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")

    assert lean_tools.main(["install"]) == 0

    assert names(tools) == [BWRAP, "elan", "install.lock"]


def test_the_version_cannot_be_read(world, home, mem_dir, capsys):
    pinned = mem_dir / "lean-tools" / "lean-toolchain"
    files.remove(pinned)

    assert lean_tools.main(["install"]) == 1

    err = capsys.readouterr().err
    assert err.startswith("kiro-lean install: Lean の版の指定を読めません: ")
    assert str(pinned) in err
    assert world.commands == []


def test_run_without_a_command_is_a_usage_error(world, home, capsys):
    assert lean_tools.main(["run"]) == 2
    assert "kiro-lean run <コマンド>" in capsys.readouterr().err
    assert world.commands == []


# --- Lean が無いとき --------------------------------------------------------------------------


def test_missing_lean_is_installed_and_the_second_time_nothing_is_fetched(
    world, home, tools, mem_dir, capsys
):
    put(mem_dir / "bin" / "bwrap")

    assert lean_tools.main(["run", *COMMAND]) == 0

    stage = tools / ".elan.part"
    setup = stage / "setup"
    assert world.commands == [
        [
            "curl",
            "-fsSL",
            "--retry",
            "2",
            "-o",
            str(setup / "elan.tar.gz"),
            ELAN_URL,
        ],
        ["sha256sum", str(setup / "elan.tar.gz")],
        ["tar", "-xzf", str(setup / "elan.tar.gz"), "-C", str(setup)],
        [
            str(setup / "elan-init"),
            "-y",
            "--no-modify-path",
            "--default-toolchain",
            TOOLCHAIN,
        ],
        [str(stage / "bin" / "elan"), "toolchain", "install", TOOLCHAIN],
        [str(stage / "toolchains" / FOLDER / "bin" / "lean"), "--version"],
        COMMAND,
    ]
    assert world.timeouts == [300, 60, 60, 60, 1800, 60, None]
    # インストールの間は、利用者の環境変数に、置き場だけを加える
    for env in (world.envs[3], world.envs[4]):
        assert env == {**os.environ, "ELAN_HOME": str(stage)}
    assert world.envs[-1]["ELAN_HOME"] == str(tools / "elan")
    assert world.envs[-1]["PATH"] == f"{tools / 'elan' / 'bin'}:{mem_dir / 'bin'}"
    assert names(tools) == ["elan", "install.lock"]
    assert names(tools / "elan") == ["bin", "toolchains"]
    assert capsys.readouterr().err.splitlines() == [
        f"Lean({TOOLCHAIN})を {tools / 'elan'} にインストールします。"
        "約 3.1 GB を使い、数分かかることがあります",
        f"Lean({TOOLCHAIN})をインストールしました",
    ]

    world.commands.clear()
    assert lean_tools.main(["run", *COMMAND]) == 0
    assert world.commands == [COMMAND]
    assert capsys.readouterr().err == ""


def test_the_version_of_the_project_is_installed_beside_the_old_one(world, home, tools, mem_dir):
    old = "leanprover/lean4:v4.30.0-rc2"
    have_lean(tools / "elan", old)
    put(mem_dir / "bin" / "bwrap")
    put(mem_dir / "project" / "lean" / "lean-toolchain", f"{TOOLCHAIN}\n")
    put(mem_dir / "lean-tools" / "lean-toolchain", f"{old}\n")

    assert lean_tools.main(["install"]) == 0

    assert names(tools / "elan" / "toolchains") == [folder_of(old), FOLDER]
    assert names(tools) == ["elan", "install.lock"]


def test_a_release_candidate_can_be_installed(world, home, tools, mem_dir):
    put(mem_dir / "bin" / "bwrap")
    put(mem_dir / "lean-tools" / "lean-toolchain", "leanprover/lean4:v4.37.0-rc1\n")
    world.lean_says = "Lean (version 4.37.0-rc1, x86_64-unknown-linux-gnu, Release)\n"

    assert lean_tools.main(["install"]) == 0

    assert names(tools / "elan" / "toolchains") == ["leanprover--lean4---v4.37.0-rc1"]


def test_outside_a_worktree_the_version_of_the_tools_is_used(world, home, tools, mem_dir):
    files.FILES.chdir(mem_dir)
    put(mem_dir / "bin" / "bwrap")

    assert lean_tools.main(["install"]) == 0

    assert names(tools / "elan" / "toolchains") == [FOLDER]


def test_leftovers_of_a_stopped_install_are_not_used(world, home, tools, mem_dir):
    put(mem_dir / "bin" / "bwrap")
    put(tools / ".elan.part" / "toolchains" / "half")
    put(tools / "elan" / "broken")

    assert lean_tools.main(["install"]) == 0

    assert names(tools / "elan") == ["bin", "toolchains"]
    assert names(tools / "elan" / "toolchains") == [FOLDER]


def wrong_hash(world, monkeypatch):
    world.hashes[ELAN_URL] = "0" * 64


def wrong_version(world, monkeypatch):
    world.lean_says = "Lean (version 4.36.01, x86_64-unknown-linux-gnu, Release)\n"


def offline(world, monkeypatch):
    world.fail["curl"] = "curl: (6) Could not resolve host\n"


def full_disk(world, monkeypatch):
    world.fail["elan"] = "error: No space left on device\n"


def bad_archive(world, monkeypatch):
    world.fail["tar"] = "tar: Error\n"


def bad_setup(world, monkeypatch):
    world.fail["elan-init"] = "error: setup\n"


def too_slow(world, monkeypatch):
    world.stuck = "elan"
    monkeypatch.setattr(os, "killpg", lambda pid, sig: None)


def other_machine(world, monkeypatch):
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")


def other_system(world, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Darwin")


GUIDE = (
    "https://github.com/leanprover/elan#installation の方法で elan をインストールしてから、"
    "もう一度走らせてください"
)


@pytest.mark.parametrize(
    ("broken", "reason"),
    [
        (wrong_hash, f"{ELAN_URL} のハッシュが違います(期待 {HASHES[ELAN_URL]}、実際 {'0' * 64})"),
        (
            wrong_version,
            "インストールした Lean の版が 4.36.0 ではありません"
            "(Lean (version 4.36.01, x86_64-unknown-linux-gnu, Release))",
        ),
        (offline, "curl: (6) Could not resolve host"),
        (bad_archive, "tar: Error"),
        (bad_setup, "error: setup"),
        (full_disk, "error: No space left on device"),
        (too_slow, "1800 秒以内に終わりませんでした"),
        (
            other_machine,
            f"この環境(Linux aarch64)では、自動でインストールできません。{GUIDE}",
        ),
        (
            other_system,
            f"この環境(Darwin x86_64)では、自動でインストールできません。{GUIDE}",
        ),
    ],
)
def test_a_failed_install_says_why_and_leaves_nothing(
    world, home, tools, mem_dir, monkeypatch, capsys, broken, reason
):
    put(mem_dir / "bin" / "bwrap")
    broken(world, monkeypatch)

    assert lean_tools.main(["run", *COMMAND]) == 1

    err = capsys.readouterr().err
    assert "kiro-lean run: Lean をインストールできませんでした: " in err
    assert reason in err
    assert COMMAND not in world.commands
    assert names(tools) == ["install.lock"]


def test_an_unknown_kind_of_version_is_not_installed(world, home, tools, mem_dir, capsys):
    put(mem_dir / "lean-tools" / "lean-toolchain", "leanprover/lean4:nightly\n")

    assert lean_tools.main(["install"]) == 1

    err = capsys.readouterr().err
    assert err == (
        "kiro-lean install: Lean をインストールできませんでした: "
        f"版の書き方「leanprover/lean4:nightly」には対応していません。{GUIDE}\n"
    )
    assert world.commands == []


def test_the_storage_cannot_be_written(world, home, tools, capsys):
    put(tools, "フォルダではない")

    assert lean_tools.main(["install"]) == 1

    assert "Lean をインストールできませんでした" in capsys.readouterr().err


def waiting_for(name: str, seconds: float) -> str:
    return f"ほかのインストールが終わるのを待っています({name} のため。最長 {seconds} 秒)"


def gave_up(tools: Path) -> str:
    return (
        "ほかのインストールが 2820 秒以内に終わりませんでした。"
        f"{tools / 'install.lock'} をロックしているインストールのプロセスを確かめ、"
        "終わらせてから、やり直してください"
    )


def test_waiting_for_another_install_is_shown_once(world, home, monkeypatch, capsys):
    clock = Clock(monkeypatch)
    files.FILES.lock_polling.busy = 3

    assert lean_tools.main(["install"]) == 0

    # 待つ上限は、Lean と bubblewrap の両方のインストールの、打ち切りの時間の合計
    first, *rest = capsys.readouterr().err.splitlines()
    assert first == waiting_for("Lean", sum(world.timeouts))
    assert len(rest) == 4  # Lean と bubblewrap の、始まりと終わり
    assert clock.sleeps == [0.2] * 3


def test_waiting_for_lean_ends_at_the_limit(world, home, tools, monkeypatch, capsys):
    clock = Clock(monkeypatch)
    began = clock.now
    files.FILES.lock_polling.busy = 100_000

    assert lean_tools.main(["run", *COMMAND]) == 1

    assert capsys.readouterr().err.splitlines() == [
        waiting_for("Lean", 2820),
        f"kiro-lean run: Lean をインストールできませんでした: {gave_up(tools)}",
    ]
    assert 2820 <= clock.now - began < 2820.3
    assert world.commands == []


def test_waiting_for_bwrap_ends_with_a_warning(world, home, tools, monkeypatch, capsys):
    have_lean(home / ".elan")
    Clock(monkeypatch)
    files.FILES.lock_polling.busy = 100_000

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert capsys.readouterr().err.splitlines() == [
        waiting_for("bubblewrap", 2820),
        f"kiro-lean: 警告: bubblewrap をインストールできませんでした: {gave_up(tools)}",
    ]
    assert world.commands == [COMMAND]


def test_an_installed_bwrap_is_used_without_waiting(
    world, home, tools, mem_dir, monkeypatch, capsys
):
    have_lean(home / ".elan")
    put(tools / BWRAP / "bwrap")
    clock = Clock(monkeypatch)
    files.FILES.lock_polling.busy = 1

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert clock.sleeps == []
    assert files.FILES.lock_polling.busy == 1  # ロックを取りに行かない
    assert capsys.readouterr().err == ""
    assert world.commands == [COMMAND]
    assert world.envs[-1]["PATH"] == f"{home / '.elan' / 'bin'}:{tools / BWRAP}:{mem_dir / 'bin'}"


def test_a_bwrap_installed_while_waiting_is_used(world, home, tools, monkeypatch):
    have_lean(home / ".elan")
    files.FILES.lock_polling.busy = 1
    monkeypatch.setattr(yaml_packages, "sleep", lambda seconds: put(tools / BWRAP / "bwrap"))

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert world.commands == [COMMAND]


def test_two_at_the_same_time_fetch_once(world, home, mem_dir, monkeypatch):
    put(mem_dir / "bin" / "bwrap")
    world.go.clear()
    waiting = signal_when_waiting(monkeypatch, world.go)
    codes: list[int] = []
    threads = [
        threading.Thread(target=lambda: codes.append(lean_tools.main(["install"])))
        for _ in range(2)
    ]
    threads[0].start()
    assert world.entered.wait(10)
    threads[1].start()
    assert waiting.wait(10)
    world.go.set()
    for thread in threads:
        thread.join(10)

    assert codes == [0, 0]
    assert world.names().count("curl") == 1


def test_what_an_install_starts_holds_the_lock_until_its_own_end(world, home, monkeypatch):
    # kiro-lean だけが止められても、動き続ける子が終わるまで、次のインストールは始まらない
    hold_locks_as(monkeypatch, 7)

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert world.names()[-2:] == ["bwrap", "lake"]
    assert world.passed == [(7,)] * (len(world.commands) - 1) + [()]


# --- bubblewrap が無いとき --------------------------------------------------------------------


@pytest.mark.parametrize("args", [["install"], ["run", *COMMAND]], ids=["install", "run"])
def test_missing_bwrap_is_taken_from_the_debian_package(world, home, tools, mem_dir, capsys, args):
    have_lean(home / ".elan")

    assert lean_tools.main(args) == 0

    stage = tools / ".bwrap.part"
    assert world.commands[:4] == [
        [
            "curl",
            "-fsSL",
            "--retry",
            "2",
            "-o",
            str(stage / "bubblewrap.deb"),
            BWRAP_URL,
        ],
        ["sha256sum", str(stage / "bubblewrap.deb")],
        ["dpkg-deb", "-x", str(stage / "bubblewrap.deb"), str(stage)],
        [str(stage / "usr" / "bin" / "bwrap"), "--version"],
    ]
    assert world.timeouts[:4] == [300, 60, 60, 60]
    assert names(tools) == [BWRAP, "install.lock"]
    assert names(tools / BWRAP) == ["bwrap"]
    assert capsys.readouterr().err.splitlines() == [
        f"bubblewrap 0.8.0-2+deb12u1 を {tools / BWRAP} にインストールします",
        "bubblewrap をインストールしました",
    ]

    world.commands.clear()
    assert lean_tools.main(["run", *COMMAND]) == 0
    assert world.commands == [COMMAND]
    assert world.envs[-1]["PATH"] == f"{home / '.elan' / 'bin'}:{tools / BWRAP}:{mem_dir / 'bin'}"


def wrong_bwrap_hash(world, monkeypatch):
    world.hashes[BWRAP_URL] = "0" * 64


def no_libraries(world, monkeypatch):
    world.fail["bwrap"] = "libcap.so.2: cannot open shared object file\n"


def no_dpkg(world, monkeypatch):
    world.fail["dpkg-deb"] = "dpkg-deb: error\n"


@pytest.mark.parametrize(
    ("broken", "reason"),
    [
        (offline, "curl: (6) Could not resolve host"),
        (wrong_bwrap_hash, f"(期待 {HASHES[BWRAP_URL]}、実際 {'0' * 64})"),
        (no_dpkg, "dpkg-deb: error"),
        (no_libraries, "libcap.so.2: cannot open shared object file"),
        (
            other_machine,
            "この環境(Linux aarch64)では、自動でインストールできません。"
            "bubblewrap を OS のパッケージでインストールしてください",
        ),
    ],
)
def test_without_bwrap_it_warns_and_goes_on(
    world, home, tools, mem_dir, monkeypatch, capsys, broken, reason
):
    have_lean(home / ".elan")
    put(tools / ".bwrap.part" / "half")
    broken(world, monkeypatch)

    assert lean_tools.main(["run", *COMMAND]) == 0

    warning = capsys.readouterr().err.splitlines()[-1]
    assert warning.startswith("kiro-lean: 警告: bubblewrap をインストールできませんでした: ")
    assert reason in warning
    assert world.commands[-1] == COMMAND
    assert world.envs[-1]["PATH"] == f"{home / '.elan' / 'bin'}:{mem_dir / 'bin'}"
    assert BWRAP not in names(tools)


def test_an_empty_part_of_the_path_is_not_a_place_to_look(world, home, mem_dir, monkeypatch):
    # PATH の空の項は、カレントディレクトリを指す。プロジェクトの物を使わない
    have_lean(home / ".elan")
    put(mem_dir / "project" / "bwrap")
    monkeypatch.setenv("PATH", f":{mem_dir / 'bin'}")

    assert lean_tools.main(["run", *COMMAND]) == 0

    assert "dpkg-deb" in world.names()
    assert not world.envs[-1]["PATH"].endswith(":")
