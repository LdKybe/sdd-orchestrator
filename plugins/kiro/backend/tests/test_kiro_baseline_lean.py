"""正の要件への反映の差分テスト(spec-baseline の要件 2.3〜2.5、3.1)。

Lean のモデル(lean/Models/BaselineReflect)と実装の決まりの関数に、Hypothesis で作った同じ入力を
流して比べる。実装の側は、反映の道具が使う決まりの関数を直に呼ぶ(ファイルの保存も git も通さない):
変更の要件の文書を `baseline_doc.parse_spec_changes` で読み、今の正の要件は書類の形
(`render_requirements`・`render_baseline_json`)から `parse_baseline` で読み戻し、
`baseline.plan_feature`(反映の見込み)と `baseline.reflection`(その結果)に当てる。反映できたら
あとの正の要件を書類の形に書いて読み戻した物を、断ったら断り方と理由の文を、モデルの結果と比べる。

モデルの仮定(lean/Models/BaselineReflect/README.md)に合わせ、作る正の要件は文書に書ける物
(整っていて、本文は 1 行の題と見出しを含まない数行)だけにする。差分も変更の要件の文書に書ける
物だけにする(その機能を 1 つも触らない差分は、文書では「その機能への差分が無い」になり、
反映しない)。モデルに渡す本文は、実装が変更の要件から作る本文(題の次の行に
`_From: <スペック> 要件 <N>_`)と同じ形で、テストの中で組み立てる。

食い違いが出たら、入力とモデルの結果と実装の結果を示して失敗する。Lean の無い場所では
(lake が無い・ビルドできない)飛ばさずに失敗する。

モデルの演算 → 比べる決まりの関数 → 入口(`baseline.main(["apply", ...])`)が使うことを確かめる
試験(Lean なし):
- `reflect` → `parse_spec_changes`・`plan_feature`・`reflection` →
  test_kiro_baseline.py::test_apply_adds_replaces_removes_and_keeps_untouched、
  test_kiro_baseline.py::test_apply_stale_refuses_and_writes_nothing
- `empty` → `empty_baseline`(と、正の書類が無い機能への `plan_feature`) →
  test_kiro_baseline_reflect.py::test_empty_baseline_takes_additions

終了コード、spec.json の `baseline_reflected`、断ったときにファイルが変わらないことは、上の
入口の試験が確かめる。比べない入力: どの要件も触らない差分(変更の要件の文書に書けない)。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec.baseline import (
    Current,
    Duplicate,
    Reflected,
    Refusal,
    Stale,
    Unknown,
    plan_feature,
    reflection,
)
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    empty_baseline,
    parse_baseline,
    parse_spec_changes,
    render_baseline_json,
    render_requirements,
)

from tests.lean_oracle import LeanOracle, session_oracle

FEATURE = "f"
SPEC = "s"
EXAMPLES = 300
TITLES = ["名前", "並べる", "消す", "a"]
LINES = ["", "本文", "**Objective:** 目的", "#### Acceptance Criteria", "1. 条件 (brief)"]

common = settings(
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

baseline_oracle = session_oracle("baseline_reflect", lean_dir=LEAN_DIR)


# --- 入力を作る ----------


@st.composite
def bodies(draw: st.DrawFn) -> tuple[str, list[str]]:
    """要件の中身: 1 行の題と、見出し(`## `・`### `)を含まない数行(終わりは空行でない)。"""
    title = draw(st.sampled_from(TITLES))
    rest = draw(st.lists(st.sampled_from(LINES), max_size=3))
    while rest and not rest[-1]:
        rest.pop()
    return title, rest


def joined(title: str, rest: list[str]) -> str:
    return "\n".join([title, *rest])


@dataclass
class Block:
    """変更の要件の 1 つ。target が None なら足す、番号なら書き換える。"""

    target: int | None
    title: str
    rest: list[str]


@dataclass
class Case:
    kind: str  # 作った差分の種類(数えるため)
    current: FeatureBaseline
    base: int
    blocks: list[Block]
    removed: list[int]

    def model_body(self, n: int) -> str:
        """変更の要件の n 番目(1 から)の、実装が作る本文。"""
        b = self.blocks[n - 1]
        return "\n".join([b.title, f"_From: {SPEC} 要件 {n}_", *b.rest])

    def model_input(self) -> dict[str, Any]:
        added = [self.model_body(n) for n, b in enumerate(self.blocks, 1) if b.target is None]
        replaced = [
            {"id": b.target, "body": self.model_body(n)}
            for n, b in enumerate(self.blocks, 1)
            if b.target is not None
        ]
        return {
            "baseline": {
                "revision": self.current.revision,
                "nextId": self.current.next_id,
                "entries": [{"id": e.id, "body": e.body} for e in self.current.entries],
            },
            "change": {
                "base": self.base,
                "added": added,
                "replaced": replaced,
                "removed": self.removed,
            },
        }

    def requirements_md(self) -> str:
        lines = ["# Requirements Document", "", "## Requirements", ""]
        for n, b in enumerate(self.blocks, 1):
            mark = "new" if b.target is None else f"R-{b.target}"
            lines += [f"### Requirement {n}: {b.title}", f"_Baseline: {FEATURE} {mark}_", *b.rest]
            lines.append("")
        if self.removed:
            lines += ["## Baseline Removals", *[f"- {FEATURE} R-{i}: 理由" for i in self.removed]]
        return "\n".join(lines) + "\n"


@st.composite
def cases(draw: st.DrawFn) -> Case:
    ids = draw(st.lists(st.integers(1, 8), unique=True, max_size=5))
    next_id = max(ids, default=0) + 1 + draw(st.integers(0, 2))
    entries = tuple(Entry(i, joined(*draw(bodies()))) for i in ids)
    revision = draw(st.integers(0, 3))
    changes = tuple(ChangeRecord(r + 1, f"spec-{r + 1}", (), (), (), ()) for r in range(revision))
    current = FeatureBaseline(FEATURE, revision, next_id, entries, changes)
    unknown_ids = [i for i in range(0, 12) if i not in ids]
    touchable = st.sampled_from(ids) if ids else st.sampled_from(unknown_ids)
    kind = draw(st.sampled_from(["plain", "plain", "plain", "stale", "duplicate", "unknown"]))
    base = revision
    if kind == "stale":
        base = draw(st.sampled_from([r for r in range(0, 5) if r != revision]))
    # 書き換える番号と消す番号(今ある番号から、重ならないように)
    pool = list(draw(st.permutations(ids)))
    n_replace = draw(st.integers(0, len(pool)))
    replace_ids = pool[:n_replace]
    removed = pool[n_replace : n_replace + draw(st.integers(0, len(pool) - n_replace))]
    if kind == "duplicate":
        dup = draw(touchable)
        how = draw(st.sampled_from(["replace twice", "replace and remove", "remove twice"]))
        if how == "replace twice":
            replace_ids = [*replace_ids, dup, dup]
        elif how == "replace and remove":
            replace_ids, removed = [*replace_ids, dup], [*removed, dup]
        else:
            removed = [*removed, dup, dup]
    elif kind == "unknown":
        missing = draw(st.sampled_from(unknown_ids))
        if draw(st.booleans()):
            replace_ids = [*replace_ids, missing]
        else:
            removed = [*removed, missing]
    blocks = [Block(i, *draw(bodies())) for i in replace_ids]
    blocks += [Block(None, *draw(bodies())) for _ in range(draw(st.integers(0, 3)))]
    if not blocks and not removed:
        # 機能を触らない差分は、変更の要件の文書に書けない(印の無い機能は、そのスペックの差分に
        # 現れない)。足す要件を 1 つ置いて、その機能への差分にする。
        blocks = [Block(None, *draw(bodies()))]
    blocks = list(draw(st.permutations(blocks)))
    return Case(kind, current, base, blocks, removed)


# --- 実装を動かす ----------


@dataclass
class Implemented:
    outcome: Reflected | Refusal
    reason: str  # 断ったときの理由の文(反映したら空)
    after: FeatureBaseline | None  # 反映のあとの正の要件を、書類の形に書いて読み戻した物


def read_back(b: FeatureBaseline) -> FeatureBaseline:
    """正の要件を書類の形(要件の文書と記録)に書き、読み戻す(ファイルは使わない)。"""
    return parse_baseline(FEATURE, render_requirements(b), render_baseline_json(b))


def implement(case: Case) -> Implemented:
    """反映の道具の決まりの関数(見込みの `plan_feature` と結果の `reflection`)を直に呼ぶ。"""
    sc = parse_spec_changes(SPEC, case.requirements_md())[FEATURE]
    current = read_back(case.current)
    fp = plan_feature(SPEC, sc, Current(current, current), None, case.base)
    result = reflection(SPEC, fp)
    if isinstance(result, str):
        return Implemented(fp.outcome, result, None)
    return Implemented(fp.outcome, "", read_back(result))


# --- 比べる ----------


class Mismatch(AssertionError):
    pass


def fail(case: Case, model: dict[str, Any], impl: Implemented, why: str) -> None:
    raise Mismatch(
        f"モデルと実装が食い違いました({why})\n"
        f"  入力: {json.dumps(case.model_input(), ensure_ascii=False)}\n"
        f"  変更の要件:\n{case.requirements_md()}\n"
        f"  モデルの結果: {model!r}\n"
        f"  実装の結果: outcome={impl.outcome!r} after={impl.after!r} reason={impl.reason!r}"
    )


def shape(b: FeatureBaseline | Reflected) -> dict[str, Any]:
    return {
        "revision": b.revision,
        "nextId": b.next_id,
        "entries": [{"id": e.id, "body": e.body} for e in b.entries],
    }


def compare(oracle: LeanOracle, case: Case) -> str:
    model = oracle.call("reflect", **case.model_input())
    impl = implement(case)
    if "ok" in model:
        kind = "ok"
        m = model["ok"]
        if not isinstance(impl.outcome, Reflected) or impl.after is None:
            fail(case, model, impl, "モデルは反映し、実装は断った")
        a = impl.after
        if shape(impl.outcome) != m or shape(a) != m:
            fail(case, model, impl, "反映のあとの正の要件")
        if len(a.changes) != a.revision or a.changes[-1].spec != SPEC:
            fail(case, model, impl, "記録の changes")
    else:
        r = model["refused"]
        kind = r["kind"]
        refusal, text = {
            "stale": (Stale(current=r.get("current")), f"今の回数 {r.get('current')}"),
            "duplicate": (Duplicate(id=r.get("id")), f"R-{r.get('id')} を 2 度触っています"),
            "unknown": (Unknown(id=r.get("id")), f"R-{r.get('id')} は正の要件にありません"),
        }[kind]
        if impl.outcome != refusal:
            fail(case, model, impl, "断り方")
        if text not in impl.reason:
            fail(case, model, impl, f"断る理由(「{text}」が無い)")
    event(f"reflect: {kind}")
    return kind


@settings(common, max_examples=EXAMPLES)
@given(case=cases())
def test_reflect_matches_model(baseline_oracle: LeanOracle, case: Case) -> None:
    compare(baseline_oracle, case)


def test_generated_inputs_cover_every_outcome(baseline_oracle: LeanOracle) -> None:
    """作る入力が、結果の種類(反映・重なり・2 度触り・無い番号)を全部出す。"""
    seen: set[str] = set()

    @settings(max_examples=EXAMPLES, database=None, deadline=None)
    @given(case=cases())
    def collect(case: Case) -> None:
        seen.add(compare(baseline_oracle, case))

    collect()
    assert {"ok", "stale", "duplicate", "unknown"} <= seen, f"出ていない種類: {seen}"


# --- 空の正の要件(3.1) ----------


def test_empty_baseline_matches_model(baseline_oracle: LeanOracle) -> None:
    """正の書類が無い機能の初めの値がモデルの空の正の要件と同じで、足す要件を当てた結果も同じ。

    正の書類が無ければ、反映の道具は `empty_baseline` から始め、始まったときの回数は 0 になる
    (記録も始まりのコミットも無い)。
    """
    empty = baseline_oracle.call("empty")["baseline"]
    start = empty_baseline(FEATURE)
    assert shape(start) == empty
    titles = ["一", "二"]
    lines = ["# Requirements Document", "", "## Requirements", ""]
    for n, title in enumerate(titles, 1):
        lines += [f"### Requirement {n}: {title}", f"_Baseline: {FEATURE} new_", "本文", ""]
    sc = parse_spec_changes(SPEC, "\n".join(lines))[FEATURE]
    # 正の書類が無い機能は、空の正の要件から始める(道具は initial_baseline でこれを作る)
    outcome = plan_feature(SPEC, sc, Current(None, start), None, 0).outcome
    assert isinstance(outcome, Reflected)

    added = [f"{t}\n_From: {SPEC} 要件 {n}_\n本文" for n, t in enumerate(titles, 1)]
    model_change = {"base": 0, "added": added, "replaced": [], "removed": []}
    model = baseline_oracle.call("reflect", baseline=empty, change=model_change)
    assert shape(outcome) == model["ok"]
