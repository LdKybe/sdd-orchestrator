"""kiro_spec のファイル I/O の口。kiro_spec のファイルの読み書きは、ここを通す。

本体の `app.files` と同じ操作の一覧を持つ。kiro_spec はプラグインのコマンド(qa-check など)から
本体を読み込まずに動くので、`app` を import せずに自分の本物の実装を持つ。試験は、`app.files` と
同じインメモリ実装を `FILES` に入れ、アプリと kiro_spec が同じファイルを見る。

このモジュールは標準ライブラリだけに依存する。
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import os
import secrets
import shutil
import stat as stat_module
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

Kind = Literal["file", "dir", "symlink", "other", "missing"]


@dataclass(frozen=True)
class FileStat:
    """ファイルの属性。`kind` は `stat(follow=...)` のたどり方に従う。"""

    size: int
    mtime_ns: int
    mode: int  # 権限の部分(0o777 など)
    kind: Kind
    inode: int  # 同じパスの物が置き換わったかを見分ける番号

    @property
    def mtime(self) -> float:
        """更新時刻の秒(os.stat の st_mtime と同じ計算)。"""
        seconds, nanoseconds = divmod(self.mtime_ns, 1_000_000_000)
        return seconds + nanoseconds * 1e-9


class Files(Protocol):
    """ファイルの操作の一覧。今の実装(`FILES`)が持つ。渡るパスは絶対パス。"""

    def read_bytes(self, path: Path) -> bytes: ...
    def read_from(self, path: Path, offset: int, *, limit: int | None = None) -> bytes: ...
    def stat(self, path: Path, *, follow: bool = True) -> FileStat: ...
    def set_mtime(self, path: Path, mtime_ns: int) -> None: ...
    def resolve(self, path: Path, *, strict: bool = False) -> Path: ...
    def real_path(self, path: Path) -> Path: ...
    def read_regular(self, path: Path, *, limit: int) -> bytes: ...
    def write_atomic(
        self,
        path: Path,
        data: bytes,
        *,
        mode: int | None = None,
        durable: bool = False,
        new: bool = False,
    ) -> None: ...
    def append(self, path: Path, data: bytes, *, durable: bool = False) -> int: ...
    def kind(self, path: Path) -> Kind: ...
    def chmod(self, path: Path, mode: int) -> None: ...
    def list_dir(self, path: Path) -> list[Path]: ...
    def scan_dir(self, path: Path) -> list[tuple[Path, Kind]]: ...
    def make_dir(self, path: Path, *, exist_ok: bool = True) -> None: ...
    def make_symlink(self, link: Path, target: Path) -> None: ...
    def cwd(self) -> Path: ...
    def remove(self, path: Path) -> None: ...
    def remove_empty_dir(self, path: Path) -> None: ...
    def remove_tree(self, path: Path, *, ignore_errors: bool = False) -> None: ...
    def rename(self, source: Path, target: Path) -> None: ...
    def copy_file(self, source: Path, target: Path) -> None: ...
    def copy_tree(self, source: Path, target: Path) -> None: ...
    def make_temp_dir(self, prefix: str) -> Path: ...
    def make_temp_file(self, prefix: str, data: bytes, *, mode: int = 0o600) -> Path: ...
    def lock(self, path: Path) -> AbstractContextManager[int | None]: ...
    def lock_polling(
        self, path: Path, wait: Callable[[], None]
    ) -> AbstractContextManager[int | None]: ...


# os.open の指定のうち、Windows に無い物は 0 にする。O_BINARY は Windows だけにある(無いと、改行が
# 書き換わる)
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_NONBLOCK = getattr(os, "O_NONBLOCK", 0)
_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_BINARY = getattr(os, "O_BINARY", 0)

_IGNORED = (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)


def _kind_of(mode: int) -> Kind:
    if stat_module.S_ISLNK(mode):
        return "symlink"
    if stat_module.S_ISDIR(mode):
        return "dir"
    if stat_module.S_ISREG(mode):
        return "file"
    return "other"


def _kind_of_entry(entry: os.DirEntry[str]) -> Kind:
    if entry.is_symlink():
        return "symlink"
    if entry.is_dir():
        return "dir"
    return "file" if entry.is_file() else "other"


def _os_fsync(fd: int, path: Path) -> None:
    """書いた分をディスクに確定させる(path はどのファイルかを示すだけ)。"""
    os.fsync(fd)


def _set_mode(fd: int, path: Path | str, mode: int) -> None:
    """開いているファイル(番号 fd、場所 path)の権限を決める。"""
    if hasattr(os, "fchmod"):
        os.fchmod(fd, mode)
    else:  # Windows の古い Python
        os.chmod(path, mode)


def _open_lock(path: Path) -> int:
    """path の錠を取るために開く。

    Windows では、フォルダを開けず、開いているファイルを置き換えられない。そこで、一時フォルダの、
    path ごとに決まった名前の空のファイルを、代わりに開く。
    """
    if fcntl is not None:
        return os.open(path, os.O_RDONLY | _CLOEXEC)
    os.stat(path)  # path が無ければ、ほかの OS と同じく FileNotFoundError
    place = os.path.normcase(os.path.realpath(path))
    folder = Path(tempfile.gettempdir()) / "kiro-locks"
    folder.mkdir(exist_ok=True)
    name = hashlib.sha256(os.fsencode(place)).hexdigest()
    return os.open(folder / name, os.O_RDWR | os.O_CREAT | _BINARY, 0o600)


def _inherited(fd: int) -> int | None:
    """子のプロセスに引き継がせる錠の番号。Windows では引き継げないので None。"""
    return None if fcntl is None else fd


def _os_flock(fd: int) -> None:
    """ほかのプロセスと排他する錠。fd を閉じると外れる。"""
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    while True:
        try:
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            return
        except OSError as error:  # 約 10 秒待っても取れないと EDEADLK。取れるまで待ち続ける
            if error.errno != errno.EDEADLK:
                raise


def _try_flock(fd: int) -> bool:
    """_os_flock と同じ錠を、待たずに取る。取れたか。"""
    if fcntl is None:
        return _try_msvcrt(fd)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _try_msvcrt(fd: int) -> bool:
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    except PermissionError:  # ほかのプロセスが持っている(EACCES)
        return False
    return True


class OsFiles:
    """OS を呼ぶだけの本物の実装。

    確定(`sync`)と錠(`flock`)は差し替えられる設定(既定は本物)。試験の `fake_file_sync` は、
    何もしない確定と、取らない flock に替える。`lock` は、同じプロセスの別のスレッドとの排他を
    パスごとのスレッドの錠で受け持ち、その中で flock を取る(どちらも再入しない)。
    """

    def __init__(
        self,
        sync: Callable[[int, Path], None] | None = None,
        flock: Callable[[int], None] | None = None,
    ) -> None:
        self.sync = sync or _os_fsync
        self.flock = flock or _os_flock
        self._guard = threading.Lock()
        self._locks: dict[Path, threading.Lock] = {}

    def read_bytes(self, path: Path) -> bytes:
        return Path(path).read_bytes()

    def read_from(self, path: Path, offset: int, *, limit: int | None = None) -> bytes:
        with open(path, "rb") as stream:
            stream.seek(offset)
            return stream.read(limit)

    def stat(self, path: Path, *, follow: bool = True) -> FileStat:
        info = os.stat(path) if follow else os.lstat(path)
        return FileStat(
            size=info.st_size,
            mtime_ns=info.st_mtime_ns,
            mode=stat_module.S_IMODE(info.st_mode),
            kind=_kind_of(info.st_mode),
            inode=info.st_ino,
        )

    def set_mtime(self, path: Path, mtime_ns: int) -> None:
        os.utime(path, ns=(os.stat(path).st_atime_ns, mtime_ns))

    def resolve(self, path: Path, *, strict: bool = False) -> Path:
        return Path(path).resolve(strict=strict)

    def real_path(self, path: Path) -> Path:
        return Path(os.path.realpath(path))

    def read_regular(self, path: Path, *, limit: int) -> bytes:
        if not _NOFOLLOW:  # Windows。リンクを辿らずに開く指定が無く、フォルダは権限の誤りになる
            if os.path.islink(path):
                raise OSError(errno.ELOOP, "シンボリックリンクです", str(path))
            if os.path.isdir(path):
                raise IsADirectoryError(errno.EISDIR, "フォルダです", str(path))
        flags = os.O_RDONLY | _NOFOLLOW | _NONBLOCK | _CLOEXEC | _BINARY
        fd = os.open(path, flags)
        try:
            stream = os.fdopen(fd, "rb")
        except OSError:  # ディレクトリ。fdopen は、失敗したときに fd を閉じない
            os.close(fd)
            raise
        with stream:
            if not stat_module.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "通常のファイルではありません", str(path))
            return stream.read(limit + 1)

    def write_atomic(
        self,
        path: Path,
        data: bytes,
        *,
        mode: int | None = None,
        durable: bool = False,
        new: bool = False,
    ) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # 一時ファイルは同じフォルダの、重ならない隠しの名前(`.名前.乱数.tmp`)。前から有る物は
        # 使わない(O_EXCL。O_CREAT と組むとリンクも辿らない)ので、その名前の所にリンクを置かれても
        # リンクの先を書き換えず、錠を持たない書き手が並んでも一時ファイルを共有しない。
        # 権限の指定があれば、作るときは本人だけにし、中身を書く前に決める
        created = 0o666 if mode is None else 0o600
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _BINARY
        temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
        fd = os.open(temporary, flags, created)
        try:
            with os.fdopen(fd, "wb") as stream:
                if mode is not None:
                    _set_mode(stream.fileno(), temporary, mode)
                stream.write(data)
                stream.flush()
                if durable:
                    self.sync(stream.fileno(), path)
            if new:
                os.link(temporary, path)  # 同じ名前が有れば FileExistsError(リンクも辿らない)
                os.unlink(temporary)
            else:
                os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        if durable:
            self._sync_folder(path.parent)

    def _sync_folder(self, folder: Path) -> None:
        # folder は書いたファイルを置き換えた先のフォルダ(ディレクトリと決まっている)
        if fcntl is None:  # Windows では、フォルダを開けず、確定させる口も無い
            return
        fd = os.open(folder, os.O_RDONLY)
        try:
            self.sync(fd, folder)
        finally:
            os.close(fd)

    def append(self, path: Path, data: bytes, *, durable: bool = False) -> int:
        with open(path, "ab") as stream:
            stream.write(data)
            stream.flush()
            if durable:
                self.sync(stream.fileno(), Path(path))
            return stream.tell()

    def kind(self, path: Path) -> Kind:
        try:
            return _kind_of(os.lstat(path).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            return "missing"

    def chmod(self, path: Path, mode: int) -> None:
        os.chmod(path, mode)

    def list_dir(self, path: Path) -> list[Path]:
        # 同じフォルダの項目どうしのパスの順は、名前の順と同じ
        return sorted(Path(path).iterdir())

    def scan_dir(self, path: Path) -> list[tuple[Path, Kind]]:
        # 種類は並べたときに分かるので、項目ごとに lstat を呼ばない
        folder = Path(path)
        with os.scandir(path) as entries:
            ordered = sorted(entries, key=lambda entry: entry.name)
        return [(folder / entry.name, _kind_of_entry(entry)) for entry in ordered]

    def make_dir(self, path: Path, *, exist_ok: bool = True) -> None:
        Path(path).mkdir(parents=True, exist_ok=exist_ok)

    def make_symlink(self, link: Path, target: Path) -> None:
        os.symlink(target, link)

    def cwd(self) -> Path:
        return Path.cwd()

    def remove(self, path: Path) -> None:
        os.unlink(path)

    def remove_empty_dir(self, path: Path) -> None:
        os.rmdir(path)

    def remove_tree(self, path: Path, *, ignore_errors: bool = False) -> None:
        def missing_is_fine(function: object, name: str, error: BaseException) -> None:
            if not ignore_errors and not isinstance(error, FileNotFoundError):
                raise error

        shutil.rmtree(path, onexc=missing_is_fine)

    def rename(self, source: Path, target: Path) -> None:
        os.replace(source, target)

    def copy_file(self, source: Path, target: Path) -> None:
        shutil.copy2(source, target)

    def copy_tree(self, source: Path, target: Path) -> None:
        shutil.copytree(source, target)

    def make_temp_dir(self, prefix: str) -> Path:
        return Path(tempfile.mkdtemp(prefix=prefix))

    def make_temp_file(self, prefix: str, data: bytes, *, mode: int = 0o600) -> Path:
        fd, name = tempfile.mkstemp(prefix=prefix)
        try:
            with os.fdopen(fd, "wb") as stream:
                _set_mode(stream.fileno(), name, mode)
                stream.write(data)
        except BaseException:  # 秘密を書きかけたまま残さない
            os.unlink(name)
            raise
        return Path(name)

    @contextmanager
    def lock(self, path: Path) -> Iterator[int | None]:
        """ロックを取り、そのファイルの番号を渡す。番号を引き継いだ子がいる間は、外れない。

        Windows では番号を引き継げないので、None を渡す。
        """
        with self._thread_lock(path):
            fd = _open_lock(path)
            try:
                self.flock(fd)
                yield _inherited(fd)
            finally:
                os.close(fd)

    @contextmanager
    def lock_polling(self, path: Path, wait: Callable[[], None]) -> Iterator[int | None]:
        """`lock` と同じロックを取る。取れない間は、`wait` を呼んでは取り直す。

        `wait` が例外を上げたら、取るのをやめる。
        """
        thread_lock = self._thread_lock(path)
        while not thread_lock.acquire(blocking=False):
            wait()
        try:
            fd = _open_lock(path)
            try:
                while not _try_flock(fd):
                    wait()
                yield _inherited(fd)
            finally:
                os.close(fd)
        finally:
            thread_lock.release()

    def _thread_lock(self, path: Path) -> threading.Lock:
        """同じプロセスの別のスレッドとの排他に使う、パスごとの錠。"""
        with self._guard:
            return self._locks.setdefault(Path(path).absolute(), threading.Lock())


FILES: Files = OsFiles()


# --- モジュールの関数: 呼ばれた時の FILES に渡す -----------------------------------------------
# 今の実装に渡るパスは絶対パス。相対パスは、今の実装のカレントディレクトリを基に絶対パスにする。


def _absolute(path: Path | str) -> Path:
    path = Path(path)
    return path if path.is_absolute() else FILES.cwd() / path


def read_bytes(path: Path) -> bytes:
    return FILES.read_bytes(_absolute(path))


def read_text(path: Path, *, errors: str = "strict") -> str:
    """UTF-8 の文字列。改行(`\\r\\n` と `\\r`)は `\\n` にそろえる(pathlib の read_text と同じ)。"""
    text = FILES.read_bytes(_absolute(path)).decode(errors=errors)  # bytes.decode の既定は UTF-8
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_from(path: Path, offset: int, *, limit: int | None = None) -> bytes:
    """offset から後ろ。limit を渡すと、そこから limit バイトまでしか読まない。"""
    return FILES.read_from(_absolute(path), offset, limit=limit)


def read_regular(path: Path, *, limit: int) -> bytes:
    return FILES.read_regular(_absolute(path), limit=limit)


def stat(path: Path, *, follow: bool = True) -> FileStat:
    return FILES.stat(_absolute(path), follow=follow)


def set_mtime(path: Path, mtime_ns: int) -> None:
    FILES.set_mtime(_absolute(path), mtime_ns)


def resolve(path: Path, *, strict: bool = False) -> Path:
    return FILES.resolve(_absolute(path), strict=strict)


def real_path(path: Path) -> Path:
    """リンクを解いたパス。リンクの輪でも例外を出さず、解けない所をそのまま繋ぐ(os.path.realpath)。"""
    return FILES.real_path(_absolute(path))


def write_atomic(
    path: Path,
    data: bytes,
    *,
    mode: int | None = None,
    durable: bool = False,
    new: bool = False,
) -> None:
    """置き換えて書く。new なら新しいファイルとしてだけ書き、同じ名前が有れば FileExistsError。"""
    FILES.write_atomic(_absolute(path), data, mode=mode, durable=durable, new=new)


def write_text_atomic(
    path: Path,
    text: str,
    *,
    mode: int | None = None,
    durable: bool = False,
    new: bool = False,
) -> None:
    # str.encode の既定は UTF-8
    FILES.write_atomic(_absolute(path), text.encode(), mode=mode, durable=durable, new=new)


def append(path: Path, data: bytes, *, durable: bool = False) -> int:
    return FILES.append(_absolute(path), data, durable=durable)


def kind(path: Path) -> Kind:
    return FILES.kind(_absolute(path))


def chmod(path: Path, mode: int) -> None:
    FILES.chmod(_absolute(path), mode)


def list_dir(path: Path) -> list[Path]:
    return FILES.list_dir(_absolute(path))


def scan_dir(path: Path) -> list[tuple[Path, Kind]]:
    """中の項目と種類(リンクはたどらない)を、名前の順に返す。"""
    return FILES.scan_dir(_absolute(path))


def make_dir(path: Path, *, exist_ok: bool = True) -> None:
    FILES.make_dir(_absolute(path), exist_ok=exist_ok)


def make_symlink(link: Path, target: Path) -> None:
    FILES.make_symlink(_absolute(link), target)


def cwd() -> Path:
    return FILES.cwd()


def remove(path: Path, *, missing_ok: bool = False) -> None:
    """ファイルかシンボリックリンクを消す。missing_ok なら、無くても何もしない(pathlib と同じ)。"""
    try:
        FILES.remove(_absolute(path))
    except FileNotFoundError:
        if not missing_ok:
            raise


def remove_empty_dir(path: Path) -> None:
    """空のフォルダを消す。中に物があれば OSError。"""
    FILES.remove_empty_dir(_absolute(path))


def remove_tree(path: Path, *, ignore_errors: bool = False) -> None:
    """フォルダを中身ごと消す。ignore_errors なら、消せない物を飛ばして、消せる物は全部消す。"""
    FILES.remove_tree(_absolute(path), ignore_errors=ignore_errors)


def rename(source: Path, target: Path) -> None:
    FILES.rename(_absolute(source), _absolute(target))


def copy_file(source: Path, target: Path) -> None:
    FILES.copy_file(_absolute(source), _absolute(target))


def copy_tree(source: Path, target: Path) -> None:
    FILES.copy_tree(_absolute(source), _absolute(target))


def make_temp_dir(prefix: str) -> Path:
    return FILES.make_temp_dir(prefix)


def make_temp_file(prefix: str, data: bytes, *, mode: int = 0o600) -> Path:
    return FILES.make_temp_file(prefix, data, mode=mode)


def lock(path: Path) -> AbstractContextManager[int | None]:
    return FILES.lock(_absolute(path))


def lock_polling(path: Path, wait: Callable[[], None]) -> AbstractContextManager[int | None]:
    return FILES.lock_polling(_absolute(path), wait)


def _stat_or_none(path: Path | str) -> FileStat | None:
    """リンクをたどった属性。無い(途中がファイル、リンクの輪、NUL を含む名前)なら None。"""
    try:
        return FILES.stat(_absolute(path))
    except ValueError:
        return None
    except OSError as error:
        if error.errno in _IGNORED:
            return None
        raise


def exists(path: Path) -> bool:
    """リンクをたどって有るか(pathlib の exists と同じ)。"""
    return _stat_or_none(path) is not None


def is_file(path: Path) -> bool:
    found = _stat_or_none(path)
    return found is not None and found.kind == "file"


def is_dir(path: Path) -> bool:
    found = _stat_or_none(path)
    return found is not None and found.kind == "dir"


def is_symlink(path: Path) -> bool:
    """リンクそのものか(たどらない)。途中がリンクの輪なら False(pathlib と同じ)。"""
    try:
        return FILES.kind(_absolute(path)) == "symlink"
    except ValueError:
        return False
    except OSError as error:
        if error.errno in _IGNORED:
            return False
        raise


def remove_temporaries(path: Path) -> None:
    """path の置き換えの途中で落ちて残った一時ファイル(`.名前.乱数.tmp`)を、消せるだけ消す。"""
    path = _absolute(path)
    prefix = f".{path.name}."
    try:
        entries = FILES.list_dir(path.parent)
    except OSError:
        return
    for entry in entries:
        if entry.name.startswith(prefix) and entry.name.endswith(".tmp"):
            # ほかの書き手が、ちょうど置き換え終えて無くなっていることもある
            with contextlib.suppress(OSError):
                FILES.remove(entry)


def walk(path: Path) -> list[Path]:
    """path の下の全部のパスを、名前の順に深さ優先で返す(pathlib の rglob("*") と同じく、
    リンクの先のディレクトリには入らず、読めないディレクトリの中は飛ばす)。path が無ければ空。"""
    found: list[Path] = []
    try:
        entries = FILES.scan_dir(_absolute(path))
    except OSError:
        return found
    for entry, kind in entries:
        found.append(entry)
        if kind == "dir":
            found.extend(walk(entry))
    return found
