"""QA の記録の型と、1 つのファイルで判定できる整合の決まりを、保存の窓口(FileQaStore)から確かめる。

記録の型の決まり(qa_model)は QA の記録の群の内側なので、共通のモジュールの窓口から動かす。質問は
一時の場所のファイルに書き、get・list で読み、put と一覧の作り直しで書き出しの形を見る。調査
(research.md)で実測した「構文は通るが意味が変わる誤り」(余分な項目、文字列の `A, C`、日付の型、
None)は、その値として読まれる YAML の文字列をファイルに書いて確かめる。
"""

import datetime
import io
import re
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa_yaml
from kiro_spec.qa_model import (
    InterviewRecord,
    Problem,
    QuestionRecord,
    validate_interview,
    validate_question,
)
from kiro_spec.qa_model import (
    index_of as make_index,
)
from kiro_spec.qa_store import FileQaStore, Invalid
from ruamel.yaml import YAML

pytestmark = pytest.mark.usefixtures("fake_file_sync")

FILE = ".kiro/specs/sample-feature/qa/Q-03.yaml"
INTERVIEW_FILE = ".kiro/specs/sample-feature/qa/interview.yaml"
INTERVIEW = "sample-feature"


def open_question(**changes: Any) -> dict[str, Any]:
    """選択肢の無い質問(`推奨どおり` の 1 つだけを持つ)の正しい例。"""
    data: dict[str, Any] = {
        "id": "Q-03",
        "interview": INTERVIEW,
        "title": "困っていること",
        "status": "未回答",
        "select": None,
        "background": "いまの困りごとを知りたい。\n",
        "question": "いちばん困っていることは何ですか。",
        "why": "目的が変わるため。\n",
        "choices": [{"id": "推奨どおり", "text": "推奨どおりに進める。", "recommended": True}],
        "recommendation": "画面の遅さを先に直す。",
        "if_no_answer": "画面の遅さを先に直すとして進めます。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


def choice_question(select: str = "1 つだけ", **changes: Any) -> dict[str, Any]:
    """選択肢のある質問の正しい例(design.md の例と同じ形)。"""
    data: dict[str, Any] = {
        "id": "Q-03",
        "interview": INTERVIEW,
        "title": "一覧をファイルとして置くか",
        "status": "確定",
        "select": select,
        "background": "1 問 1 ファイルにすると、全体を見渡すための一覧が要ります。\n",
        "question": "一覧を、ファイルとしても置きますか。",
        "why": "一覧を作り直す仕組みを作るかどうかが変わります。\n",
        "choices": [
            {"id": "A", "text": "一覧のファイルは置きません。", "recommended": False},
            {"id": "B", "text": "一覧のファイルを置きます。\n", "recommended": True},
            {"id": "C", "text": "あとで決めます。", "recommended": False},
        ],
        "recommendation": "B。画面の外でも結果を確認できるからです。",
        "if_no_answer": "B として進めます。",
        "answer": {"selected": ["B"], "text": ""},
        "conclusion": "一覧のファイルを置き、機械が質問のファイルから作り直す。",
        "history": [{"date": "2026-12-04", "note": "B で確定。"}],
        "version": 3,
    }
    data.update(changes)
    return data


def interview_data(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "interview": INTERVIEW,
        "purpose": "QA の記録を構造化する。",
        "how_to_answer": "選択肢を選ぶか、その他に書いて「回答を送信」を押してください。\n",
        "findings": ["ruamel.yaml は重複キーを断る(公式)。"],
        "assumptions": [],
        "version": 1,
    }
    data.update(changes)
    return data


def yaml_text(data: object) -> str:
    """data として読まれる YAML の文字列(日付・None・数の項目名もそのままの型で書く)。"""
    writer = YAML(typ="safe", pure=True)
    writer.default_flow_style = False
    writer.allow_unicode = True
    out = io.StringIO()
    writer.dump(data, out)
    return out.getvalue()


@pytest.fixture
def store(mem_dir: Path) -> FileQaStore:
    """面談のファイルだけを置いた、一時の場所の QA の記録。"""
    folder = mem_dir / ".kiro" / "specs" / INTERVIEW / "qa"
    files.make_dir(folder)
    files.write_text_atomic(folder / "interview.yaml", qa_yaml.dump(interview_data()))
    return FileQaStore(mem_dir)


def place(store: FileQaStore, name: str, data: object) -> Path:
    path = store.directory(INTERVIEW) / name
    files.write_text_atomic(path, yaml_text(data))
    return path


def check(
    store: FileQaStore, data: object, expected_id: str = "Q-03"
) -> QuestionRecord | list[Problem]:
    """質問を `<expected_id>.yaml` に書き、窓口から読む。通れば記録、通らなければ誤りの一覧。"""
    place(store, f"{expected_id}.yaml", data)
    try:
        return store.get(INTERVIEW, expected_id)
    except Invalid as error:
        return error.problems


def notices_of(store: FileQaStore, data: object) -> list[Problem]:
    """質問を Q-03.yaml に書き、一覧の読み込み(list)が返す、その質問の知らせ。"""
    record = check(store, data)
    assert isinstance(record, QuestionRecord), record
    return [p for p in store.list(INTERVIEW).notices if p.file == FILE]


def written(store: FileQaStore, record: QuestionRecord) -> dict[str, Any]:
    """記録の次の版を put で書き、ファイルに書かれた内容を読む。"""
    store.put(record.model_copy(update={"version": record.version + 1}), record.version)
    text = files.read_text(store.directory(INTERVIEW) / f"{record.id}.yaml")
    return qa_yaml.load(text)


def errors_of(store: FileQaStore, data: object, expected_id: str = "Q-03") -> list[Problem]:
    result = check(store, data, expected_id)
    assert isinstance(result, list), f"誤りになるはずが通った: {result!r}"
    assert result, "誤りの一覧が空"
    for problem in result:
        assert problem.file == FILE
        assert problem.severity == "error"
        assert isinstance(problem.message, str) and problem.message
    return result


def fields_of(store: FileQaStore, data: object, expected_id: str = "Q-03") -> list[str]:
    return [problem.field for problem in errors_of(store, data, expected_id)]


def with_choice(data: dict[str, Any], index: int, **changes: Any) -> dict[str, Any]:
    choices = [dict(choice) for choice in data["choices"]]
    choices[index].update(changes)
    data["choices"] = choices
    return data


# --- 正しい例 ---------------------------------------------------------------


def test_open_question_passes(store: FileQaStore) -> None:
    # 1.7: 選択肢の無い質問は、`推奨どおり` の選択肢 1 つで表せる
    record = check(store, open_question())
    assert isinstance(record, QuestionRecord)
    assert record.select is None
    assert [choice.id for choice in record.choices] == ["推奨どおり"]
    assert record.interview == INTERVIEW


def test_open_question_without_optional_fields_uses_defaults(store: FileQaStore) -> None:
    data = open_question()
    for key in ("select", "answer", "conclusion", "history"):
        del data[key]
    record = check(store, data)
    assert isinstance(record, QuestionRecord)
    assert record.answer.selected == [] and record.answer.text == ""
    assert record.conclusion == "" and record.history == []


def test_single_choice_question_passes(store: FileQaStore) -> None:
    record = check(store, choice_question())
    assert isinstance(record, QuestionRecord)
    assert record.select == "1 つだけ"
    assert record.answer.selected == ["B"]
    assert record.history[0].date == "2026-12-04"
    assert record.version == 3


def test_multi_choice_question_passes(store: FileQaStore) -> None:
    data = choice_question("複数可", answer={"selected": ["A", "C"], "text": "両方ほしい。"})
    data = with_choice(data, 0, recommended=True)
    record = check(store, data)
    assert isinstance(record, QuestionRecord)
    assert record.answer.selected == ["A", "C"]
    assert [c.recommended for c in record.choices] == [True, True, False]


def test_choice_question_with_26_choices_passes(store: FileQaStore) -> None:
    choices = [
        {"id": chr(ord("A") + i), "text": f"案 {i}", "recommended": i == 0} for i in range(26)
    ]
    assert isinstance(check(store, choice_question(choices=choices)), QuestionRecord)


def test_every_status_and_select_value_is_accepted(store: FileQaStore) -> None:
    # 5.5: 決められた値はどれも通る
    for status in ("未回答", "回答済", "回答済(変更)", "確定", "取り下げ"):
        data = choice_question(status=status, answer={"selected": [], "text": "考え中"})
        assert isinstance(check(store, data), QuestionRecord), status


def test_record_size_limit_is_below_the_database_item_limit(store: FileQaStore) -> None:
    # 10.8: 1 件の上限は 256 KiB で、データベースの 1 件の上限(400 KB)より小さい
    errors = errors_of(store, open_question(background="あ" * (256 * 1024 // 3 + 10)))
    assert [p.field for p in errors] == [""]
    assert "上限は 262144 バイト" in errors[0].message
    assert 256 * 1024 < 400 * 1000


# --- ファイル全体の誤り -----------------------------------------------------


@pytest.mark.parametrize("data", [None, "id: Q-03", ["id", "Q-03"], 3])
def test_non_mapping_is_a_whole_file_problem(store: FileQaStore, data: object) -> None:
    assert fields_of(store, data) == [""]


def test_odd_keys_are_a_whole_file_problem(store: FileQaStore) -> None:
    # 数の項目名は、YAML を読む段で、ファイル全体の誤りとして断る(型の決まりまで届かない)
    data = open_question()
    data[1] = "数の項目名"
    assert fields_of(store, data) == [""]


# --- 5.3: 決められていない名前の項目 ----------------------------------------


def test_extra_key_is_error(store: FileQaStore) -> None:
    # 実測: 文章の続きの行が「理由: …」の形だと、文章が切れて新しい項目ができる
    data = open_question(why="一覧を作り直す仕組みを")
    data["理由"] = "作るかどうかが変わります。"
    assert fields_of(store, data) == ["理由"]


def test_extra_key_in_nested_item_is_error(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 1, note="余分")
    assert fields_of(store, data) == ["choices[1].note"]


def test_extra_key_in_answer_is_error(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": ["B"], "text": "", "memo": "x"})
    assert fields_of(store, data) == ["answer.memo"]


# --- 5.4: 必要な項目が無い、値の種類が違う -----------------------------------


def test_missing_required_field_is_error(store: FileQaStore) -> None:
    data = open_question()
    del data["question"]
    assert fields_of(store, data) == ["question"]


def test_missing_version_is_error(store: FileQaStore) -> None:
    data = open_question()
    del data["version"]
    assert fields_of(store, data) == ["version"]


def test_text_field_left_empty_is_error(store: FileQaStore) -> None:
    # 実測: 文章を消して項目名だけ残すと None になる
    assert fields_of(store, open_question(background=None)) == ["background"]


def test_conclusion_none_is_error(store: FileQaStore) -> None:
    assert fields_of(store, open_question(conclusion=None)) == ["conclusion"]


def test_number_in_text_field_is_error(store: FileQaStore) -> None:
    # 実測: 引用符の無い数字は整数・小数として読まれる
    assert fields_of(store, open_question(title=123)) == ["title"]
    assert fields_of(store, open_question(if_no_answer=1.0)) == ["if_no_answer"]


def test_bool_in_text_field_is_error(store: FileQaStore) -> None:
    assert fields_of(store, open_question(recommendation=True)) == ["recommendation"]
    assert fields_of(store, open_question(if_no_answer=True)) == ["if_no_answer"]


# 「回答が無い場合」(if_no_answer)は無くてもよい項目。新しい質問は持たず、これまでの質問は
# 持ったまま通る。書き出しでは、値があれば推奨の後に書き、無ければ行ごと省く(short-labels)。
def without_if_no_answer(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k != "if_no_answer"}


@pytest.mark.parametrize("make", [open_question, choice_question])
def test_question_without_if_no_answer_passes(store: FileQaStore, make: Any) -> None:
    record = check(store, without_if_no_answer(make()))
    assert isinstance(record, QuestionRecord), record
    assert "if_no_answer" not in written(store, record)


def test_question_with_if_no_answer_passes_and_keeps_it_after_recommendation(
    store: FileQaStore,
) -> None:
    record = check(store, choice_question())
    assert isinstance(record, QuestionRecord), record
    data = written(store, record)
    assert data["if_no_answer"] == "B として進めます。"
    keys = list(data)
    assert keys[keys.index("recommendation") + 1] == "if_no_answer"


def test_if_no_answer_left_empty_passes_and_is_dropped(store: FileQaStore) -> None:
    # 項目名だけ残した `if_no_answer:` は None として読まれる。無い物として通り、書き出しで消える
    record = check(store, open_question(if_no_answer=None))
    assert isinstance(record, QuestionRecord), record
    assert "if_no_answer" not in written(store, record)


def test_unquoted_date_in_text_field_is_error(store: FileQaStore) -> None:
    # 実測: 引用符の無い 2026-12-04 は日付として読まれる
    assert fields_of(store, open_question(title=datetime.date(2026, 12, 4))) == ["title"]


def test_unquoted_date_in_history_is_error(store: FileQaStore) -> None:
    data = choice_question(history=[{"date": datetime.date(2026, 12, 4), "note": "確定。"}])
    assert fields_of(store, data) == ["history[0].date"]


def test_none_in_choice_text_is_error(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 1, text=None)
    assert fields_of(store, data) == ["choices[1].text"]


def test_string_recommended_is_error(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 1, recommended="true")
    assert fields_of(store, data) == ["choices[1].recommended"]


def test_selected_as_string_is_error(store: FileQaStore) -> None:
    # 実測: `selected: A, C` は文字列 'A, C' として読まれる
    data = choice_question("複数可", answer={"selected": "A, C", "text": ""})
    assert fields_of(store, data) == ["answer.selected"]


def test_number_in_selected_is_error(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": [1], "text": ""})
    assert fields_of(store, data) == ["answer.selected[0]"]


def test_version_must_be_integer(store: FileQaStore) -> None:
    assert fields_of(store, open_question(version="3")) == ["version"]
    assert fields_of(store, open_question(version=True)) == ["version"]
    assert fields_of(store, open_question(version=1.0)) == ["version"]


def test_choices_must_be_a_list(store: FileQaStore) -> None:
    assert fields_of(store, open_question(choices=None)) == ["choices"]


def test_several_type_errors_are_reported_together(store: FileQaStore) -> None:
    # 5.14: 最初の 1 つで止めない
    data = open_question(title=None, why=12)
    data["理由"] = "x"
    assert sorted(fields_of(store, data)) == sorted(["title", "why", "理由"])


# --- 5.5: 状況と選び方の値 ---------------------------------------------------


def test_unknown_status_is_error(store: FileQaStore) -> None:
    assert fields_of(store, open_question(status="回答済み")) == ["status"]


def test_unknown_select_is_error(store: FileQaStore) -> None:
    assert fields_of(store, choice_question("ひとつだけ")) == ["select"]


# --- 5.6 / 1.8 / 10.3: 番号とファイル名、面談の名前 -------------------------


def test_id_must_match_file_name(store: FileQaStore) -> None:
    errors = errors_of(store, open_question(id="Q-04"))
    assert [p.field for p in errors] == ["id"]
    assert "Q-03" in errors[0].message


def test_id_must_have_question_id_shape(store: FileQaStore) -> None:
    # ファイル名は窓口が番号の形に限るので、形の違う番号は中の id で確かめる
    assert fields_of(store, open_question(id="Q3")) == ["id"]


def test_interview_must_match_folder_name(store: FileQaStore) -> None:
    errors = errors_of(store, open_question(interview="other-feature"))
    assert [p.field for p in errors] == ["interview"]
    assert INTERVIEW in errors[0].message


def test_interview_field_is_required(store: FileQaStore) -> None:
    data = open_question()
    del data["interview"]
    assert fields_of(store, data) == ["interview"]


# --- 1.7: 選び方と選択肢の数・記号 -------------------------------------------


def test_open_question_needs_exactly_one_as_is_choice(store: FileQaStore) -> None:
    two = [
        {"id": "推奨どおり", "text": "推奨どおり。", "recommended": True},
        {"id": "A", "text": "別の案。", "recommended": False},
    ]
    assert fields_of(store, open_question(choices=two)) == ["choices"]
    assert fields_of(store, open_question(choices=[])) == ["choices"]


def test_open_question_choice_must_be_as_is(store: FileQaStore) -> None:
    choices = [{"id": "A", "text": "案。", "recommended": True}]
    assert fields_of(store, open_question(choices=choices)) == ["choices[0].id"]


def test_choice_question_needs_at_least_two_choices(store: FileQaStore) -> None:
    choices = [{"id": "A", "text": "案。", "recommended": True}]
    data = choice_question(choices=choices, answer={"selected": ["A"], "text": ""})
    assert fields_of(store, data) == ["choices"]


def test_choice_question_allows_at_most_26_choices(store: FileQaStore) -> None:
    choices = [{"id": "A", "text": f"案 {i}", "recommended": i == 0} for i in range(27)]
    assert "choices" in fields_of(store, choice_question(choices=choices))


def test_choice_ids_must_run_from_a_in_order(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 2, id="D")
    assert fields_of(store, data) == ["choices[2].id"]


def test_choice_ids_must_not_repeat(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 2, id="B")
    assert fields_of(store, data) == ["choices[2].id"]


def test_choice_question_must_not_use_as_is_choice(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 0, id="推奨どおり")
    assert fields_of(store, data) == ["choices[0].id"]


# --- 5.8: 推奨の数 -----------------------------------------------------------


def test_single_select_needs_exactly_one_recommended(store: FileQaStore) -> None:
    two = with_choice(choice_question(), 0, recommended=True)
    assert fields_of(store, two) == ["choices"]
    none = with_choice(choice_question(), 1, recommended=False)
    assert fields_of(store, none) == ["choices"]


def test_multi_select_needs_at_least_one_recommended(store: FileQaStore) -> None:
    none = with_choice(choice_question("複数可"), 1, recommended=False)
    assert fields_of(store, none) == ["choices"]


# --- 5.7: 選択の記号 ---------------------------------------------------------


def test_selected_must_be_a_choice_id(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": ["D"], "text": ""})
    errors = errors_of(store, data)
    assert [p.field for p in errors] == ["answer.selected[0]"]
    assert "D" in errors[0].message


def test_selected_comma_joined_in_list_is_error(store: FileQaStore) -> None:
    data = choice_question("複数可", answer={"selected": ["A, C"], "text": ""})
    assert fields_of(store, data) == ["answer.selected[0]"]


def test_selected_must_not_repeat(store: FileQaStore) -> None:
    data = choice_question("複数可", answer={"selected": ["B", "B"], "text": ""})
    assert fields_of(store, data) == ["answer.selected"]


def test_single_select_allows_at_most_one_selected(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": ["A", "B"], "text": ""})
    assert fields_of(store, data) == ["answer.selected"]


def test_open_question_accepts_as_is_selected(store: FileQaStore) -> None:
    data = open_question(status="回答済", answer={"selected": ["推奨どおり"], "text": ""})
    assert isinstance(check(store, data), QuestionRecord)


def test_open_question_rejects_letter_selected(store: FileQaStore) -> None:
    data = open_question(status="回答済", answer={"selected": ["A"], "text": ""})
    assert fields_of(store, data) == ["answer.selected[0]"]


# --- 5.9: 未回答なのに回答がある(知らせ)------------------------------------


def test_unanswered_with_selected_is_a_notice_not_error(store: FileQaStore) -> None:
    found = notices_of(store, choice_question(status="未回答", conclusion=""))
    assert len(found) == 1
    assert found[0].severity == "notice"
    assert found[0].file == FILE
    assert found[0].field == "answer"
    assert found[0].message


def test_unanswered_with_text_is_a_notice(store: FileQaStore) -> None:
    data = open_question(answer={"selected": [], "text": "遅さが困る。"})
    assert [p.severity for p in notices_of(store, data)] == ["notice"]


def test_no_notice_without_answer_or_when_answered(store: FileQaStore) -> None:
    assert notices_of(store, open_question()) == []
    assert notices_of(store, choice_question(status="回答済", conclusion="")) == []


# --- 5.10: 確定なのに回答が無い ----------------------------------------------


def test_settled_without_answer_is_error(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": [], "text": ""})
    assert fields_of(store, data) == ["answer"]


def test_settled_with_blank_text_only_is_error(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": [], "text": "  \n"})
    assert fields_of(store, data) == ["answer"]


def test_settled_with_text_only_passes(store: FileQaStore) -> None:
    data = choice_question(answer={"selected": [], "text": "C に近いが、期限を決める。"})
    assert isinstance(check(store, data), QuestionRecord)


def test_settled_answer_missing_entirely_is_error(store: FileQaStore) -> None:
    # 実測: 選んだ記号の行が文章に吸い込まれると、回答の無い確定になる
    data = choice_question()
    del data["answer"]
    assert fields_of(store, data) == ["answer"]


# --- 4.5 / 4.6 / 4.4: 結論の一文 ---------------------------------------------


def test_settled_without_conclusion_is_error(store: FileQaStore) -> None:
    assert fields_of(store, choice_question(conclusion="")) == ["conclusion"]
    assert fields_of(store, choice_question(conclusion=" \n")) == ["conclusion"]


def test_withdrawn_without_conclusion_is_error(store: FileQaStore) -> None:
    data = choice_question(status="取り下げ", answer={"selected": [], "text": ""}, conclusion="")
    assert fields_of(store, data) == ["conclusion"]


def test_withdrawn_with_conclusion_and_no_answer_passes(store: FileQaStore) -> None:
    data = choice_question(
        status="取り下げ",
        answer={"selected": [], "text": ""},
        conclusion="ほかの質問で決まったので取り下げる。",
    )
    assert isinstance(check(store, data), QuestionRecord)


@pytest.mark.parametrize(
    "status",
    ["未回答", "回答済", "回答済(変更)"],
    ids=["unanswered", "answered", "answered-changed"],
)
def test_open_statuses_allow_empty_conclusion(store: FileQaStore, status: str) -> None:
    assert isinstance(check(store, choice_question(status=status, conclusion="")), QuestionRecord)


# --- 経緯の日付と版の番号 ----------------------------------------------------


@pytest.mark.parametrize(
    "date",
    ["2026/12/04", "2026-12-4", "12月4日", "2026-13-01", ""],
    ids=["slashes", "one-digit-day", "japanese-month-day", "month-13", "empty"],
)
def test_history_date_must_be_yyyy_mm_dd(store: FileQaStore, date: str) -> None:
    data = choice_question(
        history=[{"date": "2026-12-01", "note": "質問。"}, {"date": date, "note": "確定。"}]
    )
    assert fields_of(store, data) == ["history[1].date"]


def test_history_entry_needs_note(store: FileQaStore) -> None:
    data = choice_question(history=[{"date": "2026-12-04"}])
    assert fields_of(store, data) == ["history[0].note"]


@pytest.mark.parametrize("version", [0, -1])
def test_version_must_be_at_least_one(store: FileQaStore, version: int) -> None:
    assert fields_of(store, open_question(version=version)) == ["version"]


def test_several_consistency_errors_are_reported_together(store: FileQaStore) -> None:
    data = choice_question(id="Q-09", interview="other", conclusion="", version=0)
    assert sorted(fields_of(store, data)) == sorted(["id", "interview", "conclusion", "version"])


# --- 面談のファイル(2.1〜2.4)-----------------------------------------------


def validate_iv(store: FileQaStore, data: object) -> InterviewRecord | list[Problem]:
    """面談のファイルを書き、list で読む。通れば記録、通らなければ誤りの一覧。"""
    place(store, "interview.yaml", data)
    listing = store.list(INTERVIEW)
    return listing.interview or listing.interview_problems


def interview_fields(store: FileQaStore, data: object) -> list[str]:
    result = validate_iv(store, data)
    assert isinstance(result, list), f"誤りになるはずが通った: {result!r}"
    for problem in result:
        assert problem.file == INTERVIEW_FILE
        assert problem.severity == "error"
        assert problem.message
    return [problem.field for problem in result]


def test_interview_passes(store: FileQaStore) -> None:
    record = validate_iv(store, interview_data())
    assert isinstance(record, InterviewRecord)
    assert record.purpose == "QA の記録を構造化する。"
    assert record.findings == ["ruamel.yaml は重複キーを断る(公式)。"]


def test_interview_findings_and_assumptions_can_be_empty(store: FileQaStore) -> None:
    # 2.3: 調べて分かったことと前提が無い面談では、空にできる
    data = interview_data(findings=[])
    del data["assumptions"]
    record = validate_iv(store, data)
    assert isinstance(record, InterviewRecord)
    assert record.findings == [] and record.assumptions == []


def test_interview_non_mapping_is_whole_file_problem(store: FileQaStore) -> None:
    assert interview_fields(store, ["purpose"]) == [""]


def test_interview_extra_key_is_error(store: FileQaStore) -> None:
    data = interview_data()
    data["goal"] = "x"
    assert interview_fields(store, data) == ["goal"]


def test_interview_missing_purpose_is_error(store: FileQaStore) -> None:
    data = interview_data()
    del data["purpose"]
    assert interview_fields(store, data) == ["purpose"]


def test_interview_none_and_date_in_findings_are_errors(store: FileQaStore) -> None:
    data = interview_data(findings=["a", None, datetime.date(2026, 12, 4)])
    assert interview_fields(store, data) == ["findings[1]", "findings[2]"]


def test_interview_name_must_match_folder(store: FileQaStore) -> None:
    assert interview_fields(store, interview_data(interview="other")) == ["interview"]


def test_interview_version_must_be_at_least_one(store: FileQaStore) -> None:
    assert interview_fields(store, interview_data(version=0)) == ["version"]


# --- 5.13: 誤りの文面(項目の場所と、直し方が分かる日本語)-------------------

# pydantic の英語の文面の決まり文句。読み替えが漏れると、これがそのまま出る。
ENGLISH_PHRASES = (
    "Input should",
    "Field required",
    "Extra inputs",
    "should be",
    "valid string",
    "valid integer",
    "valid boolean",
    "valid list",
    "valid dictionary",
    "not permitted",
    "[type=",
)
JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龯]")


def message_of(store: FileQaStore, data: object, field: str, expected_id: str = "Q-03") -> str:
    problems = [p for p in errors_of(store, data, expected_id) if p.field == field]
    assert len(problems) == 1, f"{field} の誤りが 1 つでない: {problems!r}"
    return problems[0].message


def with_history(**entry: Any) -> dict[str, Any]:
    return choice_question(history=[{"date": "2026-12-04", "note": "確定。", **entry}])


RECOMMENDED_FIELD = "choices[1].recommended"

# 主な型の誤りと、その項目の場所。どれも日本語で、場所を含み、英語の文面を含まない。
TYPE_ERROR_CASES: list[tuple[str, dict[str, Any], str]] = [
    ("int", open_question(title=123), "title"),
    ("float", open_question(recommendation=1.5), "recommendation"),
    ("date", with_history(date=datetime.date(2026, 12, 4)), "history[0].date"),
    ("datetime", open_question(title=datetime.datetime(2026, 12, 4, 9, 30)), "title"),
    ("none", open_question(background=None), "background"),
    ("bool", open_question(recommendation=True), "recommendation"),
    ("list-as-text", open_question(why=["a", "b"]), "why"),
    ("mapping-as-text", open_question(question={"a": "b"}), "question"),
    (
        "string-selected",
        choice_question("複数可", answer={"selected": "A, C"}),
        "answer.selected",
    ),
    ("none-selected", choice_question(answer={"selected": None}), "answer.selected"),
    ("none-choices", open_question(choices=None), "choices"),
    ("string-choice", open_question(choices=["推奨どおり"]), "choices[0]"),
    ("string-answer", choice_question(answer="B"), "answer"),
    (
        "string-recommended",
        with_choice(choice_question(), 1, recommended="true"),
        RECOMMENDED_FIELD,
    ),
    (
        "int-recommended",
        with_choice(choice_question(), 1, recommended=1),
        RECOMMENDED_FIELD,
    ),
    ("unknown-status", open_question(status="回答済み"), "status"),
    ("none-status", open_question(status=None), "status"),
    ("unknown-select", choice_question("ひとつだけ"), "select"),
    ("string-version", open_question(version="3"), "version"),
    ("bool-version", open_question(version=True), "version"),
    ("float-version", open_question(version=1.0), "version"),
    ("none-version", open_question(version=None), "version"),
    ("extra-field", {**open_question(), "理由": "x"}, "理由"),
    (
        "nested-extra-field",
        with_choice(choice_question(), 1, note="x"),
        "choices[1].note",
    ),
    (
        "missing-field",
        {k: v for k, v in open_question().items() if k != "question"},
        "question",
    ),
    (
        "nested-missing-field",
        choice_question(history=[{"date": "2026-12-04"}]),
        "history[0].note",
    ),
]


@pytest.mark.parametrize(
    ("data", "field"),
    [(data, field) for _, data, field in TYPE_ERROR_CASES],
    ids=[name for name, _, _ in TYPE_ERROR_CASES],
)
def test_type_error_message_is_japanese_with_location(
    store: FileQaStore, data: dict[str, Any], field: str
) -> None:
    message = message_of(store, data, field)
    assert f"`{field}`" in message
    assert JAPANESE.search(message)
    for phrase in ENGLISH_PHRASES:
        assert phrase not in message


def test_number_in_text_field_message(store: FileQaStore) -> None:
    message = message_of(store, open_question(title=123), "title")
    assert "数として読まれました" in message
    assert "'123'" in message and "引用符で囲んで" in message
    assert "数として読まれました" in message_of(
        store, open_question(recommendation=1.5), "recommendation"
    )


def test_unquoted_date_message(store: FileQaStore) -> None:
    # 設計の例の文面
    message = message_of(store, with_history(date=datetime.date(2026, 12, 4)), "history[0].date")
    assert message.startswith("`history[0].date` が日付として読まれました。")
    assert "'2026-12-04'" in message and "引用符で囲んで" in message
    datetime_message = message_of(
        store, open_question(title=datetime.datetime(2026, 12, 4, 9)), "title"
    )
    assert "日付" in datetime_message and "引用符で囲んで" in datetime_message


def test_none_in_text_field_message(store: FileQaStore) -> None:
    message = message_of(store, open_question(background=None), "background")
    assert "値がありません" in message
    assert "''" in message


def test_bool_in_text_field_message(store: FileQaStore) -> None:
    message = message_of(store, open_question(recommendation=True), "recommendation")
    assert "true/false" in message
    assert "引用符で囲んで" in message


def test_selected_as_string_message_shows_list_example(store: FileQaStore) -> None:
    # 実測: `selected: A, C` は文字列 'A, C' として読まれる
    data = choice_question("複数可", answer={"selected": "A, C", "text": ""})
    message = message_of(store, data, "answer.selected")
    assert "並び" in message
    assert "[A, C]" in message


def test_none_list_message_suggests_empty_list(store: FileQaStore) -> None:
    message = message_of(store, choice_question(answer={"selected": None}), "answer.selected")
    assert "値がありません" in message
    assert "[]" in message
    # 選択肢は空にできないので、空の並びは勧めない
    choices_message = message_of(store, open_question(choices=None), "choices")
    assert "値がありません" in choices_message and "[]" not in choices_message


def test_mapping_expected_message_lists_item_names(store: FileQaStore) -> None:
    message = message_of(store, open_question(choices=["推奨どおり"]), "choices[0]")
    assert "id" in message and "text" in message
    assert "selected" in message_of(store, choice_question(answer="B"), "answer")


def test_string_bool_message(store: FileQaStore) -> None:
    data = with_choice(choice_question(), 1, recommended="true")
    message = message_of(store, data, "choices[1].recommended")
    assert "true" in message and "false" in message
    assert "引用符を付けず" in message


def test_missing_field_message(store: FileQaStore) -> None:
    data = open_question()
    del data["question"]
    assert "項目 `question` がありません" in message_of(store, data, "question")
    nested = choice_question(history=[{"date": "2026-12-04"}])
    assert "項目 `history[0].note` がありません" in message_of(store, nested, "history[0].note")


def test_extra_field_message(store: FileQaStore) -> None:
    data = open_question()
    data["理由"] = "作るかどうかが変わります。"
    message = message_of(store, data, "理由")
    assert "決められていない項目 `理由` があります" in message
    assert "字下げ" in message


def test_non_string_key_message(store: FileQaStore) -> None:
    data = open_question()
    data[1] = "数の項目名"
    message = message_of(store, data, "")
    assert "項目の名前" in message


def test_unknown_status_message_lists_allowed_values(store: FileQaStore) -> None:
    message = message_of(store, open_question(status="回答済み"), "status")
    assert "'回答済み'" in message
    for status in ("未回答", "回答済", "回答済(変更)", "確定", "取り下げ"):
        assert status in message
    none_message = message_of(store, open_question(status=None), "status")
    assert "値がありません" in none_message and "取り下げ" in none_message


def test_unknown_select_message_lists_allowed_values(store: FileQaStore) -> None:
    message = message_of(store, choice_question("ひとつだけ"), "select")
    assert "1 つだけ" in message and "複数可" in message


def test_version_type_message(store: FileQaStore) -> None:
    message = message_of(store, open_question(version="3"), "version")
    assert "整数" in message and "引用符を付けず" in message and "3" in message
    assert "true/false" in message_of(store, open_question(version=True), "version")


def test_id_mismatch_message_says_how_to_fix(store: FileQaStore) -> None:
    message = message_of(store, open_question(id="Q-04"), "id")
    assert "`Q-03` にしてください" in message


def test_interview_mismatch_message_says_how_to_fix(store: FileQaStore) -> None:
    message = message_of(store, open_question(interview="other-feature"), "interview")
    assert f"`{INTERVIEW}` にしてください" in message
    problems = validate_iv(store, interview_data(interview="other"))
    assert isinstance(problems, list)
    assert f"`{INTERVIEW}` にしてください" in problems[0].message


def test_interview_type_error_messages_are_japanese(store: FileQaStore) -> None:
    problems = validate_iv(store, interview_data(findings=["a", None], version="1"))
    assert isinstance(problems, list)
    assert [p.field for p in problems] == ["findings[1]", "version"]
    for problem in problems:
        assert f"`{problem.field}`" in problem.message
        for phrase in ENGLISH_PHRASES:
            assert phrase not in problem.message


# 誤りの文面の全体。利用者とエージェントは、この文だけを見てファイルを直す。
TEXT_AS_NUMBER = "のように引用符で囲んでください。"
WITHOUT_QUOTES = "のように、引用符を付けずに整数で書いてください。"
WRITE_TRUE_OR_FALSE = "true か false を、引用符を付けずに書いてください。"
AS_A_LIST = "並びとして、1 行に 1 つずつ `- ` で始めて書いてください。"
AS_MAPPING = "の項目を持つ組(「項目名: 値」の行)として書いてください。"
STATUS_FIX = "「未回答」「回答済」「回答済(変更)」「確定」「取り下げ」のどれかにしてください。"
SELECT_FIX = (
    "「1 つだけ」「複数可」のどれかにしてください。"
    "選択肢の無い質問なら、select の行を削除してください。"
)
SELECTED_READ = "`answer.selected` が文字列"
ID_SHAPE = "のように Q- と 2 桁以上の数字で書いてください。"


def picked(value: object) -> dict[str, Any]:
    return choice_question("複数可", answer={"selected": value, "text": ""})


def without(data: dict[str, Any], key: str) -> dict[str, Any]:
    return {name: value for name, value in data.items() if name != key}


EXACT_MESSAGES: list[tuple[str, dict[str, Any], str, str]] = [
    (
        "missing",
        without(open_question(), "question"),
        "question",
        "項目 `question` がありません。追加するか、字下げの誤りで前の項目の文章に"
        "入ってしまっていないか確認してください。",
    ),
    (
        "extra",
        {**open_question(), "理由": "x"},
        "理由",
        "決められていない項目 `理由` があります。字下げの誤りで文章の続きが項目に"
        "なっていないか、項目名の書き損じでないかを確認してください。"
        "不要な項目なら削除してください。",
    ),
    # 文章の項目に、文章でない値
    (
        "text-none",
        open_question(title=None),
        "title",
        "`title` に値がありません。文章を書くか、空にするなら '' と書いてください。",
    ),
    (
        "text-true",
        open_question(title=True),
        "title",
        f"`title` が true/false(真偽値)として読まれました。文章なら 'true' {TEXT_AS_NUMBER}",
    ),
    (
        "text-int",
        open_question(title=123),
        "title",
        f"`title` が数として読まれました。文章なら '123' {TEXT_AS_NUMBER}",
    ),
    (
        "text-date",
        open_question(title=datetime.date(2026, 12, 4)),
        "title",
        f"`title` が日付として読まれました。'2026-12-04' {TEXT_AS_NUMBER}",
    ),
    (
        "text-list",
        open_question(title=["a"]),
        "title",
        "`title` が並び(`- ` で始まる行)として読まれました。"
        "文章は 1 つの値として書いてください。複数行なら `|` の書き方にしてください。",
    ),
    (
        "text-mapping",
        open_question(title={"a": "b"}),
        "title",
        "`title` が「項目名: 値」の組として読まれました。"
        "文章に `: ` を含むときは、引用符で囲むか `|` の書き方にしてください。",
    ),
    # 並びの項目に、並びでない値。書いた記号を、そのまま並びの例にする
    (
        "selected-comma",
        picked("A, C"),
        "answer.selected",
        f"{SELECTED_READ} 'A, C' として読まれました。並びとして書いてください。例: [A, C]",
    ),
    (
        "selected-other-separators",
        picked("B、D E"),
        "answer.selected",
        f"{SELECTED_READ} 'B、D E' として読まれました。並びとして書いてください。例: [B, D, E]",
    ),
    (
        "selected-one",
        picked("B"),
        "answer.selected",
        f"{SELECTED_READ} 'B' として読まれました。並びとして書いてください。例: [B]",
    ),
    (
        "selected-no-letters",
        picked(","),
        "answer.selected",
        f"{SELECTED_READ} ',' として読まれました。並びとして書いてください。例: [A, C]",
    ),
    (
        "selected-none",
        picked(None),
        "answer.selected",
        "`answer.selected` に値がありません。並びとして書くか、空なら [] と書いてください。",
    ),
    (
        "choices-none",
        open_question(choices=None),
        "choices",
        "`choices` に値がありません。選択肢を、1 行に 1 つずつ `- id: …` で始めて書いてください。",
    ),
    (
        "list-as-text",
        open_question(history="x"),
        "history",
        f"`history` が文字列 'x' として読まれました。{AS_A_LIST}",
    ),
    # 組の項目に、組でない値
    (
        "choice-as-text",
        open_question(choices=["推奨どおり"]),
        "choices[0]",
        "`choices[0]` が文字列 '推奨どおり' として読まれました。"
        f"id、recommended、text {AS_MAPPING}",
    ),
    (
        "answer-as-text",
        choice_question(answer="B"),
        "answer",
        f"`answer` が文字列 'B' として読まれました。selected、text {AS_MAPPING}",
    ),
    (
        "history-as-text",
        choice_question(history=["確定。"]),
        "history[0]",
        f"`history[0]` が文字列 '確定。' として読まれました。date、note {AS_MAPPING}",
    ),
    (
        "recommended-as-text",
        with_choice(choice_question(), 1, recommended="true"),
        RECOMMENDED_FIELD,
        f"`{RECOMMENDED_FIELD}` が文字列 'true' として読まれました。{WRITE_TRUE_OR_FALSE}",
    ),
    # 決められた値の項目
    (
        "status-unknown",
        open_question(status="回答済み"),
        "status",
        f"`status` の値 '回答済み' は決められた値ではありません。{STATUS_FIX}",
    ),
    (
        "status-none",
        open_question(status=None),
        "status",
        f"`status` に値がありません。{STATUS_FIX}",
    ),
    (
        "select-unknown",
        choice_question("ひとつだけ"),
        "select",
        f"`select` の値 'ひとつだけ' は決められた値ではありません。{SELECT_FIX}",
    ),
    # 整数の項目。直し方の例には、書かれた数を使う
    (
        "version-none",
        open_question(version=None),
        "version",
        f"`version` に値がありません。1 {WITHOUT_QUOTES}",
    ),
    (
        "version-quoted",
        open_question(version=" 7 "),
        "version",
        f"`version` が文字列 ' 7 ' として読まれました。7 {WITHOUT_QUOTES}",
    ),
    (
        "version-not-a-number",
        open_question(version="v7"),
        "version",
        f"`version` が文字列 'v7' として読まれました。1 {WITHOUT_QUOTES}",
    ),
    (
        "version-whole-float",
        open_question(version=2.0),
        "version",
        f"`version` が小数 2.0 として読まれました。2 {WITHOUT_QUOTES}",
    ),
    (
        "version-fraction",
        open_question(version=2.5),
        "version",
        f"`version` が小数 2.5 として読まれました。1 {WITHOUT_QUOTES}",
    ),
    (
        "version-zero",
        open_question(version=0),
        "version",
        "バージョンの番号(version)は 1 以上にしてください。",
    ),
    # 読まれた値の見せ方: 改行は 1 行に収め、30 文字を超えたら切る
    (
        "shown-newline",
        open_question(status="回答\n済"),
        "status",
        f"`status` の値 '回答 済' は決められた値ではありません。{STATUS_FIX}",
    ),
    (
        "shown-30-characters",
        open_question(status="あ" * 30),
        "status",
        f"`status` の値 '{'あ' * 30}' は決められた値ではありません。{STATUS_FIX}",
    ),
    (
        "shown-31-characters",
        open_question(status="あ" * 31),
        "status",
        f"`status` の値 '{'あ' * 30}…' は決められた値ではありません。{STATUS_FIX}",
    ),
    # 項目どうしの整合
    (
        "id-mismatch",
        open_question(id="Q-04"),
        "id",
        "番号 `Q-04` がファイル名の番号 `Q-03` と合いません。`Q-03` にしてください。",
    ),
    (
        "interview-mismatch",
        open_question(interview="other"),
        "interview",
        f"インタビューの名前 `other` が、置き場所のフォルダの名前 `{INTERVIEW}` と合いません。"
        f"`{INTERVIEW}` にしてください。",
    ),
    (
        "settled-without-answer",
        choice_question(answer={"selected": [], "text": ""}),
        "answer",
        "状況が「確定」ですが、選択も自由入力もありません。回答を書くか、状況を見直してください。",
    ),
    (
        "settled-without-conclusion",
        choice_question(conclusion=""),
        "conclusion",
        "状況が「確定」のときは、結論の一文(conclusion)を書いてください。",
    ),
    (
        "history-date",
        with_history(date="12/4"),
        "history[0].date",
        "日付 `12/4` は '2026-12-04' のように YYYY-MM-DD の形で書いてください。",
    ),
    (
        "open-question-choices",
        open_question(choices=[]),
        "choices",
        "選び方(select)の無い質問は、選択肢を `推奨どおり` の 1 つだけにしてください(今は 0 個)。",
    ),
    (
        "open-question-choice-id",
        open_question(choices=[{"id": "A", "text": "案。"}]),
        "choices[0].id",
        "選び方(select)の無い質問の選択肢の記号は `推奨どおり` にしてください。",
    ),
    (
        "one-choice",
        choice_question(
            choices=[{"id": "A", "text": "案。", "recommended": True}],
            answer={"selected": ["A"], "text": ""},
        ),
        "choices",
        "選択肢は 2〜26 個にしてください(今は 1 個)。"
        "選択肢が 1 つなら、選び方(select)を削除して選択肢の無い質問にしてください。",
    ),
    (
        "choice-letter",
        with_choice(choice_question(), 2, id="D"),
        "choices[2].id",
        "3 番目の選択肢の記号 `D` は `C` にしてください(A から順に重複なく並べます)。",
    ),
    (
        "single-recommended",
        with_choice(choice_question(), 0, recommended=True),
        "choices",
        "選び方が「1 つだけ」の質問は、推奨(recommended: true)の選択肢を 1 つにしてください"
        "(今は 2 個)。",
    ),
    (
        "multi-recommended",
        with_choice(choice_question("複数可"), 1, recommended=False),
        "choices",
        "選び方が「複数可」の質問は、推奨(recommended: true)の選択肢を 1 つ以上にしてください。",
    ),
    (
        "selected-unknown",
        picked(["D"]),
        "answer.selected[0]",
        "選択の記号 `D` は選択肢にありません。A、B、C から選び、"
        "複数のときは 1 行に 1 つずつ `- A` の形で書いてください。",
    ),
    (
        "selected-twice",
        picked(["B", "B"]),
        "answer.selected",
        "選択に同じ記号が 2 回以上あります。1 回ずつにしてください。",
    ),
    (
        "selected-too-many",
        choice_question(answer={"selected": ["A", "B"], "text": ""}),
        "answer.selected",
        "選び方が「1 つだけ」の質問で、選択が 2 個あります。1 つにしてください。",
    ),
]


@pytest.mark.parametrize(
    ("data", "field", "message"),
    [case[1:] for case in EXACT_MESSAGES],
    ids=[case[0] for case in EXACT_MESSAGES],
)
def test_problem_is_exactly(
    store: FileQaStore, data: dict[str, Any], field: str, message: str
) -> None:
    assert check(store, data) == [Problem(file=FILE, field=field, message=message)]


def test_27_choices_report_the_count_and_not_a_missing_letter(store: FileQaStore) -> None:
    # 27 個目には記号が無いので、記号の誤りは出さず、数の誤りだけを伝える
    letters = [chr(ord("A") + index) for index in range(26)]
    choices = [{"id": x, "text": "案", "recommended": x == "A"} for x in [*letters, "AA"]]
    assert check(store, choice_question(choices=choices)) == [
        Problem(
            file=FILE,
            field="choices",
            message=(
                "選択肢は 2〜26 個にしてください(今は 27 個)。"
                "選択肢が 1 つなら、選び方(select)を削除して選択肢の無い質問にしてください。"
            ),
        )
    ]


def test_interview_mismatch_and_version_are_reported_exactly(store: FileQaStore) -> None:
    assert validate_iv(store, interview_data(interview="other", version=0)) == [
        Problem(
            file=INTERVIEW_FILE,
            field="interview",
            message=(
                f"インタビューの名前 `other` が、置き場所のフォルダの名前 `{INTERVIEW}` と"
                f"合いません。`{INTERVIEW}` にしてください。"
            ),
        ),
        Problem(
            file=INTERVIEW_FILE,
            field="version",
            message="バージョンの番号(version)は 1 以上にしてください。",
        ),
    ]


def test_notice_is_exactly(store: FileQaStore) -> None:
    assert notices_of(store, choice_question(status="未回答", conclusion="")) == [
        Problem(
            file=FILE,
            field="answer",
            message=(
                "状況が「未回答」ですが、選択または自由入力があります。"
                "回答として受け取り、状況を「回答済」にしてください。"
            ),
            severity="notice",
        )
    ]


# --- 窓口が YAML を読む段で断る値(検査の関数は、どんな値を渡されても例外を出さない)--------------


@pytest.mark.parametrize("data", [None, "id: Q-03", ["id"], 3], ids=["none", "text", "list", "int"])
def test_validators_refuse_a_value_that_is_not_a_mapping(data: object) -> None:
    problem = Problem(
        file="f", field="", message="ファイルの最上位が「項目名: 値」の並びになっていません。"
    )
    assert validate_question(data, file="f", expected_id="Q-03", interview=INTERVIEW) == [problem]
    assert validate_interview(data, file="f", interview=INTERVIEW) == [problem]


def check_value(data: object, expected_id: str = "Q-03") -> QuestionRecord | list[Problem]:
    return validate_question(data, file=FILE, expected_id=expected_id, interview=INTERVIEW)


def test_number_keys_are_named_and_not_read_as_list_positions() -> None:
    fix = "が文字列ではありません。決められた英語の項目名で書いてください。"
    assert check_value({**open_question(), 1: "x"}) == [
        Problem(file=FILE, field="1", message=f"項目名 `1` {fix}")
    ]
    data = open_question()
    data["choices"] = [{**data["choices"][0], 1: "x"}]
    assert check_value(data) == [
        Problem(file=FILE, field="choices[0].1", message=f"項目名 `choices[0].1` {fix}")
    ]


def test_id_that_matches_the_file_but_not_the_shape_is_error() -> None:
    assert check_value(open_question(id="Q3"), "Q3") == [
        Problem(file=FILE, field="id", message=f"番号 `Q3` は `Q-01` {ID_SHAPE}")
    ]


# --- 3.2 / 3.4: 一覧の記録(一覧のファイルの作り直しで見る)------------------

STATUS_ORDER = ["未回答", "回答済", "回答済(変更)", "確定", "取り下げ"]


def record(store: FileQaStore, question_id: str, **changes: Any) -> QuestionRecord:
    result = check(store, open_question(id=question_id, **changes), expected_id=question_id)
    assert isinstance(result, QuestionRecord), result
    return result


def settled(store: FileQaStore, question_id: str, status: str = "確定") -> QuestionRecord:
    return record(
        store,
        question_id,
        status=status,
        answer={"selected": ["推奨どおり"], "text": ""},
        conclusion=f"{question_id} の結論。",
    )


def index_of(store: FileQaStore) -> dict[str, Any]:
    """一覧のファイルを作り直し、書かれた内容を読む。"""
    assert store.rebuild_index(INTERVIEW) == "written"
    return qa_yaml.load(files.read_text(store.directory(INTERVIEW) / "index.yaml"))


def test_index_orders_questions_by_number_not_text(store: FileQaStore) -> None:
    # 3.2: Q-10 は Q-02 の後(文字の順なら前になる)
    for question_id in ("Q-10", "Q-02", "Q-100", "Q-01", "Q-11"):
        record(store, question_id)
    index = index_of(store)
    assert index["interview"] == INTERVIEW
    assert [entry["id"] for entry in index["questions"]] == [
        "Q-01",
        "Q-02",
        "Q-10",
        "Q-11",
        "Q-100",
    ]


def test_index_puts_ids_of_another_shape_last(store: FileQaStore) -> None:
    # 検査を通さずに作った記録でも、一覧を作れる。番号の形でない物は、文字の順で最後に並べる
    known = record(store, "Q-02")
    others = [known.model_copy(update={"id": name}) for name in ("memo", "A-1", "Q-10")]
    index = make_index(INTERVIEW, [*others, known])
    assert [entry.id for entry in index.questions] == ["Q-02", "Q-10", "A-1", "memo"]


def test_index_entries_carry_title_status_and_conclusion(store: FileQaStore) -> None:
    settled(store, "Q-01")
    record(store, "Q-02", title="二つ目")
    first, second = index_of(store)["questions"]
    assert first == {
        "id": "Q-01",
        "title": "困っていること",
        "status": "確定",
        "conclusion": "Q-01 の結論。",
    }
    assert (second["title"], second["status"], second["conclusion"]) == ("二つ目", "未回答", "")


def test_index_counts_every_status_in_order(store: FileQaStore) -> None:
    # 3.4: 0 件の状況も持つ。順序は状況の定義の順
    settled(store, "Q-01")
    settled(store, "Q-02")
    record(store, "Q-03")
    settled(store, "Q-04", "取り下げ")
    assert list(index_of(store)["counts"].items()) == [
        ("未回答", 1),
        ("回答済", 0),
        ("回答済(変更)", 0),
        ("確定", 2),
        ("取り下げ", 1),
    ]


@pytest.mark.parametrize(
    ("conclusion", "expected"),
    [
        ("A にする。\n", "A にする。"),  # 12.1: 1 行の文は末尾の改行を落とす
        ("A にする。\n\n", "A にする。"),
        ("A にする。", "A にする。"),
        ("A にする。\nB は後で。\n", "A にする。\nB は後で。\n"),  # 12.2: 複数行はそのまま
        ("A にする。\nB は後で。", "A にする。\nB は後で。"),
        ("", ""),  # 空は空のまま
        ("A にする。 \n", "A にする。 "),  # 落とすのは改行だけ
        ("案は X\n", "案は X"),
    ],
    ids=[
        "one-line-newline",
        "one-line-two-newlines",
        "one-line-no-newline",
        "two-lines-newline",
        "two-lines-no-newline",
        "empty",
        "trailing-space-kept",
        "ends-with-a-letter",
    ],
)
def test_index_conclusion(store: FileQaStore, conclusion: str, expected: str) -> None:
    status = "確定" if conclusion else "未回答"
    answer = {"selected": ["推奨どおり"] if conclusion else [], "text": ""}
    record(store, "Q-01", status=status, answer=answer, conclusion=conclusion)
    result = index_of(store)["questions"][0]["conclusion"]
    assert result == expected
    assert result.rstrip("\n") == conclusion.rstrip("\n")  # 12.3


def test_index_of_no_questions(store: FileQaStore) -> None:
    index = index_of(store)
    assert index["questions"] == []
    assert list(index["counts"]) == STATUS_ORDER
    assert set(index["counts"].values()) == {0}


# --- 書き出しの形: 決まった項目の順(put と一覧の作り直しで見る)----------------


def assert_plain(value: object) -> None:
    # YAML に書き出せる素の値だけでできている(日付や None が混ざらない)
    if isinstance(value, dict):
        for key, item in value.items():
            assert type(key) is str
            assert_plain(item)
    elif isinstance(value, list):
        for item in value:
            assert_plain(item)
    else:
        assert type(value) in (str, int, bool), repr(value)


def test_written_question_keeps_field_order_and_values(store: FileQaStore) -> None:
    # 書き出しの順序と、将来のデータベースの 1 件の形を決めるので、設計の順に固定する
    parsed = check(store, choice_question())
    assert isinstance(parsed, QuestionRecord)
    data = written(store, parsed)
    assert list(data) == [
        "id", "interview", "title", "status", "select", "background", "question", "why",
        "choices", "recommendation", "if_no_answer", "answer", "conclusion", "history", "version",
    ]  # fmt: skip
    assert data == {**choice_question(), "version": 4}
    assert [list(choice) for choice in data["choices"]] == [["id", "recommended", "text"]] * 3
    assert list(data["answer"]) == ["selected", "text"]
    assert list(data["history"][0]) == ["date", "note"]
    assert_plain(data)


def test_written_question_round_trips(store: FileQaStore) -> None:
    multi = with_choice(choice_question("複数可", status="回答済"), 0, recommended=True)
    for source in (choice_question(), open_question(), multi):
        parsed = check(store, source)
        assert isinstance(parsed, QuestionRecord), parsed
        written(store, parsed)
        assert store.get(INTERVIEW, "Q-03") == parsed.model_copy(
            update={"version": parsed.version + 1}
        )


def test_written_open_question_omits_select(store: FileQaStore) -> None:
    # 1.4: 選び方は選択肢のある質問だけが持つ。None を書くと `select: null` の行が残る
    parsed = check(store, open_question())
    assert isinstance(parsed, QuestionRecord)
    data = written(store, parsed)
    assert "select" not in data
    assert list(data) == [
        "id", "interview", "title", "status", "background", "question", "why", "choices",
        "recommendation", "if_no_answer", "answer", "conclusion", "history", "version",
    ]  # fmt: skip
    assert_plain(data)


def test_written_index_keeps_field_and_status_order(store: FileQaStore) -> None:
    # 状況の数は、質問の並びによらず状況の定義の順に並べる(書き出しを決まった形にする。3.7)
    settled(store, "Q-02")
    record(store, "Q-01")
    data = index_of(store)
    assert list(data) == ["interview", "counts", "questions"]
    assert list(data["counts"]) == STATUS_ORDER
    assert data["questions"] == [
        {"id": "Q-01", "title": "困っていること", "status": "未回答", "conclusion": ""},
        {"id": "Q-02", "title": "困っていること", "status": "確定", "conclusion": "Q-02 の結論。"},
    ]
    assert [list(entry) for entry in data["questions"]] == [
        ["id", "title", "status", "conclusion"]
    ] * 2
    assert_plain(data)
