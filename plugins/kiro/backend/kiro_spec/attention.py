"""利用者の操作を待つスペックの決まり: 待ちの判定、操作を受けるか、件数、スペックの一覧と
QA の並び、通知、会話の QA のボタンが開く QA の並び。

ファイルも時刻も読まない純粋な関数だけを置く。規則は Lean のモデル SpecAttention と同じ
(tests/test_kiro_attention_lean.py)。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypedDict


class SpecState(TypedDict):
    """スペック 1 つの、待ちに関わる状態。"""

    name: str
    # QA が最後に更新された時刻(unix 秒)。QA が無ければ 0
    qa_updated: float
    has_qa: bool
    # 要件が書かれているか(spec.json が読めなければ偽)
    written: bool
    # 要件の本文の版
    rev: str
    approved: bool
    # 対処の済んでいない修正の依頼があるか
    open_revision: bool
    # 未回答の質問の番号
    unanswered: list[str]
    archived: bool


class Waits(TypedDict):
    """利用者の操作を待っている物。端末に通知した待ちの覚えにも同じ形を使う。"""

    approval: bool
    # 利用者の回答を待つ質問の番号
    questions: list[str]


class PanelQa(TypedDict):
    """会話の QA のボタンから開ける QA 1 つ。"""

    name: str
    # 未回答の質問の数
    unanswered: int
    # その会話がスペックを進めているか
    own: bool
    # QA が最後に更新された時刻
    revision: int


def waits(state: SpecState) -> Waits:
    """今の待ち。

    承認待ちは、要件が書かれていて未承認で、対処の済んでいない修正の依頼が無いとき。アーカイブ済みの
    スペックは、どちらの待ちにもならない。
    """
    if state["archived"]:
        return {"approval": False, "questions": []}
    approval = state["written"] and not state["approved"] and not state["open_revision"]
    return {"approval": approval, "questions": list(state["unanswered"])}


def accepts(state: SpecState, rev: str) -> bool:
    """版 rev を読んだ利用者の承認と修正の依頼を受けるか。承認待ちで、版が今と同じときだけ。"""
    return waits(state)["approval"] and rev == state["rev"]


def count(found: Sequence[Waits]) -> tuple[int, int]:
    """(承認待ちのスペックの数, 未回答の質問の数の合計)。"""
    return (
        sum(waiting["approval"] for waiting in found),
        sum(len(waiting["questions"]) for waiting in found),
    )


def list_order(waiting: Waits, updated: float) -> tuple[bool, float]:
    """スペックの一覧で並べるときの鍵。updated は書類が最後に更新された時刻。

    承認待ちか回答待ちの物を先に、同じ組の中は更新の新しい順。どちらも同じなら、渡された順のまま。
    """
    return (not (waiting["approval"] or waiting["questions"]), -updated)


def qa_list(states: Sequence[SpecState]) -> list[SpecState]:
    """QA の一覧に出すスペックを、出す順に返す。

    QA があってアーカイブ済みでない物を、回答待ちを先に、同じ組の中は更新の新しい順に並べる。
    どちらも同じなら、渡された順のまま。
    """
    shown = [state for state in states if state["has_qa"] and not state["archived"]]
    return sorted(shown, key=lambda state: (not waits(state)["questions"], -state["qa_updated"]))


def new_notices(seen: Waits, state: SpecState) -> tuple[bool, bool]:
    """通知を出すか(承認待ち, 回答待ち)。seen は前に通知した待ちの覚え。

    前に通知した待ちは繰り返さない。すでに回答待ちでも、質問が増えていれば回答待ちを通知する。
    """
    now = waits(state)
    return (
        now["approval"] and not seen["approval"],
        any(question not in seen["questions"] for question in now["questions"]),
    )


def settle(seen: Waits, state: SpecState) -> Waits:
    """利用者が画面で操作したあとの覚え。

    済んだ待ちだけを外す。まだ通知していない待ちは足さない(足すと、その通知が失われる)。
    """
    now = waits(state)
    return {
        "approval": seen["approval"] and now["approval"],
        "questions": [question for question in seen["questions"] if question in now["questions"]],
    }


def panel_order[P: PanelQa](panels: Sequence[P]) -> list[P]:
    """会話の QA のボタンから開く QA の候補の並び。ボタンは先頭の物を開く。

    未回答のある物、その会話が進めている物、更新の新しい物の順。どれも同じなら、渡された順のまま。
    """
    return sorted(panels, key=lambda p: (p["unanswered"] == 0, not p["own"], -p["revision"]))
