"""スペックと QA の画面からの書き込み(kiro_spec.screens.ScreenService)。

要件の承認、修正の依頼、アーカイブと取り消し、QA の回答を、画面と同じ口から行い、一時フォルダの
ファイルと、読み直した待ちを確かめる。ファイルの確定と錠は偽物(fake_file_sync)、時計は固定の値。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from kiro_spec import files, qa, qa_yaml, screens
from kiro_spec.screens import AnswerInput, FolderHost, ScreenService
from screen_project import (
    AGENT,
    APPROVED,
    NOT_WRITTEN,
    NOW,
    NOW_TEXT,
    PROJECT,
    Folder,
    TwoFolderHost,
    now,
    revision,
    spec_json,
)

pytestmark = pytest.mark.usefixtures("fake_file_sync")

ANSWER: AnswerInput = {"text": "", "selected": ["A"], "base_rev": "1"}
BAD_NAMES = ["none", "../shop", "Cart", "", "a/b", "empty"]
Write = Callable[[ScreenService, str], object]


def approve(service: ScreenService, spec: str, agent: str | None = None) -> screens.SpecDetail:
    """画面と同じく、読んだ版を添えて承認する。"""
    rev = service.spec_detail(PROJECT, spec, agent)["requirements_rev"]
    return service.approve(PROJECT, spec, rev, agent)


def ask(service: ScreenService, spec: str, text: str = "直す。") -> screens.SpecDetail:
    rev = service.spec_detail(PROJECT, spec)["requirements_rev"]
    return service.request_revision(PROJECT, spec, rev, text)


@pytest.fixture
def folder(mem_dir: Path) -> Folder:
    folder = Folder(mem_dir / PROJECT)
    files.make_dir(folder.path("empty"))
    return folder


@pytest.fixture
def service(folder: Folder) -> ScreenService:
    return ScreenService(FolderHost(folder.root), now)


class Pair:
    """本体と、進めている会話の作業用フォルダ。どちらにも同じスペック cart がある。"""

    def __init__(self, root: Path, working: bool) -> None:
        self.main, self.worktree = Folder(root / "main"), Folder(root / "worktree")
        self.main.spec("cart")
        self.worktree.spec("cart")
        self.host = TwoFolderHost(self.main, self.worktree, {"cart"} if working else set())
        self.service = ScreenService(self.host, now)

    def files(self) -> tuple[dict[str, bytes], dict[str, bytes]]:
        return self.main.files(), self.worktree.files()


@pytest.fixture
def pair(mem_dir: Path) -> Pair:
    return Pair(mem_dir, working=True)


@pytest.fixture
def tokyo(monkeypatch) -> Iterator[None]:
    """端末の時刻帯を日本にする。日付と時刻の変換が、世界標準時と違う値になるように。"""
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


# --- 要件の承認 ---


def test_approval_changes_only_its_fields(folder, service) -> None:
    folder.spec("cart", change_size="standard", extra={"残す": [1]})
    before = folder.read_json("cart")
    detail = approve(service, "cart")
    assert detail["waits"] == {"approval": False, "questions": []}
    assert detail["approvals"] == {"requirements": True, "design": False, "tasks": False}
    after = folder.read_json("cart")
    assert list(after) == list(before)
    assert after == {**before, "approvals": APPROVED, "updated_at": "2026-12-22T09:00:00Z"}
    text = files.read_text(folder.path("cart", "spec.json"))
    assert '\n  "feature_name": "題",\n' in text
    assert text.endswith("}\n")


def test_the_approval_is_stamped_in_utc(folder, service, tokyo) -> None:
    folder.spec("cart")
    assert approve(service, "cart")["approvals"]["requirements"] is True
    assert folder.read_json("cart")["updated_at"] == "2026-12-22T09:00:00Z"


def test_approval_of_a_small_change_lets_the_implementation_start(folder, service) -> None:
    folder.spec("cart", change_size="small")
    approve(service, "cart")
    after = folder.read_json("cart")
    assert (after["ready_for_implementation"], after["approvals"]) == (True, APPROVED)


def test_only_the_text_that_was_read_is_approved(folder, service) -> None:
    folder.spec("cart", "# 読んだ要件\n")
    rev = service.spec_detail(PROJECT, "cart")["requirements_rev"]
    folder.write("cart", "requirements.md", "# 直した要件\n")
    before = folder.files()
    for write in (
        lambda: service.approve(PROJECT, "cart", rev),
        lambda: service.request_revision(PROJECT, "cart", rev, "直す。"),
    ):
        with pytest.raises(screens.Refused) as refused:
            write()
        assert refused.value.reason == "changed"
    assert folder.files() == before


@pytest.mark.parametrize(
    "changes",
    [{"approvals": APPROVED}, {"approvals": NOT_WRITTEN}, {"archived_at": NOW_TEXT}],
    ids=["approved", "not written", "archived"],
)
def test_a_spec_not_waiting_is_neither_approved_nor_revised(folder, service, changes) -> None:
    folder.spec("cart", **changes)
    before = folder.files()
    for write in (approve, ask):
        with pytest.raises(screens.Refused) as refused:
            write(service, "cart")
        assert refused.value.reason == "not_waiting"
    assert folder.files() == before


@pytest.mark.parametrize("text", [None, "folder", "{", "[]"])
def test_a_spec_with_unreadable_spec_json_is_not_waiting(folder, service, text) -> None:
    folder.spec("cart")
    if text in (None, "folder"):
        files.remove(folder.path("cart", "spec.json"))
        if text:  # ファイルとして開けない
            files.make_dir(folder.path("cart", "spec.json"))
    else:
        folder.write("cart", "spec.json", text)
    before = folder.files()
    for write in (approve, ask):
        with pytest.raises(screens.Refused) as refused:
            write(service, "cart")
        assert refused.value.reason == "not_waiting"
    assert folder.files() == before


def test_an_edit_made_during_the_approval_is_kept(folder) -> None:
    folder.spec("cart")
    edits = iter([{"phase": "edited"}, None])

    def clock() -> datetime:
        """時刻を引く間に、エージェントが spec.json を書き換える。"""
        edit = next(edits)
        if edit:
            folder.write("cart", "spec.json", spec_json(**edit))
        return NOW

    detail = approve(ScreenService(FolderHost(folder.root), clock), "cart")
    assert (detail["phase"], detail["waits"]["approval"]) == ("edited", False)


def test_approval_is_refused_when_the_file_keeps_changing(folder) -> None:
    folder.spec("cart")
    phases = iter(["one", "two", "three"])

    def clock() -> datetime:
        folder.write("cart", "spec.json", spec_json(phase=next(phases)))
        return NOW

    with pytest.raises(screens.Refused) as refused:
        approve(ScreenService(FolderHost(folder.root), clock), "cart")
    assert refused.value.reason == "changed"
    after = folder.read_json("cart")
    assert (after["phase"], after["approvals"]["requirements"]["approved"]) == ("two", False)


# --- 修正の依頼 ---


def test_a_request_holds_the_approval_until_it_is_handled(folder, service) -> None:
    folder.spec("cart")
    before = files.read_bytes(folder.path("cart", "spec.json"))
    detail = ask(service, "cart", "\r\n要件 2 を直す。\r\n  - 理由\r\n\r\n")
    file = ".kiro/specs/cart/revisions/RR-01.yaml"
    text = "要件 2 を直す。\n  - 理由\n"
    assert detail["waits"]["approval"] is False
    assert detail["revision"] == {"id": "RR-01", "file": file, "text": text}
    assert qa_yaml.load(files.read_text(folder.root / file)) == {
        "version": 1,
        "id": "RR-01",
        "status": "未対処",
        "requested_at": NOW_TEXT,
        "text": text,
        "handled_at": "",
        "response": "",
    }
    assert files.read_bytes(folder.path("cart", "spec.json")) == before
    with pytest.raises(screens.Refused) as refused:
        ask(service, "cart")
    assert refused.value.reason == "not_waiting"
    # エージェントが要件を直し、依頼を対処済にすると、もう一度承認を待つ
    folder.write("cart", "requirements.md", "# 直した要件\n")
    folder.write("cart", "revisions/RR-01.yaml", revision(1, "対処済"))
    assert service.spec_detail(PROJECT, "cart")["waits"]["approval"] is True
    assert ask(service, "cart")["revision"]["id"] == "RR-02"


def test_a_request_takes_the_number_after_the_largest(folder, service) -> None:
    folder.spec("cart")
    for number in (2, 9):
        folder.write("cart", f"revisions/RR-{number:02d}.yaml", revision(number, "対処済"))
    before = folder.files()
    assert ask(service, "cart")["revision"]["id"] == "RR-10"
    after = folder.files()
    added = after.keys() - before.keys()
    assert added == {".kiro/specs/cart/revisions/RR-10.yaml"}
    assert {name: after[name] for name in before} == before


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "修正してほしい点を書いてください。"),
        (" \r\n\t", "修正してほしい点を書いてください。"),
        ("あ" * 20_001, "修正してほしい点は 20,000 字までです。"),
        (
            "x\x00y",
            "「text」に、保存できない文字(U+0000)があります。その文字を削除してから保存してください。",
        ),
    ],
    ids=["empty", "blank", "long", "control"],
)
def test_a_request_without_usable_text_is_invalid(folder, service, text, message) -> None:
    folder.spec("cart")
    before = folder.files()
    with pytest.raises(screens.Invalid) as invalid:
        ask(service, "cart", text)
    assert str(invalid.value) == message
    assert folder.files() == before


def test_only_blank_lines_around_the_request_are_removed(folder, service) -> None:
    folder.spec("cart")
    revision = ask(service, "cart", "\n\n  - 要件 X を直す。X\n\n")["revision"]
    assert revision["text"] == "  - 要件 X を直す。X\n"


def test_a_request_never_replaces_a_file_made_meanwhile(folder, service) -> None:
    folder.spec("cart")

    def other_writer(path: Path, data: bytes) -> bool:
        """錠を取らない書き手が、同じ番号の依頼を先に書く。"""
        folder.write("cart", "revisions/RR-01.yaml", "先に書いた物\n")
        return False

    files.FILES.fail_sync_when(other_writer)
    with pytest.raises(screens.NotFound):
        ask(service, "cart")
    assert files.read_text(folder.path("cart", "revisions/RR-01.yaml")) == "先に書いた物\n"
    assert [path.name for path in files.list_dir(folder.path("cart", "revisions"))] == [
        "RR-01.yaml"
    ]


def test_a_new_request_file_is_not_executable(folder, service) -> None:
    folder.spec("cart")
    ask(service, "cart")
    assert files.stat(folder.path("cart", "revisions/RR-01.yaml")).mode & 0o111 == 0


def test_the_longest_request_can_be_read_back(folder, service) -> None:
    folder.spec("cart")
    text = "あ\n" * 10_000
    assert ask(service, "cart", text)["revision"]["text"] == text


def test_a_failed_write_changes_nothing(folder, service) -> None:
    folder.spec("cart")
    before = folder.files()

    files.FILES.fail_sync_when(lambda path, data: True)
    for write in (approve, ask, archive):
        with pytest.raises(screens.NotFound):
            write(service, "cart")
    assert folder.files() == before


# --- 書き込む先 ---

WRITES: list[Write] = [
    lambda service, spec: service.approve(PROJECT, spec, "x"),
    lambda service, spec: service.request_revision(PROJECT, spec, "x", "直す。"),
    lambda service, spec: service.set_archived(PROJECT, spec, True),
    lambda service, spec: service.set_archived(PROJECT, spec, False),
    lambda service, spec: service.save_answer(PROJECT, spec, "Q-01", ANSWER),
]
WRITE_NAMES = ["approve", "revise", "archive", "unarchive", "answer"]


@pytest.mark.parametrize("write", WRITES, ids=WRITE_NAMES)
@pytest.mark.parametrize("name", BAD_NAMES)
def test_a_write_to_a_missing_or_misnamed_spec_is_not_found(folder, service, write, name) -> None:
    folder.spec("cart")
    before = folder.files()
    with pytest.raises(screens.NotFound):
        write(service, name)
    assert folder.files() == before


def archive(service: ScreenService, spec: str) -> screens.SpecDetail:
    return service.set_archived(PROJECT, spec, True)


def unarchive(service: ScreenService, spec: str) -> screens.SpecDetail:
    return service.set_archived(PROJECT, spec, False)


@pytest.mark.parametrize("write", [approve, ask, archive, unarchive])
@pytest.mark.parametrize("target", ["outside", "other"])
def test_a_linked_spec_is_not_written(folder, service, mem_dir, write, target) -> None:
    folder.spec("other")
    outside = Folder(mem_dir / "away")
    outside.spec("outside")
    place = outside.path("outside") if target == "outside" else folder.path("other")
    files.make_symlink(folder.path("linked"), place)
    before = (folder.files(), outside.files())
    with pytest.raises(screens.NotFound):
        write(service, "linked")
    assert (folder.files(), outside.files()) == before


@pytest.mark.parametrize("write", [archive, unarchive])
def test_a_link_to_itself_is_not_found(folder, service, write) -> None:
    files.make_symlink(folder.path("loop"), folder.path("loop"))
    with pytest.raises(screens.NotFound):
        write(service, "loop")


def test_a_linked_spec_json_is_not_written(folder, service) -> None:
    folder.spec("cart")
    folder.spec("other")
    files.remove(folder.path("cart", "spec.json"))
    files.make_symlink(folder.path("cart", "spec.json"), folder.path("other", "spec.json"))
    before = folder.files()
    with pytest.raises(screens.NotFound):
        approve(service, "cart")
    with pytest.raises(screens.NotFound):
        archive(service, "cart")
    assert folder.files() == before
    assert files.is_symlink(folder.path("cart", "spec.json"))


def test_a_write_to_a_missing_project_is_not_found(service) -> None:
    for write in (
        lambda: service.approve("other", "cart", "x"),
        lambda: service.request_revision("other", "cart", "x", "直す。"),
        lambda: service.approve(PROJECT, "cart", "x", "nobody"),
        lambda: service.set_archived("other", "cart", False),
        lambda: service.set_archived(PROJECT, "cart", False, "nobody"),
        lambda: service.save_answer("other", "cart", "Q-01", ANSWER),
    ):
        with pytest.raises(screens.NotFound):
            write()


@pytest.mark.parametrize("working", [True, False])
def test_only_the_spec_in_use_is_written(mem_dir, working) -> None:
    pair = Pair(mem_dir, working)
    for place in (pair.main, pair.worktree):
        place.question("cart", 1)
    service = pair.service
    used, unused = (AGENT, None) if working else (None, AGENT)
    rev = service.spec_detail(PROJECT, "cart")["requirements_rev"]
    before = pair.files()
    for write in (
        lambda: service.approve(PROJECT, "cart", rev, unused),
        lambda: service.request_revision(PROJECT, "cart", rev, "直す。", unused),
        lambda: service.set_archived(PROJECT, "cart", True, unused),
        lambda: service.save_answer(PROJECT, "cart", "Q-01", ANSWER, unused),
    ):
        with pytest.raises(screens.Refused) as refused:
            write()
        assert refused.value.reason == "moved"
    assert (pair.files(), pair.host.changes) == (before, [])
    service.request_revision(PROJECT, "cart", rev, "直す。", used)
    assert pair.host.changes == [(PROJECT, "cart")]
    after = pair.files()
    kept, written = (0, 1) if working else (1, 0)
    assert after[kept] == before[kept]
    assert after[written] != before[written]


def test_a_spec_only_in_the_opened_worktree_is_written(mem_dir) -> None:
    pair = Pair(mem_dir, working=False)
    for name in ("spec.json", "requirements.md"):
        files.remove(pair.main.path("cart", name))
    before = pair.main.files()
    assert approve(pair.service, "cart", AGENT)["waits"]["approval"] is False
    assert pair.worktree.read_json("cart")["approvals"] == APPROVED
    assert pair.main.files() == before


def test_the_answer_of_a_write_shows_the_opened_folder(pair) -> None:
    pair.worktree.write("cart", "requirements.md", "# 作業用の要件\n")
    rev = pair.service.spec_detail(PROJECT, "cart", AGENT)["requirements_rev"]
    asked = pair.service.request_revision(PROJECT, "cart", rev, "直す。", AGENT)
    assert (asked["requirements_rev"], asked["revision"]["id"]) == (rev, "RR-01")
    archived = pair.service.set_archived(PROJECT, "cart", True, AGENT)
    assert (archived["requirements_rev"], archived["archived_at"]) == (rev, NOW_TEXT)
    restored = pair.service.set_archived(PROJECT, "cart", False, AGENT)
    assert (restored["requirements_rev"], restored["archived_at"]) == (rev, None)


def test_undoing_the_archive_from_a_missing_folder_changes_nothing(pair) -> None:
    pair.main.spec("cart", archived_at=NOW_TEXT)
    before = pair.files()
    with pytest.raises(screens.NotFound):
        pair.service.set_archived(PROJECT, "cart", False, "nobody")
    assert (pair.files(), pair.host.changes) == (before, [])


def test_the_approval_in_the_worktree_is_told_to_the_host(pair) -> None:
    assert approve(pair.service, "cart", AGENT)["waits"]["approval"] is False
    assert pair.worktree.read_json("cart")["approvals"] == APPROVED
    assert pair.main.read_json("cart") == spec_json()
    assert pair.host.changes == [(PROJECT, "cart")]


# --- アーカイブと取り消し ---


def test_archiving_hides_the_waits_and_undoing_it_restores_them(folder, service) -> None:
    folder.spec("cart")
    folder.question("cart", 1)
    before = folder.files()
    waiting = service.spec_detail(PROJECT, "cart")["waits"]
    detail = archive(service, "cart")
    assert (detail["archived_at"], detail["waits"]) == (
        NOW_TEXT,
        {"approval": False, "questions": []},
    )
    assert folder.read_json("cart") == {**spec_json(), "archived_at": NOW_TEXT}
    assert [row["archived_at"] for row in service.spec_rows(PROJECT)] == [NOW_TEXT]
    assert service.qa_rows(PROJECT) == []
    detail = unarchive(service, "cart")
    assert (detail["archived_at"], detail["waits"]) == (None, waiting)
    assert waiting == {"approval": True, "questions": ["Q-01"]}
    assert [row["name"] for row in service.qa_rows(PROJECT)] == ["cart"]
    assert folder.files() == before


def test_the_same_state_changes_nothing(folder, service) -> None:
    folder.spec("cart")
    folder.write("cart", "spec.json", '{"phase": "x", "archived_at": "2026-12-01"}')
    folder.spec("shop")
    before = folder.files()
    assert archive(service, "cart")["archived_at"] == "2026-12-01"
    assert unarchive(service, "shop")["archived_at"] is None
    assert folder.files() == before


@pytest.mark.parametrize("text", [None, "folder", "{", "[]"])
def test_a_spec_without_readable_spec_json_cannot_be_archived(folder, service, text) -> None:
    folder.spec("cart")
    if text in (None, "folder"):
        files.remove(folder.path("cart", "spec.json"))
        if text:  # ファイルとして開けない
            files.make_dir(folder.path("cart", "spec.json"))
    else:
        folder.write("cart", "spec.json", text)
    before = folder.files()
    with pytest.raises(screens.Invalid) as invalid:
        archive(service, "cart")
    assert str(invalid.value) == "spec.json を読めないので、アーカイブできません。"
    assert unarchive(service, "cart")["archived_at"] is None
    assert folder.files() == before


@pytest.mark.parametrize("agent", [None, AGENT])
def test_undoing_the_archive_clears_both_copies(pair, agent) -> None:
    for place in (pair.main, pair.worktree):
        place.spec("cart", archived_at=NOW_TEXT)
    assert pair.service.set_archived(PROJECT, "cart", False, agent)["archived_at"] is None
    assert (pair.main.read_json("cart"), pair.worktree.read_json("cart")) == (
        spec_json(),
        spec_json(),
    )
    assert [row["archived_at"] for row in pair.service.spec_rows(PROJECT)] == [None]
    assert pair.host.changes == [(PROJECT, "cart")]


@pytest.mark.parametrize("missing", ["main", "worktree"])
@pytest.mark.parametrize("agent", [None, AGENT])
def test_a_copy_without_the_spec_is_skipped(mem_dir, missing, agent) -> None:
    pair = Pair(mem_dir, working=missing == "main")
    without, place = (pair.main, pair.worktree) if missing == "main" else (pair.worktree, pair.main)
    files.remove(without.path("cart", "spec.json"))
    files.remove(without.path("cart", "requirements.md"))
    files.remove_empty_dir(without.path("cart"))
    place.spec("cart", archived_at=NOW_TEXT)
    before = without.files()
    assert pair.service.set_archived(PROJECT, "cart", False, agent)["archived_at"] is None
    assert place.read_json("cart") == spec_json()
    assert without.files() == before


# --- QA の回答 ---


def test_an_answer_is_saved_and_leaves_the_waits(folder, service) -> None:
    folder.spec("cart")
    folder.question("cart", 1)
    folder.question("cart", 2)
    saved = service.save_answer(PROJECT, "cart", "Q-01", {**ANSWER, "text": "補足。"})
    assert (saved["status"], saved["answer"], saved["rev"]) == ("回答済", "補足。", "2")
    assert [choice["selected"] for choice in saved["choices"]] == [True, False]
    assert service.spec_detail(PROJECT, "cart")["waits"]["questions"] == ["Q-02"]


def test_an_answer_in_the_worktree_is_told_to_the_host(pair) -> None:
    pair.worktree.question("cart", 1)
    before = pair.main.files()
    pair.service.save_answer(PROJECT, "cart", "Q-01", ANSWER, AGENT)
    assert pair.host.changes == [(PROJECT, "cart")]
    assert pair.main.files() == before


@pytest.mark.parametrize("question_id", ["Q-09", "Q-1", "../Q-01", ""])
def test_an_answer_to_a_missing_question_is_not_found(folder, service, question_id) -> None:
    folder.spec("cart")
    folder.question("cart", 1)
    before = folder.files()
    with pytest.raises(screens.NotFound):
        service.save_answer(PROJECT, "cart", question_id, ANSWER)
    assert folder.files() == before


@pytest.mark.parametrize(
    ("status", "selected"), [("未回答", ["Z"]), ("未回答", ["A", "B"]), ("取り下げ", ["A"])]
)
def test_an_answer_that_does_not_fit_is_invalid(folder, service, status, selected) -> None:
    folder.spec("cart")
    folder.question("cart", 1, status)
    before = folder.files()
    with pytest.raises(screens.Invalid) as invalid:
        service.save_answer(PROJECT, "cart", "Q-01", {**ANSWER, "selected": selected})
    assert "Q-01" in str(invalid.value)
    assert folder.files() == before


def test_an_answer_to_a_changed_question_returns_the_current_one(folder, service) -> None:
    folder.spec("cart")
    folder.question("cart", 1)
    before = folder.files()
    with pytest.raises(qa.Conflict) as conflict:
        service.save_answer(PROJECT, "cart", "Q-01", {**ANSWER, "base_rev": "0"})
    assert conflict.value.current["rev"] == "1"
    assert folder.files() == before


def test_changing_a_settled_answer_keeps_the_previous_one_with_the_date(folder, tokyo) -> None:
    folder.spec("cart")
    folder.question("cart", 1, "確定")
    late = datetime(2031, 3, 4, 20, 0, tzinfo=UTC)
    service = ScreenService(FolderHost(folder.root), lambda: late)
    saved = service.save_answer(PROJECT, "cart", "Q-01", {**ANSWER, "selected": ["B"]})
    assert saved["status"] == "回答済(変更)"
    assert saved["history"] == [{"date": "2031-03-05", "note": "変更前の回答: 選択 A"}]
