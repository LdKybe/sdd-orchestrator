"""スペックを進めている会話の規則。スペックごとに 1 つの会話を記録し、一覧に出す行を決める。

ファイルも本体も読まない。規則は Lean のモデル SpecHolders と同じ。
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import TypedDict

from kiro_spec.specs import SpecSummary, WorkInfo

# 名前の無い会話の題(本体の会話の一覧と同じ)
UNTITLED = "(無題)"


class Holder(TypedDict):
    """スペックを進めている会話の記録。"""

    session: str
    at: str  # 記録した時刻(UTC の ISO 8601)


Holders = Mapping[str, Holder]  # スペックの名前 → 記録
Chats = Mapping[str, bool]  # 今ある会話の id → 終了したか


class Located(TypedDict):
    """会話の作業フォルダから読んだスペック。"""

    session: str
    spec: SpecSummary
    worktree: bool  # 作業用フォルダから読んだなら真。本体のフォルダなら偽


def leader(holders: Holders, chats: Chats, spec: str) -> Holder | None:
    """スペックを進めている会話の記録。記録が無いか、記録の会話が消えていれば None。"""
    found = holders.get(spec)
    return found if found is not None and found["session"] in chats else None


def _live(chats: Chats, session: str) -> bool:
    """会話が今あって、終了していないか。"""
    return chats.get(session) is False


def take(
    holders: Holders, chats: Chats, marked: bool, spec: str, holder: Holder
) -> dict[str, Holder]:
    """会話がスペックを書いたあとの記録。`marked` は、書いた会話に統括の印があるか。

    進めている会話が無いか終了していれば記録する。終了していない別の会話が進めていれば、印のある
    会話だけが引き継ぐ。すでに自分が進めていれば変えない。
    """
    now = leader(holders, chats, spec)
    if now is not None and (
        now["session"] == holder["session"] or (_live(chats, now["session"]) and not marked)
    ):
        return dict(holders)
    return _replaced(holders, {spec: holder})


def _replaced(holders: Holders, new: Holders) -> dict[str, Holder]:
    """`new` のスペックの前の記録を除き、`new` を末尾に足した記録。"""
    return {**{spec: h for spec, h in holders.items() if spec not in new}, **new}


def led_by(holders: Holders, chats: Chats, session: str) -> list[str]:
    """会話が進めているスペックの名前。記録した順に並べる。"""
    return [
        spec
        for spec in holders
        if (now := leader(holders, chats, spec)) is not None and now["session"] == session
    ]


def adopt(owners: Holders, holders: Holders, chats: Chats) -> dict[str, Holder]:
    """仕事の記録の担当を、進めている会話の記録と合わせて 1 つにする。

    `owners` は、仕事の記録の、スペックごとの最後の担当。進めている会話は、合わせる前の決まりで
    決めた会話と同じになる。
    """
    leading = {
        spec: owner for spec, owner in owners.items() if _owner_leads(owner, holders, chats, spec)
    }
    return _replaced(holders, leading)


def _owner_leads(owner: Holder, holders: Holders, chats: Chats, spec: str) -> bool:
    """仕事の記録の担当がスペックを進めているか。

    担当の会話が今あり、ほかに進めている会話の記録が無いか、担当の会話が終了していなくて、記録が
    その会話より古くないとき。
    """
    if owner["session"] not in chats:
        return False
    now = leader(holders, chats, spec)
    if now is None:
        return True
    return _live(chats, owner["session"]) and _moment(now) <= _moment(owner)


def _moment(holder: Holder) -> datetime:
    return datetime.fromisoformat(holder["at"])


def list_rows(
    main: list[SpecSummary],
    tree: list[Located],
    holders: Holders,
    chats: Chats,
    titles: Mapping[str, str],
) -> list[SpecSummary]:
    """一覧の行。`main` は本体のスペック、`tree` は進めている会話の作業フォルダから読んだスペック。

    分割の印のあるスペック(本体か写しのどちらかに印がある名前)は、どの行にも出さない。進めている
    会話が終了していないスペックは、写しから読んだ作業中の行にし、本体の行は出さない。
    並びは更新の新しい順、同じ日時は名前の順。入力は書き換えない。
    """
    hidden = {spec["name"] for spec in [*main, *(item["spec"] for item in tree)] if spec["split"]}
    working = [item for item in tree if _works(holders, chats, item)]
    names = {item["spec"]["name"] for item in working}
    rows = [spec for spec in main if spec["name"] not in hidden | names]
    rows += [
        {**item["spec"], "work": _work(item, titles)}
        for item in working
        if item["spec"]["name"] not in hidden
    ]
    return sorted(rows, key=lambda row: (-row["updated_at"], row["name"]))


def _works(holders: Holders, chats: Chats, item: Located) -> bool:
    """写しのスペックが作業中か。その写しの会話が進めていて、終了していないときだけ。"""
    now = leader(holders, chats, item["spec"]["name"])
    return now is not None and now["session"] == item["session"] and _live(chats, item["session"])


def _work(item: Located, titles: Mapping[str, str]) -> WorkInfo:
    session = item["session"]
    title = titles.get(session) or UNTITLED
    return {"session": session, "title": title, "worktree": item["worktree"]}
