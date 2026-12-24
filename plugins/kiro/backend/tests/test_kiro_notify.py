"""統括の印のある会話だけが、端末へ通知を出せること(本体の通知の道具に登録した確かめ)。"""

from __future__ import annotations

import json
import os

import pytest
from kiro_spec import files, guard

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import notify_tool, push
from tests.chat_helpers import start_chat

SUBSCRIPTION = {"endpoint": "https://push.example/sub-1", "p256dh": "", "auth": ""}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_a_chat_can_notify_once_it_is_the_orchestrator(
    isolated_workspace, fake_git, fake_http, monkeypatch
) -> None:
    files.make_dir(isolated_workspace / "alpha")
    bodies: list[str] = []
    fake_http.on_webpush = lambda _info, **kwargs: bodies.append(json.loads(kwargs["data"])["body"])
    push.add(SUBSCRIPTION)  # type: ignore[arg-type]
    sid = start_chat("alpha")["id"]
    tools = notify_tool.build(sid)  # 接続を開いたときに渡る道具
    assert tools is not None

    assert (await tools.handler({"text": "印の無い会話から"}))["is_error"] is True
    marks = guard.marks_dir(os.environ)
    files.make_dir(marks)
    files.write_atomic(marks / sid, b"")  # 統括のスキルを使うと付く
    await tools.handler({"text": "cart が済みました"})
    assert bodies == ["cart が済みました"]
