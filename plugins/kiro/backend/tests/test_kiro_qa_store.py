"""qa_store.py の単体テスト。ファイルによる保存の窓口(FileQaStore)の契約を確かめる。

- 3 つの操作(get / list / put)と、版の番号による衝突(10.4、10.5)
- 置き場所の制限(決まった名前と、シンボリックリンクの先。8.12)
- 一覧のファイルの作り直し(誤りがあれば書かない、同じなら書かない。3.6〜3.8)と、list が一覧の
  ファイルを読まないこと(8.4、8.8)

ファイルの確定と錠は偽物(fake_file_sync)にする。本物の確定と、ロックによるプロセスをまたいだ
書き込みの直列化(9.5)は、test_kiro_boundary_qa_store_files.py が確かめる。
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa_model, qa_store, qa_yaml, specs
from kiro_spec.qa_model import Answer, Problem, QuestionRecord
from kiro_spec.qa_store import (
    Broken,
    FileQaStore,
    Invalid,
    Listing,
    NotFound,
    QaStore,
    VersionConflict,
)

INTERVIEW = "sample-feature"
QA = f".kiro/specs/{INTERVIEW}/qa"

pytestmark = pytest.mark.usefixtures("fake_file_sync")


def question_data(qid: str = "Q-01", **changes: Any) -> dict[str, Any]:
    """選択肢のある、検査に通る質問の例。"""
    data: dict[str, Any] = {
        "id": qid,
        "interview": INTERVIEW,
        "title": f"{qid} の件名",
        "status": "未回答",
        "select": "1 つだけ",
        "background": "背景の文章。\n",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "recommended": True, "text": "A にする。"},
            {"id": "B", "recommended": False, "text": "B にする。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


def interview_data(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "interview": INTERVIEW,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": ["分かったこと。"],
        "assumptions": [],
        "version": 1,
    }
    data.update(changes)
    return data


def qa_dir(project: Path, interview: str = INTERVIEW) -> Path:
    return project / ".kiro" / "specs" / interview / "qa"


def write(project: Path, name: str, content: str | dict[str, Any]) -> Path:
    path = qa_dir(project) / name
    files.make_dir(path.parent)
    files.write_text_atomic(path, content if isinstance(content, str) else qa_yaml.dump(content))
    return path


def record_of(data: dict[str, Any]) -> QuestionRecord:
    record = qa_model.validate_question(
        data, file="x", expected_id=data["id"], interview=data["interview"]
    )
    assert isinstance(record, QuestionRecord), record
    return record


def answered(record: QuestionRecord, *, selected: str = "A") -> QuestionRecord:
    """画面から回答を保存したときの、次の版の記録。"""
    return record.model_copy(
        update={
            "status": "回答済",
            "answer": Answer(selected=[selected], text=""),
            "version": record.version + 1,
        }
    )


def snapshot(directory: Path) -> dict[str, tuple[bytes, int]]:
    """フォルダの中のファイルの中身と更新の時刻。変わっていないことを確かめるのに使う。"""
    return {
        entry.name: (files.read_bytes(entry), files.stat(entry).mtime_ns)
        for entry in sorted(files.list_dir(directory))
        if files.is_file(entry) and not files.is_symlink(entry)
    }


def file_problem(name: str, message: str) -> Problem:
    """ファイル全体の誤り(項目の場所を持たない)。"""
    return Problem(file=f"{QA}/{name}", field="", message=message)


def too_large(name: str, size: int) -> Problem:
    return file_problem(
        name,
        f"ファイルが大きすぎます({size} バイト)。上限は 262144 バイトです。"
        "文章を短くするか、経緯を要約してください。",
    )


def misnamed(name: str, fixed: str) -> Problem:
    return file_problem(
        name,
        f"ファイル名 `{name}` は質問のファイルの名前の決まりに合いません。"
        f"`{fixed}` のように、`Q-` と 2 桁以上の半角の数字に `.yaml` を付けた"
        "名前にしてください(中の id も同じ番号にします)。",
    )


def overlapping(name: str, number: int, names: str) -> Problem:
    return file_problem(
        name,
        f"番号の数 {number} が {names} で重なっています。1 つの番号は 1 つの質問だけに"
        "使い、どちらかのファイルの名前と id を、まだ使っていない番号にしてください。",
    )


def age(path: Path) -> None:
    # 更新の時刻を過去にしておく。書き直されたら時刻が変わるので、書かなかったことを確かめられる。
    files.set_mtime(path, 1_000_000_000)


@pytest.fixture
def project(mem_dir: Path) -> Path:
    write(mem_dir, "interview.yaml", interview_data())
    write(mem_dir, "Q-01.yaml", question_data("Q-01"))
    write(mem_dir, "Q-02.yaml", question_data("Q-02"))
    return mem_dir


@pytest.fixture
def store(project: Path) -> FileQaStore:
    return FileQaStore(project)


def test_file_store_satisfies_the_store_contract(store: FileQaStore) -> None:
    # 将来のデータベースの実装と同じ 3 つの操作の型で使える(10.4)。
    contract: QaStore = store
    assert callable(contract.get) and callable(contract.list) and callable(contract.put)


# --- 置き場所 ---------------------------------------------------------------------------------


def test_spec_name_rule_matches_specs() -> None:
    # 面談の名前 = スペックの名前。スペックの画面と同じ規則で受ける。
    assert qa_store.SPEC_NAME == specs.SPEC_NAME


def test_directory_is_the_qa_folder_of_the_spec(store: FileQaStore, project: Path) -> None:
    assert store.directory(INTERVIEW) == files.resolve(qa_dir(project))


@pytest.mark.parametrize(
    "name",
    [
        "",
        "..",
        "../sample-feature",
        "Sample-Feature",
        "-sample",
        "sample/feature",
        "a b",
        "名前",
    ],
    ids=[
        "empty",
        "parent",
        "parent-path",
        "upper-case",
        "leading-hyphen",
        "slash",
        "space",
        "japanese",
    ],
)
def test_directory_refuses_names_outside_the_rule(store: FileQaStore, name: str) -> None:
    with pytest.raises(NotFound) as caught:
        store.directory(name)
    assert caught.value.args == (name,)
    with pytest.raises(NotFound):
        store.list(name)


def test_directory_refuses_a_missing_or_non_directory_qa(store: FileQaStore, project: Path) -> None:
    files.make_dir(project / ".kiro" / "specs" / "no-qa")
    with pytest.raises(NotFound):
        store.directory("no-qa")
    file_qa = project / ".kiro" / "specs" / "file-qa"
    files.make_dir(file_qa)
    files.write_text_atomic(file_qa / "qa", "not a directory")
    with pytest.raises(NotFound, match="^file-qa$"):
        store.directory("file-qa")
    with pytest.raises(NotFound, match="^absent$"):
        store.directory("absent")


def test_directory_refuses_a_spec_folder_that_cannot_be_entered(
    store: FileQaStore, project: Path
) -> None:
    # 中へ入れないフォルダは、権限の誤りを漏らさず、無い面談と同じに断る。
    folder = project / ".kiro" / "specs" / INTERVIEW
    files.chmod(folder, 0o600)
    with pytest.raises(NotFound, match=f"^{INTERVIEW}$"):
        store.directory(INTERVIEW)
    assert store.interviews() == []


def outside_interview(mem_dir: Path) -> Path:
    """プロジェクトの外に、正しい形の面談のフォルダを作る。"""
    outside = mem_dir / "outside" / "qa"
    files.make_dir(outside)
    files.write_text_atomic(
        outside / "interview.yaml", qa_yaml.dump(interview_data(interview="evil"))
    )
    files.write_text_atomic(
        outside / "Q-01.yaml",
        qa_yaml.dump(question_data("Q-01", interview="evil", title="外の秘密")),
    )
    return outside


def test_directory_refuses_a_qa_folder_symlinked_outside(mem_dir: Path) -> None:
    project = mem_dir / "project"
    outside = outside_interview(mem_dir)
    spec = project / ".kiro" / "specs" / "evil"
    files.make_dir(spec)
    files.make_symlink(spec / "qa", outside)
    store = FileQaStore(project)
    with pytest.raises(NotFound):
        store.directory("evil")
    with pytest.raises(NotFound):
        store.list("evil")
    with pytest.raises(NotFound):
        store.get("evil", "Q-01")
    assert store.interviews() == []


def test_directory_refuses_a_spec_folder_symlinked_outside(mem_dir: Path) -> None:
    project = mem_dir / "project"
    outside = outside_interview(mem_dir)
    files.make_dir(project / ".kiro" / "specs")
    files.make_symlink(project / ".kiro" / "specs" / "evil", outside.parent)
    with pytest.raises(NotFound):
        FileQaStore(project).list("evil")


def test_directory_refuses_a_symlink_to_another_interview(
    store: FileQaStore, project: Path
) -> None:
    # 中を指していても、別の名前の面談のフォルダは断る。面談の名前はフォルダの名前で決まる(10.3)。
    alias = project / ".kiro" / "specs" / "alias"
    files.make_dir(alias)
    files.make_symlink(alias / "qa", qa_dir(project))
    with pytest.raises(NotFound):
        store.list("alias")


def test_project_given_through_a_symlink_still_works(mem_dir: Path, project: Path) -> None:
    link = mem_dir.parent / f"{mem_dir.name}-link"
    files.make_dir(link.parent)
    files.make_symlink(link, project)
    try:
        assert FileQaStore(link).get(INTERVIEW, "Q-01").id == "Q-01"
    finally:
        files.remove(link)


# --- get --------------------------------------------------------------------------------------


def test_get_returns_the_record(store: FileQaStore) -> None:
    assert store.get(INTERVIEW, "Q-02") == record_of(question_data("Q-02"))


def test_get_raises_not_found_for_a_missing_question(store: FileQaStore) -> None:
    with pytest.raises(NotFound, match="^Q-09$"):
        store.get(INTERVIEW, "Q-09")


@pytest.mark.parametrize(
    "question_id",
    ["Q-1", "q-01", "Q-01.yaml", "../Q-01", "interview", "index", "Q-٠١", ""],
    ids=[
        "one-digit",
        "lower-case",
        "with-extension",
        "parent-path",
        "interview",
        "index",
        "arabic-indic-digits",
        "empty",
    ],
)
def test_get_refuses_ids_outside_the_rule(store: FileQaStore, question_id: str) -> None:
    with pytest.raises(NotFound) as caught:
        store.get(INTERVIEW, question_id)
    assert caught.value.args == (question_id,)


def test_get_raises_invalid_with_located_yaml_problems(store: FileQaStore, project: Path) -> None:
    write(project, "Q-03.yaml", "id: Q-03\ntitle: 件名: コロン\n")
    with pytest.raises(Invalid) as caught:
        store.get(INTERVIEW, "Q-03")
    [problem] = caught.value.problems
    assert problem.file == f"{QA}/Q-03.yaml"
    assert problem.field == ""
    assert "2 行" in problem.message and "列" in problem.message
    assert problem.severity == "error"


def test_get_raises_invalid_with_all_record_problems(store: FileQaStore, project: Path) -> None:
    write(project, "Q-03.yaml", question_data("Q-04", status="確定", interview="other"))
    with pytest.raises(Invalid) as caught:
        store.get(INTERVIEW, "Q-03")
    fields = {problem.field for problem in caught.value.problems}
    # 最初の 1 つで止めずに、番号・面談の名前・確定の決まりの誤りをまとめて返す(5.14)。
    assert {"id", "interview", "answer", "conclusion"} <= fields
    # 例外の文は、すべての誤りを「ファイル: 項目: 文面」の形でつなぐ。
    assert str(caught.value) == "; ".join(
        f"{QA}/Q-03.yaml: {problem.field}: {problem.message}" for problem in caught.value.problems
    )


def test_get_refuses_a_question_symlinked_outside(mem_dir: Path) -> None:
    project = mem_dir / "project"
    write(project, "interview.yaml", interview_data())
    secret = mem_dir / "secret.yaml"
    files.write_text_atomic(secret, qa_yaml.dump(question_data("Q-01", title="外の秘密")))
    files.make_dir(qa_dir(project))
    files.make_symlink(qa_dir(project) / "Q-01.yaml", secret)
    with pytest.raises(NotFound):
        FileQaStore(project).get(INTERVIEW, "Q-01")


def test_get_refuses_an_oversized_file(store: FileQaStore, project: Path) -> None:
    big = question_data("Q-03", background="あ" * (qa_model.MAX_RECORD_BYTES // 3 + 10))
    size = files.stat(write(project, "Q-03.yaml", big)).size
    with pytest.raises(Invalid) as caught:
        store.get(INTERVIEW, "Q-03")
    assert caught.value.problems == [too_large("Q-03.yaml", size)]
    # 大きすぎるファイルの中身は、画面にも返さない(10.8)。
    entry = store.list(INTERVIEW).questions[2]
    assert entry == Broken("Q-03", f"{QA}/Q-03.yaml", [too_large("Q-03.yaml", size)], "")


def test_get_reads_a_file_of_exactly_the_limit(store: FileQaStore, project: Path) -> None:
    text = qa_yaml.dump(question_data("Q-03"))
    padding = qa_model.MAX_RECORD_BYTES - len(text.encode()) - len("#\n")
    path = write(project, "Q-03.yaml", f"{text}#{'x' * padding}\n")
    assert files.stat(path).size == qa_model.MAX_RECORD_BYTES
    assert store.get(INTERVIEW, "Q-03") == record_of(question_data("Q-03"))


class ChangedWhileReading:
    """ファイル I/O の口の偽物: 名前の合うファイルを読む前か後に、ほかの書き手の変更を挟む。"""

    def __init__(
        self,
        name: str,
        *,
        before: Callable[[], None] = lambda: None,
        after: Callable[[], None] = lambda: None,
    ) -> None:
        self._files = files.FILES
        self._name = name
        self._before = before
        self._after = after

    def __getattr__(self, name: str) -> Any:
        return getattr(self._files, name)

    def read_regular(self, path: Path, *, limit: int) -> bytes:
        if path.name != self._name:
            return self._files.read_regular(path, limit=limit)
        self._before()
        data = self._files.read_regular(path, limit=limit)
        self._after()
        return data


def test_oversized_file_removed_while_reading_reports_the_size_read(
    store: FileQaStore, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(project, "Q-03.yaml", "x" * (qa_model.MAX_RECORD_BYTES + 100))
    changed = ChangedWhileReading("Q-03.yaml", after=lambda: files.remove(path))
    monkeypatch.setattr(files, "FILES", changed)
    with pytest.raises(Invalid) as caught:
        store.get(INTERVIEW, "Q-03")
    # 読むのは上限を 1 バイト超えた所まで。
    assert caught.value.problems == [too_large("Q-03.yaml", qa_model.MAX_RECORD_BYTES + 1)]


def test_oversized_file_swapped_for_a_link_does_not_tell_the_size_outside(
    store: FileQaStore, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(project, "Q-03.yaml", "x" * (qa_model.MAX_RECORD_BYTES + 100))
    outside = project.parent / f"{project.name}-outside.yaml"
    files.write_text_atomic(outside, "x" * (qa_model.MAX_RECORD_BYTES * 2))

    def swap() -> None:
        files.remove(path)
        files.make_symlink(path, outside)

    monkeypatch.setattr(files, "FILES", ChangedWhileReading("Q-03.yaml", after=swap))
    with pytest.raises(Invalid) as caught:
        store.get(INTERVIEW, "Q-03")
    assert caught.value.problems == [too_large("Q-03.yaml", qa_model.MAX_RECORD_BYTES + 1)]


# --- list -------------------------------------------------------------------------------------


def test_list_returns_interview_and_questions_in_number_order(project: Path) -> None:
    write(project, "Q-10.yaml", question_data("Q-10"))
    write(project, "Q-03.yaml", question_data("Q-03"))
    listing = FileQaStore(project).list(INTERVIEW)
    assert isinstance(listing, Listing)
    assert listing.interview is not None and listing.interview.purpose == "面談の目的。"
    assert listing.interview_problems == []
    assert [entry.id for entry in listing.questions] == ["Q-01", "Q-02", "Q-03", "Q-10"]
    assert all(isinstance(entry, QuestionRecord) for entry in listing.questions)
    assert listing.notices == []


def test_list_keeps_a_broken_question_in_place_with_its_text(project: Path) -> None:
    broken_text = "id: Q-02\ntitle: [閉じ忘れ\n"
    write(project, "Q-02.yaml", broken_text)
    write(project, "Q-03.yaml", question_data("Q-03"))
    listing = FileQaStore(project).list(INTERVIEW)
    first, second, third = listing.questions
    assert isinstance(first, QuestionRecord) and isinstance(third, QuestionRecord)
    assert isinstance(second, Broken)
    assert second.id == "Q-02"
    assert second.file == f"{QA}/Q-02.yaml"
    assert second.text == broken_text
    assert second.problems and all(problem.file == second.file for problem in second.problems)


def test_list_collects_problems_of_every_broken_file(project: Path) -> None:
    # 1 つ目の誤りで止めずに、すべての壊れた質問と面談のファイルの誤りを返す(5.14)。
    write(project, "interview.yaml", interview_data(version=0, interview="other"))
    write(project, "Q-01.yaml", question_data("Q-01", status="確定"))
    write(project, "Q-02.yaml", "- not a mapping\n")
    listing = FileQaStore(project).list(INTERVIEW)
    assert listing.interview is None
    assert {problem.field for problem in listing.interview_problems} == {"interview", "version"}
    assert [type(entry) for entry in listing.questions] == [Broken, Broken]
    first, _ = listing.questions
    assert isinstance(first, Broken)
    assert {problem.field for problem in first.problems} == {"answer", "conclusion"}


def test_list_reports_a_missing_interview_file(project: Path) -> None:
    files.remove(qa_dir(project) / "interview.yaml")
    listing = FileQaStore(project).list(INTERVIEW)
    assert listing.interview is None
    [problem] = listing.interview_problems
    assert problem == file_problem(
        "interview.yaml",
        "インタビューのファイル interview.yaml がありません。"
        "インタビューの目的と回答方法を書いた interview.yaml を、"
        "質問のファイルより先に配置してください。",
    )
    assert [entry.id for entry in listing.questions] == ["Q-01", "Q-02"]


def test_list_reports_misnamed_question_files_in_number_order(project: Path) -> None:
    write(project, "Q-3.yaml", question_data("Q-03"))
    write(project, "q-04.yaml", question_data("Q-04"))
    write(project, "Q-05.yml", question_data("Q-05"))
    listing = FileQaStore(project).list(INTERVIEW)
    assert [entry.id for entry in listing.questions] == ["Q-01", "Q-02", "Q-3", "q-04", "Q-05"]
    assert listing.questions[2:] == [
        Broken(
            id=qid,
            file=f"{QA}/{name}",
            problems=[misnamed(name, fixed)],
            text=qa_yaml.dump(question_data(fixed.removesuffix(".yaml"))),
        )
        for qid, name, fixed in (
            ("Q-3", "Q-3.yaml", "Q-03.yaml"),
            ("q-04", "q-04.yaml", "Q-04.yaml"),
            ("Q-05", "Q-05.yml", "Q-05.yaml"),
        )
    ]


def test_list_reports_question_numbers_that_overlap(project: Path) -> None:
    # 重なりの無い質問(Q-01、Q-02)が間にあっても、重なる質問の両方に同じ誤りを付ける。
    write(project, "Q-0100.yaml", question_data("Q-0100"))
    write(project, "Q-100.yaml", question_data("Q-100", version=0))
    first, second, padded, plain = FileQaStore(project).list(INTERVIEW).questions
    assert isinstance(first, QuestionRecord) and isinstance(second, QuestionRecord)
    assert isinstance(padded, Broken) and isinstance(plain, Broken)
    names = "`Q-0100.yaml`、`Q-100.yaml`"
    assert (padded.id, plain.id) == ("Q-0100", "Q-100")
    assert padded.problems == [overlapping("Q-0100.yaml", 100, names)]
    # 前からあった誤りは、重なりの誤りの後に残す。
    assert plain.problems == [
        overlapping("Q-100.yaml", 100, names),
        Problem(
            file=f"{QA}/Q-100.yaml",
            field="version",
            message="バージョンの番号(version)は 1 以上にしてください。",
        ),
    ]


def test_list_skips_a_question_removed_while_reading(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = qa_dir(project) / "Q-01.yaml"
    changed = ChangedWhileReading("Q-01.yaml", before=lambda: files.remove(path))
    monkeypatch.setattr(files, "FILES", changed)
    assert [entry.id for entry in FileQaStore(project).list(INTERVIEW).questions] == ["Q-02"]


def test_list_shows_a_question_that_is_not_utf8_with_the_line(project: Path) -> None:
    files.write_atomic(qa_dir(project) / "Q-02.yaml", b"id: Q-02\nwhy: x\ntitle: a\xffb\n")
    entry = FileQaStore(project).list(INTERVIEW).questions[1]
    message = "3 行: UTF-8 として読めない文字があります。UTF-8 で再保存してください。"
    assert entry == Broken(
        id="Q-02",
        file=f"{QA}/Q-02.yaml",
        problems=[file_problem("Q-02.yaml", message)],
        text="id: Q-02\nwhy: x\ntitle: a\ufffdb\n",
    )


def test_list_reports_why_a_question_was_not_read(project: Path) -> None:
    folder = qa_dir(project)
    files.make_symlink(folder / "Q-03.yaml", folder / "Q-01.yaml")
    files.make_dir(folder / "Q-04.yaml")
    files.chmod(write(project, "Q-05.yaml", question_data("Q-05")), 0o000)
    reasons = {
        "Q-03": "シンボリックリンクは使えません。QA の記録のフォルダに、ファイルそのものを"
        "配置してください。",
        "Q-04": "通常のファイルではありません。YAML のファイルとして置いてください。",
        "Q-05": "ファイルを開けません(Permission denied)。",
    }
    assert FileQaStore(project).list(INTERVIEW).questions[2:] == [
        Broken(qid, f"{QA}/{qid}.yaml", [file_problem(f"{qid}.yaml", reason)], "")
        for qid, reason in reasons.items()
    ]


def test_list_ignores_other_files_and_never_reads_the_index(project: Path) -> None:
    # 一覧のファイルが嘘をついていても、壊れていても、list は質問のファイルから求める(8.4、8.8)。
    write(project, "index.yaml", "interview: [壊れた一覧\nquestions: 嘘\n")
    write(project, "notes.txt", "メモ")
    write(project, "Q-01.yaml.bak", "古い写し")
    write(project, ".Q-01.yaml.swp", "編集中")
    listing = FileQaStore(project).list(INTERVIEW)
    assert [entry.id for entry in listing.questions] == ["Q-01", "Q-02"]
    assert all(isinstance(entry, QuestionRecord) for entry in listing.questions)
    assert listing.interview_problems == []


def test_list_refuses_to_read_a_question_symlinked_outside(mem_dir: Path) -> None:
    project = mem_dir / "project"
    write(project, "interview.yaml", interview_data())
    write(project, "Q-01.yaml", question_data("Q-01"))
    secret = mem_dir / "secret.yaml"
    files.write_text_atomic(secret, "外の秘密\n")
    files.make_dir(qa_dir(project))
    files.make_symlink(qa_dir(project) / "Q-02.yaml", secret)
    listing = FileQaStore(project).list(INTERVIEW)
    first, second = listing.questions
    assert isinstance(first, QuestionRecord)
    assert isinstance(second, Broken)
    assert second.text == ""
    assert "外の秘密" not in repr(listing)


def test_list_aggregates_notices(project: Path) -> None:
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["B"], "text": ""}))
    listing = FileQaStore(project).list(INTERVIEW)
    [notice] = listing.notices
    assert notice.severity == "notice"
    assert notice.file == f"{QA}/Q-02.yaml"
    assert all(isinstance(entry, QuestionRecord) for entry in listing.questions)


def test_list_and_get_never_change_files(project: Path) -> None:
    write(project, "Q-03.yaml", "id: [壊れた\n")
    write(project, "index.yaml", "古い一覧\n")
    before = snapshot(qa_dir(project))
    store = FileQaStore(project)
    store.list(INTERVIEW)
    store.get(INTERVIEW, "Q-01")
    with pytest.raises(Invalid):
        store.get(INTERVIEW, "Q-03")
    store.index_is_current(INTERVIEW)
    assert snapshot(qa_dir(project)) == before


def test_list_raises_not_found_without_a_qa_folder(mem_dir: Path) -> None:
    with pytest.raises(NotFound):
        FileQaStore(mem_dir).list(INTERVIEW)


# --- put --------------------------------------------------------------------------------------


def test_put_writes_the_record_and_rebuilds_the_index(store: FileQaStore, project: Path) -> None:
    current = store.get(INTERVIEW, "Q-02")
    saved = store.put(answered(current), current.version)
    assert saved == answered(current)
    assert saved.version == 2
    text = files.read_text(qa_dir(project) / "Q-02.yaml")
    assert text == qa_yaml.dump(qa_model.to_data(saved))
    assert store.get(INTERVIEW, "Q-02") == saved
    index = qa_yaml.load(files.read_text(qa_dir(project) / "index.yaml"))
    assert index["questions"][1] == {
        "id": "Q-02",
        "title": "Q-02 の件名",
        "status": "回答済",
        "conclusion": "",
    }
    assert store.index_is_current(INTERVIEW)


def test_put_keeps_if_no_answer_of_an_earlier_file(store: FileQaStore, project: Path) -> None:
    # これまでの質問のファイルの「回答が無い場合」は、回答を保存しても文が残る(short-labels 2.5)
    write(project, "Q-02.yaml", question_data("Q-02", if_no_answer="A として進めます。"))
    current = store.get(INTERVIEW, "Q-02")
    store.put(answered(current), current.version)
    saved = qa_yaml.load(files.read_text(qa_dir(project) / "Q-02.yaml"))
    assert saved["if_no_answer"] == "A として進めます。"


def test_put_does_not_add_if_no_answer_to_a_file_without_it(
    store: FileQaStore, project: Path
) -> None:
    write(project, "Q-02.yaml", question_data("Q-02"))
    current = store.get(INTERVIEW, "Q-02")
    store.put(answered(current), current.version)
    text = files.read_text(qa_dir(project) / "Q-02.yaml")
    assert "if_no_answer" not in text


def test_put_leaves_no_temporary_files_and_keeps_the_mode(
    store: FileQaStore, project: Path
) -> None:
    path = qa_dir(project) / "Q-01.yaml"
    files.chmod(path, 0o640)
    current = store.get(INTERVIEW, "Q-01")
    store.put(answered(current), 1)
    assert sorted(entry.name for entry in files.list_dir(qa_dir(project))) == [
        "Q-01.yaml",
        "Q-02.yaml",
        "index.yaml",
        "interview.yaml",
    ]
    assert files.stat(path).mode == 0o640


def test_put_requires_the_next_version(store: FileQaStore, project: Path) -> None:
    current = store.get(INTERVIEW, "Q-01")
    before = snapshot(qa_dir(project))
    with pytest.raises(ValueError) as caught:
        store.put(answered(current), current.version + 1)
    assert str(caught.value) == "record.version must be expected_version + 1 (got 2 for 2)"
    with pytest.raises(ValueError):
        store.put(current, current.version)
    assert snapshot(qa_dir(project)) == before


def test_put_conflict_changes_neither_question_nor_index(store: FileQaStore, project: Path) -> None:
    # ほかの書き手(エージェント)が先に版 2 を書いた後で、版 1 を元にした保存が来る。
    write(project, "Q-01.yaml", question_data("Q-01", title="エージェントが直した", version=2))
    assert store.rebuild_index(INTERVIEW) == "written"
    for entry in files.list_dir(qa_dir(project)):
        age(entry)
    before = snapshot(qa_dir(project))
    stale = answered(record_of(question_data("Q-01")))
    with pytest.raises(VersionConflict) as caught:
        store.put(stale, 1)
    assert str(caught.value) == "Q-01 is at version 2"
    assert caught.value.current.version == 2
    assert caught.value.current.title == "エージェントが直した"
    assert snapshot(qa_dir(project)) == before


def test_put_refuses_a_record_that_fails_validation(store: FileQaStore, project: Path) -> None:
    store.rebuild_index(INTERVIEW)
    before = snapshot(qa_dir(project))
    current = store.get(INTERVIEW, "Q-01")
    # 確定なのに回答も結論も無い。型には通るが、整合の決まりに通らない(9.9)。
    settled = current.model_copy(update={"status": "確定", "version": 2})
    with pytest.raises(Invalid) as caught:
        store.put(settled, 1)
    assert {problem.field for problem in caught.value.problems} == {"answer", "conclusion"}
    assert all(problem.file == f"{QA}/Q-01.yaml" for problem in caught.value.problems)
    assert snapshot(qa_dir(project)) == before


def test_put_refuses_unwritable_characters(store: FileQaStore, project: Path) -> None:
    before = snapshot(qa_dir(project))
    current = store.get(INTERVIEW, "Q-01")
    record = answered(current).model_copy(update={"answer": Answer(text="行 区切り")})
    with pytest.raises(Invalid) as caught:
        store.put(record, 1)
    assert caught.value.problems == [
        file_problem(
            "Q-01.yaml",
            "「answer.text」に、保存できない文字(U+2028)があります。"
            "その文字を削除してから保存してください。",
        )
    ]
    assert snapshot(qa_dir(project)) == before


def test_put_refuses_an_oversized_record(store: FileQaStore, project: Path) -> None:
    before = snapshot(qa_dir(project))
    current = store.get(INTERVIEW, "Q-01")
    big = answered(current).model_copy(
        update={"answer": Answer(text="あ" * (qa_model.MAX_RECORD_BYTES // 3 + 10))}
    )
    with pytest.raises(Invalid) as caught:
        store.put(big, 1)
    size = len(qa_yaml.dump(qa_model.to_data(big)).encode())
    assert caught.value.problems == [too_large("Q-01.yaml", size)]
    assert snapshot(qa_dir(project)) == before


def test_put_writes_a_record_of_exactly_the_limit(store: FileQaStore, project: Path) -> None:
    current = store.get(INTERVIEW, "Q-01")

    def with_text(length: int) -> QuestionRecord:
        return answered(current).model_copy(update={"answer": Answer(text="x" * length)})

    # 文章のほかの分の大きさ(長い文章は改行してから書かれるので、長い例で測る)。
    base = len(qa_yaml.dump(qa_model.to_data(with_text(10_000))).encode()) - 10_000
    saved = store.put(with_text(qa_model.MAX_RECORD_BYTES - base), 1)
    assert files.stat(qa_dir(project) / "Q-01.yaml").size == qa_model.MAX_RECORD_BYTES
    assert store.get(INTERVIEW, "Q-01") == saved


def test_put_refuses_text_that_cannot_be_read_back(store: FileQaStore, project: Path) -> None:
    # 複数行の文章の中の C1 制御文字は、書き出せるが読み戻せない。書いた後に壊れた質問に
    # ならないよう、書く前の読み戻しで断る。
    before = snapshot(qa_dir(project))
    current = store.get(INTERVIEW, "Q-01")
    record = answered(current).model_copy(update={"answer": Answer(text="一行目\x98\n二行目")})
    text = qa_yaml.dump(qa_model.to_data(record))
    line = text.count("\n", 0, text.index("\x98")) + 1
    column = text.index("\x98") - text.rindex("\n", 0, text.index("\x98"))
    with pytest.raises(Invalid) as caught:
        store.put(record, 1)
    assert caught.value.problems == [
        file_problem(
            "Q-01.yaml",
            f"{line} 行 {column} 列: 使えない文字(U+0098)があります。その文字を削除してください。",
        )
    ]
    assert snapshot(qa_dir(project)) == before


def test_put_refuses_an_id_outside_the_rule(store: FileQaStore) -> None:
    record = answered(store.get(INTERVIEW, "Q-01")).model_copy(update={"id": "Q-1"})
    with pytest.raises(NotFound):
        store.put(record, 1)


@pytest.mark.parametrize("name", ["Q-01.yaml", "index.yaml"])
def test_put_makes_the_question_and_the_index_durable(
    store: FileQaStore, project: Path, files_in_memory: Any, name: str
) -> None:
    # 質問も一覧もディスクへの確定まで行う(9.10)。確定に失敗したら保存の失敗として伝え、
    # 確定できなかったファイルは元のまま残す。
    store.rebuild_index(INTERVIEW)
    before = files.read_bytes(qa_dir(project) / name)
    files_in_memory.fail_sync_when(lambda path, data: path.name == name)
    with pytest.raises(OSError):
        store.put(answered(store.get(INTERVIEW, "Q-01")), 1)
    assert files.read_bytes(qa_dir(project) / name) == before


def test_put_refuses_when_the_current_file_is_missing_or_broken(
    store: FileQaStore, project: Path
) -> None:
    with pytest.raises(NotFound):
        store.put(answered(record_of(question_data("Q-07"))), 1)
    write(project, "Q-02.yaml", "id: [壊れた\n")
    before = snapshot(qa_dir(project))
    with pytest.raises(Invalid):
        store.put(answered(record_of(question_data("Q-02"))), 1)
    assert snapshot(qa_dir(project)) == before


def test_put_refuses_an_interview_outside_the_rule(store: FileQaStore) -> None:
    record = answered(record_of(question_data("Q-01", interview="Other")))
    with pytest.raises(NotFound):
        store.put(record, 1)


def test_put_succeeds_but_skips_the_index_when_another_question_is_broken(
    store: FileQaStore, project: Path
) -> None:
    store.rebuild_index(INTERVIEW)
    index = qa_dir(project) / "index.yaml"
    age(index)
    before = (files.read_bytes(index), files.stat(index).mtime_ns)
    write(project, "Q-03.yaml", "id: [壊れた\n")
    current = store.get(INTERVIEW, "Q-01")
    saved = store.put(answered(current), 1)
    assert store.get(INTERVIEW, "Q-01") == saved
    # 誤りのある質問があるときは、一覧を書き換えない(3.8)。
    assert (files.read_bytes(index), files.stat(index).mtime_ns) == before


# --- 一覧の作り直し ---------------------------------------------------------------------------


def test_rebuild_index_writes_a_header_and_the_index(store: FileQaStore, project: Path) -> None:
    write(project, "Q-10.yaml", question_data("Q-10", status="取り下げ", conclusion="要らない。"))
    assert store.rebuild_index(INTERVIEW) == "written"
    text = files.read_text(qa_dir(project) / "index.yaml")
    lines = text.splitlines()
    assert lines[0].startswith("# ") and "機械が作ります" in lines[0]
    assert "手で書き換えないでください" in lines[0]
    assert lines[1] == "# 作り直すときは qa-check <面談の名前> を走らせます。"
    records = [store.get(INTERVIEW, qid) for qid in ("Q-01", "Q-02", "Q-10")]
    expected = qa_model.to_data(qa_model.index_of(INTERVIEW, records))
    assert qa_yaml.load(text) == expected
    assert list(qa_yaml.load(text)["counts"].values()) == [2, 0, 0, 0, 1]


def test_rebuild_index_does_not_rewrite_an_unchanged_index(
    store: FileQaStore, project: Path
) -> None:
    assert store.rebuild_index(INTERVIEW) == "written"
    index = qa_dir(project) / "index.yaml"
    age(index)
    before = (files.read_bytes(index), files.stat(index).mtime_ns)
    assert store.rebuild_index(INTERVIEW) == "unchanged"
    assert (files.read_bytes(index), files.stat(index).mtime_ns) == before


def test_rebuild_index_rewrites_a_hand_edited_index(store: FileQaStore, project: Path) -> None:
    store.rebuild_index(INTERVIEW)
    index = qa_dir(project) / "index.yaml"
    expected = files.read_bytes(index)
    files.write_text_atomic(index, "interview: 手で書いた\n")
    assert not store.index_is_current(INTERVIEW)
    assert store.rebuild_index(INTERVIEW) == "written"
    assert files.read_bytes(index) == expected


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("Q-02.yaml", "id: [壊れた\n"),
        ("Q-02.yaml", question_data("Q-02", status="確定")),
        ("Q-3.yaml", question_data("Q-03")),
        ("interview.yaml", interview_data(purpose=None)),
    ],
    ids=["yaml-syntax-error", "record-error", "bad-file-name", "interview-error"],
)
def test_rebuild_index_skips_when_a_file_has_errors(
    store: FileQaStore, project: Path, name: str, content: str | dict[str, Any]
) -> None:
    store.rebuild_index(INTERVIEW)
    index = qa_dir(project) / "index.yaml"
    age(index)
    before = (files.read_bytes(index), files.stat(index).mtime_ns)
    write(project, name, content)
    assert store.rebuild_index(INTERVIEW) == "skipped"
    assert (files.read_bytes(index), files.stat(index).mtime_ns) == before
    assert not store.index_is_current(INTERVIEW)


def test_rebuild_index_skips_without_an_interview_file(store: FileQaStore, project: Path) -> None:
    files.remove(qa_dir(project) / "interview.yaml")
    assert store.rebuild_index(INTERVIEW) == "skipped"
    assert not files.exists(qa_dir(project) / "index.yaml")


def test_rebuild_index_writes_when_there_are_only_notices(
    store: FileQaStore, project: Path
) -> None:
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["B"], "text": ""}))
    assert store.rebuild_index(INTERVIEW) == "written"


def test_rebuild_index_replaces_an_index_symlinked_outside(mem_dir: Path) -> None:
    project = mem_dir / "project"
    write(project, "interview.yaml", interview_data())
    write(project, "Q-01.yaml", question_data("Q-01"))
    outside = mem_dir / "outside.yaml"
    files.write_text_atomic(outside, "外のファイル\n", mode=0o600)
    files.make_dir(qa_dir(project))
    files.make_symlink(qa_dir(project) / "index.yaml", outside)
    store = FileQaStore(project)
    assert not store.index_is_current(INTERVIEW)
    assert store.rebuild_index(INTERVIEW) == "written"
    # リンクの先は書き換えず、リンクを一覧のファイルに置き換える。
    assert files.read_text(outside) == "外のファイル\n"
    assert not files.is_symlink(qa_dir(project) / "index.yaml")
    # 権限も、リンクの先のファイルからは引き継がない。
    assert files.stat(qa_dir(project) / "index.yaml").mode == 0o644
    assert store.index_is_current(INTERVIEW)


def test_index_is_current(store: FileQaStore, project: Path) -> None:
    assert not store.index_is_current(INTERVIEW)
    store.rebuild_index(INTERVIEW)
    assert store.index_is_current(INTERVIEW)
    write(project, "Q-02.yaml", question_data("Q-02", title="件名を直した", version=2))
    assert not store.index_is_current(INTERVIEW)


def test_interviews_lists_specs_that_have_a_qa_folder(store: FileQaStore, project: Path) -> None:
    specs_dir = project / ".kiro" / "specs"
    files.make_dir(specs_dir / "another" / "qa")
    files.make_dir(specs_dir / "no-qa")
    files.make_dir(specs_dir / "Bad-Name" / "qa")
    files.write_text_atomic(specs_dir / "loose-file", "x")
    assert store.interviews() == ["another", INTERVIEW]


def test_interviews_is_empty_without_specs(mem_dir: Path) -> None:
    assert FileQaStore(mem_dir).interviews() == []


def test_problem_type_is_shared_with_the_model() -> None:
    # 窓口が返す誤りは、検査の決まりと同じ型(画面とコマンドが同じ形で扱う)。
    broken = Broken(
        id="Q-01", file="f", problems=[Problem(file="f", field="", message="m")], text=""
    )
    assert broken.problems[0].severity == "error"
