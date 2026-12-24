"""qa.py の単体テスト。QA の記録を API の形にする組み立てと、画面からの回答の保存を確かめる。

- 読む: 面談の項目、質問の構造化した項目、読めない質問(その番号の場所)、面談の誤り(8.1〜8.3、
  8.6、8.7)。選び方と推奨どおりの選択肢の見せ方。版は str(version)。
- 保存: 状況の移り変わり(9.1)、版の番号(9.2)、ほかの項目を変えない(9.3)、確定からの変更の
  経緯(9.4)、一覧の作り直し(9.5)、衝突(9.6)、取り下げ・壊れた質問・選択の誤り・書けない文字の
  拒否(9.8、9.9)、何も変わらない保存で版を増やさない。
"""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa, qa_store, qa_yaml
from kiro_spec.qa_store import FileQaStore

pytestmark = pytest.mark.usefixtures("fake_file_sync")

INTERVIEW = "sample-feature"
TODAY = date(2026, 12, 4)


def question_data(qid: str = "Q-01", **changes: Any) -> dict[str, Any]:
    """選択肢のある(1 つだけ)、検査に通る質問の例。"""
    data: dict[str, Any] = {
        "id": qid,
        "interview": INTERVIEW,
        "title": f"{qid} の件名",
        "status": "未回答",
        "select": "1 つだけ",
        "background": "背景の文章。\n二行目。\n",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "recommended": True, "text": "A にする。"},
            {"id": "B", "recommended": False, "text": "B にする。"},
            {"id": "C", "recommended": False, "text": "C にする。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


def open_question_data(qid: str = "Q-02", **changes: Any) -> dict[str, Any]:
    """選択肢の無い質問(`推奨どおり` の 1 つだけ)。ファイルでは recommended を省いてもよい。"""
    data = question_data(qid, choices=[{"id": "推奨どおり", "text": "推奨どおりにする。"}])
    del data["select"]
    data.update(changes)
    return data


def interview_data(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "interview": INTERVIEW,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": ["分かったこと。"],
        "assumptions": ["前提。"],
        "version": 1,
    }
    data.update(changes)
    return data


def qa_dir(project: Path) -> Path:
    return project / ".kiro" / "specs" / INTERVIEW / "qa"


def write(project: Path, name: str, content: str | dict[str, Any]) -> Path:
    path = qa_dir(project) / name
    files.make_dir(path.parent)
    files.write_text_atomic(path, content if isinstance(content, str) else qa_yaml.dump(content))
    return path


def stored(project: Path, qid: str = "Q-01") -> dict[str, object]:
    return qa_yaml.load(files.read_text(qa_dir(project) / f"{qid}.yaml"))


@pytest.fixture
def project(mem_dir: Path) -> Path:
    write(mem_dir, "interview.yaml", interview_data())
    write(mem_dir, "Q-01.yaml", question_data("Q-01"))
    write(mem_dir, "Q-02.yaml", open_question_data("Q-02"))
    return mem_dir


@pytest.fixture
def store(project: Path) -> FileQaStore:
    return FileQaStore(project)


def save(store: qa_store.QaStore, qid: str = "Q-01", **kwargs: Any) -> qa.QaQuestionOut:
    kwargs.setdefault("text", "")
    kwargs.setdefault("selected", None)
    if "base_rev" not in kwargs:
        kwargs["base_rev"] = str(store.get(INTERVIEW, qid).version)
    return qa.save_answer(store, INTERVIEW, qid, today=TODAY, **kwargs)


# --- 読む ---------------------------------------------------------------------------------------


def test_read_record_returns_interview_and_structured_questions(store: FileQaStore) -> None:
    record = qa.read_record(store, INTERVIEW)

    assert record["interview"] == {
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": ["分かったこと。"],
        "assumptions": ["前提。"],
    }
    assert record["interview_problems"] == []
    first = record["questions"][0]
    assert first == {
        "kind": "question",
        "id": "Q-01",
        "title": "Q-01 の件名",
        "status": "未回答",
        "select": "single",
        "background": "背景の文章。\n二行目。\n",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "text": "A にする。", "recommended": True, "selected": False},
            {"id": "B", "text": "B にする。", "recommended": False, "selected": False},
            {"id": "C", "text": "C にする。", "recommended": False, "selected": False},
        ],
        "recommendation": "A。",
        "answer": "",
        "conclusion": "",
        "history": [],
        "rev": "1",
    }
    # API の形は保存先の形に頼らない(10.6): 面談の名前や版の番号そのものは返さない。
    assert "interview" not in first and "version" not in first


def test_read_record_maps_select_and_open_question(project: Path, store: FileQaStore) -> None:
    write(project, "Q-03.yaml", question_data("Q-03", select="複数可"))

    questions = qa.read_record(store, INTERVIEW)["questions"]

    assert [(q["id"], q["select"]) for q in questions if q["kind"] == "question"] == [
        ("Q-01", "single"),
        ("Q-02", None),
        ("Q-03", "multi"),
    ]
    # `推奨どおり` の選択肢は、ファイルで recommended を省いても、常に推奨として返す。
    open_choices = questions[1]["choices"]
    assert open_choices == [
        {"id": "推奨どおり", "text": "推奨どおりにする。", "recommended": True, "selected": False}
    ]


def test_read_record_reports_answer_selection_history_and_rev(
    project: Path, store: FileQaStore
) -> None:
    write(
        project,
        "Q-01.yaml",
        question_data(
            status="確定",
            answer={"selected": ["B"], "text": "補足。"},
            conclusion="B にする。",
            history=[{"date": "2026-12-01", "note": "B で確定。"}],
            version=7,
        ),
    )

    question = qa.read_record(store, INTERVIEW)["questions"][0]

    assert question["kind"] == "question"
    assert question["answer"] == "補足。"
    assert [c["id"] for c in question["choices"] if c["selected"]] == ["B"]
    assert question["conclusion"] == "B にする。"
    assert question["history"] == [{"date": "2026-12-01", "note": "B で確定。"}]
    assert question["rev"] == "7"


def test_read_record_puts_broken_question_in_place(project: Path, store: FileQaStore) -> None:
    broken_text = "id: Q-02\nstatus: [壊れた\n"
    write(project, "Q-02.yaml", broken_text)
    write(project, "Q-03.yaml", question_data("Q-03"))

    questions = qa.read_record(store, INTERVIEW)["questions"]

    assert [(q["kind"], q["id"]) for q in questions] == [
        ("question", "Q-01"),
        ("broken", "Q-02"),
        ("question", "Q-03"),
    ]
    broken = questions[1]
    assert broken["kind"] == "broken"
    assert broken["file"] == f".kiro/specs/{INTERVIEW}/qa/Q-02.yaml"
    assert broken["text"] == broken_text
    assert broken["problems"]
    problem = broken["problems"][0]
    assert set(problem) == {"file", "field", "message", "severity"}
    assert problem["file"] == broken["file"]
    assert problem["severity"] == "error"


def test_read_record_without_interview_returns_null_and_problems(
    project: Path, store: FileQaStore
) -> None:
    files.remove(qa_dir(project) / "interview.yaml")

    record = qa.read_record(store, INTERVIEW)

    assert record["interview"] is None
    assert record["interview_problems"]
    assert record["interview_problems"][0]["file"] == f".kiro/specs/{INTERVIEW}/qa/interview.yaml"
    # 面談のファイルが無くても、質問は通常どおり返す(8.7)。
    assert [q["id"] for q in record["questions"]] == ["Q-01", "Q-02"]


def test_read_record_of_missing_interview_is_not_found(mem_dir: Path) -> None:
    with pytest.raises(qa.NotFound):
        qa.read_record(FileQaStore(mem_dir), INTERVIEW)


# --- 保存: 状況の移り変わり ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("before", "text", "selected", "after"),
    [
        ("未回答", "答え", None, "回答済"),
        ("未回答", "", ["A"], "回答済"),
        ("回答済", "別の答え", None, "回答済"),
        ("回答済(変更)", "別の答え", None, "回答済(変更)"),
        ("確定", "別の答え", None, "回答済(変更)"),
        ("回答済", "", [], "未回答"),
        ("確定", "", [], "未回答"),
    ],
    ids=[
        "unanswered-text-to-answered",
        "unanswered-selection-to-answered",
        "answered-stays-answered",
        "answered-changed-stays",
        "settled-to-answered-changed",
        "answered-cleared-to-unanswered",
        "settled-cleared-to-unanswered",
    ],
)
def test_save_moves_status(
    project: Path,
    store: FileQaStore,
    before: str,
    text: str,
    selected: list[str] | None,
    after: str,
) -> None:
    answer = {"selected": [], "text": ""}
    if before != "未回答":
        answer = {"selected": ["B"], "text": "元"}
    conclusion = "B にする。" if before == "確定" else ""
    write(project, "Q-01.yaml", question_data(status=before, answer=answer, conclusion=conclusion))

    result = save(store, text=text, selected=selected)

    assert result["status"] == after
    assert stored(project)["status"] == after


def test_save_writes_answer_and_bumps_version_keeping_other_fields(
    project: Path, store: FileQaStore
) -> None:
    before = stored(project)

    result = save(store, text="一行目\n二行目", selected=["C"], base_rev="1")

    assert result["answer"] == "一行目\n二行目"
    assert [c["id"] for c in result["choices"] if c["selected"]] == ["C"]
    assert result["rev"] == "2"
    after = stored(project)
    assert after["answer"] == {"selected": ["C"], "text": "一行目\n二行目"}
    assert after["version"] == 2
    # 質問文・選択肢・推奨・経緯は変えない(9.3)。
    unchanged = {key for key in before if key not in ("answer", "status", "version")}
    assert {key: after[key] for key in unchanged} == {key: before[key] for key in unchanged}


def test_save_keeps_selection_when_selected_is_none(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", question_data(status="回答済", answer={"selected": ["B"]}))

    result = save(store, text="補足")

    assert [c["id"] for c in result["choices"] if c["selected"]] == ["B"]
    assert stored(project)["answer"] == {"selected": ["B"], "text": "補足"}


def test_save_orders_selection_by_choices(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", question_data(select="複数可"))

    save(store, selected=["C", "A"])

    assert stored(project)["answer"] == {"selected": ["A", "C"], "text": ""}


def test_save_normalizes_line_breaks_and_trims_blank_edges(
    project: Path, store: FileQaStore
) -> None:
    result = save(store, text="\r\n\n  一行目\r\n二行目\r三行目\n\n")

    assert result["answer"] == "  一行目\n二行目\n三行目"
    assert stored(project)["answer"] == {"selected": [], "text": "  一行目\n二行目\n三行目"}


def test_save_treats_whitespace_only_text_as_empty(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", question_data(status="回答済", answer={"text": "元"}))

    result = save(store, text=" \n \n")

    assert result["status"] == "未回答"
    assert result["answer"] == ""


def test_save_on_open_question_accepts_recommended_as_is(project: Path, store: FileQaStore) -> None:
    result = save(store, "Q-02", selected=["推奨どおり"])

    assert result["status"] == "回答済"
    assert result["select"] is None
    assert result["choices"] == [
        {"id": "推奨どおり", "text": "推奨どおりにする。", "recommended": True, "selected": True}
    ]


def test_save_rebuilds_index(project: Path, store: FileQaStore) -> None:
    save(store, text="答え")

    index = qa_yaml.load(files.read_text(qa_dir(project) / "index.yaml"))
    assert index["questions"][0] == {
        "id": "Q-01",
        "title": "Q-01 の件名",
        "status": "回答済",
        "conclusion": "",
    }


# --- 保存: 何も変わらない保存 -------------------------------------------------------------------


def test_save_without_change_returns_current_without_bumping_version(
    project: Path, store: FileQaStore
) -> None:
    write(
        project,
        "Q-01.yaml",
        question_data(
            status="確定", answer={"selected": ["B"], "text": "元"}, conclusion="B。", version=4
        ),
    )
    before = files.read_bytes(qa_dir(project) / "Q-01.yaml")

    for selected in (None, ["B"]):
        result = save(store, text="元\r\n", selected=selected)
        assert result["status"] == "確定"
        assert result["rev"] == "4"
    assert files.read_bytes(qa_dir(project) / "Q-01.yaml") == before


def test_save_same_text_as_agent_block_scalar_is_unchanged(
    project: Path, store: FileQaStore
) -> None:
    # エージェントが `text: |` で書くと末尾に改行が付く。画面は前後の空行を除いて送るので、
    # 両方をそろえて比べないと、同じ内容の送信で確定が回答済(変更)に移ってしまう。
    answer = {"selected": ["B"], "text": "1 行目\n2 行目\n"}
    data = question_data(status="確定", answer=answer, conclusion="B。", version=4)
    path = write(project, "Q-01.yaml", data)
    assert "text: |\n" in files.read_text(path)
    assert store.get(INTERVIEW, "Q-01").answer.text == "1 行目\n2 行目\n"
    before = files.read_bytes(path)

    result = save(store, text="1 行目\n2 行目", selected=["B"])

    assert result["status"] == "確定"
    assert result["rev"] == "4"
    assert files.read_bytes(path) == before


# --- 保存: 確定からの変更の経緯 -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "note"),
    [
        ({"selected": ["A", "C"], "text": "文章"}, "変更前の回答: 選択 A, C / 文章"),
        ({"selected": ["A"], "text": ""}, "変更前の回答: 選択 A"),
        ({"selected": [], "text": "文章"}, "変更前の回答: 文章"),
        (
            {"selected": [], "text": "一行目。\n\n  二行目。\n三行目。\n"},
            "変更前の回答: 一行目。 二行目。 三行目。",
        ),
        ({"selected": ["B"], "text": "一\n二"}, "変更前の回答: 選択 B / 一 二"),
        ({"selected": [], "text": "a  b\n c"}, "変更前の回答: a  b c"),
    ],
    ids=[
        "selections-and-text",
        "selection-only",
        "text-only",
        "multiline-text-joined",
        "selection-and-two-lines",
        "spaces-inside-a-line-kept",
    ],
)
def test_change_from_settled_appends_history(
    project: Path, store: FileQaStore, answer: dict[str, Any], note: str
) -> None:
    write(
        project,
        "Q-01.yaml",
        question_data(
            select="複数可",
            status="確定",
            answer=answer,
            conclusion="決まった。",
            history=[{"date": "2026-11-30", "note": "前の経緯。"}],
        ),
    )

    result = save(store, text="新しい答え", selected=["B"])

    assert result["history"] == [
        {"date": "2026-11-30", "note": "前の経緯。"},
        {"date": "2026-12-04", "note": note},
    ]
    assert stored(project)["history"] == result["history"]


def test_change_from_settled_open_question_writes_recommended_as_is(
    project: Path, store: FileQaStore
) -> None:
    write(
        project,
        "Q-02.yaml",
        open_question_data(
            status="確定", answer={"selected": ["推奨どおり"]}, conclusion="推奨どおり。"
        ),
    )

    result = save(store, "Q-02", text="やはり別にする", selected=[])

    assert result["history"] == [{"date": "2026-12-04", "note": "変更前の回答: 選択 推奨どおり"}]


def test_change_from_settled_with_empty_previous_answer_writes_empty_mark(
    project: Path, store: FileQaStore
) -> None:
    # 確定で回答が空のファイルは検査に通らない(5.10)ので、窓口を通さずに記録を渡す。
    record = (
        qa_store.FileQaStore(project)
        .get(INTERVIEW, "Q-01")
        .model_copy(update={"status": "確定", "conclusion": "決まった。"})
    )

    class Fake:
        def get(self, interview: str, question_id: str) -> Any:
            return record

        def list(self, interview: str) -> Any:
            raise AssertionError

        def put(self, new: Any, expected_version: int) -> Any:
            return new

    result = qa.save_answer(
        Fake(), INTERVIEW, "Q-01", text="答え", selected=None, base_rev="1", today=TODAY
    )

    assert result["history"] == [{"date": "2026-12-04", "note": "変更前の回答: (空)"}]


def test_change_from_non_settled_does_not_append_history(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", question_data(status="回答済(変更)", answer={"text": "元"}))

    assert save(store, text="新しい")["history"] == []


def test_history_uses_today_when_not_given(project: Path, store: FileQaStore) -> None:
    write(
        project,
        "Q-01.yaml",
        question_data(status="確定", answer={"text": "元"}, conclusion="決まった。"),
    )

    result = qa.save_answer(store, INTERVIEW, "Q-01", text="新", selected=None, base_rev="1")

    assert result["history"][-1]["date"] == date.today().isoformat()


# --- 保存: 拒否 ---------------------------------------------------------------------------------


def test_save_with_stale_rev_raises_conflict_with_current(
    project: Path, store: FileQaStore
) -> None:
    save(store, text="先の回答", base_rev="1")
    before = files.read_bytes(qa_dir(project) / "Q-01.yaml")

    with pytest.raises(qa.Conflict) as caught:
        save(store, text="後の回答", base_rev="1")

    assert str(caught.value) == "Q-01 was changed (rev 2)"
    assert caught.value.current["answer"] == "先の回答"
    assert caught.value.current["rev"] == "2"
    assert files.read_bytes(qa_dir(project) / "Q-01.yaml") == before


def test_version_conflict_inside_put_raises_conflict(project: Path, store: FileQaStore) -> None:
    # qa.py が比べた後、put がロックの中で比べるまでの間に、ほかの書き手が書いた場合。
    class Racing:
        def get(self, interview: str, question_id: str) -> Any:
            return store.get(interview, question_id)

        def list(self, interview: str) -> Any:
            return store.list(interview)

        def put(self, record: Any, expected_version: int) -> Any:
            write(project, "Q-01.yaml", question_data(answer={"text": "割り込み"}, version=2))
            return store.put(record, expected_version)

    with pytest.raises(qa.Conflict) as caught:
        qa.save_answer(Racing(), INTERVIEW, "Q-01", text="x", selected=None, base_rev="1")

    assert caught.value.current["answer"] == "割り込み"
    assert stored(project)["answer"] == {"text": "割り込み"}
    assert stored(project)["version"] == 2


def test_save_to_withdrawn_question_is_refused(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", question_data(status="取り下げ", conclusion="やめた。"))
    before = files.read_bytes(qa_dir(project) / "Q-01.yaml")

    with pytest.raises(qa.Withdrawn) as caught:
        save(store, text="答え", base_rev="1")

    assert str(caught.value) == "Q-01 は取り下げた質問なので、回答を保存できません。"

    assert files.read_bytes(qa_dir(project) / "Q-01.yaml") == before


def test_save_to_broken_question_is_refused(project: Path, store: FileQaStore) -> None:
    write(project, "Q-01.yaml", "id: [Q-01\n")
    with pytest.raises(qa_store.Invalid) as broken:
        store.get(INTERVIEW, "Q-01")

    with pytest.raises(qa.Invalid) as caught:
        save(store, text="答え", base_rev="1")

    # 画面には、質問のファイルのどこが壊れているかを、窓口の誤りの文のまま伝える。
    [problem] = broken.value.problems
    assert str(caught.value) == f".kiro/specs/{INTERVIEW}/qa/Q-01.yaml: : {problem.message}"
    assert files.read_text(qa_dir(project) / "Q-01.yaml") == "id: [Q-01\n"


def test_save_to_missing_question_is_not_found(store: FileQaStore) -> None:
    with pytest.raises(qa.NotFound):
        qa.save_answer(store, INTERVIEW, "Q-09", text="x", selected=None, base_rev="1")


@pytest.mark.parametrize(
    ("qid", "selected", "message"),
    [
        ("Q-01", ["Z"], "Q-01 に選択肢 Z はありません。A, B, C から選んでください。"),
        ("Q-01", ["Z", "A", "Y"], "Q-01 に選択肢 Z, Y はありません。A, B, C から選んでください。"),
        ("Q-01", ["A", "A"], "Q-01 の選択に、同じ記号が 2 回以上あります。"),
        ("Q-01", ["A", "B"], "Q-01 は 1 つだけ選ぶ質問です。"),
        (
            "Q-01",
            ["推奨どおり"],
            "Q-01 に選択肢 推奨どおり はありません。A, B, C から選んでください。",
        ),
        ("Q-02", ["A"], "Q-02 に選択肢 A はありません。推奨どおり から選んでください。"),
    ],
)
def test_save_with_invalid_selection_is_refused(
    project: Path, store: FileQaStore, qid: str, selected: list[str], message: str
) -> None:
    before = files.read_bytes(qa_dir(project) / f"{qid}.yaml")

    with pytest.raises(qa.Invalid) as caught:
        save(store, qid, selected=selected, base_rev="1")

    assert str(caught.value) == message
    assert files.read_bytes(qa_dir(project) / f"{qid}.yaml") == before


@pytest.mark.parametrize(
    ("text", "code"),
    [("\x00", "U+0000"), ("a\u2028b", "U+2028"), ("\x1b[31m", "U+001B")],
    ids=["U+0000", "U+2028", "escape-sequence"],
)
def test_save_with_unwritable_characters_is_refused(
    project: Path, store: FileQaStore, text: str, code: str
) -> None:
    before = files.read_bytes(qa_dir(project) / "Q-01.yaml")

    with pytest.raises(qa.Invalid) as caught:
        save(store, text=text, base_rev="1")

    assert str(caught.value) == (
        f".kiro/specs/{INTERVIEW}/qa/Q-01.yaml: : 「answer.text」に、"
        f"保存できない文字({code})があります。その文字を削除してから保存してください。"
    )

    assert files.read_bytes(qa_dir(project) / "Q-01.yaml") == before
    assert not files.exists(qa_dir(project) / "index.yaml")


def test_saved_answer_is_returned_when_only_index_rebuild_fails(
    project: Path, store: FileQaStore
) -> None:
    # put が質問のファイルを置き換えた後、一覧の書き込みだけが OSError で失敗した場合(2.4 の
    # 持ち越し)。回答は保存済みなので、失敗にせず保存した質問を返す。一覧の場所をフォルダに
    # して、置き換えを本当に失敗させる。
    files.make_dir(qa_dir(project) / "index.yaml")

    result = save(store, text="答え", base_rev="1")

    assert result["answer"] == "答え"
    assert result["rev"] == "2"
    assert stored(project)["version"] == 2


def test_failed_question_write_still_raises(project: Path, store: FileQaStore) -> None:
    # 質問のファイルが書けない(フォルダに書き込めない)ときは、保存の失敗として伝える。
    folder = qa_dir(project)
    files.chmod(folder, 0o555)
    try:
        with pytest.raises(OSError):
            save(store, text="答え", base_rev="1")
    finally:
        files.chmod(folder, 0o755)

    assert stored(project)["version"] == 1
    assert sorted(path.name for path in files.list_dir(folder)) == [
        "Q-01.yaml",
        "Q-02.yaml",
        "interview.yaml",
    ]


def test_failed_write_raises_when_the_question_cannot_be_read_back(
    project: Path, store: FileQaStore
) -> None:
    # 書き込みに失敗し、質問のファイルも無くなっているときは、保存できたと言わない。
    class Failing:
        def get(self, interview: str, question_id: str) -> Any:
            return store.get(interview, question_id)

        def list(self, interview: str) -> Any:
            return store.list(interview)

        def put(self, record: Any, expected_version: int) -> Any:
            files.remove(qa_dir(project) / "Q-01.yaml")
            raise OSError("書けない")

    with pytest.raises(OSError, match="^書けない$"):
        qa.save_answer(Failing(), INTERVIEW, "Q-01", text="答え", selected=None, base_rev="1")
