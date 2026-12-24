"""ScreenHost の Web チャットでの実装(web_host.WebHost)。画面と同じ ScreenService を通して確かめる。

本体のフォルダと、進めている会話の作業用フォルダのどちらのスペックを使うかと、書き込む先を
見る。作業用フォルダの作り・消しは本体の土台の偽物が受け持つ。
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from kiro_spec import screens
from kiro_spec.screens import ScreenService
from screen_project import APPROVED, NOW_TEXT, Folder, now, spec_json

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, write_watch
from app.main import delete_session
from tests.chat_helpers import change_entry, start_chat

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")

web_host = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.web_host")
PROJECT = "alpha"
ARCHIVED = {"archived_at": NOW_TEXT}
CHAT = "00000000-0000-4000-8000-000000000001"
WORK = {"session": CHAT, "title": "カートを作る", "worktree": True}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def main(isolated_workspace: Path) -> Folder:
    return Folder(isolated_workspace / PROJECT)


@pytest.fixture
def service(main: Folder) -> ScreenService:
    return ScreenService(web_host.WebHost(), now)


def working(spec: str = "cart") -> Folder:
    """スペックを進めている会話(CHAT)の作業用フォルダ。"""
    chat = start_chat(PROJECT, title="カートを作る", session_id=CHAT)
    write_watch.wrote(CHAT, f".kiro/specs/{spec}/spec.json", "Write")
    return Folder(Path(chat["worktree"]))


def approve(service: ScreenService, session: str | None) -> screens.SpecDetail:
    rev = service.spec_detail(PROJECT, "cart", session)["requirements_rev"]
    return service.approve(PROJECT, "cart", rev, session)


def refused(service: ScreenService, session: str | None) -> str:
    with pytest.raises(screens.Refused) as error:
        approve(service, session)
    return error.value.reason


def rows(service: ScreenService) -> list[tuple[str, str | None, str | None]]:
    return [
        (row["name"], row["work"]["session"] if row["work"] else None, row["archived_at"])
        for row in service.spec_rows(PROJECT)
    ]


def test_rows_read_the_worktree_of_the_spec_in_progress(main, service) -> None:
    tree = working()
    main.spec("cart", approvals=APPROVED)
    main.spec("shipping")
    tree.spec("cart")
    tree.question("cart", 1)
    rows = {row["name"]: row for row in service.spec_rows(PROJECT)}
    assert rows["cart"]["waits"] == {"approval": True, "questions": ["Q-01"]}
    assert rows["shipping"]["waits"] == {"approval": True, "questions": []}
    assert [(r["name"], r["work"]) for r in service.qa_rows(PROJECT)] == [("cart", WORK)]
    # 会話の作業用フォルダだけを読むと、そのフォルダのスペックだけが並ぶ
    assert [r["name"] for r in service.spec_rows(PROJECT, CHAT)] == ["cart"]


def test_waiting_specs_come_first_in_the_project_and_in_the_opened_chat(main, service) -> None:
    tree = working()
    main.spec("quiet", approvals=APPROVED, at=300)
    main.spec("cart", approvals=APPROVED, at=400)
    tree.spec("cart", at=100)
    tree.spec("shipping", approvals=APPROVED, at=200)
    # cart は、作業用フォルダの写しだけが承認待ち
    assert [(r["name"], r["work"]) for r in service.spec_rows(PROJECT)] == [
        ("cart", WORK),
        ("quiet", None),
    ]
    assert [r["name"] for r in service.spec_rows(PROJECT, CHAT)] == ["cart", "shipping"]


def test_detail_tells_where_the_spec_in_progress_is(main, service) -> None:
    tree = working()
    main.spec("cart", approvals=APPROVED)
    tree.spec("cart")
    in_main = service.spec_detail(PROJECT, "cart")
    in_worktree = service.spec_detail(PROJECT, "cart", CHAT)
    assert (in_main["work"], in_worktree["work"]) == (WORK, WORK)
    assert (in_main["waits"]["approval"], in_worktree["waits"]["approval"]) == (False, True)


def test_documents_and_steering_are_read_from_the_opened_folder(main, service) -> None:
    tree = working()
    main.spec("cart", "# 本体\n")
    tree.spec("cart", "# 作業用\n")
    main.file("steering/tech.md", "# 技術\n", at=100)
    main.file("steering/product.md", "# 製品\n", at=200)
    name = "requirements.md"
    assert service.document(PROJECT, "cart", name) == {"name": name, "text": "# 本体\n"}
    in_worktree = service.document(PROJECT, "cart", name, CHAT)
    assert in_worktree == {"name": name, "text": "# 作業用\n"}
    assert service.steering_files(PROJECT) == [
        {"name": "product.md", "updated_at": 200},
        {"name": "tech.md", "updated_at": 100},
    ]
    assert service.steering_file(PROJECT, "tech.md") == {"name": "tech.md", "text": "# 技術\n"}


def test_the_baseline_is_read_again_every_time_it_is_opened(main, service) -> None:
    tree = working()
    assert service.baseline_features(PROJECT) == []
    main.file("baseline/cart/design.md", "# 買い物かご\n", at=100)
    main.file("baseline/cart/requirements.md", "# 前の要件\n", at=100)
    row = {"name": "cart", "title": "買い物かご", "updated_at": 100}
    assert service.baseline_features(PROJECT) == [row]
    assert service.baseline_feature(PROJECT, "cart")["title"] == "買い物かご"
    before = service.baseline_document(PROJECT, "cart", "requirements.md")
    assert before == {"name": "requirements.md", "text": "# 前の要件\n"}
    # 取り込みが現行仕様を書き換えたあとに開くと、新しい内容になる
    main.file("baseline/cart/design.md", "# かご\n", at=100)
    main.file("baseline/cart/requirements.md", "# 今の要件\n", at=100)
    assert service.baseline_features(PROJECT) == [{**row, "title": "かご"}]
    assert service.baseline_feature(PROJECT, "cart")["title"] == "かご"
    after = service.baseline_document(PROJECT, "cart", "requirements.md")
    assert after["text"] == "# 今の要件\n"
    # 作業用フォルダを開いているときは、そのフォルダの現行仕様を読む
    agent = CHAT
    tree.file("baseline/shipping/design.md", "# 配送\n")
    tree.file("baseline/shipping/requirements.md", "# 配送の要件\n")
    assert [row["name"] for row in service.baseline_features(PROJECT, agent)] == ["shipping"]
    assert service.baseline_feature(PROJECT, "shipping", agent)["title"] == "配送"
    document = service.baseline_document(PROJECT, "shipping", "requirements.md", agent)
    assert document["text"] == "# 配送の要件\n"


def test_the_qa_record_is_read_from_the_opened_folder(main, service) -> None:
    tree = working()
    for place, status in ((main, "確定"), (tree, "未回答")):
        place.spec("cart")
        place.question("cart", 1, status)
    record = service.qa_record(PROJECT, "cart")
    assert record["path"] == ".kiro/specs/cart/qa"
    assert [q["status"] for q in record["questions"]] == ["確定"]
    in_worktree = service.qa_record(PROJECT, "cart", CHAT)
    assert [q["status"] for q in in_worktree["questions"]] == ["未回答"]


def test_split_specs_of_the_opened_chat_are_not_listed(main, service) -> None:
    tree = working()
    tree.spec("cart")
    tree.spec("divided")
    tree.write("divided", "split.json", "{}")
    assert [r["name"] for r in service.spec_rows(PROJECT, CHAT)] == ["cart"]


def test_the_copy_of_the_working_chat_is_used(main, service) -> None:
    tree = working()
    main.spec("cart")
    main.spec("quiet")
    tree.spec("cart", at=300)
    listed = {row["name"]: row["work"] for row in service.spec_rows(PROJECT)}
    assert listed == {"cart": WORK, "quiet": None}
    assert service.spec_detail(PROJECT, "cart")["work"] == WORK
    assert refused(service, None) == "moved"
    approve(service, CHAT)
    assert tree.read_json("cart")["approvals"] == APPROVED
    assert main.read_json("cart") == spec_json()


@pytest.mark.parametrize("case", ["no chat", "no copy", "ended"])
def test_the_main_copy_is_used_without_a_working_copy(main, service, case) -> None:
    main.spec("cart")
    if case != "no chat":
        tree = working()
        if case == "ended":
            tree.spec("cart")
            change_entry(CHAT, ended_at=1.0)
            assert rows(service) == [("cart", None, None)]
    assert service.spec_detail(PROJECT, "cart")["waits"]["approval"] is True
    approve(service, None)
    assert main.read_json("cart")["approvals"] == APPROVED


def test_a_chat_without_a_copy_works_on_the_main_one(main, service) -> None:
    main.spec("cart")
    working()
    work = {**WORK, "worktree": False}
    [row] = service.spec_rows(PROJECT)
    assert row["work"] == service.spec_detail(PROJECT, "cart")["work"] == work


def test_a_spec_archived_in_the_main_folder_stays_archived(main, service) -> None:
    tree = working()
    main.spec("cart", **ARCHIVED)
    tree.spec("cart")
    assert rows(service) == [("cart", None, NOW_TEXT)]
    assert service.spec_detail(PROJECT, "cart")["work"] is None
    assert refused(service, CHAT) == "moved"


def test_archiving_writes_to_the_working_copy(main, service) -> None:
    tree = working()
    main.spec("cart")
    tree.spec("cart")
    service.set_archived(PROJECT, "cart", True, CHAT)
    assert tree.read_json("cart") == {**spec_json(), **ARCHIVED}
    assert main.read_json("cart") == spec_json()
    assert rows(service) == [("cart", CHAT, NOW_TEXT)]


def test_undoing_the_archive_of_both_copies_brings_the_spec_back(main, service) -> None:
    tree = working()
    main.spec("cart", **ARCHIVED)
    tree.spec("cart", **ARCHIVED)
    detail = service.set_archived(PROJECT, "cart", False)
    assert detail["archived_at"] is None
    assert (main.read_json("cart"), tree.read_json("cart")) == (spec_json(), spec_json())
    assert rows(service) == [("cart", CHAT, None)]


def test_an_ended_chat_copy_is_left_alone(main, service) -> None:
    tree = working()
    main.spec("cart", **ARCHIVED)
    tree.spec("cart", **ARCHIVED)
    change_entry(CHAT, ended_at=1.0)
    service.set_archived(PROJECT, "cart", False)
    assert rows(service) == [("cart", None, None)]
    assert tree.read_json("cart")["archived_at"] == NOW_TEXT


def test_a_missing_project_is_not_found(service) -> None:
    for read in (service.spec_rows, service.qa_rows):
        with pytest.raises(screens.NotFound):
            read("nope")
    with pytest.raises(screens.NotFound):
        service.set_archived("nope", "cart", False)


def test_a_spec_only_in_the_chat_copy_is_listed(main, service) -> None:
    working().spec("cart")
    assert rows(service) == [("cart", CHAT, None)]


def test_the_documents_of_the_chat_copy_are_shown(main, service) -> None:
    tree = working()
    main.spec("cart")
    tree.spec("cart", requirements="# 作業中の要件\n")
    assert service.document(PROJECT, "cart", "requirements.md", CHAT)["text"] == (
        "# 作業中の要件\n"
    )


@pytest.mark.anyio
async def test_a_removed_chat_leaves_the_main_copy(main, service) -> None:
    tree = working()
    main.spec("cart")
    tree.spec("cart")
    await delete_session(CHAT)
    assert rows(service) == [("cart", None, None)]
    approve(service, None)
    assert main.read_json("cart")["approvals"] == APPROVED


def test_a_spec_whose_files_are_gone_is_not_listed(main, service) -> None:
    working("gone")
    assert rows(service) == []
