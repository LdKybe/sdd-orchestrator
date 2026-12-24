"""読み直しの記録(`.kiro/specs/<名前>/wording-review.json`)の更新と判定。

形はスペック spec-japanese-check の design.md の「設定と記録の形」。記録の読み書きは 1 つの保存先
(`RecordStore`)を通す。既定の保存先(`FileRecordStore`)はスペックのフォルダの JSON に書く。
記録に時刻は入れない(同じ入力から同じ記録ができる)。
"""

import json
from pathlib import Path
from typing import Protocol

from kiro_spec import files

RECORD_FILE = "wording-review.json"
VERSION = 1
BY_REVIEWER = "reviewer"
BY_SELF = "self"

# 書き手に向けた説明の文。試験は、記録のファイルの名前が入ることを確かめる。
CANNOT_OPEN = "{path} を読めません({error})。"
BAD_SHAPE = "{path} の形が違います(files がありません)。"
CANNOT_WRITE = "{path} に書けません({error})。"


class RecordError(Exception):
    """記録が読めない、または書けない。文面は書き手に向けた説明。"""


class RecordStore(Protocol):
    def read(self, folder: Path) -> dict: ...

    def write(self, folder: Path, record: dict) -> None: ...


class FileRecordStore:
    """スペックのフォルダの `wording-review.json` に読み書きする保存先。"""

    def read(self, folder: Path) -> dict:
        path = folder / RECORD_FILE
        try:
            text = files.read_text(path)
            data = json.loads(text)
        except FileNotFoundError:
            return empty()
        except (OSError, ValueError) as error:
            raise RecordError(CANNOT_OPEN.format(path=path, error=error)) from None
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            raise RecordError(BAD_SHAPE.format(path=path))
        return data

    def write(self, folder: Path, record: dict) -> None:
        text = (
            json.dumps(
                record,
                ensure_ascii=False,  # pragma: no mutate: None も偽で、False と同じ結果になる
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        try:
            files.write_text_atomic(folder / RECORD_FILE, text)
        except OSError as error:
            raise RecordError(CANNOT_WRITE.format(path=folder / RECORD_FILE, error=error)) from None


def empty() -> dict:
    return {"version": VERSION, "files": {}}


def entry(record: dict, key: str) -> dict:
    found = record.get("files", {}).get(key)
    return found if isinstance(found, dict) else {}


def mark_reviewed(record: dict, key: str, digest: str, findings: int, by: str) -> None:
    """読み直しの結果を書く。指摘が 0 なら今の中身を読み直し済みにし、あれば回数を 1 増やす。"""
    current = entry(record, key)
    updated = {
        "settled": current.get("settled"),
        "reviewed": digest,
        "findings": findings,
        "round": _round(current) + 1,
        "by": by,
    }
    if findings == 0:
        updated.update(settled=digest, round=0)
    record.setdefault("files", {})[key] = updated


def is_settled(record: dict, key: str, digest: str) -> bool:
    return entry(record, key).get("settled") == digest


def settle(record: dict, key: str, digest: str, max_reviews: int) -> bool:
    """指摘のあった読み直しが上限の回数に達し、そのあと中身が変わっていれば、読み直し済みにする。"""
    current = entry(record, key)
    if _round(current) < max_reviews or current.get("reviewed") in (None, digest):
        return False
    record["files"][key] = {**current, "settled": digest, "round": 0}
    return True


def _round(current: dict) -> int:
    value = current.get("round")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
