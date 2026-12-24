"""本体の保存データ(会話の一覧)の、読むだけの写し。

保存データは数 MB になり、書き込みの知らせはイベントループの上で届くので、ファイルが変わるまで前に
読んだ中身を使い回す。返す中身は書き換えない(書き換える処理は、本体の chats の関数を使う)。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

from app import files, store


class _Copy(NamedTuple):
    key: tuple[Path, int, int, int]  # 道筋、inode、更新時刻、大きさ
    data: dict[str, Any]


_copy: _Copy | None = None


def _load() -> dict[str, Any]:
    global _copy
    path = store.STORE
    try:
        found = files.stat(path)
    except OSError:
        return store.STORAGE.load()
    # 読む前の印を付けるので、読むあいだに替わっても、次に読み直す
    key = (path, found.inode, found.mtime_ns, found.size)
    copy = _copy
    if copy is None or copy.key != key:
        data = store.STORAGE.load()
        if not data["plain"]:
            # 読めなかったときも空が返る。覚えると、次に変わるまで会話が全部消えて見える
            return data
        copy = _copy = _Copy(key, data)
    return copy.data


def _refuse(data: dict[str, Any]) -> None:
    raise RuntimeError("保存データの写しは、読むだけにする")


# chats.get などに渡す、読むだけの口
VIEW = store.STORAGE._replace(load=_load, save=_refuse)
