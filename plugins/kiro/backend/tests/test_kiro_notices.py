"""SpecNotices: 利用者の操作を待つようになったスペックを、端末に通知する(spec-side-menu の 4.4)。

会話の書き込みと作業の終わりを知らせ、進められる時計で tick を呼んで、送った通知を見る。端末への
送信は、送った内容を覚える関数に替える。作業用フォルダの作り・消しは本体の土台の偽物が受け持つ。
"""

from __future__ import annotations

import asyncio
import importlib
from pathlib import Path

import pytest
from claude_agent_sdk import ClaudeSDKClient
from fastapi import HTTPException
from kiro_spec import files
from kiro_spec.screens import ScreenService
from screen_project import APPROVED, NOW_TEXT, Folder, now, opened_files, revision

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import (
    background_tasks,
    chats,
    plugin_host,
    plugin_settings,
    push,
    store,
    write_watch,
)
from tests import fake_sdk
from tests.chat_helpers import start_chat

pytestmark = [pytest.mark.usefixtures("fake_git", "fake_file_sync"), pytest.mark.anyio]

kiro = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro")
notices = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.notices")
routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")
spec_holders = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.spec_holders")
web_host = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.web_host")
PROJECT = "alpha"
CHAT = "00000000-0000-4000-8000-000000000001"
APPROVAL = (PROJECT, "cart: 要件の承認を待っています", "/projects/alpha/specs/cart/requirements.md")


def answers(count: int) -> tuple[str, str, str]:
    return (PROJECT, f"cart: 質問への回答を待っています({count} 件)", "/projects/alpha/qa/cart")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Phone:
    """進められる時計と、送った通知の覚えを持つ SpecNotices。"""

    def __init__(self) -> None:
        self.time = 1000.0
        # 送信に失敗するスペック
        self.broken: str | None = None
        self.sent: list[tuple[str, str, str]] = []
        self.restart()

    def restart(self) -> None:
        self.notices = notices.SpecNotices(lambda: self.time, self._send)

    async def _send(self, title: str, body: str, url: str) -> None:
        if self.broken is not None and self.broken in body:
            raise OSError(body)
        self.sent.append((title, body, url))

    async def after(self, seconds: float) -> list[tuple[str, str, str]]:
        """時間を進めて確かめ、そのあいだに送った通知を返す。"""
        self.time += seconds
        self.sent = []
        await self.notices.tick()
        return self.sent


@pytest.fixture
def phone() -> Phone:
    return Phone()


@pytest.fixture
def main(isolated_workspace: Path) -> Folder:
    folder = Folder(isolated_workspace / PROJECT)
    chats.begin(CHAT, PROJECT, worktree=False)
    return folder


def wrote(
    phone: Phone, name: str = "requirements.md", session: str = CHAT, spec: str = "cart"
) -> None:
    """会話がスペックのファイルを書いた知らせ。登録された順と同じく、進めている会話の記録が先。"""
    path = f".kiro/specs/{spec}/{name}"
    spec_holders.on_write(session, path, "Write")
    phone.notices.wrote(session, path, "Write")


async def background(message: dict) -> None:
    """会話の裏の作業の知らせを、本物の SDK の型にして伝える。"""
    cli = fake_sdk.FakeCli()
    async with ClaudeSDKClient(transport=cli) as client:
        cli.emit(message)
        cli.end()
        async for typed in client.receive_messages():
            background_tasks.apply(CHAT, typed)


async def test_a_spec_that_starts_to_wait_for_approval_is_notified_once(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    assert await phone.after(59) == []
    assert await phone.after(1) == [APPROVAL]
    assert await phone.after(600) == []
    wrote(phone, "spec.json")
    assert await phone.after(60) == []


async def test_questions_written_in_a_row_make_one_notice(main, phone) -> None:
    main.spec("cart", approvals=APPROVED)
    for number in (1, 2, 3):
        main.question("cart", number)
        wrote(phone, f"qa/Q-0{number}.yaml")
        assert await phone.after(30) == []
    assert await phone.after(30) == [answers(3)]


async def test_the_end_of_the_work_does_not_wait_for_a_minute(main, phone) -> None:
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1)
    wrote(phone, "qa/Q-01.yaml")
    phone.notices.ended(CHAT)
    assert await phone.after(0) == [answers(1)]


async def test_the_end_of_another_conversation_does_not_hurry(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    phone.notices.ended("00000000-0000-4000-8000-000000000009")
    assert await phone.after(0) == []


async def test_running_background_work_keeps_the_minute(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    await background(fake_sdk.task_started("t1", "調べもの"))
    phone.notices.ended(CHAT)
    assert await phone.after(0) == []
    await background(fake_sdk.task_notification("t1"))
    phone.notices.ended(CHAT)
    assert await phone.after(0) == [APPROVAL]


async def test_the_end_of_the_work_finds_changes_made_by_commands(main, phone) -> None:
    main.spec("cart", approvals=APPROVED)
    wrote(phone, "brief.md")
    assert await phone.after(60) == []
    main.question("cart", 1)
    phone.notices.ended(CHAT)
    assert await phone.after(0) == [answers(1)]


async def test_the_end_of_the_work_does_not_read_the_store_until_the_check(main, phone) -> None:
    # 作業の終わりはイベントループの上で届く。保存データは大きいので、そこでは読まない
    main.spec("cart", approvals=APPROVED)
    wrote(phone, "spec.json")
    assert await phone.after(60) == []
    main.question("cart", 1)
    with opened_files() as opened:
        phone.notices.ended(CHAT)
    assert str(store.STORE) not in opened
    assert await phone.after(0) == [answers(1)]


async def test_a_write_reads_the_store_only_when_it_changed(main, phone) -> None:
    # 書き込みの知らせもイベントループの上で届く
    main.spec("cart")
    with opened_files() as opened:
        wrote(phone)
        first = opened.count(str(store.STORE))
        wrote(phone)
    assert first <= 1
    assert opened.count(str(store.STORE)) == first
    assert await phone.after(60) != []


async def test_a_failed_notice_does_not_stop_the_others(main, phone, caplog) -> None:
    phone.broken = "cart"
    for spec in ("cart", "shop"):
        main.spec(spec)
        wrote(phone, spec=spec)
    title, body, url = APPROVAL
    other = (title, body.replace("cart", "shop"), url.replace("cart", "shop"))
    assert await phone.after(60) == [other]
    assert "cart" in caplog.text


async def test_both_waits_make_two_notices(main, phone) -> None:
    main.spec("cart")
    main.question("cart", 1)
    wrote(phone)
    assert await phone.after(60) == [APPROVAL, answers(1)]


async def test_a_restart_does_not_repeat_a_notice(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    assert await phone.after(60) == [APPROVAL]
    phone.restart()
    assert await phone.after(0) == []
    wrote(phone)
    assert await phone.after(60) == []


async def test_a_restart_before_the_check_does_not_lose_the_notice(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    phone.restart()
    assert await phone.after(0) == [APPROVAL]


async def test_a_handled_revision_is_notified_again(main, phone) -> None:
    main.spec("cart")
    wrote(phone)
    assert await phone.after(60) == [APPROVAL]
    service = ScreenService(web_host.WebHost(), now)
    rev = service.spec_detail(PROJECT, "cart")["requirements_rev"]
    service.request_revision(PROJECT, "cart", rev, "要件 2 を直す。")
    handled = {"handled_at": NOW_TEXT, "response": "直した。\n"}
    main.write("cart", "revisions/RR-01.yaml", revision(1, "対処済", **handled))
    wrote(phone, "revisions/RR-01.yaml")
    assert await phone.after(60) == [APPROVAL]


async def test_an_answer_keeps_the_notice_of_a_newer_question(main, phone) -> None:
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1)
    main.question("cart", 2)
    wrote(phone, "qa/Q-02.yaml")
    assert await phone.after(60) == [answers(2)]
    main.question("cart", 3)
    wrote(phone, "qa/Q-03.yaml")
    main.question("cart", 2, "回答済")
    phone.notices.settled(PROJECT, "cart")
    assert await phone.after(60) == [answers(2)]
    phone.notices.settled(PROJECT, "cart")
    wrote(phone, "qa/Q-03.yaml")
    assert await phone.after(60) == []


async def test_a_screen_operation_on_an_unwatched_spec_is_harmless(main, phone) -> None:
    main.spec("cart")
    phone.notices.settled(PROJECT, "cart")
    assert await phone.after(60) == []
    wrote(phone)
    assert await phone.after(60) == [APPROVAL]


async def test_an_archived_spec_is_not_notified(main, phone) -> None:
    main.spec("cart", archived_at=NOW_TEXT)
    main.question("cart", 1)
    wrote(phone)
    assert await phone.after(60) == []


@pytest.mark.parametrize(
    "path",
    ["brief.md", "design.md", "tasks.md", "revisions/notes.yaml", "revisions/sub/RR-01.yaml"],
)
async def test_other_files_are_not_checked(main, phone, path) -> None:
    main.spec("cart")
    wrote(phone, path)
    assert await phone.after(60) == []


async def test_a_project_without_kiro_is_not_checked(main, phone) -> None:
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), PROJECT, "kiro", False)
    main.spec("cart")
    wrote(phone)
    assert await phone.after(60) == []


async def test_the_address_opens_the_working_copy(main, phone) -> None:
    chat = start_chat(PROJECT)
    main.spec("cart", approvals=APPROVED)
    tree = Folder(Path(chat["worktree"]))
    tree.spec("cart")
    tree.question("cart", 1)
    wrote(phone, session=chat["id"])
    query = f"?agent={chat['id']}"
    expected = [(title, body, url + query) for title, body, url in (APPROVAL, answers(1))]
    assert await phone.after(60) == expected


async def test_a_failed_check_is_tried_at_the_next_write(main, phone, caplog) -> None:
    main.spec("cart")
    wrote(phone)
    record = store.STORE.with_name("spec-holders")
    files.rename(record, record.with_name("away"))
    files.write_text_atomic(record, "")
    assert await phone.after(60) == []
    assert "cart" in caplog.text
    files.remove(record)
    files.rename(record.with_name("away"), record)
    assert await phone.after(60) == []
    wrote(phone)
    assert await phone.after(60) == [APPROVAL]


async def test_the_end_of_the_work_is_kept_until_the_record_can_be_read(
    main, phone, caplog
) -> None:
    main.spec("cart", approvals=APPROVED)
    wrote(phone, "spec.json")
    assert await phone.after(60) == []
    main.question("cart", 1)
    phone.notices.ended(CHAT)
    files.make_dir(plugin_settings.PATH.parent)
    files.write_text_atomic(plugin_settings.PATH, "壊れている")
    assert await phone.after(5) == []
    assert "進めているスペックを引けませんでした" in caplog.text
    files.remove(plugin_settings.PATH)
    assert await phone.after(5) == [answers(1)]


async def test_a_removed_project_is_forgotten_after_a_restart(main, phone, caplog) -> None:
    main.spec("cart")
    wrote(phone)
    files.rename(main.root, main.root.parent.parent / "gone")
    phone.restart()
    assert await phone.after(0) == []
    assert caplog.text == ""


async def test_the_running_app_notifies_what_a_conversation_wrote(
    main, fake_clock, monkeypatch
) -> None:
    """起動の処理が予定を見続け、会話の知らせが通知まで届く。"""
    arrived: asyncio.Future[tuple[str, str, str]] = asyncio.get_running_loop().create_future()

    async def send(*notice: str) -> None:
        arrived.set_result(notice)

    monkeypatch.setattr(push, "send", send)
    main.spec("cart")
    waiting = asyncio.ensure_future(fake_clock.scheduled())
    async with kiro.lifespan(None):
        await waiting
        write_watch.wrote(CHAT, ".kiro/specs/cart/requirements.md", "Write")
        write_watch.feed(CHAT, {"type": "turn_end"})
        await fake_clock.advance(5)
        assert await asyncio.wait_for(arrived, 10) == APPROVAL


# --- 会話の QA の口からの回答 ---


def answer_in_chat(base_rev: str, choice: str = "A"):
    body = routes.QaAnswer(
        path=".kiro/specs/cart/qa", answer="", selected=[choice], base_rev=base_rev
    )
    return routes.put_qa_answer(CHAT, "Q-01", body)


async def test_a_question_answered_in_the_chat_is_notified_when_it_waits_again(main, phone) -> None:
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1)
    wrote(phone, "qa/Q-01.yaml")
    assert await phone.after(60) == [answers(1)]
    assert answer_in_chat("1")["status"] == "回答済"
    main.question("cart", 1)
    wrote(phone, "qa/Q-01.yaml")
    assert await phone.after(60) == [answers(1)]


@pytest.mark.parametrize(("base_rev", "choice"), [("9", "A"), ("1", "Z")])
async def test_an_answer_that_is_not_saved_keeps_what_was_notified(
    main, phone, base_rev, choice
) -> None:
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1)
    wrote(phone, "qa/Q-01.yaml")
    assert await phone.after(60) == [answers(1)]
    # 質問が済んだ状態で断られても、覚えは変わらない(変わると、戻したときにまた通知する)
    main.question("cart", 1, "回答済")
    if choice == "Z":
        with pytest.raises(HTTPException) as refused:
            answer_in_chat(base_rev, choice)
        assert refused.value.status_code == 422
    else:
        assert answer_in_chat(base_rev, choice).status_code == 409
    main.question("cart", 1)
    wrote(phone, "qa/Q-01.yaml")
    assert await phone.after(60) == []
