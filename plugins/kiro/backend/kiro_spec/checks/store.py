"""記録の置き場。git の共有のフォルダの下に、記録 1 件を 1 ファイルで置く。

    areas/<area>/<鍵>/<番号>.json      記録
    usage/<スペック>.jsonl             起動の控え。1 行が 1 回

番号は、保存した時刻(ナノ秒)と乱数。名前の順が、古い順になる。
"""

import contextlib
import json
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kiro_spec import files
from kiro_spec.checks.rules import digest

# 置き場。git の共有のフォルダからの相対
RECORDS = "kiro/records"
VERSION = 1
# 出力に秘密が混じることがあるので、持ち主だけが読める
OWNER_ONLY = 0o600
_AREA = re.compile(r"[a-z-]+")
_KEY = re.compile(r"[0-9a-f]{64}")
_SUFFIX = ".json"


@dataclass(frozen=True)
class Stored:
    """記録 1 件。番号と、使う側の中身。"""

    number: str
    data: Mapping[str, Any]


@dataclass(frozen=True)
class Launch:
    """起動の控え 1 行。`by` は記録を作った役、`started_at` と `seconds` はその検査の物。"""

    time: int
    role: str
    check: str
    ran: bool
    by: str
    started_at: str
    seconds: float
    code: int
    record: str | None
    usable: bool


# 控えの 1 行の、キーと値の型
_LAUNCH: Mapping[str, tuple[type, ...]] = {
    "time": (int,),
    "role": (str,),
    "check": (str,),
    "ran": (bool,),
    "by": (str,),
    "started_at": (str,),
    "seconds": (int, float),
    "code": (int,),
    "record": (str, type(None)),
    "usable": (bool,),
}


class Store:
    """1 つのリポジトリの置き場。"""

    def __init__(self, shared: Path) -> None:
        self._folder = shared / RECORDS

    def add(self, area: str, key: str, data: object, now: int) -> str:
        """いまの時刻 now(ナノ秒)の 1 件を保存し、番号を返す。書けなければ OSError。"""
        folder = self._records(area, key)
        saved = now
        numbers = _numbers(folder)
        if numbers:  # 時計が戻っても、前の記録より新しい名前にする
            saved = max(saved, saved_at(numbers[-1]) + 1)
        number = f"{saved:020}-{secrets.token_hex(4)}"
        record = {
            "version": VERSION,
            "area": area,
            "key": key,
            "digest": digest(data),
            "data": data,
        }
        text = json.dumps(record)
        files.write_text_atomic(folder / f"{number}{_SUFFIX}", text, mode=OWNER_ONLY)
        return number

    def find(self, area: str, key: str) -> list[Stored]:
        """その鍵の記録。古い順。読めない物と、決まった形になっていない物は入れない。"""
        folder = self._records(area, key)
        found = []
        for number in _numbers(folder):
            data = _read(folder / f"{number}{_SUFFIX}", area, key)
            if data is not None:
                found.append(Stored(number, data))
        return found

    def note(self, spec: str, launch: Mapping[str, Any]) -> None:
        """スペックの起動の控えに 1 行を足す。書けなければ OSError。"""
        path = self._usage(spec)
        with contextlib.suppress(FileExistsError):
            files.write_atomic(path, b"", mode=OWNER_ONLY, new=True)
        line = json.dumps({"version": VERSION, **launch})
        files.append(path, f"{line}\n".encode())

    def launches(self, spec: str) -> list[Launch]:
        """スペックの起動の控え。始めた順。読めなければ OSError。"""
        path = self._usage(spec)
        return _launches(path) if files.exists(path) else []

    def prune(self, before: int) -> tuple[int, int]:
        """before(ナノ秒)より前の、記録と起動の控えを消し、それぞれの件数を返す。

        控えは、最後の起動が前の物を消す。形の分からないファイルは残す。消せなければ OSError。
        """
        records = 0
        for area in _folders(self._folder / "areas"):
            for folder in _folders(area):
                old = [number for number in _numbers(folder) if saved_at(number) < before]
                for number in old:
                    _remove(folder / f"{number}{_SUFFIX}")
                records += len(old)
                with contextlib.suppress(OSError):  # まだ記録がある
                    files.remove_empty_dir(folder)
        notes = 0
        for path in _paths(self._folder / "usage"):
            launches = _launches(path)
            if launches and launches[-1].time < before:
                _remove(path)
                notes += 1
        return records, notes

    def _usage(self, spec: str) -> Path:
        return self._folder / "usage" / f"{spec}.jsonl"

    def _records(self, area: str, key: str) -> Path:
        if not _AREA.fullmatch(area):
            raise ValueError(f"area に使えるのは、英小文字とハイフンだけです: {area}")
        if not _KEY.fullmatch(key):
            raise ValueError(f"key は、Parts.key が返す値です: {key}")
        return self._folder / "areas" / area / key


def saved_at(number: str) -> int:
    """番号の、保存した時刻(ナノ秒)。"""
    return int(number[:20])


def _remove(path: Path) -> None:
    try:
        files.remove(path)
    except FileNotFoundError:  # 同じときに、ほかの起動が消した
        pass


def _paths(folder: Path) -> list[Path]:
    return files.list_dir(folder) if files.is_dir(folder) else []


def _folders(folder: Path) -> list[Path]:
    return [path for path in _paths(folder) if files.is_dir(path)]


def _launches(path: Path) -> list[Launch]:
    """控えのファイルの中身。始めた順。"""
    found = [_launch(line) for line in files.read_bytes(path).splitlines()]
    return sorted((one for one in found if one is not None), key=lambda one: one.time)


def _launch(line: bytes) -> Launch | None:
    """控えの 1 行。書きかけの行と、知らない形の行は None。"""
    try:
        written = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(written, dict) or written.get("version") != VERSION:
        return None
    values = {key: written.get(key) for key in _LAUNCH}
    if not all(isinstance(value, _LAUNCH[key]) for key, value in values.items()):
        return None
    return Launch(**values)


def _numbers(folder: Path) -> list[str]:
    try:
        paths = files.list_dir(folder)
    except OSError:
        return []
    return [path.stem for path in paths if re.fullmatch(r"\d{20}-[0-9a-f]{8}\.json", path.name)]


def _read(path: Path, area: str, key: str) -> Mapping[str, Any] | None:
    try:
        record = json.loads(files.read_bytes(path))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict) or type(record.get("version")) is not int:
        return None
    data = record.get("data")
    expected = {
        "version": VERSION,
        "area": area,
        "key": key,
        "digest": digest(data),
        "data": data,
    }
    return data if record == expected and isinstance(data, dict) else None
