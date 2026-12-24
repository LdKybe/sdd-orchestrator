"""kiro_spec/holders.py: 一覧の行の中身と並び。

どのスペックを作業中にするかの条件と、記録の引き継ぎは、モデルとの差分テスト
(test_kiro_spec_holders_lean.py)と、記録を通した試験(test_kiro_spec_holders.py)が確かめる。
"""

from __future__ import annotations

from copy import deepcopy

from kiro_spec import holders

AT = "2026-12-17T00:00:00.000Z"


def spec(name: str, updated: float = 1.0) -> dict:
    return {
        "name": name,
        "phase": None,
        "approvals": None,
        "tasks": {"state": "none", "done": 0, "total": 0},
        "updated_at": updated,
        "change_size": None,
        "split": False,
        "work": None,
    }


def test_rows_are_newest_first_then_by_name() -> None:
    main = [spec("a", 1.0), spec("c", 2.0), spec("b", 2.0)]
    tree = [{"session": "s1", "spec": spec("n", 3.0), "worktree": True}]
    record = {"n": {"session": "s1", "at": AT}}
    rows = holders.list_rows(main, tree, record, {"s1": False}, {"s1": "題"})
    assert [row["name"] for row in rows] == ["n", "b", "c", "a"]


def test_a_work_row_has_the_title_and_where_it_was_read() -> None:
    main = [spec("a"), spec("b")]
    tree = [
        {"session": "s1", "spec": spec("a", 5.0), "worktree": True},
        {"session": "s2", "spec": spec("b", 4.0), "worktree": False},
    ]
    record = {"a": {"session": "s1", "at": AT}, "b": {"session": "s2", "at": AT}}
    given = deepcopy((main, tree, record))
    rows = holders.list_rows(main, tree, record, {"s1": False, "s2": False}, {"s1": "カート"})
    assert [(row["updated_at"], row["work"]) for row in rows] == [
        (5.0, {"session": "s1", "title": "カート", "worktree": True}),
        (4.0, {"session": "s2", "title": "(無題)", "worktree": False}),
    ]
    assert (main, tree, record) == given  # 入力は変えない
