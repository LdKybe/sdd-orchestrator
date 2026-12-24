"""kiro のプラグインの HTTP の口: ルーターの起動の処理(lifespan)と、会話の要約の口の形。

振る舞いは受け口の関数を直に呼ぶ試験(test_kiro_retire.py・test_kiro_conversation.py)が確かめる。
ここは、起動の処理が本体の起動のあとに走ること・失敗しても起動を止めないことと、経路・状態コード・
見出し・応答の形だけを確かめる。作業場は試験ごとの一時フォルダ(isolated_workspace)。
"""

from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from kiro_spec import qa_yaml
from test_kiro_api import qa_question

from app import plugin_host, plugin_install_store, store, write_watch
from app.main import app
from tests.chat_helpers import start_chat

pytestmark = [pytest.mark.boundary, pytest.mark.usefixtures("fake_git")]

PLUGINS = Path(__file__).resolve().parents[3]  # app/plugins

client = TestClient(app)


@pytest.fixture
def workspace(isolated_workspace, monkeypatch):
    monkeypatch.setenv("PLUGINS_DIR", str(PLUGINS))
    (isolated_workspace / "alpha").mkdir()
    return isolated_workspace


def test_the_router_lifespan_runs_after_the_app_startup(workspace):
    registry = plugin_host.load(PLUGINS)
    left = store.STORE.with_name("kiro-adopted.json")  # 前の版の印。起動の処理が片づける
    left.parent.mkdir(parents=True, exist_ok=True)
    left.write_text("{}", encoding="utf-8")
    seen = []

    @asynccontextmanager
    async def startup(_):
        # 本体の起動の処理の時点では、まだ片づけていない
        seen.append(left.exists())
        yield

    started = FastAPI(lifespan=startup)
    plugin_host.install_routes(started, registry)
    with TestClient(started):
        seen.append(left.exists())
    assert seen == [True, False]


def test_the_lifespan_does_not_stop_the_startup(workspace, caplog):
    registry = plugin_host.load(PLUGINS)
    # 入れた物の記録を読めないので、写しの片づけが失敗する
    plugin_install_store.PATH.parent.mkdir(parents=True, exist_ok=True)
    plugin_install_store.PATH.write_text("{", "utf-8")
    started = FastAPI()
    plugin_host.install_routes(started, registry)
    with TestClient(started) as running:
        # 起動が止まらず、API が答える
        assert running.get("/api/plugins/kiro/projects/alpha/specs").status_code == 200
    assert "kiro の古い写しを片づけられませんでした" in caplog.text


def test_summary_answers_json_without_cache(workspace):
    chat = start_chat("alpha")
    folder = Path(chat["worktree"]) / ".kiro/specs/demo/qa"
    folder.mkdir(parents=True)
    question = folder / "Q-01.yaml"
    question.write_text(qa_yaml.dump(qa_question()), encoding="utf-8")
    write_watch.wrote(chat["id"], ".kiro/specs/demo/qa/Q-01.yaml", "Write")

    res = client.get(f"/api/plugins/kiro/sessions/{chat['id']}/summary")

    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    path = ".kiro/specs/demo/qa"
    qa = {"path": path, "folder": path, "revision": question.stat().st_mtime_ns}
    assert res.json() == {
        "qa": qa,
        "qas": [{**qa, "name": "demo", "unanswered": 1, "own": True, "agent": chat["id"]}],
        "specs": ["demo"],
        "unanswered": 1,
        "orchestrating": False,
        "worktree_agent": chat["id"],
    }


def test_summary_of_a_missing_conversation_is_404_and_a_bad_id_is_422(workspace):
    missing = client.get("/api/plugins/kiro/sessions/00000000-0000-4000-8000-000000000999/summary")
    assert missing.status_code == 404
    assert missing.headers["cache-control"] == "no-store"
    assert client.get("/api/plugins/kiro/sessions/not-a-uuid/summary").status_code == 422
