"""同じ作業フォルダの、同じ検査の順番。"""

import contextlib
import fcntl
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kiro_spec import files

# ロックが空くのを待つ間の休み(秒)
_PAUSE = 0.2
_EMPTY = b""


class Clock(Protocol):
    """時計と休み。"""

    def now(self) -> int: ...  # いまの時刻(UTC の始まりからのナノ秒)
    def elapsed(self) -> float: ...  # かかった時間をはかるための秒。差だけに意味がある
    def sleep(self, seconds: float) -> None: ...


class Run(Protocol):
    """走っている検査 1 回。`end` を呼ぶまで、実行中を示すロックを持つ。"""

    @property
    def number(self) -> str: ...  # 実行番号
    @property
    def lock(self) -> int | None: ...  # 検査に引き継がせるファイル記述子
    def end(self) -> None: ...


class Gate(Protocol):
    """走らせるかどうかを決める間だけ持つロック。"""

    def running(self, key: str) -> list[str]: ...  # いま走っている同じ検査の、実行番号
    def begin(self, key: str) -> Run: ...


class Turns(Protocol):
    """同じ検査の順番。"""

    @property
    def place(self) -> str: ...  # 待ち始めの知らせに出す、ロックのフォルダの場所
    def deciding(self) -> AbstractContextManager[Gate]: ...
    def wait(self, runs: Sequence[str]) -> None: ...  # 実行番号の検査が全部終わるまで待つ


class _Held(Exception):
    """ほかの起動がロックを持っている。"""


def _refuse() -> None:
    raise _Held


def _create(path: Path) -> None:
    """ロックのファイルを作る。もうあれば、それを使う。置き換えると、別々のファイルのロックになる。"""
    with contextlib.suppress(FileExistsError):
        files.write_atomic(path, _EMPTY, new=True)


@dataclass(frozen=True)
class _File:
    """走っている検査 1 回の、ロックのファイル `run-<鍵>-<実行番号>.lock`。"""

    path: Path

    @property
    def key(self) -> str:
        return self.path.stem.split("-")[1]

    @property
    def number(self) -> str:
        return self.path.stem.split("-")[2]

    def held(self) -> bool:
        """ほかの起動か、その検査が、ロックを持っているか。"""
        try:
            with files.lock_polling(self.path, _refuse):
                return False
        except _Held:
            return True
        except FileNotFoundError:  # 見ている間に終わった
            return False

    def clear(self) -> bool:
        """強制終了で残った物なら消す。だれかがロックを持っていれば、消さずに False を返す。"""
        try:
            with files.lock_polling(self.path, _refuse):
                files.remove(self.path)
        except _Held:
            return False
        except FileNotFoundError:  # 見ている間に終わった
            return True
        return True


class _FileRun:
    """自分が走らせている検査。"""

    def __init__(self, path: Path) -> None:
        self.number = _File(path).number
        self._path = path
        self._holding = files.lock(path)
        self.lock = self._holding.__enter__()

    def end(self) -> None:
        try:
            files.remove(self._path)
        except OSError:  # 消せなくても、次の起動が消す
            pass
        if self.lock is not None:  # 検査が裏に残したプロセスも、同じロックを持っている
            fcntl.flock(self.lock, fcntl.LOCK_UN)
        self._holding.__exit__(None, None, None)


class FileTurns:
    """本物の順番。作業フォルダごとのフォルダに、ロックのファイルを置く。

    `gate.lock` は決める間だけ、`run-*.lock` は検査が走っている間だけ持つ。検査にも引き継がせる
    ので、kiro-check だけが強制終了しても、検査が終わるまで外れない。
    """

    def __init__(self, folder: Path, clock: Clock) -> None:
        self.place = str(folder)
        self._folder = folder
        self._clock = clock

    @contextmanager
    def deciding(self) -> Iterator["FileTurns"]:
        files.make_dir(self._folder)
        gate = self._folder / "gate.lock"
        _create(gate)
        with files.lock_polling(gate, self._pause):
            yield self

    def _pause(self) -> None:
        self._clock.sleep(_PAUSE)

    def _files(self) -> list[_File]:
        return [_File(path) for path in files.list_dir(self._folder) if path.match("run-*-*.lock")]

    def running(self, key: str) -> list[str]:
        """いま走っている同じ検査。強制終了で残ったファイルは、ここで消す。"""
        held = [file for file in self._files() if not file.clear()]
        return [file.number for file in held if file.key == key]

    def begin(self, key: str) -> _FileRun:
        path = self._folder / f"run-{key}-{uuid.uuid4().hex}.lock"
        _create(path)
        return _FileRun(path)

    def wait(self, runs: Sequence[str]) -> None:
        for file in self._files():
            while file.number in runs and file.held():
                self._pause()


class SystemClock:
    """本物の時計。"""

    now = staticmethod(time.time_ns)
    elapsed = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
