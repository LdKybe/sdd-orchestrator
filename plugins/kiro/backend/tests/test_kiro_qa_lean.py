"""QA の回答の保存の差分テスト (lean-model-pilot の要件 2.4〜2.6、5)。

Lean のモデル (lean/Models/QaAnswer) と実装 (qa.save_answer、FileQaStore.put) に、
Hypothesis で作った同じ入力を流し、結果を比べる。実装の側は、画面からの保存が通るのと同じ
qa.save_answer と、共通のモジュールの窓口 FileQaStore.put を、一時の場所の FileQaStore で動かす。
保存されている質問は、毎回ファイルから読み直して比べる。

| モデルの操作 | 実装の呼び出し |
| --- | --- |
| save | qa.save_answer(store, 面談, Q-01, text=, selected=, base_rev=) |
| put | FileQaStore.put(記録, 期待する版) |

比べる関数は、決まりそのもの: qa.save_answer (回答の保存の受け口が呼ぶ関数で、HTTP もエージェントも
通さない) と、版を確かめて置き換える窓口 FileQaStore.put。put の版の比べはファイルの窓口の中に
あり、ファイルの記録そのものが決まりの対象なので、ファイルを使う。
一時の場所は試験ごとに 1 つ作り、例の初めに中を空にして質問を書き直す (例ごとの状態の戻し)。
ファイルの確定と錠は偽物 (fake_file_sync) にする。本物は test_kiro_boundary_qa_store_files.py。

入口がその結果を応答に出すことを確かめる試験 (Lean なし):
- save: test_kiro_qa.py::test_save_moves_status、
  test_kiro_qa.py::test_save_with_stale_rev_raises_conflict_with_current。受け口の経路は
  test_kiro_boundary_http_routes.py::test_answer_reads_the_body_and_conflict_is_409_json
- put: test_kiro_qa_store.py::test_put_writes_the_record_and_rebuilds_the_index、
  test_kiro_qa_store.py::test_put_conflict_changes_neither_question_nor_index

モデルの仮定 (lean/Models/QaAnswer/README.md) に合わせ、作る質問はファイルの検査に通る物だけに
し、保存されている文章はそろえたあとの値にする。ファイルの検査に通らない質問は、実装の入口が
作れない入力なので比べない。モデルには、画面からの文章をそろえたあとの値 (cleaned) を渡す。

食い違いが出たら、入力とモデルの結果と実装の結果を示して失敗する。Hypothesis の print_blob で、
同じ入力を再現する指定 (@reproduce_failure) も出る。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, event, given, reporting, settings
from hypothesis import reproduce_failure as hypothesis_reproduce_failure
from hypothesis import strategies as st
from hypothesis.control import currently_in_test_context
from kiro_places import LEAN_DIR
from kiro_spec import qa, qa_store, qa_yaml
from kiro_spec.qa_model import RECOMMENDED_AS_IS, Answer, QuestionRecord
from kiro_spec.qa_store import FileQaStore

from tests.lean_oracle import LeanOracle, session_oracle

INTERVIEW = "lean-diff"
QID = "Q-01"
STATUSES = ["未回答", "回答済", "回答済(変更)", "確定", "取り下げ"]
# 決めた入力の名前(試験の id)は ASCII にする。mutmut が pytest に渡し直せるように。
STATUS_IDS = {
    "未回答": "unanswered",
    "回答済": "answered",
    "回答済(変更)": "answered-changed",
    "確定": "settled",
    "取り下げ": "withdrawn",
}
SELECTS: list[str | None] = ["1 つだけ", "複数可", None]
# 文章は少ない文字から作る (同じ中身が出やすいように)。
# そろえる処理の前の形 (前後の空行、\r\n) は送信の側で作る
WORDS = ["", "あ", "い", "あ\nい"]
UNKNOWN = "Z"

SINGLE_EXAMPLES = 300
SEQUENCE_EXAMPLES = 100
MAX_STEPS = 30

common = settings(
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

qa_oracle = session_oracle("qa_answer", lean_dir=LEAN_DIR)

pytestmark = pytest.mark.usefixtures("fake_file_sync")


def cleaned(text: str) -> str:
    """画面からの文章のそろえ方: 改行をそろえ、前後の空行を除き、空白だけなら空にする。"""
    lines = qa_yaml.clean_text(text).split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


# --- 入力を作る ----------


@st.composite
def questions(draw: st.DrawFn) -> dict[str, Any]:
    """ファイルの検査に通る質問 (YAML に書く dict)。"""
    select = draw(st.sampled_from(SELECTS))
    if select is None:
        ids = [RECOMMENDED_AS_IS]
        choices = [{"id": RECOMMENDED_AS_IS, "text": "推奨どおりにする。"}]
    else:
        n = draw(st.integers(2, 4))
        ids = [chr(ord("A") + i) for i in range(n)]
        if select == "1 つだけ":
            rec = {draw(st.sampled_from(ids))}
        else:
            rec = set(draw(st.lists(st.sampled_from(ids), min_size=1, unique=True)))
        choices = [{"id": i, "recommended": i in rec, "text": f"{i} にする。"} for i in ids]
    max_sel = len(ids) if select == "複数可" else 1
    selected = draw(st.lists(st.sampled_from(ids), unique=True, max_size=max_sel))
    text = draw(st.sampled_from(WORDS))
    status = draw(st.sampled_from(STATUSES))
    if status == "確定" and not selected and not text:
        # 確定は回答を持つ (ファイルの検査)
        text = "あ"
    history = draw(st.integers(0, 2))
    return {
        "id": QID,
        "interview": INTERVIEW,
        "title": "件名",
        "status": status,
        **({"select": select} if select else {}),
        "background": "背景。",
        "question": "どれにしますか。",
        "why": "理由。",
        "choices": choices,
        "recommendation": "推奨。",
        "answer": {"selected": selected, "text": text},
        # 確定・取り下げは結論の一文を持つ (ファイルの検査)。ほかの状況でもあってよい
        "conclusion": "結論。",
        "history": [{"date": "2026-12-01", "note": f"経緯 {i}"} for i in range(history)],
        "version": draw(st.integers(1, 5)),
    }


@dataclass
class Submission:
    kind: str  # 送信の種類 (数えるため)
    base: int
    text: str
    selected: list[str] | None


@st.composite
def submissions(draw: st.DrawFn, q: dict[str, Any]) -> Submission:
    """質問 q に対する画面からの送信。"""
    ids = [c["id"] for c in q["choices"]]
    current = q["answer"]
    kind = draw(
        st.sampled_from(["same", "empty", "free", "free", "keep", "unknown", "duplicate", "stale"])
    )
    base = q["version"]
    text = draw(st.sampled_from(WORDS))
    selected: list[str] | None = draw(
        st.one_of(st.none(), st.lists(st.sampled_from(ids), unique=True, max_size=len(ids)))
    )
    if kind == "same":
        # 今と同じ中身。選択は並びを変えてもよい (集まりとして比べる)
        text = current["text"] + draw(st.sampled_from(["", "\n", "\n\n"]))
        selected = draw(st.permutations(current["selected"]))
    elif kind == "empty":
        text, selected = draw(st.sampled_from(["", "\n", " "])), []
    elif kind == "keep":
        selected = None
    elif kind == "unknown":
        selected = [*draw(st.lists(st.sampled_from(ids), unique=True, max_size=1)), UNKNOWN]
    elif kind == "duplicate":
        symbol = draw(st.sampled_from(ids))
        selected = [symbol, symbol]
    elif kind == "stale":
        base = draw(st.sampled_from([base - 1, base + 1, 0]))
    if draw(st.booleans()):
        # そろえる処理の前の形 (前後の空行、\r\n)
        text = draw(st.sampled_from(["", "\n", "\r\n"])) + text.replace("\n", "\r\n")
    return Submission(kind=kind, base=base, text=text, selected=selected)


# --- モデルと実装の形をそろえる ----------


def model_question(q: dict[str, Any]) -> dict[str, Any]:
    """YAML の質問を、モデルとのやり取りの形にする。"""
    return {
        "status": q["status"],
        "select": q.get("select"),
        "choices": [c["id"] for c in q["choices"]],
        "version": q["version"],
        "selected": list(q["answer"]["selected"]),
        "text": q["answer"]["text"],
        "history": len(q["history"]),
    }


def record_model(record: QuestionRecord) -> dict[str, Any]:
    """実装の記録を、モデルとのやり取りの形にする。"""
    return {
        "status": record.status,
        "select": record.select,
        "choices": [c.id for c in record.choices],
        "version": record.version,
        "selected": list(record.answer.selected),
        "text": record.answer.text,
        "history": len(record.history),
    }


def compared(model_q: dict[str, Any]) -> dict[str, Any]:
    """比べる項目 (状況、版、選択、文章、経緯の件数)。"""
    return {k: model_q[k] for k in ("status", "version", "selected", "text", "history")}


def record_compared(record: QuestionRecord) -> dict[str, Any]:
    return {
        "status": record.status,
        "version": record.version,
        "selected": list(record.answer.selected),
        "text": record.answer.text,
        "history": len(record.history),
    }


def implementation_save(store: FileQaStore, sub: Submission) -> str:
    try:
        qa.save_answer(
            store,
            INTERVIEW,
            QID,
            text=sub.text,
            selected=sub.selected,
            base_rev=str(sub.base),
        )
    except qa.Withdrawn:
        return "withdrawn"
    except qa.Conflict:
        return "conflict"
    except qa.Invalid:
        return "invalid"
    return "ok"


def implementation_put(store: FileQaStore, new: QuestionRecord, expected: int) -> str:
    try:
        store.put(new, expected)
    except qa_store.VersionConflict:
        return "conflict"
    except ValueError:
        return "value_error"
    return "ok"


class Mismatch(AssertionError):
    pass


def check_same(step: str, given_input: Any, model: dict[str, Any], impl: dict[str, Any]) -> None:
    if model != impl:
        raise Mismatch(
            f"モデルと実装が食い違いました ({step})\n"
            f"  入力: {given_input!r}\n"
            f"  モデルの結果: {model!r}\n"
            f"  実装の結果:   {impl!r}"
        )


class Box:
    """一時の場所の QA の記録。試験ごとに 1 つ作り、例の初めに中を空にして使い回す。"""

    def __init__(self, root: Path) -> None:
        self.folder = root / ".kiro" / "specs" / INTERVIEW / "qa"
        self.folder.mkdir(parents=True)
        self.store = FileQaStore(root)

    def reset(self, q: dict[str, Any]) -> None:
        """前の例のファイル (質問・一覧) を消し、質問 q だけを置く。"""
        for path in self.folder.iterdir():
            path.unlink()
        (self.folder / f"{QID}.yaml").write_text(qa_yaml.dump(q), "utf-8")

    def stored(self) -> QuestionRecord:
        return self.store.get(INTERVIEW, QID)


@pytest.fixture
def box(tmp_path: Path) -> Box:
    return Box(tmp_path)


Oracle = Callable[..., dict[str, Any]]


def count(name: str) -> None:
    """結果の種類の内訳を数える。Hypothesis の外 (決めた入力のテスト) では数えない。"""
    if currently_in_test_context():
        event(name)


def save_step(oracle: Oracle, box: Box, model_q: dict[str, Any], sub: Submission) -> dict[str, Any]:
    """1 回の保存を両方に流して比べ、モデルの側の保存のあとの質問を返す。"""
    model_sub = {"base": sub.base, "text": cleaned(sub.text), "selected": sub.selected}
    reply = oracle("save", question=model_q, submission=model_sub)
    impl_result = implementation_save(box.store, sub)
    # 結果の種類の内訳 (pytest --hypothesis-show-statistics で見る)
    count(f"save: {impl_result}")
    given_input = {"question": model_q, "submission": sub}
    model_after = {**model_q, **reply["question"]}
    check_same(
        "save",
        given_input,
        {"result": reply["result"], **compared(model_after)},
        {"result": impl_result, **record_compared(box.stored())},
    )
    return model_after


# --- 1 回の保存 ----------


@st.composite
def single_cases(draw: st.DrawFn) -> tuple[dict[str, Any], Submission]:
    q = draw(questions())
    return q, draw(submissions(q))


def run_single(oracle: Oracle, box: Box, case: tuple[dict[str, Any], Submission]) -> None:
    q, sub = case
    box.reset(q)
    save_step(oracle, box, model_question(q), sub)


@settings(common, max_examples=SINGLE_EXAMPLES)
@given(case=single_cases())
def test_single_save_matches_model(qa_oracle: LeanOracle, box: Box, case) -> None:
    run_single(qa_oracle.call, box, case)


# --- 種類ごとに決めた入力 ----------
# lean-model-pilot の要件 5.3 の種類は、乱数の偏りで欠けることがある (300 例で約 0.25% の回)。
# 乱数とは別に、種類ごとに決めた入力を毎回流して比べる (flaky-tests の要件 1)。

# 要件 5.3 の種類: 5 つの状況、1 つだけ選ぶ質問と複数選べる質問、空の回答、今と同じ中身、
# 選択肢に無い記号、同じ記号の重なり、古い版の番号。選択を変えない送信 (keep) も含める
REQUIRED_KINDS = {f"status:{s}" for s in STATUSES} | {
    "select:1 つだけ",
    "select:複数可",
    "submission:same",
    "submission:unknown",
    "submission:duplicate",
    "submission:stale",
    "submission:keep",
    "empty-answer",
}


def kinds_of(case: tuple[dict[str, Any], Submission]) -> set[str]:
    """入力が当たる種類。"""
    q, sub = case
    kinds = {f"status:{q['status']}", f"select:{q.get('select')}", f"submission:{sub.kind}"}
    if not cleaned(sub.text) and sub.selected == []:
        kinds.add("empty-answer")
    return kinds


def fixed_question(
    status: str = "回答済",
    select: str | None = "1 つだけ",
    selected: list[str] | None = None,
    text: str = "あ",
) -> dict[str, Any]:
    """ファイルの検査に通る、決まった質問 (選択肢は A・B・C、版は 2、経緯は 1 件)。"""
    if select is None:
        ids = [RECOMMENDED_AS_IS]
        choices = [{"id": RECOMMENDED_AS_IS, "text": "推奨どおりにする。"}]
    else:
        ids = ["A", "B", "C"]
        choices = [{"id": i, "recommended": i == "A", "text": f"{i} にする。"} for i in ids]
    return {
        "id": QID,
        "interview": INTERVIEW,
        "title": "件名",
        "status": status,
        **({"select": select} if select else {}),
        "background": "背景。",
        "question": "どれにしますか。",
        "why": "理由。",
        "choices": choices,
        "recommendation": "推奨。",
        "answer": {"selected": [ids[0]] if selected is None else selected, "text": text},
        "conclusion": "結論。",
        "history": [{"date": "2026-12-01", "note": "経緯 0"}],
        "version": 2,
    }


def fixed_submission(
    kind: str, text: str = "い", selected: list[str] | None = None, base: int = 2
) -> Submission:
    return Submission(kind=kind, base=base, text=text, selected=selected)


FIXED_CASES: dict[str, tuple[dict[str, Any], Submission]] = {
    # 5 つの状況のそれぞれに、中身を変える送信
    **{
        f"status-{STATUS_IDS[status]}": (
            fixed_question(status),
            fixed_submission("free", selected=["B"]),
        )
        for status in STATUSES
    },
    "select-multiple": (
        fixed_question(select="複数可", selected=["A"]),
        fixed_submission("free", selected=["C", "A"]),
    ),
    "select-as-recommended": (
        fixed_question(select=None),
        fixed_submission("free", selected=[]),
    ),
    # 今と同じ中身 (末尾の空行と \r\n は、そろえると同じになる)
    "same": (
        fixed_question(select="複数可", selected=["A", "B"], text="あ\nい"),
        fixed_submission("same", text="あ\r\nい\r\n", selected=["B", "A"]),
    ),
    "empty-answer": (fixed_question(), fixed_submission("empty", text="\n", selected=[])),
    "keep": (fixed_question(), fixed_submission("keep", text="い", selected=None)),
    "unknown": (fixed_question(), fixed_submission("unknown", selected=["A", UNKNOWN])),
    "duplicate": (fixed_question(), fixed_submission("duplicate", selected=["B", "B"])),
    "stale-older": (
        fixed_question(),
        fixed_submission("stale", selected=["B"], base=1),
    ),
    "stale-newer": (
        fixed_question(),
        fixed_submission("stale", selected=["B"], base=3),
    ),
}


@pytest.mark.parametrize("name", list(FIXED_CASES))
def test_fixed_case_matches_model(qa_oracle: LeanOracle, box: Box, name: str) -> None:
    run_single(qa_oracle.call, box, FIXED_CASES[name])


def test_fixed_cases_cover_required_kinds() -> None:
    """決めた入力が、要件 5.3 の種類を全部含む (乱数によらない)。"""
    seen: set[str] = set()
    for case in FIXED_CASES.values():
        seen |= kinds_of(case)
    assert REQUIRED_KINDS <= seen, f"含まれていない種類: {sorted(REQUIRED_KINDS - seen)}"


# --- 操作の列 ----------


@dataclass
class Put:
    """版を確かめる書き込み。今の質問の状況を書き換えて書く。"""

    status: str
    # 期待する版 = 今の版 + expected_offset。-1 は、古い版を読んだ書き手が、ほかの書き手のあとに
    # 書く場合 (現実の衝突)。+1 は、まだ無い版を期待する場合
    expected_offset: int
    # 書き込む版 = 期待する版 + version_offset。正しいのは +1。0 と +2 は誤り (小さすぎ・大きすぎ)
    version_offset: int


def puts() -> st.SearchStrategy[Put]:
    return st.builds(
        Put,
        status=st.sampled_from(STATUSES),
        expected_offset=st.sampled_from([0, 0, -1, 1]),
        version_offset=st.sampled_from([1, 1, 0, 2]),
    )


@st.composite
def sequences(draw: st.DrawFn) -> tuple[dict[str, Any], list[Any]]:
    q = draw(questions())
    # 送信は最初の質問の形から作る。版は手ごとに「今の版」か「古い版」に置き換える
    ops = draw(
        st.lists(st.one_of(submissions(q), puts()), min_size=1, max_size=MAX_STEPS),
    )
    return q, ops


def put_record(current: QuestionRecord, op: Put) -> tuple[QuestionRecord, int]:
    """書き込む記録と、期待する版。書いた結果がファイルの検査に通るよう、状況だけを変える。"""
    status = op.status
    if status == "確定" and not (current.answer.selected or current.answer.text.strip()):
        status = "回答済"
    # 版は 1 以上なので、期待する版は 0 以上になる
    expected = current.version + op.expected_offset
    version = expected + op.version_offset
    return current.model_copy(update={"status": status, "version": version}), expected


def run_sequence(oracle: Oracle, box: Box, case: tuple[dict[str, Any], list[Any]]) -> None:
    q, ops = case
    box.reset(q)
    model_q = model_question(q)
    for index, op in enumerate(ops):
        step = f"{index + 1} 手目"
        if isinstance(op, Submission):
            # 今の版で送るか、古い版で送るか (作ったときの種類で決める)
            base = model_q["version"] if op.kind != "stale" else op.base
            sub = Submission(kind=op.kind, base=base, text=op.text, selected=op.selected)
            model_q = save_step(oracle, box, model_q, sub)
        else:
            current = box.stored()
            new, expected = put_record(current, op)
            new_model = record_model(new)
            reply = oracle("put", stored=model_q, new=new_model, expected=expected)
            impl_result = implementation_put(box.store, new, expected)
            count(f"put: {impl_result}")
            model_after = {**model_q, **reply["question"]}
            check_same(
                f"put ({step})",
                {"stored": model_q, "new": new_model, "expected": expected},
                {"result": reply["result"], **compared(model_after)},
                {"result": impl_result, **record_compared(box.stored())},
            )
            model_q = model_after


def test_generated_puts_cover_both_sides() -> None:
    """put の期待する版は古い・同じ・新しいの 3 通り、書く版の誤りは小さすぎ・大きすぎの両方。"""
    seen: set[tuple[str, int]] = set()

    @settings(max_examples=200, database=None, deadline=None)
    @given(op=puts())
    def collect(op: Put) -> None:
        seen.add(("expected", op.expected_offset))
        seen.add(("version", op.version_offset))

    collect()
    expected = {("expected", -1), ("expected", 0), ("expected", 1)}
    expected |= {("version", 0), ("version", 1), ("version", 2)}
    assert expected <= seen, f"出ていない種類: {sorted(expected - seen)}"


@settings(common, max_examples=SEQUENCE_EXAMPLES)
@given(case=sequences())
def test_save_sequence_matches_model(qa_oracle: LeanOracle, box: Box, case) -> None:
    qa_oracle.reset()
    run_sequence(qa_oracle.call, box, case)


# --- 食い違いの示し方と再現 ----------


def tampered(oracle: LeanOracle) -> Oracle:
    """モデルの返事を書き換える偽の部品。保存が成功した返事の版を 1 つ多くする。"""

    def call(op: str, **fields: Any) -> dict[str, Any]:
        reply = oracle.call(op, **fields)
        if op == "save" and reply["result"] == "ok" and reply["question"]["version"] >= 3:
            reply = {**reply, "question": {**reply["question"], "version": 99}}
        return reply

    return call


REPRODUCE = re.compile(r"@reproduce_failure\('([^']+)', (b'[^']*'|b\"[^\"]*\")\)")


def test_mismatch_shows_input_and_both_results_and_reproduces(
    qa_oracle: LeanOracle, box: Box
) -> None:
    call = tampered(qa_oracle)
    reports: list[str] = []

    def inner(case: tuple[dict[str, Any], Submission]) -> None:
        run_single(call, box, case)

    first = settings(max_examples=200, database=None, deadline=None, print_blob=True)(
        given(case=single_cases())(inner)
    )
    with reporting.with_reporter(reports.append), pytest.raises(Mismatch) as err:
        first()
    message = str(err.value)
    assert "入力:" in message
    assert "モデルの結果:" in message and "'version': 99" in message
    assert "実装の結果:" in message

    # 再現の指定は、Hypothesis の版によって、例外の注記か報告の出力に出る
    shown = "\n".join([*getattr(err.value, "__notes__", []), *reports])
    found = REPRODUCE.search(shown)
    assert found, f"再現の指定が出ていません: {shown}"
    version, blob = found.group(1), eval(found.group(2))  # noqa: S307 (Hypothesis が出した bytes の表記)
    again = hypothesis_reproduce_failure(version, blob)(
        settings(database=None, deadline=None)(given(case=single_cases())(inner))
    )
    with pytest.raises(Mismatch) as err_again:
        again()
    assert str(err_again.value) == message


def test_answer_record_keeps_fields_for_model() -> None:
    # モデルの形にする部品が、選択の並びと文章をそのまま渡す (並べ直さない)
    q = {
        "status": "回答済",
        "choices": [{"id": "A"}, {"id": "B"}],
        "version": 2,
        "answer": Answer(selected=["B", "A"], text="あ").model_dump(),
        "history": [],
        "select": "複数可",
    }
    assert model_question(q)["selected"] == ["B", "A"]
