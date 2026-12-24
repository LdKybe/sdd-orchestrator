"""記録の置き場。git の共有のフォルダの下に、記録 1 件を 1 ファイルで置く。

    areas/<area>/<鍵>/<番号>.json      記録
    usage/<スペック>.jsonl             起動の控え。1 行が 1 回

番号は、保存した時刻(ナノ秒)と乱数。名前の順が、古い順になる。
"""

import contextlib
import json
import re
import secrets
from collections.abc import Callable, Mapping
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


class Store:
    """1 つのリポジトリの置き場。"""

    def __init__(self, shared: Path, now: Callable[[], int]) -> None:
        self._folder = shared / RECORDS
        self._now = now

    def add(self, area: str, key: str, data: object) -> str:
        """1 件を保存し、番号を返す。書けなければ OSError。"""
        folder = self._records(area, key)
        saved = self._now()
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
        path = self._folder / "usage" / f"{spec}.jsonl"
        with contextlib.suppress(FileExistsError):
            files.write_atomic(path, b"", mode=OWNER_ONLY, new=True)
        line = json.dumps({"version": VERSION, **launch}, ensure_ascii=False)
        files.append(path, f"{line}\n".encode())

    def _records(self, area: str, key: str) -> Path:
        if not _AREA.fullmatch(area):
            raise ValueError(f"area に使えるのは、英小文字とハイフンだけです: {area}")
        if not _KEY.fullmatch(key):
            raise ValueError(f"key は、Parts.key が返す値です: {key}")
        return self._folder / "areas" / area / key


def saved_at(number: str) -> int:
    """番号の、保存した時刻(ナノ秒)。"""
    return int(number[:20])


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
