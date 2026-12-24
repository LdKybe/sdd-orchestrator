"""Lean と bubblewrap を探し、無ければインストールする(`kiro-lean install` と `kiro-lean run`)。

インストール先は yaml_packages.tools_dir()。一時フォルダに入れ終えて、版を確かめてから、正式な名前に
変えるので、途中で止まっても、不完全な物を使わない。同時に呼ばれたときは、`install.lock` のロックを
取った 1 つだけがインストールし、ほかは待ってから使う。途中で止められて、起動したコマンドだけが
残ったときも、それが終わるまで待つ。
"""

import os
import platform
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Final

from kiro_spec import files
from kiro_spec.yaml_packages import (
    CommandFailed,
    Run,
    install_lock,
    run_to_end,
    succeed,
    tools_dir,
)

# 上げるときは、版と SHA-256 の両方を変える
ELAN_VERSION: Final = "4.5.0"
ELAN_URL: Final = (
    f"https://github.com/leanprover/elan/releases/download/v{ELAN_VERSION}/"
    "elan-x86_64-unknown-linux-gnu.tar.gz"
)
ELAN_SHA256: Final = "797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4"
BWRAP_VERSION: Final = "0.8.0-2+deb12u1"
BWRAP_URL: Final = (
    "https://snapshot.debian.org/archive/debian/20240816T203754Z/pool/main/b/bubblewrap/"
    f"bubblewrap_{BWRAP_VERSION}_amd64.deb"
)
BWRAP_SHA256: Final = "3cc9134a3286ad01a323dcd924ba123eb634cefaeec82d774257e06308aeaadb"

PLATFORM: Final = ("Linux", "x86_64")
# 自分でインストールする人への案内
ELAN_GUIDE: Final = "https://github.com/leanprover/elan#installation"
# elan が置く名前の決まった版だけを、自動でインストールする
RELEASE = re.compile(r"leanprover/lean4:v(\d+\.\d+\.\d+(?:-rc\d+)?)")
DOWNLOAD_SECONDS = 300
SIZE: Final = "約 3.1 GB を使い、数分かかることがあります"
TOOLCHAIN_SECONDS = 1800
CHECK_SECONDS = 60
# 1 回のインストールの、各段階の打ち切りの時間の合計
FETCH_SECONDS = DOWNLOAD_SECONDS + CHECK_SECONDS  # 取得と、ハッシュの確かめ
LEAN_SECONDS = FETCH_SECONDS + 2 * CHECK_SECONDS + TOOLCHAIN_SECONDS + CHECK_SECONDS
BWRAP_SECONDS = FETCH_SECONDS + 2 * CHECK_SECONDS
# ほかのインストールを待つ上限。同じロックで、Lean と bubblewrap を続けてインストールすることがある
WAIT_SECONDS = LEAN_SECONDS + BWRAP_SECONDS


class InstallError(Exception):
    """インストールできなかった物の名前と、その理由。利用者に見せる日本語の文。"""


def ensure(toolchain: str, *, run: Run = run_to_end) -> dict[str, str]:
    """Lean と bubblewrap を使えるようにし、使うための環境変数(PATH と ELAN_HOME)を返す。

    Lean をインストールできなければ InstallError。bubblewrap は、警告を出して続ける。
    """
    elan = _find_elan(toolchain) or _install("Lean", run, partial(_lean, toolchain))
    places = [str(elan / "bin")]
    if not _on_path("bwrap"):
        try:
            places.append(str(_find_bwrap() or _install("bubblewrap", run, _bubblewrap)))
        except InstallError as error:
            print(f"kiro-lean: 警告: {error}", file=sys.stderr)
    return {"PATH": os.pathsep.join([*places, *_search_path()]), "ELAN_HOME": str(elan)}


def _search_path() -> list[str]:
    return [place for place in os.environ.get("PATH", "").split(os.pathsep) if place]


def _on_path(command: str) -> bool:
    return any(files.is_file(Path(place) / command) for place in _search_path())


def _install(name: str, run: Run, install: Callable[[Run], Path]) -> Path:
    """ロックを取ってインストールし、使う場所を返す。失敗したら、名前と理由の InstallError。"""
    lock = tools_dir() / "install.lock"
    try:
        # フォルダにするのは、同時に作っても、同じ物をロックできるようにするため
        files.make_dir(lock)
        with install_lock(lock, run, name=name, limit=WAIT_SECONDS) as locked_run:
            return install(locked_run)
    except (OSError, CommandFailed) as error:
        raise InstallError(f"{name} をインストールできませんでした: {error}") from error


# --- Lean -------------------------------------------------------------------------------------


def _find_elan(toolchain: str) -> Path | None:
    """指定の版の Lean が入っている elan の場所。無ければ None。"""
    given = os.environ.get("ELAN_HOME")
    homes = [Path(given)] if given else []
    for home in [*homes, Path.home() / ".elan", tools_dir() / "elan"]:
        if files.is_file(home / "bin" / "lake") and files.is_dir(_toolchain_dir(home, toolchain)):
            return home
    return None


def _toolchain_dir(elan: Path, toolchain: str) -> Path:
    return elan / "toolchains" / toolchain.replace("/", "--").replace(":", "---")


def _lean(toolchain: str, run: Run) -> Path:
    found = _find_elan(toolchain)  # 待っている間に、ほかのプロセスが入れたか
    if found is not None:
        return found
    release = RELEASE.fullmatch(toolchain)
    if release is None:
        raise CommandFailed(f"版の書き方「{toolchain}」には対応していません。{_guide()}")
    _check_platform(_guide())
    home = tools_dir() / "elan"
    stage = home.with_name(".elan.part")
    print(f"Lean({toolchain})を {home} にインストールします。{SIZE}", file=sys.stderr)
    files.remove_tree(stage)
    try:
        _stage_lean(stage, toolchain, release[1], run)
        if files.is_file(home / "bin" / "lake"):  # 別の版は残し、この版だけを加える
            files.rename(_toolchain_dir(stage, toolchain), _toolchain_dir(home, toolchain))
        else:
            files.remove_tree(home)
            files.rename(stage, home)
    finally:
        files.remove_tree(stage)
    print(f"Lean({toolchain})をインストールしました", file=sys.stderr)
    return home


def _guide() -> str:
    return f"{ELAN_GUIDE} の方法で elan をインストールしてから、もう一度走らせてください"


def _stage_lean(stage: Path, toolchain: str, version: str, run: Run) -> None:
    """stage を elan の置き場にして、Lean を入れ、版を確かめる。"""
    env = {**os.environ, "ELAN_HOME": str(stage)}
    setup = stage / "setup"
    archive = setup / "elan.tar.gz"
    files.make_dir(setup)
    _download(ELAN_URL, ELAN_SHA256, archive, run)
    succeed(run, ["tar", "-xzf", str(archive), "-C", str(setup)], timeout=CHECK_SECONDS)
    options = ["-y", "--no-modify-path", "--default-toolchain", toolchain]
    succeed(run, [str(setup / "elan-init"), *options], timeout=CHECK_SECONDS, env=env)
    files.remove_tree(setup)
    elan = str(stage / "bin" / "elan")
    succeed(run, [elan, "toolchain", "install", toolchain], timeout=TOOLCHAIN_SECONDS, env=env)
    lean = str(_toolchain_dir(stage, toolchain) / "bin" / "lean")
    shown = succeed(run, [lean, "--version"], timeout=CHECK_SECONDS).strip()
    if not shown.startswith(f"Lean (version {version},"):
        raise CommandFailed(f"インストールした Lean の版が {version} ではありません({shown})")


# --- bubblewrap -------------------------------------------------------------------------------


def _bwrap_dir() -> Path:
    return tools_dir() / f"bwrap-{BWRAP_VERSION}"


def _find_bwrap() -> Path | None:
    """前にインストールした `bwrap` のフォルダ。無ければ None。"""
    folder = _bwrap_dir()
    return folder if files.is_file(folder / "bwrap") else None


def _bubblewrap(run: Run) -> Path:
    """`bwrap` を Debian のパッケージから取り出し、そのフォルダを返す。"""
    found = _find_bwrap()  # 待っている間に、ほかのプロセスが入れたか
    if found is not None:
        return found
    folder = _bwrap_dir()
    _check_platform("bubblewrap を OS のパッケージでインストールしてください")
    print(f"bubblewrap {BWRAP_VERSION} を {folder} にインストールします", file=sys.stderr)
    stage = folder.with_name(".bwrap.part")
    package = stage / "bubblewrap.deb"
    files.remove_tree(stage)
    try:
        files.make_dir(stage)
        _download(BWRAP_URL, BWRAP_SHA256, package, run)
        succeed(run, ["dpkg-deb", "-x", str(package), str(stage)], timeout=CHECK_SECONDS)
        programs = stage / "usr" / "bin"  # このパッケージでは、中にあるのは bwrap だけ
        succeed(run, [str(programs / "bwrap"), "--version"], timeout=CHECK_SECONDS)
        files.remove_tree(folder)
        files.rename(programs, folder)
    finally:
        files.remove_tree(stage)
    print("bubblewrap をインストールしました", file=sys.stderr)
    return folder


# --- 共通 -------------------------------------------------------------------------------------


def _check_platform(advice: str) -> None:
    system, machine = platform.system(), platform.machine()
    if (system, machine) != PLATFORM:
        raise CommandFailed(
            f"この環境({system} {machine})では、自動でインストールできません。{advice}"
        )


def _download(url: str, sha256: str, target: Path, run: Run) -> None:
    command = ["curl", "-fsSL", "--retry", "2", "-o", str(target), url]
    succeed(run, command, timeout=DOWNLOAD_SECONDS)
    shown = succeed(run, ["sha256sum", str(target)], timeout=CHECK_SECONDS)
    actual = shown.partition(" ")[0]
    if actual != sha256:
        raise CommandFailed(f"{url} のハッシュが違います(期待 {sha256}、実際 {actual})")
