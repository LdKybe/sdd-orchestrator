"""検査の入力: 作業フォルダとコミットの中身、版のコマンドの出力。"""

import hashlib
import json
import os
import platform
import shlex
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kiro_spec import files
from kiro_spec.checks.rules import digest
from kiro_spec.checks.settings import Range, hits

# ファイル 1 つ: パス、種類、中身のハッシュ
Entry = tuple[str, str, str]
_LINK, _EXECUTABLE, _FILE = "link", "executable", "file"
# 検査に渡す標準入力を読まず、検査の標準エラーに何も足さずに、出力だけを受け取る
_QUIET = {
    "stdin": subprocess.DEVNULL,
    "stdout": subprocess.PIPE,
    "stderr": subprocess.PIPE,
}
_MIXED = {**_QUIET, "stderr": subprocess.STDOUT}
_FAILED = (127, b"")
# 実行できるファイルの権限
_RUNS, _RUNS_BY_OWNER = 0o111, 0o100
# コミットの一覧に出る、サブモジュールの種類
_SUBMODULE = "160000"
_PLUGIN = Path(__file__).resolve().parents[3] / "plugin.json"
# 範囲を書いていない検査の入力
EVERYTHING = Range("全部のファイル", ("**",))


class Unreadable(Exception):
    """入力の中身が分からない理由。"""


class Git(Protocol):
    """git を root で起動し、(終了コード, 標準出力) を返す。起動できなければ、0 でない。"""

    def __call__(self, root: Path, args: Sequence[str]) -> tuple[int, bytes]: ...


class Probe(Protocol):
    """版のコマンドを起動し、(終了コード, 出力) を返す。起動できなければ、0 でない終了コード。"""

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str]
    ) -> tuple[int, bytes]: ...


def system_git(root: Path, args: Sequence[str]) -> tuple[int, bytes]:
    """本物の git。"""
    try:
        done = subprocess.run(
            ["git", "-C", os.fspath(root), *args],
            **_QUIET,
        )
    except OSError:
        return _FAILED
    if args[0] == "ls-files" and done.stderr:  # 開けないフォルダを飛ばしても、終了コードは 0
        return _FAILED
    return done.returncode, done.stdout


def system_probe(command: Sequence[str], cwd: Path, env: Mapping[str, str]) -> tuple[int, bytes]:
    """本物の版のコマンド。版を標準エラーに出す道具もあるので、両方を受け取る。"""
    try:
        done = subprocess.run(command, cwd=cwd, env=env, **_MIXED)
    except (OSError, ValueError):
        return _FAILED
    return done.returncode, done.stdout


def _ask(git: Git, root: Path, *args: str) -> bytes:
    code, output = git(root, args)
    if code != 0:
        raise Unreadable(f"git {args[0]} が失敗しました")
    return output


def _path(output: bytes) -> Path:
    return Path(os.fsdecode(output.removesuffix(b"\n")))


def top(git: Git, folder: Path) -> Path:
    """folder のある作業フォルダの最上位。"""
    code, output = git(folder, ["rev-parse", "--show-toplevel"])
    if code != 0:
        raise Unreadable("git のリポジトリではありません")
    return _path(output)


def shared_folder(git: Git, root: Path) -> Path:
    """どの作業フォルダからも同じ、git の共有のフォルダ。"""
    return _path(_ask(git, root, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def fingerprint(git: Git, root: Path, ranges: Sequence[Range], commits: Sequence[str]) -> object:
    """範囲の中の、作業フォルダの中身と、コミットの中身。ハッシュにする前の値。"""
    listed = _ask(git, root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    present = _present(root, _names(listed), ranges)
    _refuse_empty(ranges, present)
    inside = [path for path in present if _counted(ranges, path)]
    return [
        [_entry(root, path) for path in inside],
        [_committed(git, root, ranges, revision) for revision in commits],
    ]


def _names(output: bytes) -> list[str]:
    """NUL で区切った名前。重なりを除いて、パスの順。"""
    return sorted({os.fsdecode(name) for name in output.split(b"\0") if name})


def _counted(ranges: Iterable[Range], path: str) -> bool:
    return any(one.holds(path) for one in ranges)


def _refuse_repository(ranges: Iterable[Range], folder: str) -> None:
    """範囲の中に入りうる別の git のリポジトリは、中身が分からない。"""
    if any(one.reaches(f"{folder}/") for one in ranges):
        raise Unreadable(f"入力の範囲の中に、別の git のリポジトリがあります: {folder}")


def _present(root: Path, names: Sequence[str], ranges: Sequence[Range]) -> list[str]:
    """作業フォルダにあるファイル。管理に残っていても、消えている物は入れない。"""
    found = []
    for name in names:
        kind = _kind(root, name)
        if kind == "dir":  # git がフォルダとして出すのは、別のリポジトリだけ
            _refuse_repository(ranges, name.removesuffix("/"))
        elif kind != "missing":
            found.append(name)
    return found


def _kind(root: Path, name: str) -> files.Kind:
    try:
        return files.kind(root / name)
    except OSError as error:
        raise _unreadable(name, error) from error


def _unreadable(name: str, error: OSError) -> Unreadable:
    return Unreadable(f"{name} を読めません({type(error).__name__})")


def _refuse_empty(ranges: Iterable[Range], present: Sequence[str]) -> None:
    """書き間違いで何も数えない範囲を断る。"""
    for one in ranges:
        for glob in one.include:
            if not any(hits(glob, path) for path in present):
                raise Unreadable(f"入力の範囲「{one.name}」の {glob} に合うファイルがありません")
        if not any(one.holds(path) for path in present):
            raise Unreadable(f"入力の範囲「{one.name}」は、exclude で除くとファイルが残りません")


def _entry(root: Path, name: str) -> Entry:
    path = root / name
    if _kind(root, name) == "other":  # 名前付きパイプなど。読むと、書く側を待ち続ける
        raise Unreadable(f"{name} は、ファイルでもリンクでもありません")
    try:
        if files.is_symlink(path):
            kind, data = _LINK, os.fsencode(files.read_link(path))
        else:
            kind = _EXECUTABLE if files.stat(path).mode & _RUNS_BY_OWNER else _FILE
            data = files.read_bytes(path)
    except OSError as error:
        raise _unreadable(name, error) from error
    return name, kind, hashlib.sha256(data).hexdigest()


def resolve(git: Git, root: Path, revision: str) -> str:
    """コミットの SHA。"""
    code, output = git(root, ["rev-parse", "--verify", f"{revision}^{{commit}}"])
    if code != 0:
        raise Unreadable(f"コミット「{revision}」がありません")
    return output.decode().strip()


def _committed(git: Git, root: Path, ranges: Sequence[Range], revision: str) -> list[Entry]:
    """コミットの、範囲の中のファイル。中身のハッシュは、git が持つ物を使う。"""
    listed = _ask(git, root, "ls-tree", "-r", "-z", resolve(git, root, revision))
    found: list[Entry] = []
    for row in _names(listed):
        about, _, path = row.partition("\t")
        mode, _, sha = about.split()
        if mode == _SUBMODULE:
            _refuse_repository(ranges, path)
        elif _counted(ranges, path):
            found.append((path, mode, sha))
    return found


def head(git: Git, root: Path) -> dict[str, object]:
    """記録に書く、いまのコミットと、コミットしていない変更があるか。"""
    try:
        sha = resolve(git, root, "HEAD")
    except Unreadable:  # まだコミットが無い
        sha = None
    _, changes = git(root, ["--no-optional-locks", "status", "--porcelain"])
    return {"sha": sha, "uncommitted": changes != b""}


# --- 道具と環境の版 ----------


def tools(
    launch: tuple[str, Path, Mapping[str, str]],
    versions: Sequence[Sequence[str]],
    probe: Probe,
    root: Path,
    caller: Mapping[str, str],
) -> list[object]:
    """道具と環境の版。launch は、起動するコマンドの名前・フォルダ・環境変数。"""
    return [
        f"{platform.system()} {platform.machine()}",
        hashlib.sha256(_executable(*launch)).hexdigest(),
        json.loads(files.read_bytes(_PLUGIN))["version"],
        [_version(command, probe, root, caller) for command in versions],
    ]


def _executable(name: str, folder: Path, env: Mapping[str, str]) -> bytes:
    """起動するコマンドの実体の中身。"""
    places = [folder] if "/" in name else [folder / place for place in os.get_exec_path(env)]
    for place in places:
        path = place / name
        if _runs(path):
            try:
                return files.read_bytes(path)
            except OSError as error:
                raise _unreadable(str(path), error) from error
    raise Unreadable(f"{name} が見つかりません")


def _runs(path: Path) -> bool:
    """起動できるファイルか。入れないフォルダの中は、シェルと同じに、無い物とみなす。"""
    try:
        return files.is_file(path) and files.stat(path).mode & _RUNS != 0
    except OSError:
        return False


def _version(command: Sequence[str], probe: Probe, root: Path, env: Mapping[str, str]) -> str:
    code, output = probe(command, root, env)
    if code != 0:
        name = shlex.join(command)
        raise Unreadable(f"版のコマンド `{name}` が、終了コード {code} で終わりました")
    return output.decode(errors="surrogateescape")


# --- 検査が作る物 ----------


@dataclass(frozen=True)
class Made:
    """検査が作る物の、いまの中身。`whole` は、全部あるか。"""

    digest: str
    whole: bool


def made(root: Path, paths: Sequence[str]) -> Made:
    """読めない物があれば Unreadable。"""
    try:
        found = [_product(root / path) for path in paths]
    except OSError as error:
        raise _unreadable("検査が作る物", error) from error
    return Made(digest(found), None not in found)


def _product(path: Path) -> list[Entry] | None:
    """作った物 1 つの中身。フォルダなら、中の全部。リンクなら、行き先の中身も。無ければ None。"""
    kind = files.kind(path)
    if kind == "missing":
        return None
    if kind == "dir":
        return [_entry(path, str(one.relative_to(path))) for one in _inside(path)]
    entry = _entry(path.parent, path.name)
    if kind != "symlink":
        return [entry]
    place = files.real_path(path)
    target = (
        None if files.is_symlink(place) else _product(place)
    )  # 輪になったリンクは、行き先が無い
    return None if target is None else [entry, *target]


def _inside(folder: Path) -> list[Path]:
    """フォルダの中の、フォルダでない物の全部。読めないフォルダがあれば OSError。"""
    found = []
    for path, kind in files.scan_dir(folder):
        found += _inside(path) if kind == "dir" else [path]
    return found
