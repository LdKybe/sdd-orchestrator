"""spec_holders: スペックを進めている会話の記録と、その引き当て。

会話の書き込みの知らせ(on_write)で記録し、スペックを進めている会話の口(/owner)で読み戻す。
作業用フォルダの作り・消しは本体の土台の偽物が受け持つ。統括の印は、統括のスキルが作る物と同じ
場所に置く。
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest
from fastapi import Response
from kiro_spec import files, guard

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import handoff_tools, plugin_host, plugin_settings, store
from app.main import delete_session
from tests.chat_helpers import change_entry, start_chat
from tests.handoff_helpers import FakePorts, call, children_of, failed, text_of

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")

routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")
spec_holders = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.spec_holders")
PROJECT = "alpha"
CHAT = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-000000000002"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def project(isolated_workspace: Path, fake_clock) -> Path:
    folder = isolated_workspace / PROJECT
    for spec in ("cart", "basket"):
        files.make_dir(folder / ".kiro/specs" / spec)
        files.write_text_atomic(folder / ".kiro/specs" / spec / "requirements.md", "# 要件\n")
    return folder


def chat(session: str = CHAT, *, worktree: bool = True) -> str:
    start_chat(PROJECT, worktree=worktree, title=f"題 {session[-1]}", session_id=session)
    return session


def orchestrate(session: str) -> str:
    """会話に統括の印を付ける。"""
    marks = guard.marks_dir(os.environ)
    files.make_dir(marks)
    files.write_atomic(marks / session, b"")
    return session


def end(session: str) -> None:
    change_entry(session, ended_at=1.0)


def write(session: str, name: str = "requirements.md", spec: str = "cart") -> None:
    spec_holders.on_write(session, f".kiro/specs/{spec}/{name}", "Write")


def owner(spec: str = "cart") -> dict | None:
    return routes.get_spec_owner(PROJECT, spec, Response())["owner"]


def holder(spec: str = "cart") -> str | None:
    found = owner(spec)
    return found["agent"] if found else None


def test_nobody_works_on_a_spec_at_first() -> None:
    assert owner() is None


@pytest.mark.parametrize("name", ["requirements.md", "spec.json", "qa/Q-01.yaml"])
def test_a_chat_that_writes_a_spec_works_on_it(name) -> None:
    write(chat(), name)
    assert owner() == {"agent": CHAT, "name": "題 1", "ended": False, "orchestrating": False}
    assert holder("basket") is None


def test_a_chat_in_the_main_folder_works_on_a_spec(project) -> None:
    chat(worktree=False)
    spec_holders.on_write(CHAT, str(project / ".kiro/specs/cart/requirements.md"), "Edit")
    assert holder() == CHAT


def test_a_chat_without_a_title_has_a_name() -> None:
    write(start_chat(PROJECT)["id"])
    assert owner()["name"] == "(無題)"


def test_an_orchestrating_chat_always_takes_over() -> None:
    write(chat())
    write(orchestrate(chat(OTHER)))
    assert (holder(), owner()["orchestrating"]) == (OTHER, True)


def test_an_ordinary_chat_does_not_take_over() -> None:
    write(orchestrate(chat()))
    write(chat(OTHER))
    assert holder() == CHAT


@pytest.mark.anyio
async def test_a_removed_chat_does_not_count() -> None:
    write(chat())
    await delete_session(CHAT)
    assert holder() is None
    write(chat(OTHER))
    assert holder() == OTHER


def test_an_ended_chat_is_marked_and_an_ordinary_chat_can_follow() -> None:
    write(chat())
    end(CHAT)
    assert (holder(), owner()["ended"]) == (CHAT, True)
    write(chat(OTHER))
    assert (holder(), owner()["ended"]) == (OTHER, False)


@pytest.mark.parametrize("path", ["README.md", ".kiro/specs/cart/sub/x.md", ""])
def test_other_files_do_nothing(path) -> None:
    spec_holders.on_write(chat(), path, "Write")
    assert holder() is None


def test_an_unknown_conversation_does_nothing() -> None:
    write(OTHER)
    assert holder() is None


def test_a_project_without_kiro_does_nothing() -> None:
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), PROJECT, "kiro", False)
    write(chat())
    assert holder() is None


RECORD = "spec-holders/alpha.json"


@pytest.mark.parametrize(
    "broken",
    [
        "{",
        "[]",
        '{"version": 1, "holders": [], "seen": {}}',
        '{"version": 1, "holders": {"cart": {"session": 3, "at": "x"}}, "seen": {}}',
        '{"version": 1, "holders": {"cart": "x"}, "seen": {}}',
        '{"version": 2, "holders": {}, "seen": {}}',
    ],
)
def test_a_broken_record_counts_as_empty(broken, caplog) -> None:
    path = store.STORE.parent / RECORD
    files.make_dir(path.parent)
    files.write_text_atomic(path, broken)
    assert holder() is None
    assert "alpha.json" in caplog.text
    write(chat())
    assert holder() == CHAT


def test_a_record_that_cannot_be_written_does_not_stop_the_conversation(caplog) -> None:
    files.write_text_atomic(store.STORE.parent / "spec-holders", "")
    write(chat())
    assert holder() is None
    assert "cart" in caplog.text


def test_a_record_that_cannot_be_read_is_not_overwritten(caplog) -> None:
    write(chat())
    path = store.STORE.parent / RECORD
    saved = path.with_name("away")
    files.rename(path, saved)
    files.make_symlink(path, Path(path.name))  # 自分を指すので、読もうとすると失敗する
    write(orchestrate(chat(OTHER)))
    assert "cart" in caplog.text
    files.remove(path)
    files.rename(saved, path)
    assert holder() == CHAT


def test_two_specs_are_recorded_side_by_side() -> None:
    write(chat())
    write(chat(OTHER), spec="basket")
    assert (holder(), holder("basket")) == (CHAT, OTHER)


def test_a_chat_of_another_project_does_not_count(isolated_workspace) -> None:
    files.make_dir(isolated_workspace / "beta")
    write(chat())
    change_entry(CHAT, project="beta")
    assert holder() is None


# --- 起動の道具でスペックの名前を付けた起動(restore-subsession-nesting 8.1) ---


async def spawned(parent: str, spec: str | None = "cart") -> str:
    """`parent` の会話から、設計者を起動する。子の会話の id を返す。"""
    toolset = handoff_tools.build(parent, FakePorts())
    given = {"agent": "kiro:designer", "job": "cart-job", "message": "頼みます"}
    reply = await call(toolset, "spawn_agent", **given, **({"spec": spec} if spec else {}))
    assert not failed(reply), text_of(reply)
    return children_of(parent)[-1].session_id


@pytest.mark.anyio
async def test_a_child_spawned_with_a_spec_works_on_it() -> None:
    child = await spawned(chat())
    assert holder() == child
    assert holder("basket") is None


@pytest.mark.anyio
async def test_a_child_spawned_without_a_spec_works_on_nothing() -> None:
    await spawned(chat(), spec=None)
    assert holder() is None


@pytest.mark.anyio
async def test_a_child_spawned_by_the_orchestrator_takes_over() -> None:
    write(chat(OTHER))
    child = await spawned(orchestrate(chat()))
    assert holder() == child


@pytest.mark.anyio
async def test_a_child_spawned_by_an_ordinary_chat_does_not_take_over() -> None:
    write(chat(OTHER))
    await spawned(chat())
    assert holder() == OTHER
