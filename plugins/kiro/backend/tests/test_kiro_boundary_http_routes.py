"""kiro の API の HTTP の口(/api/plugins/kiro の下。routes.py のルーター)。

経路・引数の読み取り(`{spec:path}` と符号にした `/`、`?agent=`、質問の番号の形、本文の型)・
状態コード・応答の形(戻り値の型による絞り込み)・キャッシュの見出しだけを、少数で確かめる。
振る舞いは test_kiro_api.py・test_kiro_worktree_api.py・test_kiro_lean_setting.py が受け口の関数で
確かめる。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from kiro_spec import qa_yaml
from test_kiro_api import QA_INTERVIEW, QA_PATH, QA_QUESTION_KEYS, SID, qa_question
from yaml_environment import install, without_ruamel

from app import sessions, write_watch
from app.main import app
from tests.chat_helpers import start_chat

pytestmark = [pytest.mark.boundary, pytest.mark.usefixtures("fake_git")]

client = TestClient(app)
BASE = "/api/plugins/kiro"


@pytest.fixture
def workspace(isolated_workspace):
    """alpha に QA の記録とスペック demo を置く。会話 SID は alpha で動く。"""
    root = isolated_workspace
    for name in ("alpha", "beta"):
        (root / name).mkdir()
    qa = root / "alpha" / QA_PATH
    qa.mkdir(parents=True)
    (qa / "interview.yaml").write_text(qa_yaml.dump(QA_INTERVIEW), encoding="utf-8")
    (qa / "Q-01.yaml").write_text(qa_yaml.dump(qa_question()), encoding="utf-8")
    (qa.parent / "spec.json").write_text('{"phase": "initialized"}', encoding="utf-8")
    (qa.parent / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    (root / "alpha" / "secret.md").write_text("secret", encoding="utf-8")
    sessions.remember(SID, "alpha")
    return root


def test_session_qa_reads_the_query_and_answers_the_record(workspace):
    res = client.get(f"{BASE}/sessions/{SID}/qa?path={quote(QA_PATH, safe='')}")

    assert res.status_code == 200
    doc = res.json()
    assert set(doc) == {"path", "interview", "interview_problems", "questions"}
    assert set(doc["questions"][0]) == QA_QUESTION_KEYS


def test_answer_reads_the_body_and_conflict_is_409_json(workspace):
    url = f"{BASE}/sessions/{SID}/qa/answers/Q-01"
    first = client.put(url, json={"path": QA_PATH, "answer": "先", "base_rev": "1"})
    assert first.status_code == 200
    assert first.json()["answer"] == "先"

    stale = client.put(url, json={"path": QA_PATH, "answer": "後", "base_rev": "1"})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "conflict"
    assert stale.json()["current"]["rev"] == "2"


@pytest.mark.parametrize(
    "url",
    [
        # 質問の番号の形が違う
        f"{BASE}/sessions/{SID}/qa/answers/x",
        f"{BASE}/projects/alpha/specs/demo/qa/answers/x",
    ],
)
def test_malformed_question_id_is_422(workspace, url):
    body = {"path": QA_PATH, "answer": "x", "base_rev": "1"}
    assert client.put(url, json=body).status_code == 422


def test_too_long_answer_is_422(workspace):
    body = {"answer": "あ" * 20_001, "base_rev": "1"}
    res = client.put(f"{BASE}/projects/alpha/specs/demo/qa/answers/Q-01", json=body)
    assert res.status_code == 422


@pytest.mark.parametrize("spec", ["..%2Fdemo", "demo%2F..%2Fdemo", "%2E%2E"])
def test_encoded_slash_in_spec_name_reaches_the_same_qa_404(workspace, spec):
    # `{spec:path}` なので、経路の 404(「Not Found」)にならず、名前の検証の 404 になる
    res = client.get(f"{BASE}/projects/alpha/specs/{spec}/qa")
    assert res.status_code == 404
    assert res.json() == {"detail": "QA file not found"}
    assert res.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "path",
    [
        "/projects/alpha/specs/demo/documents/..%2F..%2F..%2Fsecret.md",
        "/projects/alpha/steering/..%2F..%2Fsecret.md",
        "/projects/alpha/specs/%2E%2E/documents/secret.md",
        "/projects/alpha/specs/demo/documents/qa%2Finterview.yaml",
    ],
)
def test_encoded_slash_in_document_names_reaches_the_same_404(workspace, path):
    res = client.get(f"{BASE}{path}")
    assert res.status_code == 404
    assert res.json() == {"detail": "Not found"}
    assert res.headers["cache-control"] == "no-store"


def test_spec_list_and_detail_keep_the_typed_fields_without_cache(workspace):
    # 経路は戻り値の型で応答を絞るので、型に欄が無いと応答から消える
    listed = client.get(f"{BASE}/projects/alpha/specs")
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    [demo] = listed.json()["specs"]
    assert "change_size" in demo and "work" in demo
    detail = client.get(f"{BASE}/projects/alpha/specs/demo")
    assert "change_size" in detail.json() and "documents" in detail.json()
    assert detail.headers["cache-control"] == "no-store"


def test_agent_query_reads_the_agent_worktree(workspace):
    a = start_chat("alpha", title="カートを作る")
    spec = Path(a["worktree"]) / ".kiro" / "specs" / "tree-only"
    spec.mkdir(parents=True)
    (spec / "spec.json").write_text('{"phase": "initialized"}', encoding="utf-8")

    res = client.get(f"{BASE}/projects/alpha/specs?agent={a['id']}")

    assert res.status_code == 200
    assert [s["name"] for s in res.json()["specs"]] == ["tree-only"]
    owner = client.get(f"{BASE}/projects/alpha/specs/tree-only/owner?agent={a['id']}")
    assert owner.status_code == 200
    assert owner.json() == {"owner": None}

    write_watch.wrote(a["id"], ".kiro/specs/tree-only/spec.json", "Write")
    rows = client.get(f"{BASE}/projects/alpha/specs").json()["specs"]
    works = {row["name"]: row["work"] for row in rows}
    assert works["tree-only"] == {"session": a["id"], "title": "カートを作る", "worktree": True}
    owner = client.get(f"{BASE}/projects/alpha/specs/tree-only/owner?agent={a['id']}")
    assert owner.json() == {
        "owner": {
            "agent": a["id"],
            "name": "カートを作る",
            "ended": False,
            "orchestrating": False,
        }
    }


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("impl-flow", {"review": "major", "extra": "x"}),
        ("impl-flow", {}),
        ("lean-setting", {"enabled": "false"}),
        ("lean-setting", {"enabled": False, "extra": "x"}),
    ],
)
def test_settings_body_is_read_strictly(workspace, path, body):
    assert client.put(f"{BASE}/projects/alpha/{path}", json=body).status_code == 422


def test_settings_answer_without_cache(workspace):
    for path in ("impl-flow", "lean-setting"):
        res = client.get(f"{BASE}/projects/alpha/{path}")
        assert res.status_code == 200, path
        assert res.headers["cache-control"] == "no-store"
    saved = client.put(f"{BASE}/projects/alpha/impl-flow", json={"review": "task"})
    assert (saved.status_code, saved.json()["review"]["value"]) == (200, "task")
    assert saved.headers["cache-control"] == "no-store"
    saved = client.put(f"{BASE}/projects/alpha/lean-setting", json={"enabled": False})
    assert (saved.status_code, saved.json()["enabled"]["value"]) == (200, False)


def test_spec_sessions_endpoint_is_gone(workspace):
    res = client.get(f"{BASE}/projects/alpha/specs/demo/sessions")
    assert res.status_code == 404 and res.json() != {"detail": "Not found"}


# --- 本体の道筋は答えない(kiro の API は /api/plugins/kiro の下だけ) ----------

CORE_PATHS = [
    ("GET", f"/api/sessions/{SID}/qa?path={quote(QA_PATH, safe='')}"),
    ("PUT", f"/api/sessions/{SID}/qa/answers/Q-01"),
    ("GET", "/api/projects/alpha/specs"),
    ("GET", "/api/projects/alpha/specs/demo"),
    ("GET", "/api/projects/alpha/specs/demo/documents/tasks.md"),
    ("GET", "/api/projects/alpha/specs/demo/sessions"),
    ("GET", "/api/projects/alpha/specs/demo/qa"),
    ("PUT", "/api/projects/alpha/specs/demo/qa/answers/Q-01"),
    ("GET", "/api/projects/alpha/steering"),
    ("GET", "/api/projects/alpha/steering/product.md"),
    ("GET", "/api/projects/alpha/impl-flow"),
    ("PUT", "/api/projects/alpha/impl-flow"),
]


@pytest.mark.parametrize(("method", "path"), CORE_PATHS)
def test_the_core_paths_do_not_answer(workspace, method, path):
    body = {"path": QA_PATH, "answer": "x", "base_rev": "r"} if "answers" in path else None
    if path.endswith("impl-flow") and method == "PUT":
        body = {"review": "task"}
    res = client.request(method, path, json=body)
    # 経路が無いときの 404(FastAPI の「Not Found」)か、GET しか無い道の 405
    assert res.status_code in (404, 405)
    if res.status_code == 404:
        assert res.json() == {"detail": "Not Found"}


def test_the_plugin_paths_answer(workspace):
    for path in ("specs", "steering", "impl-flow", "lean-setting"):
        assert client.get(f"{BASE}/projects/alpha/{path}").status_code == 200, path


def test_screen_writes_answer_over_http(workspace):
    # 承認・修正の依頼・アーカイブ・QA の一覧の口が、本文を読み、待ちの付いた詳細と理由を返す
    base = f"{BASE}/projects/alpha/specs/demo"
    folder = workspace / "alpha" / ".kiro" / "specs" / "demo"
    (folder / "requirements.md").write_text("# 要件\n", encoding="utf-8")
    entry = {"generated": True, "approved": False}
    spec_json = {
        "phase": "x",
        "approvals": dict.fromkeys(("requirements", "design", "tasks"), entry),
    }
    (folder / "spec.json").write_text(json.dumps(spec_json), encoding="utf-8")
    rev = client.get(base).json()["requirements_rev"]

    stale = client.put(f"{base}/approval", json={"requirements_rev": "old"})
    assert (stale.status_code, stale.json()) == (409, {"detail": "changed"})
    assert stale.headers["cache-control"] == "no-store"
    asked = client.post(f"{base}/revisions", json={"requirements_rev": rev, "text": "直す。"})
    assert (asked.status_code, asked.json()["revision"]["text"]) == (200, "直す。\n")
    waiting = client.put(f"{base}/approval", json={"requirements_rev": rev})
    assert (waiting.status_code, waiting.json()) == (409, {"detail": "not_waiting"})
    archived = client.put(f"{base}/archive", json={"archived": True})
    assert archived.status_code == 200
    assert archived.json()["archived_at"]
    assert archived.json()["waits"] == {"approval": False, "questions": []}
    assert client.get(f"{BASE}/projects/alpha/qa").json() == {"specs": []}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", "approval", {}),
        ("PUT", "approval", {"requirements_rev": "x", "path": "/etc/passwd"}),
        ("POST", "revisions", {"requirements_rev": "x", "text": ""}),
        ("POST", "revisions", {"requirements_rev": "x", "text": "あ" * 20_001}),
        ("PUT", "archive", {"archived": "true"}),
    ],
)
def test_screen_writes_refuse_other_bodies(workspace, method, path, body):
    res = client.request(method, f"{BASE}/projects/alpha/specs/demo/{path}", json=body)
    assert res.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", "approval", {"requirements_rev": "x"}),
        ("POST", "revisions", {"requirements_rev": "x", "text": "a"}),
        ("PUT", "archive", {"archived": True}),
    ],
)
@pytest.mark.parametrize("name", ["none", "..%2F..%2Fsecret"])
def test_screen_writes_to_a_missing_spec_are_404(workspace, method, path, body, name):
    res = client.request(method, f"{BASE}/projects/alpha/specs/{name}/{path}", json=body)
    assert (res.status_code, res.json()) == (404, {"detail": "Not found"})


class Uv:
    """偽物の `subprocess.Popen`。`online` のときだけ、インストールできる。"""

    online = False
    pid = 0

    def __init__(self, command, **options):
        self.returncode = 0 if Uv.online else 1
        if Uv.online and "--target" in command:
            install(Path(command[command.index("--target") + 1]))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def communicate(self, timeout=None):
        return "", "offline"


def test_yaml_apis_are_503_until_the_packages_can_be_installed(workspace, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(subprocess, "Popen", Uv)
    monkeypatch.setattr(Uv, "online", False)
    chat = start_chat("alpha")
    shutil.copytree(workspace / "alpha" / QA_PATH, Path(chat["worktree"]) / QA_PATH)
    write_watch.wrote(chat["id"], ".kiro/specs/demo/requirements.md", "Write")
    reading = [
        f"{BASE}/sessions/{SID}/qa?path={quote(QA_PATH, safe='')}",
        f"{BASE}/projects/alpha/specs/demo/qa",
        f"{BASE}/sessions/{chat['id']}/summary",
    ]

    with without_ruamel():
        for url in reading:
            res = client.get(url)
            assert res.status_code == 503, url
            assert res.json()["detail"].endswith("をインストールできませんでした: offline")
            assert res.headers["cache-control"] == "no-store"
        # YAML を読まない画面は、そのまま使える
        assert client.get(f"{BASE}/projects/alpha/specs/demo/documents/tasks.md").status_code == 200

        # インストールできるようになると、再起動しないで使える
        Uv.online = True
        for url in reading:
            assert client.get(url).status_code == 200, url
