"""owner_migration: 仕事の記録にあるスペックの担当を、進めている会話の記録に合わせる。仕事の記録は
消さない(本体の受け渡しの道具が読み書きを続ける。restore-subsession-nesting 7.1・7.2)。

仕事の記録は、前の版が書いた形の行をファイルに置いて用意する。移した結果は、スペックを進めている
会話の口(/owner)で読む。
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest
from fastapi import Response
from kiro_spec import files

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, store, write_watch
from tests.chat_helpers import change_entry, start_chat

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")

owner_migration = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.owner_migration")
routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")
SPECS = ("cart", "shop", "quiet")


@pytest.fixture(autouse=True)
def workspace(isolated_workspace: Path) -> Path:
    for project in ("alpha", "beta"):
        for spec in SPECS:
            folder = isolated_workspace / project / ".kiro/specs" / spec
            files.make_dir(folder)
            files.write_text_atomic(folder / "requirements.md", "# 要件\n")
    return isolated_workspace


def work() -> Path:
    return store.STORE.with_name("work")


def own(session: str, spec: str, at: str, seq: int = 1) -> dict:
    """前の版が書いた、担当の出来事。"""
    return {
        "v": 1,
        "seq": seq,
        "at": at,
        "kind": "own",
        "sender": {"type": "system", "id": None, "role": None},
        "agent": {"type": "agent", "id": session, "role": "設計者"},
        "spec": spec,
        "source": "spawn",
    }


def put(project: str, job: str, *lines: dict | str) -> None:
    path = work() / project / f"{job}.jsonl"
    files.make_dir(path.parent)
    texts = [line if isinstance(line, str) else json.dumps(line) for line in lines]
    files.write_text_atomic(path, "".join(f"{text}\n" for text in texts))


def chat(project: str = "alpha") -> str:
    return start_chat(project)["id"]


def writes(session: str, spec: str) -> None:
    write_watch.wrote(session, f".kiro/specs/{spec}/spec.json", "Write")


def kept() -> dict[str, str]:
    """仕事の記録のファイルと中身。"""
    found = [path for path in files.walk(work()) if files.is_file(path)]
    return {str(path.relative_to(work())): files.read_text(path) for path in found}


def holders(project: str = "alpha") -> list[str | None]:
    owners = [routes.get_spec_owner(project, spec, Response())["owner"] for spec in SPECS]
    return [owner["agent"] if owner else None for owner in owners]


def at(minute: int) -> str:
    """fake_clock の始まりを 0 分とした時刻。"""
    return f"2026-01-01T00:{minute:02d}:00.000Z"


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_both_records_become_one(fake_clock) -> None:
    fake_clock.sleep_blocking(600)
    older, newer, writer = chat(), chat(), chat()
    writes(writer, "cart")
    writes(writer, "shop")
    put("alpha", "job-b", own(older, "cart", at(20)), own(older, "quiet", at(5), 2))
    put("alpha", "job-a", own(newer, "cart", at(30)), own(newer, "shop", at(5), 2))
    before = kept()
    owner_migration.run()
    # cart は最後の担当が新しく、shop は書いた会話の方が新しい。quiet は担当だけ
    assert holders() == [newer, writer, older]
    assert sorted(before) == ["alpha/job-a.jsonl", "alpha/job-b.jsonl"]
    assert kept() == before


def test_the_last_of_the_same_time_is_by_job_and_number() -> None:
    first, second, third = chat(), chat(), chat()
    put("alpha", "job-a", own(second, "cart", at(1), 9), own(first, "shop", at(1), 1))
    put(
        "alpha",
        "job-b",
        own(third, "shop", at(1), 3),
        own(second, "shop", at(1), 2),
        own(third, "cart", at(1), 1),
    )
    owner_migration.run()
    assert holders() == [third, third, None]


def test_an_ended_owner_gives_way_to_a_living_chat() -> None:
    owner, writer = chat(), chat()
    writes(writer, "cart")
    put("alpha", "job", own(owner, "cart", "2999-01-01T00:00:00.000Z"), own(owner, "shop", at(1)))
    change_entry(owner, ended_at=1.0)
    owner_migration.run()
    assert holders() == [writer, owner, None]


def test_lines_that_cannot_be_read_are_skipped() -> None:
    session = chat()
    good = own(session, "cart", at(1))
    put(
        "alpha",
        "job",
        good,
        "{",
        "[]",
        "",
        {**good, "kind": "report", "agent": None},
        {**good, "agent": "x"},
        {**good, "agent": {"id": 3}},
        {**good, "spec": 3},
        {**good, "seq": "x"},
        {**good, "at": "昨日"},
        {**good, "at": None},
        {**good, "at": "2030-01-01T00:00:00"},
        {**good, "spec": "shop", "agent": {"id": "消えた会話"}},
    )
    files.write_text_atomic(work() / "alpha/job.lock", "")
    before = kept()
    owner_migration.run()
    assert holders() == [session, None, None]
    assert kept() == before


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_a_project_that_failed_is_tried_again(caplog) -> None:
    one, two = chat("alpha"), chat("beta")
    put("alpha", "job", own(one, "cart", at(1)))
    put("beta", "job", own(two, "cart", at(1)))
    record = store.STORE.with_name("spec-holders") / "alpha.json"
    files.make_dir(record.parent)
    files.make_symlink(record, record.name)  # 自分を指すので、読もうとすると失敗する
    owner_migration.run()
    assert "alpha" in caplog.text
    assert holders("beta") == [two, None, None]
    files.remove(record)
    owner_migration.run()
    assert holders("alpha") == [one, None, None]
    assert sorted(folder.name for folder in files.list_dir(work())) == ["alpha", "beta"]


def test_the_record_of_a_removed_project_is_left_unread(caplog) -> None:
    put("gone", "job", "{")
    owner_migration.run()
    assert kept() == {"gone/job.jsonl": "{\n"}
    assert not files.exists(store.STORE.with_name("spec-holders") / "gone.json")
    assert caplog.text == ""


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_moving_again_changes_nothing(fake_clock) -> None:
    # 起動のたびに走る。古い担当の出来事は、あとから進め始めた会話を上書きしない
    owner, later = chat(), chat()
    put("alpha", "job", own(owner, "cart", at(1)), own(owner, "shop", at(1), 2))
    owner_migration.run()
    record = files.read_text(store.STORE.with_name("spec-holders") / "alpha.json")
    owner_migration.run()
    assert files.read_text(store.STORE.with_name("spec-holders") / "alpha.json") == record
    fake_clock.sleep_blocking(600)
    change_entry(owner, ended_at=1.0)
    writes(later, "cart")
    assert holders() == [later, owner, None]
    owner_migration.run()
    assert holders() == [later, owner, None]


def test_nothing_happens_without_a_record() -> None:
    owner_migration.run()
    assert holders() == [None, None, None]
    assert not files.exists(work())


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_nothing_is_moved_while_the_workspace_cannot_be_read(workspace, caplog) -> None:
    owner = chat()
    put("alpha", "job", own(owner, "cart", at(1)))
    files.chmod(workspace, 0)
    try:
        owner_migration.run()
    finally:
        files.chmod(workspace, 0o700)
    assert "work" in caplog.text
    assert holders() == [None, None, None]
    owner_migration.run()
    assert holders() == [owner, None, None]


def test_a_record_that_cannot_be_listed_does_not_stop_the_start(caplog) -> None:
    files.write_text_atomic(work(), "")
    owner_migration.run()
    assert "work" in caplog.text
