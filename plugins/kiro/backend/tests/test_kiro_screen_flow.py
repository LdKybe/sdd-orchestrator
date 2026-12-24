"""承認から通知までの流れ(spec-side-menu の 7.1)。

会話の書き込みと画面の操作を、承認待ち → 修正の依頼 → 対処 → 再び承認待ち → 承認の順に行い、
スペックの画面の待ち・一覧の待ち・端末への通知・知らせる相手が、どの段でも食い違わないことを見る。
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi import Response
from kiro_spec.screens import ScreenService
from screen_project import NOW_TEXT, Folder, now, revision

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, write_watch
from tests.chat_helpers import start_chat

pytestmark = [pytest.mark.usefixtures("fake_git", "fake_file_sync"), pytest.mark.anyio]

notices = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.notices")
routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")
web_host = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.web_host")
PROJECT = "alpha"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Work:
    """会話がスペックを自分の作業用フォルダで進め、利用者が画面で操作する。"""

    def __init__(self, session: str, tree: Folder) -> None:
        self.session = session
        self.tree = tree
        self.service = ScreenService(web_host.WebHost(), now)
        self.time = 1000.0
        self.sent: list[tuple[str, str, str]] = []
        self.notices = notices.SpecNotices(lambda: self.time, self._send)

    async def _send(self, title: str, body: str, url: str) -> None:
        self.sent.append((title, body, url))

    def wrote(self, name: str) -> None:
        path = f".kiro/specs/cart/{name}"
        write_watch.wrote(self.session, path, "Write")
        self.notices.wrote(self.session, path, "Write")

    async def notified(self) -> list[tuple[str, str, str]]:
        """1 分たったあとに届いた通知。"""
        self.time += 60
        self.sent = []
        await self.notices.tick()
        return self.sent

    def approval(self) -> bool:
        """承認を待っているか。画面・一覧・知らせる相手が、同じスペックを見ていることも確かめる。"""
        detail = self.service.spec_detail(PROJECT, "cart", self.session)
        [row] = self.service.spec_rows(PROJECT)
        owner = routes.get_spec_owner(PROJECT, "cart", Response(), self.session)["owner"]
        assert detail["waits"] == row["waits"]
        assert row["work"] is not None and owner is not None
        assert (row["work"]["session"], owner["agent"]) == (self.session, self.session)
        return detail["waits"]["approval"]

    def rev(self) -> str:
        rev = self.service.spec_detail(PROJECT, "cart", self.session)["requirements_rev"]
        assert rev is not None
        return rev


@pytest.fixture
def work(isolated_workspace: Path) -> Work:
    Folder(isolated_workspace / PROJECT)
    chat = start_chat(PROJECT)
    return Work(chat["id"], Folder(Path(chat["worktree"])))


async def test_from_the_wait_for_approval_to_the_approval(work: Work) -> None:
    notice = (
        PROJECT,
        "cart: 要件の承認を待っています",
        f"/projects/{PROJECT}/specs/cart/requirements.md?agent={work.session}",
    )
    work.tree.spec("cart")
    work.wrote("requirements.md")
    assert work.approval()
    assert await work.notified() == [notice]

    # 修正を頼むと、直し終わるまで承認を待たない
    work.service.request_revision(PROJECT, "cart", work.rev(), "要件 2 を直す。", work.session)
    assert not work.approval()
    assert await work.notified() == []

    work.tree.write("cart", "requirements.md", "# 直した要件\n")
    work.wrote("requirements.md")
    assert not work.approval()
    assert await work.notified() == []

    handled = revision(1, "対処済", handled_at=NOW_TEXT, response="直した。\n")
    work.tree.write("cart", "revisions/RR-01.yaml", handled)
    work.wrote("revisions/RR-01.yaml")
    assert work.approval()
    assert await work.notified() == [notice]

    work.service.approve(PROJECT, "cart", work.rev(), work.session)
    assert not work.approval()
    work.wrote("spec.json")
    assert await work.notified() == []
    assert work.tree.read_json("cart")["approvals"]["requirements"]["approved"] is True
