"""画面から書く `spec.json` の決まった欄(要件の承認、アーカイブの記録)と、書き込む先の確かめ。

書き込みは QA の記録(qa_store)と同じく、スペックのフォルダの錠を取り、同じフォルダの一時ファイル
から置き換える。エージェントは錠を取らずに書くので、置き換える直前に中身が変わっていれば、読み直して
やり直す。
"""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from kiro_spec import files, qa_store

SPEC_JSON = "spec.json"
# アーカイブした時刻を書く欄。kiro-baseline archive も同じ欄に書く
ARCHIVED_KEY = "archived_at"
# スキルが書く spec.json と同じ形(字下げ 2、日本語はそのまま)
_JSON = json.JSONEncoder(ensure_ascii=False, indent=2)


class Missing(Exception):
    """スペックが無い、名前の形が違う、外や別のスペックを指すリンク。"""


class KeepsChanging(Exception):
    """書こうとする間に、ほかの書き手が書き換え続けた。何も書いていない。"""


# 今の中身(読めない・対応表でなければ None)から、書く中身を決める。None なら書かない。
# 断るときは例外を送出する
Decide = Callable[[dict[str, object] | None], dict[str, object] | None]


def spec_folder(directory: Path, spec: str) -> Path:
    """書き込んでよいスペックのフォルダの、リンクを解いた絶対パス。外れたら Missing。

    解いた先は、作業フォルダの中の `.kiro/specs/<同じ名前>` そのものでなければならない
    (qa_store の directory と同じ)。
    """
    if not re.fullmatch(qa_store.SPEC_NAME, spec):
        raise Missing
    expected = files.resolve(directory) / qa_store.SPECS_DIR / spec
    try:
        target = files.resolve(expected)
    except (OSError, RuntimeError) as exc:  # リンクの輪
        raise Missing from exc
    if target != expected or not files.is_dir(target):
        raise Missing
    return target


def edit_spec_json(directory: Path, spec: str, decide: Decide) -> None:
    """spec.json を、decide の返した中身に置き換える。None か、今と同じ中身なら書かない。

    decide は錠の中で呼ぶ。読んでから置き換えるまでにほかの書き手が書いていれば、もう一度だけ
    やり直す(decide も呼び直す)。
    """
    folder = spec_folder(directory, spec)
    path = folder / SPEC_JSON
    if files.is_symlink(path):
        raise Missing
    with files.lock(folder):
        for _ in range(2):
            before = _read(path)
            data = _parse(before)
            after = decide(data)
            if after is None or after == data:
                return
            if _read(path) == before:
                text = _JSON.encode(after) + "\n"
                qa_store.replace_file(folder, SPEC_JSON, text)
                return
    raise KeepsChanging


def approved(data: dict[str, object], now: datetime) -> dict[str, object]:
    """要件を承認済みにした spec.json の中身。

    小さな変更は設計とタスクを持たないので、実装を始められる印も付ける(change-size.md)。
    """
    approvals = data["approvals"]
    assert isinstance(approvals, dict)
    after = {
        **data,
        "approvals": {
            **approvals,
            "requirements": {**approvals["requirements"], "approved": True},
        },
        "updated_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if data.get("change_size") == "small":
        after["ready_for_implementation"] = True
    return after


def archived(data: dict[str, object], now: datetime) -> dict[str, object]:
    """アーカイブ済みにした spec.json の中身。すでにアーカイブ済みなら、時刻も変えない。"""
    if data.get(ARCHIVED_KEY) is not None:
        return data
    return {**data, ARCHIVED_KEY: now.isoformat(timespec="seconds")}


def unarchived(data: dict[str, object] | None) -> dict[str, object] | None:
    """アーカイブの記録を消した spec.json の中身。"""
    return data and {key: value for key, value in data.items() if key != ARCHIVED_KEY}


def _read(path: Path) -> bytes | None:
    """今の中身。無い・読めないなら None(読み出しが「不明」とするのと同じ)。"""
    try:
        return files.read_bytes(path)
    except OSError:
        return None


def _parse(raw: bytes | None) -> dict[str, object] | None:
    try:
        data = None if raw is None else json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
