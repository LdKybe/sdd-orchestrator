"""前の版の保存データ・仕事の記録・入れてある写しのある所で起動し、移した会話の一連の操作が
続けて働くこと。起動の処理は、アプリに登録した物(本体、続いて kiro)を実際の順で走らせる。
"""

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException, Response
from kiro_spec import files

from app import main, plugin_host, plugin_install_store, sessions, store
from app.plugin_install_manifest import file_digest
from tests import fake_sdk
from tests.test_conversations import close_hosts, install_sdk
from tests.transcripts import Transcript
from tests.waits import wait_for_event

pytestmark = [
    pytest.mark.boundary,
    pytest.mark.anyio,
    pytest.mark.usefixtures("fake_git", "fake_file_sync"),
]

routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")
conversation = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.conversation")

LIVE, SHARED, ENDED, ARCHIVED = (f"00000000-0000-4000-8000-00000000000{n}" for n in range(1, 5))
SKILL = ".claude/skills/kiro-impl"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def sdk(monkeypatch, fake_sdks):
    fake = install_sdk(monkeypatch, fake_sdks)
    fake.reply = fake_sdk.turn
    yield fake
    await close_hosts(fake_sdks)


def role_chat(id: str, name: str, **extra: Any) -> dict[str, Any]:
    """前の版が書いた、ロールから始めた会話の項目。"""
    return {
        "id": id,
        "project": "alpha",
        "role_id": "r1",
        "name": name,
        "instructions": "あなたは実装者です。",
        "model": "opus",
        "started": True,
        "created_at": 1000.0,
        "job": "cart",
        "ended": False,
        "spawned_by": None,
        "unit_run": "run1",
        "handoff": [],
        **extra,
    }


def tree(branch: str) -> dict[str, Any]:
    return {"project": "alpha", "job": "cart", "branch": branch, "created_at": 1.0}


def put(path: Path, text: str) -> None:
    files.make_dir(path.parent)
    files.write_text_atomic(path, text)


@pytest.fixture
def folder(isolated_workspace: Path, sdk_history: Path) -> Path:
    """プロジェクト alpha に、前の版の物を一度に用意する。返り値は、2 つの会話が使う作業用
    フォルダ。"""
    alpha, trees = isolated_workspace / "alpha", isolated_workspace / ".worktrees/alpha"
    shared, own = trees / "cart", trees / "ended"
    for place in (alpha, shared, own):
        put(place / ".kiro/specs/cart/requirements.md", "# 要件\n")
    data = {
        "migrated": 3,
        "archive_migrated": True,
        "spawned": {
            LIVE: role_chat(LIVE, "設計者", worktree=str(shared)),
            SHARED: role_chat(SHARED, "実装者", worktree=str(shared)),
            ENDED: role_chat(ENDED, "点検役", worktree=str(own), ended=True, ended_at=2000.0),
            ARCHIVED: role_chat(ARCHIVED, "前の人", ended=True, archived_at=3000.0),
        },
        "plain": {},
        "worktrees": {str(shared): tree("agent/cart"), str(own): tree("agent/ended")},
        "worktree_removals": [],
        "roles": {"r1": {"id": "r1"}},
        "units": {"u1": {"id": "u1"}},
        "unit_runs": {"run1": {"id": "run1"}},
    }
    put(store.STORE, json.dumps(data))
    own_event = {
        "v": 1,
        "seq": 1,
        "at": "2026-01-01T00:00:00.000Z",
        "kind": "own",
        "sender": {"type": "system", "id": None, "role": None},
        "agent": {"type": "agent", "id": LIVE, "role": "設計者"},
        "spec": "cart",
        "source": "spawn",
    }
    put(store.STORE.with_name("work") / "alpha/cart.jsonl", json.dumps(own_event) + "\n")
    put(alpha / SKILL / "SKILL.md", "# kiro-impl\n")
    entry = {
        "plugin": "kiro",
        "version": "1.0.0",
        "digest": file_digest(alpha / SKILL),
        "at": 1.0,
    }
    plugin_install_store.write("alpha", {f"file:{SKILL}": entry})  # type: ignore[dict-item]
    return shared


@pytest.fixture
def records(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """4 つの会話の記録。前の版が書いたのと同じ、会話の作業フォルダの置き場に書く。"""
    alpha = folder.parents[2] / "alpha"
    places = {LIVE: folder, SHARED: folder, ENDED: folder.parent / "ended", ARCHIVED: alpha}
    for sid, place in places.items():
        sessions.remember(sid, "alpha", place)
        Transcript.in_place(monkeypatch, sid).user("始めて")


async def start() -> None:
    """アプリを起動し、止める。覚えていた会話の場所は、再起動で無くなる。"""
    sessions.reset()
    async with main.app.router.lifespan_context(main.app):
        pass


def listed() -> dict[str, bool]:
    return {row["session_id"]: row["ended"] for row in main.list_sessions()}


def archived() -> set[str]:
    return {row["session_id"] for row in main.list_archive("alpha")}


def logged(err: str, logger: str) -> list[list[int]]:
    """標準エラーに出たログのうち、`logger` の行に書かれた数。"""
    lines = [line.partition(f" INFO {logger}: ") for line in err.splitlines()]
    return [[int(n) for n in re.findall(r"\d+", text)] for _, found, text in lines if found]


def owner() -> str | None:
    found = routes.get_spec_owner("alpha", "cart", Response())["owner"]
    return found["agent"] if found else None


def everything(root: Path) -> dict[str, bytes]:
    """保存の置き場とプロジェクトにあるファイルの中身。"""
    places = (store.STORE.parent, root / "alpha")
    found = [path for place in places for path in files.walk(place)]
    return {str(path): files.read_bytes(path) for path in found if files.is_file(path)}


@pytest.mark.usefixtures("records")
async def test_the_previous_data_is_moved_once(folder, isolated_workspace, fake_clock, sdk) -> None:
    await start()
    assert listed() == {LIVE: False, SHARED: False, ENDED: True}
    assert archived() == {ARCHIVED}
    assert owner() == LIVE  # 「会話に戻る」の行き先
    # 仕事の記録は、本体が読み書きを続けるので、起動で消さない
    assert files.is_file(store.STORE.with_name("work") / "alpha/cart.jsonl")
    assert not files.exists(isolated_workspace / "alpha" / SKILL)
    before = everything(isolated_workspace)
    await start()
    assert everything(isolated_workspace) == before
    assert files.is_dir(folder)


@pytest.mark.usefixtures("records")
async def test_what_was_moved_is_counted_in_the_log_once(folder, sdk, capfd) -> None:
    kept = folder.parents[2] / "alpha" / ".claude/skills/kiro-review"
    put(kept / "SKILL.md", "利用者が直した\n")
    entry = {"plugin": "kiro", "version": "1.0.0", "digest": "x", "at": 1.0}
    plugin_install_store.write("alpha", {"file:.claude/skills/kiro-review": entry})  # type: ignore[dict-item]
    kiro = f"{plugin_host.MODULE_PREFIX}.kiro"
    await start()
    err = capfd.readouterr().err
    # 移した会話 4、うち終了していない会話 2、使う会話の無い作業用フォルダ 1
    assert logged(err, "app.role_removal") == [[4, 2, 1]]
    # 移した担当 1、仕事の記録を読めたプロジェクト 1 / 1
    assert logged(err, f"{kiro}.owner_migration") == [[1, 1, 1]]
    # 消した写し 1、残した写し 1
    assert logged(err, f"{kiro}.retire") == [[1, 1]]
    await start()
    err = capfd.readouterr().err
    assert [logged(err, name) for name in ("app.role_removal", f"{kiro}.retire")] == [[], []]


@pytest.mark.usefixtures("records")
async def test_the_moved_chats_go_on_to_the_end(folder, fake_clock, sdk) -> None:
    await start()
    await main.send_message(LIVE, main.MessageRequest(message="続けて"))
    await wait_for_event(LIVE, lambda events: any(e["type"] == "turn_end" for e in events))
    assert (sdk.last.options.resume, sdk.last.options.cwd) == (LIVE, str(folder))
    assert conversation.get_summary(LIVE, Response())["specs"] == ["cart"]

    await main.archive_session(LIVE)
    assert (listed(), archived()) == ({SHARED: False, ENDED: True}, {LIVE, ARCHIVED})
    assert files.is_dir(folder)  # もう 1 つの会話が使っている
    main.restore_session(LIVE)
    assert listed()[LIVE] is True
    with pytest.raises(HTTPException) as refused:
        await main.send_message(LIVE, main.MessageRequest(message="もう一度"))
    assert refused.value.status_code == 409

    await main.archive_session(SHARED)
    assert not files.exists(folder)  # 使う会話が無くなった
    await main.delete_session(LIVE)
    await main.delete_session(ENDED)
    assert (listed(), archived()) == ({}, {SHARED, ARCHIVED})
    assert not files.exists(folder.parent / "ended")
    await start()
    assert (listed(), archived()) == ({}, {SHARED, ARCHIVED})
