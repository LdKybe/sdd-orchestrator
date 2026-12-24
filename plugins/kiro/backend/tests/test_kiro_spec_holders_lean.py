"""スペックを進めている会話のモデル(SpecHolders)と、実装(kiro_spec/holders.py)の差分テスト。

モデルの実行ファイル(spec_holders_oracle)は状態を持たない。やり取りの形はモデルの Oracle.lean の
説明のとおり。同じ入力を両方に渡して比べる。

- `take`・`leader`・`led_by`・`adopt` → 同じ名前の関数。記録は並びの順も比べる。
- `old_leader` → 移し替えの前の決まり。実装からは消えたので、このファイルの old_leader と比べる。
  移し替えたあとの記録だけで決めた会話が、これと同じになることも見る。
- `rows` → `list_rows`。並びの順はモデルに無い(test_kiro_holders.py が確かめる)。

時刻は、モデルの整数を分とみなして ISO 8601 の文字列にする。同じ時刻の書き方(`Z` と `+00:00`)を
混ぜる。入力は、当てたい場合を先に選んでから組み立てるので、どの場合も毎回出る。Lean の無い場所
では、飛ばさずに失敗する(tests/lean_oracle.py)。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec import holders

from tests.lean_oracle import LeanOracle, session_oracle

lean = session_oracle("spec_holders", lean_dir=LEAN_DIR)

Row = dict[str, Any]
SPEC = "target"
SPECS = ["a", "b", SPEC]
ME = "me"
OTHER = "other"
SESSIONS = [ME, OTHER, "third", "gone"]
START = datetime(2026, 1, 1, tzinfo=UTC)
EXAMPLES = settings(max_examples=60, deadline=None)

times = st.integers(min_value=0, max_value=4)
flags = st.booleans()


# --- 入力 ---


@st.composite
def records(draw: st.DrawFn, fixed: dict[str, tuple[str, int]] | None = None) -> list[Row]:
    """スペックごとに 1 つの記録。`fixed` のスペックはその記録にし、ほかは任意。"""
    found = {
        spec: (draw(st.sampled_from(SESSIONS)), draw(times))
        for spec in draw(st.lists(st.sampled_from(SPECS), unique=True))
        if fixed is None or spec != SPEC
    }
    found |= fixed or {}
    return [
        {"spec": spec, "session": found[spec][0], "time": found[spec][1]}
        for spec in draw(st.permutations(sorted(found)))
    ]


@st.composite
def chat_lists(draw: st.DrawFn, fixed: dict[str, bool | None] | None = None) -> list[Row]:
    """今ある会話。`fixed` の値は終了したか、None は消えた会話。"""
    ended = {session: draw(st.sampled_from([True, False, None])) for session in SESSIONS[:3]}
    ended |= fixed or {}
    return [
        {"id": session, "ended": ended[session]}
        for session in draw(st.permutations(sorted(ended)))
        if ended[session] is not None
    ]


# --- 実装の側 ---


def moment(time: int) -> str:
    text = (START + timedelta(minutes=time)).isoformat(timespec="milliseconds")
    return text.replace("+00:00", "Z") if time % 2 else text


def to_holders(rows: list[Row]) -> dict[str, holders.Holder]:
    return {r["spec"]: {"session": r["session"], "at": moment(r["time"])} for r in rows}


def to_chats(rows: list[Row]) -> dict[str, bool]:
    return {r["id"]: r["ended"] for r in rows}


def to_row(spec: str, holder: holders.Holder) -> Row:
    time = (datetime.fromisoformat(holder["at"]) - START) // timedelta(minutes=1)
    return {"spec": spec, "session": holder["session"], "time": time}


def to_rows(found: dict[str, holders.Holder]) -> list[Row]:
    return [to_row(spec, holder) for spec, holder in found.items()]


def leader(rows: list[Row], chats: list[Row], spec: str) -> Row | None:
    found = holders.leader(to_holders(rows), to_chats(chats), spec)
    return to_row(spec, found) if found else None


def old_leader(owners: list[Row], rows: list[Row], chats: list[Row], spec: str) -> Row | None:
    """移し替えの前の決まり: 仕事の記録の担当と、進めている会話の記録の、新しい方。

    消えた会話は数えない。終了した担当は、ほかに進めている会話が無いときだけ数える。
    """
    ended = to_chats(chats)
    owner = next((o for o in owners if o["spec"] == spec and o["session"] in ended), None)
    holder = next((h for h in rows if h["spec"] == spec and h["session"] in ended), None)
    if owner is None or holder is None:
        return owner or holder
    return holder if ended[owner["session"]] or holder["time"] > owner["time"] else owner


# --- 記録 ---

NOW: dict[str, dict[str, tuple[str, int]]] = {
    "no record": {},
    "mine": {SPEC: (ME, 1)},
    "another": {SPEC: (OTHER, 1)},
}


@pytest.mark.parametrize("marked", [True, False])
@pytest.mark.parametrize("ended", [True, False, None])
@pytest.mark.parametrize("now", list(NOW))
@EXAMPLES
@given(data=st.data())
def test_take_matches_model(
    lean: LeanOracle, now: str, ended: bool | None, marked: bool, data: st.DataObject
) -> None:
    rows = data.draw(records(NOW[now]))
    chats = data.draw(chat_lists({OTHER: ended, ME: data.draw(flags)}))
    holder = {"spec": SPEC, "session": ME, "time": data.draw(times)}
    expected = lean.call("take", holders=rows, chats=chats, marked=marked, holder=holder)
    [(spec, new)] = to_holders([holder]).items()
    actual = holders.take(to_holders(rows), to_chats(chats), marked, spec, new)
    assert to_rows(actual) == expected["holders"]
    taken = now == "no record" or (now == "another" and (marked or ended is not False))
    kept = [*(r for r in rows if r["spec"] != SPEC), holder] if taken else rows
    assert expected["holders"] == kept


@settings(max_examples=300, deadline=None)
@given(rows=records(), chats=chat_lists(), session=st.sampled_from(SESSIONS))
def test_leader_and_led_by_match_model(
    lean: LeanOracle, rows: list[Row], chats: list[Row], session: str
) -> None:
    for spec in SPECS:
        expected = lean.call("leader", holders=rows, chats=chats, spec=spec)
        assert leader(rows, chats, spec) == expected["holder"]
    expected = lean.call("led_by", holders=rows, chats=chats, session=session)
    assert holders.led_by(to_holders(rows), to_chats(chats), session) == expected["specs"]


# --- 担当の移し替え ---


@pytest.mark.parametrize("newer", ["owner", "same", "chat"])
@pytest.mark.parametrize("chat", [True, False, None])
@pytest.mark.parametrize("owner", [True, False, None])
@EXAMPLES
@given(data=st.data())
def test_adopt_matches_model(
    lean: LeanOracle, owner: bool | None, chat: bool | None, newer: str, data: st.DataObject
) -> None:
    owners = data.draw(records({SPEC: (OTHER, 3 if newer == "owner" else 2)}))
    rows = data.draw(records({SPEC: (ME, 3 if newer == "chat" else 2)}))
    chats = data.draw(chat_lists({OTHER: owner, ME: chat}))
    world = {"owners": owners, "holders": rows, "chats": chats}
    adopted = holders.adopt(to_holders(owners), to_holders(rows), to_chats(chats))
    assert to_rows(adopted) == lean.call("adopt", **world)["holders"]
    for spec in SPECS:
        before = old_leader(owners, rows, chats, spec)
        assert before == lean.call("old_leader", **world, spec=spec)["holder"]
        assert leader(to_rows(adopted), chats, spec) == before


@EXAMPLES
@given(owners=records({SPEC: (OTHER, 1)}), chats=chat_lists({OTHER: False}))
def test_adopt_without_a_record_matches_model(
    lean: LeanOracle, owners: list[Row], chats: list[Row]
) -> None:
    adopted = holders.adopt(to_holders(owners), {}, to_chats(chats))
    expected = lean.call("adopt", owners=owners, holders=[], chats=chats)["holders"]
    assert to_rows(adopted) == expected
    assert {"spec": SPEC, "session": OTHER, "time": 1} in expected


# --- 一覧の行 ---


def summary(spec: Row) -> dict[str, Any]:
    """モデルのスペックを、実装の SpecSummary の形にする。"""
    return {
        "name": spec["name"],
        "phase": None,
        "approvals": None,
        "tasks": {"state": "none", "done": 0, "total": 0},
        "updated_at": float(spec["updated"]),
        "change_size": None,
        "split": spec["split"],
        "work": None,
    }


@st.composite
def spec_rows(draw: st.DrawFn, fixed: dict[str, Any] | None = None) -> list[Row]:
    names = draw(st.lists(st.sampled_from(["a", "b"]), unique=True))
    found = [{"name": name, "updated": draw(times), "split": draw(flags)} for name in names]
    found += [{"name": SPEC, "updated": draw(times), **fixed}] if fixed else []
    return list(draw(st.permutations(found)))


SPLITS = {"none": (False, False), "main": (True, False), "copy": (False, True)}
WORKERS: dict[str, tuple[dict[str, tuple[str, int]], bool | None]] = {
    "live": ({SPEC: (ME, 1)}, False),
    "ended": ({SPEC: (ME, 1)}, True),
    "gone": ({SPEC: (ME, 1)}, None),
    "another": ({SPEC: (OTHER, 1)}, False),
    "no record": ({}, False),
}


@pytest.mark.parametrize("split", list(SPLITS))
@pytest.mark.parametrize("worker", list(WORKERS))
@EXAMPLES
@given(data=st.data())
def test_rows_match_model(lean: LeanOracle, worker: str, split: str, data: st.DataObject) -> None:
    record, ended = WORKERS[worker]
    rows = data.draw(records(record))
    chats = data.draw(chat_lists({ME: ended}))
    main = data.draw(spec_rows({"split": SPLITS[split][0]}))
    mine = data.draw(spec_rows({"split": SPLITS[split][1]}))
    tree = [{"session": ME, "spec": spec} for spec in mine]
    tree += [{"session": OTHER, "spec": spec} for spec in data.draw(spec_rows())]
    expected = lean.call("rows", main=main, tree=tree, holders=rows, chats=chats)["rows"]
    actual = holders.list_rows(
        [summary(spec) for spec in main],  # type: ignore[misc]
        [{**item, "spec": summary(item["spec"]), "worktree": True} for item in tree],  # type: ignore[misc]
        to_holders(rows),
        to_chats(chats),
        {},
    )
    shown = [
        {
            "name": row["name"],
            "updated": int(row["updated_at"]),
            "session": row["work"]["session"] if row["work"] else None,
        }
        for row in actual
    ]
    key = lambda row: (row["name"], row["updated"], row["session"] or "")  # noqa: E731
    assert sorted(shown, key=key) == sorted(expected, key=key)
    sessions = [row["session"] for row in expected if row["name"] == SPEC]
    assert sessions == ([] if split != "none" else [ME] if worker == "live" else [None])
