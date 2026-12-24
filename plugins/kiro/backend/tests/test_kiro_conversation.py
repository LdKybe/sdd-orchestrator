"""会話の QA とスペックと未回答の数の API。

GET /api/plugins/kiro/sessions/{id}/summary の受け口(conversation.get_summary)は、その会話が
進めているスペックと、その QA の記録の候補を、開く順に並べて返す。試験は受け口の関数を直に呼ぶ。
経路・状態コード・見出しは test_kiro_boundary_http_plugin.py が確かめる。
"""

import importlib
import os
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.responses import Response
from kiro_spec import files, guard, qa_yaml
from screen_project import opened_files
from test_kiro_api import QA_INTERVIEW, qa_question

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import chats, handoff_tools, plugin_host, store, write_watch
from tests.chat_helpers import change_entry, start_chat
from tests.handoff_helpers import FakePorts, call, children_of, failed, text_of
from tests.transcripts import Transcript

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")

conversation = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.conversation")
routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")


@pytest.fixture
def workspace(isolated_workspace):
    files.make_dir(isolated_workspace / "alpha")
    return isolated_workspace


def _put_qa(folder: Path, statuses: list[str]) -> None:
    files.make_dir(folder)
    interview = {**QA_INTERVIEW, "interview": folder.parent.name}
    files.write_text_atomic(folder / "interview.yaml", qa_yaml.dump(interview))
    for n, status in enumerate(statuses, start=1):
        qid = f"Q-{n:02d}"
        extra = {"conclusion": "決まった。"} if status in ("確定", "取り下げ") else {}
        if status in ("回答済", "確定"):
            extra["answer"] = {"selected": ["A"], "text": ""}
        question = qa_question(qid, status=status, interview=interview["interview"], **extra)
        files.write_text_atomic(folder / f"{qid}.yaml", qa_yaml.dump(question))


def _revision(folder: Path) -> int:
    return max(files.stat(p).mtime_ns for p in files.list_dir(folder))


def leading(*specs: str) -> dict:
    """スペックを書いた順に進めている会話。"""
    chat = start_chat("alpha")
    for spec in specs:
        write_watch.wrote(chat["id"], f".kiro/specs/{spec}/requirements.md", "Write")
    return chat


def summary(session_id: str):
    response = Response()
    body = conversation.get_summary(session_id, response)
    assert response.headers["cache-control"] == "no-store"
    return body


def empty(**changes) -> dict:
    """スペックも QA も無い会話の要約。"""
    nothing = {"qa": None, "qas": [], "specs": [], "unanswered": None}
    return {**nothing, "orchestrating": False, "worktree_agent": None, **changes}


def candidate(folder: Path, unanswered: int, agent: str | None) -> dict:
    name = folder.parent.name
    path = f".kiro/specs/{name}/qa"
    place = {"path": path, "folder": path, "revision": _revision(folder)}
    return {"name": name, "unanswered": unanswered, "own": True, "agent": agent, **place}


def at(folder: Path, seconds: int) -> Path:
    """QA の記録のファイルの更新時刻を、その秒にする。"""
    for path in files.list_dir(folder):
        files.set_mtime(path, seconds * 1_000_000_000)
    return folder


def names(body: dict) -> list[str]:
    return [qa["name"] for qa in body["qas"]]


def test_summary_returns_specs_qa_and_unanswered(workspace):
    a = leading("first", "demo", "no-qa")
    tree = Path(a["worktree"])
    first = tree / ".kiro/specs/first/qa"
    _put_qa(first, ["未回答"])
    at(first, 100)
    folder = tree / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答", "回答済", "未回答", "確定"])
    assert summary(a["id"]) == {
        "qa": {
            "path": ".kiro/specs/demo/qa",
            "folder": ".kiro/specs/demo/qa",
            "revision": _revision(folder),
        },
        "qas": [candidate(folder, 2, a["id"]), candidate(first, 1, a["id"])],
        "specs": ["first", "demo", "no-qa"],
        "unanswered": 2,
        "orchestrating": False,
        "worktree_agent": a["id"],
    }


def test_an_older_spec_with_an_unanswered_question_comes_first(workspace):
    a = leading("old", "new")
    specs_dir = Path(a["worktree"]) / ".kiro/specs"
    _put_qa(specs_dir / "old/qa", ["未回答"])
    _put_qa(specs_dir / "new/qa", ["確定"])
    at(specs_dir / "old/qa", 100)
    at(specs_dir / "new/qa", 200)
    body = summary(a["id"])
    assert names(body) == ["old", "new"]
    assert (body["qa"]["path"], body["unanswered"]) == (".kiro/specs/old/qa", 1)


@pytest.mark.parametrize("where", ["main", "worktree"])
def test_the_qa_of_an_archived_spec_is_not_a_candidate(workspace, where):
    a = leading("demo", "done")
    tree = Path(a["worktree"])
    _put_qa(tree / ".kiro/specs/done/qa", ["未回答"])
    _put_qa(tree / ".kiro/specs/demo/qa", ["確定"])
    folder = (workspace / "alpha" if where == "main" else tree) / ".kiro/specs/done"
    files.make_dir(folder)
    files.write_text_atomic(folder / "requirements.md", "# 要件\n")
    files.write_text_atomic(folder / "spec.json", '{"archived_at": "2026-12-22T00:00:00Z"}')
    body = summary(a["id"])
    assert names(body) == ["demo"]
    assert body["specs"] == ["demo", "done"]


def test_the_revision_changes_when_a_file_changes(workspace):
    a = leading("demo")
    folder = Path(a["worktree"]) / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    before = summary(a["id"])["qa"]["revision"]
    at(folder, 4_000_000_000)
    assert summary(a["id"])["qa"]["revision"] == 4_000_000_000 * 10**9 != before


@pytest.mark.parametrize("worktree", [True, False])
def test_summary_of_an_orchestrating_chat(workspace, worktree):
    session = "00000000-0000-4000-8000-000000000001"
    chats.begin(session, "alpha", worktree=worktree)
    tree = chats.get(session, store.STORAGE).worktree
    folder = Path(tree or workspace / "alpha") / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    assert summary(session) == empty(worktree_agent=session if worktree else None)
    marks = guard.marks_dir(os.environ)
    files.make_dir(marks)
    files.write_atomic(marks / session, b"")
    write_watch.wrote(session, ".kiro/specs/demo/qa/Q-01.yaml", "Write")
    # 本体のフォルダで動く会話のスペックは、指定なしで開く
    found = candidate(folder, 1, session if worktree else None)
    assert summary(session) == {
        "qa": {key: found[key] for key in ("path", "folder", "revision")},
        "qas": [found],
        "specs": ["demo"],
        "unanswered": 1,
        "orchestrating": True,
        "worktree_agent": session if worktree else None,
    }
    # 要約の folder で、会話の QA の口がそのまま読める
    record = routes.get_qa(session, found["folder"])
    assert [question["id"] for question in record["questions"]] == ["Q-01"]


def test_a_spec_of_another_chat_is_not_shown(workspace):
    leading("demo")
    other = start_chat("alpha")
    assert summary(other["id"]) == empty(worktree_agent=other["id"])


def test_qa_folder_pointing_outside_is_not_shown(workspace, mem_dir):
    # 作業フォルダの外を指す QA の記録のフォルダは読まない(スペックは出す)
    a = leading("demo")
    outside = mem_dir / "outside"
    _put_qa(outside, ["未回答"])
    spec = Path(a["worktree"]) / ".kiro/specs/demo"
    files.make_dir(spec)
    files.make_symlink(spec / "qa", outside)
    assert summary(a["id"]) == empty(specs=["demo"], worktree_agent=a["id"])


@pytest.mark.parametrize("worktree", [True, False])
def test_summary_qa_folder_reads_and_writes_the_record_through_the_session_qa(worktree, workspace):
    # 要約の qa.folder を会話の QA の口にそのまま渡すと、同じ記録を読み書きできる
    session = "00000000-0000-4000-8000-000000000001"
    chats.begin(session, "alpha", worktree=worktree)
    base = Path(chats.get(session).worktree) if worktree else workspace / "alpha"
    folder = base / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    write_watch.wrote(session, ".kiro/specs/demo/qa/Q-01.yaml", "Write")
    body = summary(session)
    assert body["qa"] is not None and body["unanswered"] == 1
    record = routes.get_qa(session, body["qa"]["folder"])
    rev = next(q["rev"] for q in record["questions"] if q["id"] == "Q-01")
    answer = routes.QaAnswer(answer="往復", selected=["A"], base_rev=rev, path=body["qa"]["folder"])
    routes.put_qa_answer(session, "Q-01", answer)
    assert "往復" in files.read_text(folder / "Q-01.yaml")
    assert summary(session)["unanswered"] == 0


def test_summary_of_a_removed_worktree_does_not_point_at_the_main_record(workspace):
    # ワークツリーが片づいた会話は、会話の QA の口と同じく記録どおりの道筋を見る。本体に同じ名前の
    # 記録があっても、それを会話の QA の記録として出さない(QA の画面の読み書きが 404 になるため)
    a = leading("demo")
    _put_qa(Path(a["worktree"]) / ".kiro/specs/demo/qa", ["未回答"])
    _put_qa(workspace / "alpha/.kiro/specs/demo/qa", ["未回答", "未回答"])
    files.remove_tree(a["worktree"])
    body = summary(a["id"])
    assert body == empty(specs=["demo"])


def test_summary_of_a_removed_project_has_no_qa(workspace):
    a = leading("demo")
    _put_qa(Path(a["worktree"]) / ".kiro/specs/demo/qa", ["未回答"])
    assert names(summary(a["id"])) == ["demo"]
    files.remove_tree(workspace / "alpha")
    body = summary(a["id"])
    assert (body["qa"], body["qas"], body["unanswered"]) == (None, [], None)


def test_the_store_is_not_read_again_while_it_is_unchanged(workspace):
    # 保存データは大きく、会話の画面は、スペックと QA のボタンの情報を出来事のたびに取り直す。
    # 変わるまで読み直さない
    a = leading("first", "second", "third")
    summary(a["id"])
    with opened_files() as opened:
        assert summary(a["id"])["specs"] == ["first", "second", "third"]
    assert str(store.STORE) not in opened


def test_a_failed_read_of_the_store_is_not_kept(workspace):
    # 読めなかったことを覚えると、保存データが次に変わるまで会話が消えて見える
    a = leading("demo")
    summary(a["id"])
    files.set_mtime(store.STORE, 1)  # 前に読んだ中身と違う印にする
    mode = files.stat(store.STORE).mode
    files.chmod(store.STORE, 0)
    with pytest.raises(PermissionError):
        summary(a["id"])
    files.chmod(store.STORE, mode)
    assert summary(a["id"])["specs"] == ["demo"]


def test_an_ended_chat_opens_specs_in_the_project(workspace):
    # 終了した会話の作業用フォルダは片づくので、スペックは本体のフォルダで開く
    a = leading("demo")
    assert summary(a["id"])["worktree_agent"] == a["id"]
    change_entry(a["id"], ended_at=1.0)
    body = summary(a["id"])
    assert (body["specs"], body["worktree_agent"]) == (["demo"], None)


def test_the_qa_of_an_ended_chat_points_at_its_remaining_worktree(workspace):
    # 記録は残っている作業用フォルダの物なので、その会話の id で開く
    a = leading("demo")
    folder = Path(a["worktree"]) / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    change_entry(a["id"], ended_at=1.0)
    assert summary(a["id"])["qas"] == [candidate(folder, 1, a["id"])]


def test_summary_of_a_conversation_outside_the_app_is_empty(monkeypatch, mem_dir):
    t = Transcript(monkeypatch, mem_dir)
    t.user("こんにちは")
    assert summary(t.sid) == empty()


def test_missing_conversation_is_404_and_bad_id_is_422(workspace):
    missing = "00000000-0000-4000-8000-000000000999"
    with pytest.raises(HTTPException) as gone:
        conversation.get_summary(missing, Response())
    assert gone.value.status_code == 404
    assert gone.value.headers == {"Cache-Control": "no-store"}
    with pytest.raises(HTTPException) as bad:
        conversation.get_summary("not-a-uuid", Response())
    assert bad.value.status_code == 422


# --- 同じ仕事の会話と、上の会話にもスペックを出す(restore-subsession-nesting 8.2) ---


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def spawn(parent: str, agent: str, spec: str | None = None) -> chats.Chat:
    toolset = handoff_tools.build(parent, FakePorts())
    given = {"agent": f"kiro:{agent}", "job": "feat", "message": "頼みます"}
    reply = await call(toolset, "spawn_agent", **given, **({"spec": spec} if spec else {}))
    assert not failed(reply), text_of(reply)
    return children_of(parent)[-1]


@pytest.mark.anyio
async def test_the_spec_shows_in_the_conversations_of_the_same_job_and_above(workspace):
    top = start_chat("alpha")
    unrelated = start_chat("alpha")
    designer = await spawn(top["id"], "designer", spec="demo")
    implementer = await spawn(top["id"], "implementer")
    below = await spawn(designer.session_id, "validator")
    folder = Path(designer.worktree) / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    for chat in (designer, implementer, below):
        body = summary(chat.session_id)
        assert (body["specs"], names(body), body["unanswered"]) == (["demo"], ["demo"], 1)
    assert summary(top["id"])["specs"] == ["demo"]
    assert summary(unrelated["id"]) == empty(worktree_agent=unrelated["id"])


def answer_through(session_id: str, folder: str, text: str):
    """会話の QA の口から Q-01 に回答する。"""
    record = routes.get_qa(session_id, folder)
    rev = next(q["rev"] for q in record["questions"] if q["id"] == "Q-01")
    answer = routes.QaAnswer(answer=text, selected=["A"], base_rev=rev, path=folder)
    return routes.put_qa_answer(session_id, "Q-01", answer)


@pytest.mark.anyio
async def test_the_conversation_above_reads_and_answers_the_record_of_the_leading_one(workspace):
    # 上の会話の作業フォルダは別。QA の記録は、進めている会話の作業フォルダの物を読み書きする
    top = start_chat("alpha")
    designer = await spawn(top["id"], "designer", spec="demo")
    assert top["worktree"] != designer.worktree
    folder = Path(designer.worktree) / ".kiro/specs/demo/qa"
    _put_qa(folder, ["未回答"])
    body = summary(top["id"])
    assert (names(body), body["unanswered"]) == (["demo"], 1)
    # どの会話から見ても、QA は進めている会話の id で開く
    same_job = await spawn(top["id"], "implementer")
    for session in (top["id"], designer.session_id, same_job.session_id):
        assert summary(session)["qas"] == [candidate(folder, 1, designer.session_id)]
    found = candidate(folder, 1, designer.session_id)
    assert body["qa"] == {key: found[key] for key in ("path", "folder", "revision")}
    answer_through(top["id"], body["qa"]["folder"], "上から")
    assert "上から" in files.read_text(folder / "Q-01.yaml")
    assert not files.exists(Path(top["worktree"]) / ".kiro/specs/demo/qa")
    assert summary(top["id"])["unanswered"] == summary(designer.session_id)["unanswered"] == 0


@pytest.mark.anyio
async def test_a_spec_that_is_not_shown_stays_in_the_own_folder_of_the_conversation(workspace):
    # 関係のない会話と、ほかのプロジェクトへ移った会話のフォルダには届かない
    top = start_chat("alpha")
    unrelated = start_chat("alpha")
    designer = await spawn(top["id"], "designer", spec="demo")
    _put_qa(Path(designer.worktree) / ".kiro/specs/demo/qa", ["未回答"])
    path = ".kiro/specs/demo/qa"
    with pytest.raises(HTTPException) as refused:
        routes.get_qa(unrelated["id"], path)
    assert refused.value.status_code == 404
    own = Path(unrelated["worktree"]) / path
    _put_qa(own, ["未回答"])
    answer_through(unrelated["id"], path, "自分の所")
    assert "自分の所" in files.read_text(own / "Q-01.yaml")
    files.make_dir(workspace / "beta")
    change_entry(designer.session_id, project="beta")
    assert summary(top["id"])["qas"] == []
    with pytest.raises(HTTPException) as refused:
        routes.get_qa(top["id"], path)
    assert refused.value.status_code == 404
