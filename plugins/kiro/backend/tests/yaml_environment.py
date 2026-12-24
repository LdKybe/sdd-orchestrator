"""`ruamel` の無い環境を、テストのプロセスの中に作る。

本物の `ruamel` は、偽物の uv がインストールした場所が `sys.path` に入ったときだけ読み込める。
"""

import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from kiro_spec import files, yaml_packages

INSTALLED = "installed"  # 偽物の uv が、インストール先に置くファイル


class Finder:
    """`ruamel` を、偽物の uv がインストールした場所が `sys.path` にあるときだけ見つける。"""

    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] not in ("ruamel", "_ruamel_yaml"):
            return None
        if any(files.is_file(Path(entry) / INSTALLED) for entry in sys.path):
            return None  # この先は、本物の探し方に任せる
        raise ModuleNotFoundError(f"No module named {name!r}", name=name)


def loaded() -> list[str]:
    """`ruamel` と、それを使うモジュールの、読み込み済みの名前。"""
    return [
        name
        for name in sys.modules
        if name in ("ruamel", "_ruamel_yaml", "kiro_spec.yaml_engine") or name.startswith("ruamel.")
    ]


@contextmanager
def without_ruamel() -> Iterator[None]:
    """`ruamel` を読み込めない環境にし、終わったら元に戻す。"""
    path, finders = list(sys.path), list(sys.meta_path)
    originals = {name: sys.modules.pop(name) for name in loaded()}
    sys.meta_path.insert(0, Finder())
    try:
        yield
    finally:
        sys.path[:], sys.meta_path[:] = path, finders
        for name in loaded():
            del sys.modules[name]
        sys.modules.update(originals)


def install(target: Path) -> None:
    """偽物の uv のインストール。"""
    files.make_dir(target)
    files.write_text_atomic(target / INSTALLED, "")


def hold_locks_as(monkeypatch: pytest.MonkeyPatch, number: int) -> None:
    """ロックを、本物と同じに、開いたファイルの番号を渡す物にする(インメモリの実装は渡さない)。"""

    @contextmanager
    def lock_polling(path: Path, wait: Callable[[], None]) -> Iterator[int]:
        yield number

    monkeypatch.setattr(files.FILES, "lock_polling", lock_polling)


class MemoryLocks:
    """インメモリの `lock_polling`。

    `busy` は、ほかのプロセスがロックを持っているように見せる回数。
    """

    def __init__(self) -> None:
        self.busy: float = 0
        self._locks: dict[Path, threading.Lock] = {}

    @contextmanager
    def __call__(self, path: Path, wait: Callable[[], None]) -> Iterator[None]:
        while self.busy > 0:
            self.busy -= 1
            wait()
        lock = self._locks.setdefault(path, threading.Lock())
        while not lock.acquire(blocking=False):
            wait()
        try:
            yield
        finally:
            lock.release()


class Clock:
    """ロックを待つ時計。休むと、待たずに時刻だけが進む。"""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []
        monkeypatch.setattr(yaml_packages, "clock", lambda: self.now)
        monkeypatch.setattr(yaml_packages, "sleep", self.sleep)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now = round(self.now + seconds, 3)  # 足し算の誤差を残さない


def signal_when_waiting(monkeypatch: pytest.MonkeyPatch, go: threading.Event) -> threading.Event:
    """ロックを待ち始めたら立つ合図。休みは、`go` が立つまで続く。"""
    waiting = threading.Event()

    def sleep(seconds: float) -> None:
        waiting.set()
        assert go.wait(10)

    monkeypatch.setattr(yaml_packages, "sleep", sleep)
    return waiting
