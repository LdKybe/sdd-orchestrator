"""本体に件数を渡す関数 sidebar_counts。

本体と同じく、読み込んだプラグインのモジュールから名前で取り出して呼ぶ。スペックは一時の作業場に書き、
会話の作業用フォルダの作り・消しと、`uv` の起動は、偽物が受け持つ。
"""

from __future__ import annotations

import importlib
import subprocess
from pathlib import Path

import pytest
from kiro_spec.screens import ScreenService
from kiro_spec.yaml_packages import PackagesUnavailable
from screen_project import APPROVED, Folder, now, spec_json
from yaml_environment import without_ruamel

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, write_watch
from tests.chat_helpers import start_chat

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")

KIRO = f"{plugin_host.MODULE_PREFIX}.kiro"
sidebar_counts = importlib.import_module(KIRO).sidebar_counts
web_host = importlib.import_module(f"{KIRO}.web_host")
PROJECT = "alpha"
CHAT = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def main(isolated_workspace: Path) -> Folder:
    return Folder(isolated_workspace / PROJECT)


def test_both_counts_are_given_under_the_ids_of_the_sidebar_items(main) -> None:
    main.spec("cart")
    main.spec("shipping")
    main.question("shipping", 1)
    main.spec("search", approvals=APPROVED)
    main.question("search", 1)
    main.question("search", 2)
    main.question("search", 3, "確定")
    assert sidebar_counts(PROJECT) == {"specs": 2, "qa": 3}


def test_zero_is_given_when_nothing_waits(main) -> None:
    assert sidebar_counts(PROJECT) == {"specs": 0, "qa": 0}
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1, "確定")
    assert sidebar_counts(PROJECT) == {"specs": 0, "qa": 0}


def test_a_spec_in_progress_is_counted_once_in_the_folder_of_its_chat(main) -> None:
    chat = start_chat(PROJECT, title="カートを作る", session_id=CHAT)
    write_watch.wrote(CHAT, ".kiro/specs/cart/spec.json", "Write")
    tree = Folder(Path(chat["worktree"]))
    main.spec("cart", approvals=APPROVED)
    main.question("cart", 1)
    tree.spec("cart")
    for number in (1, 2):
        tree.question("cart", number)
    assert sidebar_counts(PROJECT) == {"specs": 1, "qa": 2}
    # 元のフォルダも承認待ちになっても、同じ名前のスペックは 1 つと数える
    main.spec("cart")
    assert sidebar_counts(PROJECT) == {"specs": 1, "qa": 2}


def test_the_next_call_gives_the_counts_after_each_change(main) -> None:
    service = ScreenService(web_host.WebHost(), now)
    for name in ("cart", "shipping"):
        main.spec(name, at=100)
    for number in (1, 2):
        main.question("cart", number, at=100)
    assert sidebar_counts(PROJECT) == {"specs": 2, "qa": 2}

    service.approve(PROJECT, "cart", service.spec_detail(PROJECT, "cart")["requirements_rev"])
    assert sidebar_counts(PROJECT) == {"specs": 1, "qa": 2}

    asked = service.qa_record(PROJECT, "cart")["questions"][0]
    answer = {"text": "", "selected": ["A"], "base_rev": asked["rev"]}
    service.save_answer(PROJECT, "cart", asked["id"], answer)
    assert sidebar_counts(PROJECT) == {"specs": 1, "qa": 1}

    # 画面を通さない書き換え
    main.write("shipping", "spec.json", spec_json(approvals=APPROVED), at=200)
    assert sidebar_counts(PROJECT) == {"specs": 0, "qa": 1}
    main.question("cart", 2, "確定", at=200)
    main.question("shipping", 1, at=200)
    main.question("shipping", 2, at=200)
    assert sidebar_counts(PROJECT) == {"specs": 0, "qa": 2}


@pytest.mark.parametrize("name", ["nope", "../alpha"])
def test_a_missing_project_has_no_counts(main, name) -> None:
    main.spec("cart")
    assert sidebar_counts(name) is None


class Offline:
    """偽物の `subprocess.Popen`。ネットワークが無く、インストールに失敗した `uv`。"""

    returncode = 1

    def __init__(self, command, **options) -> None: ...

    def __enter__(self) -> Offline:
        return self

    def __exit__(self, *exc: object) -> None: ...

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        return "", "offline"


def test_a_project_that_cannot_be_counted_is_an_error(main, monkeypatch) -> None:
    main.spec("cart")
    main.question("cart", 1)
    monkeypatch.setattr(subprocess, "Popen", Offline)
    with without_ruamel(), pytest.raises(PackagesUnavailable, match="offline"):
        sidebar_counts(PROJECT)
    # 覚えずに、次の呼び出しで数え直す
    assert sidebar_counts(PROJECT) == {"specs": 1, "qa": 1}
