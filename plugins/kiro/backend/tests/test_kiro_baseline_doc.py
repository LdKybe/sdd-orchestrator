"""正の要件・変更の要件・まとめの書類の切り出しと書き戻し。

spec-baseline の要件 1.2, 1.5, 2.2, 3.1。
"""

import json

import pytest
from kiro_spec.baseline_doc import (
    ChangeRecord,
    DocError,
    Entry,
    FeatureBaseline,
    MarkedRequirement,
    MarkScan,
    Removal,
    consistency_errors,
    empty_baseline,
    parse_baseline,
    parse_seed,
    parse_spec_changes,
    render_baseline_json,
    render_requirements,
    scan_marks,
    seed_sources,
)

BODY_1 = (
    "名前を付ける\n_From: old-spec 要件 1_\n\n**Objective:** 名前を付けたい。\n\n"
    "#### Acceptance Criteria\n1. 名前を付ける (brief)"
)
BODY_3 = "消す\n_From: new-spec 要件 2_\n\n#### Acceptance Criteria\n1. 消す (Q-01)"


def _baseline() -> FeatureBaseline:
    return FeatureBaseline(
        feature="agent-roles",
        revision=2,
        next_id=4,
        entries=(Entry(1, BODY_1), Entry(3, BODY_3)),
        changes=(
            ChangeRecord(1, "old-spec", ("older",), (1, 2), (), ()),
            ChangeRecord(2, "new-spec", (), (3,), (1,), (2,)),
        ),
    )


# --- 正の要件 ---------------------------------------------------------------------------------


def test_render_then_parse_returns_same_baseline() -> None:
    b = _baseline()
    text = render_requirements(b)
    again = parse_baseline("agent-roles", text, render_baseline_json(b))
    assert again == b


def test_render_shape() -> None:
    text = render_requirements(_baseline())
    lines = text.splitlines()
    assert lines[0] == "# agent-roles の要件"
    assert "## R-1: 名前を付ける" in lines
    assert "## R-3: 消す" in lines
    assert text.index("## R-1:") < text.index("## R-3:") < text.index("## 変えたスペック")
    assert "| 1 | old-spec | R-1, R-2 | — | — |" in lines
    assert "| 2 | new-spec | R-3 | R-1 | R-2 |" in lines
    assert text.endswith("\n")


def test_changes_table_is_not_parsed_as_entries() -> None:
    b = _baseline()
    text = render_requirements(b)
    # 表の中身を書き換えても切り出しは変わらない(表は記録から作る)
    tampered = text.replace("| 1 | old-spec |", "| 9 | other |")
    assert parse_baseline("agent-roles", tampered, render_baseline_json(b)).entries == b.entries


def test_baseline_json_shape() -> None:
    data = json.loads(render_baseline_json(_baseline()))
    assert data == {
        "feature": "agent-roles",
        "revision": 2,
        "next_id": 4,
        "changes": [
            {
                "revision": 1,
                "spec": "old-spec",
                "seeded_from": ["older"],
                "added": [1, 2],
                "replaced": [],
                "removed": [],
            },
            {
                "revision": 2,
                "spec": "new-spec",
                "seeded_from": [],
                "added": [3],
                "replaced": [1],
                "removed": [2],
            },
        ],
    }


def test_empty_baseline_and_roundtrip() -> None:
    e = empty_baseline("x")
    assert (e.revision, e.next_id, e.entries, e.changes) == (0, 1, (), ())
    assert parse_baseline("x", render_requirements(e), render_baseline_json(e)) == e


def test_body_with_empty_title_roundtrips() -> None:
    b = FeatureBaseline("x", 1, 2, (Entry(1, "\n本文"),), (ChangeRecord(1, "s", (), (1,), (), ()),))
    assert parse_baseline("x", render_requirements(b), render_baseline_json(b)) == b


def test_heading_without_number_is_refused_with_line() -> None:
    text = "# x の要件\n\n## R-1: a\n\n## R-: b\n"
    with pytest.raises(DocError) as e:
        parse_baseline("x", text, render_baseline_json(empty_baseline("x")))
    assert "5 行" in str(e.value)


def test_other_level2_heading_is_refused() -> None:
    text = "# x の要件\n\n## 何か\n"
    with pytest.raises(DocError):
        parse_baseline("x", text, render_baseline_json(empty_baseline("x")))


def test_same_number_twice_is_refused() -> None:
    text = "# x の要件\n\n## R-1: a\n\n## R-1: b\n"
    with pytest.raises(DocError) as e:
        parse_baseline("x", text, render_baseline_json(empty_baseline("x")))
    assert "R-1" in str(e.value)


@pytest.mark.parametrize(
    "data",
    [
        "{",
        "[]",
        '{"feature": "x", "revision": "1", "next_id": 1, "changes": []}',
        '{"feature": "x", "revision": 0, "next_id": 1}',
        '{"feature": "x", "revision": 0, "next_id": 1, "changes": [{"revision": 1}]}',
        '{"feature": "x", "revision": -1, "next_id": 1, "changes": []}',
    ],
    ids=[
        "unclosed",
        "list",
        "revision-string",
        "no-changes",
        "change-without-fields",
        "negative-revision",
    ],
)
def test_broken_baseline_json_is_refused(data: str) -> None:
    with pytest.raises(DocError):
        parse_baseline("x", "# x の要件\n", data)


# --- 変更の要件 -------------------------------------------------------------------------------

SPEC_REQS = """# Requirements Document

## Introduction
### Requirement 9: 前書きの見出しは要件ではない

## Requirements

### Requirement 1: 新しく足す
_Baseline: agent-roles new_
**Objective:** 足したい。

#### Acceptance Criteria
1. 足す (brief)

### Requirement 2: 書き換える
_Baseline: agent-roles R-3_
**Objective:** 書き換えたい。

#### Acceptance Criteria
1. 書き換える (Q-01)

### Requirement 3: 別の機能
_Baseline: unit-runtime new_
**Objective:** 別。

#### Acceptance Criteria
1. 別 (brief)

### Requirement 4: もう 1 つ足す
_Baseline: agent-roles new_
**Objective:** もう 1 つ。

## Baseline Removals
<!-- 消す要件 -->
- agent-roles R-5: 要件 2 に入った
- unit-runtime R-1: 使わない
"""


def test_spec_changes_split_by_feature_in_document_order() -> None:
    changes = parse_spec_changes("my-spec", SPEC_REQS)
    assert sorted(changes) == ["agent-roles", "unit-runtime"]
    ar = changes["agent-roles"]
    assert ar.added == (
        "新しく足す\n_From: my-spec 要件 1_\n**Objective:** 足したい。\n\n"
        "#### Acceptance Criteria\n1. 足す (brief)",
        "もう 1 つ足す\n_From: my-spec 要件 4_\n**Objective:** もう 1 つ。",
    )
    assert ar.replaced == (
        Entry(
            3,
            "書き換える\n_From: my-spec 要件 2_\n**Objective:** 書き換えたい。\n\n"
            "#### Acceptance Criteria\n1. 書き換える (Q-01)",
        ),
    )
    assert ar.removed == (5,)
    assert ar.touches == {3: ("要件 2",), 5: ("Baseline Removals",)}
    ur = changes["unit-runtime"]
    assert len(ur.added) == 1 and ur.replaced == () and ur.removed == (1,)


def test_mark_line_is_not_in_body() -> None:
    changes = parse_spec_changes("my-spec", SPEC_REQS)
    for c in changes.values():
        for body in (*c.added, *(e.body for e in c.replaced)):
            assert "_Baseline:" not in body


def test_double_touch_is_passed_through() -> None:
    text = """## Requirements

### Requirement 1: a
_Baseline: f R-1_

### Requirement 2: b
_Baseline: f R-1_

## Baseline Removals
- f R-1: 消す
"""
    c = parse_spec_changes("s", text)["f"]
    assert [e.id for e in c.replaced] == [1, 1]
    assert c.removed == (1,)
    assert c.touches == {1: ("要件 1", "要件 2", "Baseline Removals")}


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("## Requirements\n\n### Requirement 1: a\n_Baseline: f R-x_\n", "4 行"),
        ("## Requirements\n\n### Requirement 1: a\n_Baseline: F new_\n", "4 行"),
        (
            "## Requirements\n\n### Requirement 1: a\n_Baseline: f new_\n_Baseline: f R-1_\n",
            "要件 1",
        ),
        ("## Requirements\n\n### Requirement 1: a\n**Objective:** x\n", "要件 1"),
        (
            "## Requirements\n\n### Requirement 1: a\n**Objective:** x\n_Baseline: f new_\n",
            "要件 1",
        ),
        (
            "## Requirements\n\n### Requirement 1: a\n_Baseline: f new_\n\n"
            "## Baseline Removals\n- f R-2\n",
            "7 行",
        ),
    ],
    ids=[
        "bad-number",
        "upper-case-feature",
        "two-marks",
        "no-mark",
        "mark-after-objective",
        "bad-removal-line",
    ],
)
def test_broken_marks_are_refused_with_place(text: str, needle: str) -> None:
    with pytest.raises(DocError) as e:
        parse_spec_changes("s", text)
    assert needle in str(e.value)


def test_scan_marks_reports_all_problems() -> None:
    text = "## Requirements\n\n### Requirement 1: a\n\n### Requirement 2: b\n_Baseline: f bad_\n"
    scan = scan_marks(text)
    assert len(scan.errors) == 2
    assert [r.number for r in scan.requirements] == [1, 2]


# --- まとめの書類 -----------------------------------------------------------------------------

SEED = """# agent-roles のまとめ

### Requirement 1: 名前を付ける
_From: old-spec 要件 1_

**Objective:** 名前。

### Requirement 2: 並べる
_From: other-spec 要件 3_
1. 並べる (brief)
"""


def test_seed_blocks_keep_their_from_lines() -> None:
    bodies = parse_seed("my-spec", "agent-roles", SEED)
    assert bodies == (
        "名前を付ける\n_From: old-spec 要件 1_\n\n**Objective:** 名前。",
        "並べる\n_From: other-spec 要件 3_\n1. 並べる (brief)",
    )
    assert seed_sources(bodies) == ("old-spec", "other-spec")


def test_seed_block_without_from_is_refused() -> None:
    with pytest.raises(DocError) as e:
        parse_seed("my-spec", "agent-roles", "### Requirement 1: a\n本文\n")
    assert "_From:" in str(e.value)


def test_seed_ignores_text_outside_requirements() -> None:
    """要件でない見出しは塊を閉じ、その下の文はどの塊にも入れない。"""
    seed = (
        "前書き\n### Requirement 1: a\n_From: old 要件 1_\n\n## 覚え書き\n拾わない\n"
        "### 補足\n拾わない\n### Requirement 2: b\n_From: old 要件 2_\n"
    )
    assert parse_seed("s", "f", seed) == ("a\n_From: old 要件 1_", "b\n_From: old 要件 2_")


def test_seed_refusal_names_file_and_line() -> None:
    with pytest.raises(DocError) as e:
        parse_seed("my-spec", "agent-roles", "# 題\n\n### Requirement 4: a\n本文\n")
    assert str(e.value) == (
        ".kiro/specs/my-spec/baseline-seed/agent-roles.md: 3 行: 要件 4 に "
        "`_From: <前のスペック> 要件 <番号>_` の行がありません"
    )


# --- 断る文と書く物の全体 --------------------------------------------------------------------


def test_render_whole_documents() -> None:
    b = FeatureBaseline(
        "x", 1, 2, (Entry(1, "題\n本文"),), (ChangeRecord(1, "s", ("前",), (1,), (), ()),)
    )
    assert render_requirements(b) == (
        "# x の要件\n\n"
        "<!-- kiro-baseline: この文書は kiro-baseline が書きます。"
        "手で直さず、スペックの要件で変えてください。 -->\n\n"
        "## R-1: 題\n本文\n\n"
        "## 変えたスペック\n\n"
        "| 回数 | スペック | 足した | 書き換えた | 消した |\n"
        "|---|---|---|---|---|\n"
        "| 1 | s | R-1 | — | — |\n"
    )
    assert (
        render_baseline_json(b)
        == """{
  "feature": "x",
  "revision": 1,
  "next_id": 2,
  "changes": [
    {
      "revision": 1,
      "spec": "s",
      "seeded_from": [
        "前"
      ],
      "added": [
        1
      ],
      "replaced": [],
      "removed": []
    }
  ]
}
"""
    )


EMPTY_RECORD = render_baseline_json(empty_baseline("x"))


def test_changes_heading_may_have_trailing_spaces() -> None:
    text = "## R-1: a\n\n## 変えたスペック  \n\n## 表の下は読まない\n"
    assert parse_baseline("x", text, EMPTY_RECORD).entries == (Entry(1, "a"),)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "# x\n\n## 何か\n",
            "requirements.md: 3 行: 正の要件の見出しは `## R-<番号>: <題>` の形に"
            "してください: ## 何か",
        ),
        (
            "## R-1: a\n\n## R-2: b\n## R-1: c\n",
            "requirements.md: 4 行: R-1 が 2 つあります(1 行と 4 行)",
        ),
    ],
    ids=["other-heading", "same-number"],
)
def test_broken_requirements_message(text: str, message: str) -> None:
    with pytest.raises(DocError) as e:
        parse_baseline("x", text, EMPTY_RECORD)
    assert str(e.value) == message


def _record(**over: object) -> str:
    return json.dumps({"revision": 1, "next_id": 2, "changes": [], **over})


def _change(**over: object) -> str:
    """2 番目の回だけ over で崩した記録。"""
    good = {
        "revision": 1,
        "spec": "s",
        "seeded_from": ["old"],
        "added": [1],
        "replaced": [],
        "removed": [],
    }
    return _record(changes=[good, {**good, **over}])


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (
            "{",
            "JSON として読めません: Expecting property name enclosed in double quotes: "
            "line 1 column 2 (char 1)",
        ),
        ("[]", "オブジェクトにしてください"),
        ("{}", "revision がありません"),
        ('{"revision": 1}', "next_id がありません"),
        ('{"revision": 1, "next_id": 2}', "changes がありません"),
        (_record(revision="1"), "revision は 0 以上の整数にしてください"),
        (_record(next_id=-1), "next_id は 0 以上の整数にしてください"),
        (_record(changes={}), "changes は並びにしてください"),
        (_record(changes=["x"]), "changes の 1 番目 はオブジェクトにしてください"),
        (
            _record(changes=[{"revision": 1, "spec": "s", "added": [], "replaced": []}]),
            "changes の 1 番目 に seeded_from, removed がありません",
        ),
        (_change(spec=3), "changes の 2 番目 の spec は文字列にしてください"),
        (_change(revision=True), "changes の 2 番目 の revision は 0 以上の整数にしてください"),
        (
            _change(seeded_from="old"),
            "changes の 2 番目 の seeded_from は文字列の並びにしてください",
        ),
        (_change(seeded_from=[1]), "changes の 2 番目 の seeded_from は文字列の並びにしてください"),
        (_change(added=1), "changes の 2 番目 の added は整数の並びにしてください"),
        (_change(added=["1"]), "changes の 2 番目 の added は 0 以上の整数にしてください"),
        (_change(replaced=1), "changes の 2 番目 の replaced は整数の並びにしてください"),
        (_change(replaced=[-1]), "changes の 2 番目 の replaced は 0 以上の整数にしてください"),
        (_change(removed=1), "changes の 2 番目 の removed は整数の並びにしてください"),
        (_change(removed=[None]), "changes の 2 番目 の removed は 0 以上の整数にしてください"),
    ],
)
def test_broken_record_message(data: str, message: str) -> None:
    with pytest.raises(DocError) as e:
        parse_baseline("x", "", data)
    assert str(e.value) == f"baseline.json: {message}"


def test_consistency_errors() -> None:
    entries = (Entry(1, "a"), Entry(3, "b"), Entry(5, "c"))
    assert consistency_errors(FeatureBaseline("x", 2, 3, entries, ())) == [
        "R-3 が next_id (3) より小さくありません",
        "R-5 が next_id (3) より小さくありません",
        "revision (2) が changes の数 (0) と違います",
    ]


# 印と消す要件の誤りを全部入れた文書
BROKEN_REQS = """# 題
### Requirement 9: 要件の節の外

## Requirements
節の前書き

### Requirement 1: 印なし
本文

### Requirement 2: 印が 2 つ
_Baseline: f new_
_Baseline: f R-1_

### Requirement 3: 形の違う印
_Baseline: f bad_

### Requirement 4: 離れた印
本文
_Baseline: f R-2_

### 補足
どの要件にも入れない
_Baseline: f new_

### Requirement 5: 良い印

_Baseline: f R-6_
本文

## 間の節
- 拾わない

## Baseline Removals \n
<!-- 1 行のコメント -->
- f R-7: 不要 -->
<!-- 閉じていない
- f R-8

- g R-9: 不要
"""


@pytest.mark.parametrize("file", ["requirements.md", None])
def test_scan_marks_whole_result(file: str | None) -> None:
    """誤りがあっても最後まで読み、要件・消す要件・誤りを文書の順に返す。"""
    errors = (
        "7 行: 要件 1 に `_Baseline:` の印がありません",
        "10 行: 要件 2 に印が 2 つあります(11 行、12 行)",
        "15 行: 印は `_Baseline: <機能> new_` か `_Baseline: <機能> R-<番号>_` の形に"
        "してください: _Baseline: f bad_",
        "19 行: 要件 4 の印は見出しの次の行に書いてください",
        "37 行: 消す要件は `- <機能> R-<番号>: <理由>` の形にしてください: <!-- 閉じていない",
        "38 行: 消す要件は `- <機能> R-<番号>: <理由>` の形にしてください: - f R-8",
    )
    place = f"{file}: " if file else ""
    scan = scan_marks(BROKEN_REQS) if file else scan_marks(BROKEN_REQS, None)
    assert scan == MarkScan(
        requirements=(
            MarkedRequirement(1, 7, "印なし\n本文", None),
            MarkedRequirement(2, 10, "印が 2 つ", None),
            MarkedRequirement(3, 14, "形の違う印", None),
            MarkedRequirement(4, 17, "離れた印\n本文", None),
            MarkedRequirement(5, 25, "良い印\n\n本文", ("f", 6)),
        ),
        removals=(Removal("f", 7, 36), Removal("g", 9, 40)),
        errors=tuple(place + e for e in errors),
    )


def test_spec_changes_refusal_lists_all_problems() -> None:
    text = "## Requirements\n### Requirement 1: a\n### Requirement 2: b\n"
    with pytest.raises(DocError) as e:
        parse_spec_changes("s", text)
    assert str(e.value) == (
        "requirements.md: 2 行: 要件 1 に `_Baseline:` の印がありません\n"
        "requirements.md: 3 行: 要件 2 に `_Baseline:` の印がありません"
    )


def test_seed_text_outside_the_blocks_is_left_out() -> None:
    seed = "## 経緯\n前の話\n\n" + SEED + "\n## 補足\n後の話\n\n## 終わり\n"
    assert parse_seed("my-spec", "agent-roles", seed) == parse_seed("my-spec", "agent-roles", SEED)
