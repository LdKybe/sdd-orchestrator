"""スペックと QA の画面の口の中身(kiro_spec.screens.ScreenService)。

一時フォルダのスペックを、フォルダ 1 つだけの環境(FolderHost)から読み書きする。
時計は固定の値を渡す。
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pytest
from kiro_spec import baseline, files, screens
from kiro_spec.screens import FolderHost, ScreenService
from screen_project import (
    APPROVED,
    NOT_WRITTEN,
    PROJECT,
    Folder,
    now,
    opened_files,
    question,
    revision,
)

ARCHIVED = "2026-12-20T00:00:00+00:00"
NO_WAITS = {"approval": False, "questions": []}


@pytest.fixture
def folder(mem_dir: Path) -> Folder:
    return Folder(mem_dir / PROJECT)


@pytest.fixture
def service(folder: Folder) -> ScreenService:
    return ScreenService(FolderHost(folder.root), now)


def waits(service: ScreenService, spec: str = "cart") -> dict:
    return dict(service.spec_detail(PROJECT, spec)["waits"])


# --- 一覧 ---


def test_rows_show_waits_archive_and_progress_newest_first(folder, service) -> None:
    folder.spec("old", at=100, archived_at=ARCHIVED)
    folder.question("old", 1, at=100)
    folder.spec("cart", at=200)
    folder.write("cart", "tasks.md", "- [x] 1. a\n  - [ ] 1.1 b\n", at=200)
    folder.question("cart", 2, at=300)
    folder.question("cart", 1, "確定", at=300)
    rows = service.spec_rows(PROJECT)
    assert [(r["name"], r["archived_at"], r["waits"]) for r in rows] == [
        ("cart", None, {"approval": True, "questions": ["Q-02"]}),
        ("old", ARCHIVED, NO_WAITS),
    ]
    assert rows[0]["tasks"] == {"state": "counted", "done": 1, "total": 2}
    assert rows[0]["updated_at"] == 300
    assert rows[0]["phase"] == "requirements-generated"
    assert rows[0]["approvals"] == {"requirements": False, "design": False, "tasks": False}


@pytest.mark.parametrize("text", ["{", "[]", '{"approvals": []}'])
def test_a_spec_with_unreadable_spec_json_stays_unknown_without_waits(
    folder, service, text
) -> None:
    folder.spec("cart")
    folder.write("cart", "spec.json", text)
    (row,) = service.spec_rows(PROJECT)
    assert (row["name"], row["phase"], row["approvals"]) == ("cart", None, None)
    assert (row["archived_at"], row["waits"]) == (None, NO_WAITS)


def test_rows_of_a_missing_project_are_not_found(service) -> None:
    for call in (service.spec_rows, service.qa_rows):
        with pytest.raises(screens.NotFound):
            call("other")
    with pytest.raises(screens.NotFound):
        service.spec_rows(PROJECT, "nobody")


def test_split_specs_are_not_listed(folder, service) -> None:
    folder.spec("cart")
    folder.spec("divided")
    folder.write("divided", "split.json", "{}")
    assert [r["name"] for r in service.spec_rows(PROJECT)] == ["cart"]


def test_rows_waiting_for_the_user_come_first(folder, service) -> None:
    folder.spec("approval-old", at=100)
    folder.spec("answer-old", approvals=APPROVED, at=200)
    folder.question("answer-old", 1, at=200)
    folder.spec("settled-new", approvals=APPROVED, at=500)
    # 待ちの種類では分けず、更新の新しい順。アーカイブ済みは、質問が残っていても待たない
    folder.spec("approval-new", at=300)
    folder.spec("settled-old", approvals=APPROVED, at=150)
    folder.question("settled-old", 1, "確定", at=150)
    folder.spec("archived", archived_at=ARCHIVED, at=400)
    folder.question("archived", 1, at=400)
    assert [r["name"] for r in service.spec_rows(PROJECT)] == [
        "approval-new",
        "answer-old",
        "approval-old",
        "settled-new",
        "archived",
        "settled-old",
    ]


def test_rows_updated_at_the_same_time_are_in_name_order(folder, service) -> None:
    for name in ("d", "b"):
        folder.spec(name, approvals=APPROVED, at=200)
    for name in ("c", "a"):
        folder.spec(name, at=100)
    assert [r["name"] for r in service.spec_rows(PROJECT)] == ["a", "c", "b", "d"]


def test_ordering_keeps_every_row_as_it_is(folder, service) -> None:
    folder.write("no-json", "requirements.md", "# 要件\n", at=300)
    folder.spec("no-tasks", approvals=APPROVED, at=200)
    folder.spec("waiting", at=100)
    folder.write("waiting", "tasks.md", "- [x] 1. a\n  - [ ] 1.1 b\n", at=100)
    folder.write("no-count", "tasks.md", "# タスク\n", at=50)
    rows = service.spec_rows(PROJECT)
    assert [(r["name"], r["updated_at"], r["phase"], r["tasks"]["state"]) for r in rows] == [
        ("waiting", 100, "requirements-generated", "counted"),
        ("no-json", 300, None, "none"),
        ("no-tasks", 200, "requirements-generated", "none"),
        ("no-count", 50, None, "unknown"),
    ]
    assert rows[0]["tasks"] == {"state": "counted", "done": 1, "total": 2}
    assert [r["approvals"] for r in rows] == [
        {"requirements": False, "design": False, "tasks": False},
        None,
        {"requirements": True, "design": False, "tasks": False},
        None,
    ]


# --- 件数 ---


def test_every_unanswered_question_is_counted(folder, service) -> None:
    folder.spec("cart", approvals=APPROVED)
    statuses = ["未回答", "回答済", "未回答", "確定", "取り下げ", "未回答"]
    for number, status in enumerate(statuses, start=1):
        folder.question("cart", number, status)
    assert service.counts(PROJECT) == {"specs": 0, "qa": 3}
    folder.spec("shipping", approvals=APPROVED)
    folder.question("shipping", 1)
    assert service.counts(PROJECT) == {"specs": 0, "qa": 4}


def test_only_specs_waiting_for_approval_are_counted(folder, service) -> None:
    for name in ("cart", "shipping"):
        folder.spec(name)
    folder.spec("approved", approvals=APPROVED)
    # 要件の承認を待っていないスペックでも、未回答の質問は数える
    folder.spec("revising")
    folder.write("revising", "revisions/RR-01.yaml", revision(1))
    folder.question("revising", 1)
    folder.spec("unwritten", approvals=NOT_WRITTEN)
    folder.question("unwritten", 1)
    folder.question("unwritten", 2)
    assert service.counts(PROJECT) == {"specs": 2, "qa": 3}


def test_archived_and_unreadable_specs_are_not_counted(folder, service) -> None:
    folder.spec("old", archived_at=ARCHIVED)
    folder.question("old", 1)
    folder.spec("broken")
    folder.write("broken", "spec.json", "{")
    assert service.counts(PROJECT) == {"specs": 0, "qa": 0}


def test_counts_agree_with_the_waits_in_the_list(folder, service) -> None:
    folder.spec("both")
    folder.question("both", 1)
    folder.question("both", 2)
    folder.spec("approval")
    folder.spec("answer", approvals=APPROVED)
    folder.question("answer", 1)
    folder.spec("settled", approvals=APPROVED)
    folder.spec("old", archived_at=ARCHIVED)
    folder.question("old", 1)
    waiting = [row["waits"] for row in service.spec_rows(PROJECT)]
    counts = service.counts(PROJECT)
    assert counts == {"specs": 2, "qa": 3}
    assert counts["specs"] == sum(w["approval"] for w in waiting)
    assert counts["qa"] == sum(len(w["questions"]) for w in waiting)


def test_counts_of_a_missing_project_are_not_found(service) -> None:
    with pytest.raises(screens.NotFound):
        service.counts("other")


# --- 詳細と待ち ---


def test_detail_has_documents_and_the_waiting_state(folder, service) -> None:
    folder.spec("cart", baseline_reflected={"spec-viewer": 1})
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["documents"] == ["requirements.md"]
    assert detail["baseline_reflected"] == ["spec-viewer"]
    assert detail["waits"] == {"approval": True, "questions": []}
    assert (detail["archived_at"], detail["revision"], detail["work"]) == (None, None, None)


def test_requirements_rev_follows_the_text(folder, service) -> None:
    folder.spec("cart", "# 要件 1\n")
    first = service.spec_detail(PROJECT, "cart")["requirements_rev"]
    assert first and len(first) <= 200
    assert service.spec_detail(PROJECT, "cart")["requirements_rev"] == first
    folder.write("cart", "requirements.md", "# 要件 2\n")
    assert service.spec_detail(PROJECT, "cart")["requirements_rev"] != first


@pytest.mark.parametrize(
    "changes",
    [{"approvals": APPROVED}, {"approvals": NOT_WRITTEN}, {"archived_at": ARCHIVED}],
    ids=["approved", "not written", "archived"],
)
def test_specs_that_do_not_wait_for_approval(folder, service, changes) -> None:
    folder.spec("cart", **changes)
    assert waits(service) == NO_WAITS
    folder.write("cart", "spec.json", "{}")
    folder.spec("cart")
    assert waits(service) == {"approval": True, "questions": []}


def test_a_spec_without_requirements_does_not_wait(folder, service) -> None:
    folder.spec("cart")
    files.remove(folder.path("cart", "requirements.md"))
    assert waits(service) == NO_WAITS
    assert service.spec_detail(PROJECT, "cart")["requirements_rev"] == ""


def test_an_open_revision_is_shown_and_holds_the_approval(folder, service) -> None:
    folder.spec("cart")
    folder.write("cart", "revisions/RR-01.yaml", revision(1, "対処済"))
    assert waits(service)["approval"] is True
    folder.write("cart", "revisions/RR-02.yaml", revision(2))
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["waits"]["approval"] is False
    assert detail["revision"] == {
        "id": "RR-02",
        "file": ".kiro/specs/cart/revisions/RR-02.yaml",
        "text": "要件 2 を直す。\n",
    }
    folder.write("cart", "revisions/RR-02.yaml", revision(2, "対処済"))
    assert waits(service)["approval"] is True


def test_the_examples_in_the_rule_are_read_as_written(folder, service) -> None:
    # 設計者は決まりの例の形で書く。例の 1 つ目は未対処、2 つ目は同じ依頼を対処済にした物
    rule = Path(__file__).parents[2] / "rules/revision-requests.md"
    text = files.read_text(rule)
    examples = re.findall(r"```yaml\n(.*?)\n *```", text, re.DOTALL)
    assert len(examples) == 2
    asked, handled = examples
    folder.spec("cart")
    folder.write("cart", "revisions/RR-01.yaml", asked)
    revision = service.spec_detail(PROJECT, "cart")["revision"]
    assert revision is not None and revision["id"] == "RR-01"
    assert revision["text"] == "要件 2 の受け入れ条件に、空のカートのときを足してください。\n"
    assert waits(service)["approval"] is False
    folder.write("cart", "revisions/RR-01.yaml", textwrap.dedent(handled))
    assert service.spec_detail(PROJECT, "cart")["revision"] is None
    assert waits(service)["approval"] is True


@pytest.mark.parametrize("text", ["", "status: [", "- a\n", "status: 済\n", "text: 3\n"])
def test_an_unreadable_revision_counts_as_open(folder, service, text) -> None:
    folder.spec("cart")
    folder.write("cart", "revisions/RR-01.yaml", text)
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["waits"]["approval"] is False
    assert detail["revision"] == {
        "id": "RR-01",
        "file": ".kiro/specs/cart/revisions/RR-01.yaml",
        "text": None,
    }


def test_a_linked_revision_is_not_read(folder, service, mem_dir) -> None:
    folder.spec("cart")
    outside = mem_dir / "outside.yaml"
    files.write_text_atomic(outside, "status: 対処済\n")
    files.make_dir(folder.path("cart", "revisions"))
    files.make_symlink(folder.path("cart", "revisions/RR-01.yaml"), outside)
    detail = service.spec_detail(PROJECT, "cart")
    assert (detail["waits"]["approval"], detail["revision"]["text"]) == (False, None)


def test_a_linked_revision_folder_counts_as_open(folder, service, mem_dir) -> None:
    folder.spec("cart")
    files.make_dir(mem_dir / "outside")
    files.make_symlink(folder.path("cart", "revisions"), mem_dir / "outside")
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["waits"]["approval"] is False
    assert detail["revision"] == {
        "id": "",
        "file": ".kiro/specs/cart/revisions",
        "text": None,
    }


def test_an_unreadable_revision_folder_counts_as_open(folder, service) -> None:
    folder.spec("cart")
    folder.write("cart", "revisions", "フォルダではない")
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["waits"]["approval"] is False
    assert detail["revision"] == {
        "id": "",
        "file": ".kiro/specs/cart/revisions",
        "text": None,
    }


def test_an_older_open_revision_is_found_behind_a_handled_one(folder, service) -> None:
    folder.spec("cart")
    folder.write("cart", "revisions/RR-01.yaml", revision(1))
    folder.write("cart", "revisions/RR-02.yaml", revision(2, "対処済"))
    detail = service.spec_detail(PROJECT, "cart")
    assert (detail["waits"]["approval"], detail["revision"]["id"]) == (False, "RR-01")


def test_other_files_in_the_revision_folder_are_ignored(folder, service) -> None:
    folder.spec("cart")
    folder.write("cart", "revisions/.RR-01.yaml.0a.tmp", "x")
    folder.write("cart", "revisions/README.md", "x")
    assert waits(service)["approval"] is True


@pytest.mark.parametrize("name", ["none", "../shop", "Cart", "", "a/b"])
def test_detail_of_a_missing_or_misnamed_spec_is_not_found(folder, service, name) -> None:
    folder.spec("cart")
    with pytest.raises(screens.NotFound):
        service.spec_detail(PROJECT, name)


def test_a_spec_archived_by_the_reflection_command_is_archived(folder, service) -> None:
    folder.spec("cart", phase="implementation-complete")
    folder.question("cart", 1)
    files.FILES.chdir(folder.root)
    assert baseline.main(["archive", "cart"]) == 0
    detail = service.spec_detail(PROJECT, "cart")
    assert detail["archived_at"] == folder.read_json("cart")["archived_at"]
    assert detail["waits"] == NO_WAITS
    assert service.qa_rows(PROJECT) == []


# --- QA の一覧 ---


def test_qa_rows_put_unanswered_first_then_newest(folder, service) -> None:
    for name, status, at in [
        ("done-new", "確定", 500),
        ("wait-old", "未回答", 200),
        ("wait-new", "未回答", 300),
        ("done-old", "回答済", 400),
        ("archived", "未回答", 600),
    ]:
        folder.spec(name, archived_at=ARCHIVED if name == "archived" else None)
        folder.question(name, 1, status, at=at)
    folder.question("wait-old", 2, "確定", at=100)
    folder.question("wait-old", 3, "取り下げ", at=100)
    folder.spec("no-qa")
    assert service.qa_rows(PROJECT) == [
        {"name": name, "unanswered": n, "total": total, "updated_at": at, "work": None}
        for name, n, total, at in [
            ("wait-new", 1, 1, 300),
            ("wait-old", 1, 3, 200),
            ("done-new", 0, 1, 500),
            ("done-old", 0, 1, 400),
        ]
    ]


def test_broken_questions_are_counted_but_do_not_wait(folder, service) -> None:
    folder.spec("cart", approvals=APPROVED)
    folder.write("cart", "qa/Q-01.yaml", "status: [", at=100)
    folder.write("cart", "qa/q-2.yml", question("cart", 2), at=100)
    folder.question("cart", 3, at=100)
    folder.write("cart", "qa/Q-003.yaml", {**question("cart", 3), "id": "Q-003"}, at=100)
    folder.question("cart", 4, at=100)
    folder.write("cart", "qa/notes.txt", "x")
    (row,) = service.qa_rows(PROJECT)
    assert (row["unanswered"], row["total"]) == (1, 5)
    assert waits(service) == {"approval": False, "questions": ["Q-04"]}


def test_lists_do_not_open_the_qa_of_archived_specs(folder, service) -> None:
    for name in ("old", "cart"):
        folder.spec(name, archived_at=ARCHIVED if name == "old" else None)
        folder.question(name, 1)
        folder.write(name, "qa/index.yaml", "interview: x\n")
    with opened_files() as opened:
        service.spec_rows(PROJECT)
        service.qa_rows(PROJECT)
    in_qa = [path for path in opened if "/qa/" in path]
    assert any("/cart/qa/" in path for path in in_qa)
    assert [path for path in in_qa if "/old/" in path] == []


def test_questions_are_listed_in_number_order(folder, service) -> None:
    folder.spec("cart")
    for number in (100, 9, 11):
        folder.question("cart", number)
    assert waits(service)["questions"] == ["Q-09", "Q-11", "Q-100"]


def test_changed_questions_are_read_again(folder, service) -> None:
    folder.spec("cart")
    folder.question("cart", 1, at=100)
    folder.question("cart", 2, at=100)
    assert waits(service)["questions"] == ["Q-01", "Q-02"]
    folder.question("cart", 1, "回答済", at=101)
    files.remove(folder.path("cart", "qa/Q-02.yaml"))
    folder.question("cart", 3, at=100)
    assert waits(service)["questions"] == ["Q-03"]


def test_unchanged_questions_are_not_read_again(folder, service) -> None:
    folder.spec("cart")
    path = folder.question("cart", 1, at=100)
    assert waits(service)["questions"] == ["Q-01"]
    # 中身を同じ大きさの読めない物に替え、更新時刻を戻しても、前に読んだ結果のまま
    files.write_atomic(path, b"[" * files.stat(path).size)
    files.set_mtime(path, 100 * 1_000_000_000)
    assert waits(service)["questions"] == ["Q-01"]
    files.set_mtime(path, 101 * 1_000_000_000)
    assert waits(service)["questions"] == []


# --- 書類・steering・現行仕様・QA の読み出し ---


def test_what_cannot_be_read_is_not_found(folder, service) -> None:
    folder.spec("cart")
    for read in (
        lambda: service.document(PROJECT, "cart", "design.md"),
        lambda: service.document(PROJECT, "cart", "spec.json"),
        lambda: service.document("other", "cart", "requirements.md"),
        lambda: service.steering_files("other"),
        lambda: service.steering_file(PROJECT, "none.md"),
        lambda: service.baseline_features("other"),
        lambda: service.baseline_feature(PROJECT, "none"),
        lambda: service.baseline_document(PROJECT, "none", "requirements.md"),
        lambda: service.qa_record(PROJECT, "cart"),
        lambda: service.qa_record(PROJECT, "none"),
    ):
        with pytest.raises(screens.NotFound):
            read()
