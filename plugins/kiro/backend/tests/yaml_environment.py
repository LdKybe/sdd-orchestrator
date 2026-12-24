"""`ruamel` の無い環境を、テストのプロセスの中に作る。

本物の `ruamel` は、偽物の uv がインストールした場所が `sys.path` に入ったときだけ読み込める。
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from kiro_spec import files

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
    def lock(path: Path) -> Iterator[int]:
        yield number

    monkeypatch.setattr(files.FILES, "lock", lock)
