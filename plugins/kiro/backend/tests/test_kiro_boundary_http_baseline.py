"""正の書類の HTTP の口(/api/plugins/kiro/projects/{project}/baseline の下)。

経路の読み取り(符号にした `/`、`?agent=`)・GET だけの経路・状態コード・応答の形(戻り値の型による
絞り込み)・キャッシュの見出しだけを、少数で確かめる。振る舞いは test_kiro_baseline_api.py が
受け口の関数で確かめる。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_kiro_baseline_api import put, put_feature

from app.main import app
from tests.chat_helpers import start_chat

pytestmark = [pytest.mark.boundary, pytest.mark.usefixtures("fake_git")]

client = TestClient(app)
BASE = "/api/plugins/kiro/projects"


@pytest.fixture
def workspace(isolated_workspace):
    """alpha に機能 agent-roles の正の書類と、作業ディレクトリの秘密のファイルを置く。"""
    root = isolated_workspace
    put_feature(root / "alpha")
    put(root / "alpha", ".env", "SECRET=1\n")
    return root


def test_three_routes_answer_the_typed_fields_without_cache(workspace):
    listed = client.get(f"{BASE}/alpha/baseline")
    detail = client.get(f"{BASE}/alpha/baseline/agent-roles")
    doc = client.get(f"{BASE}/alpha/baseline/agent-roles/documents/design.md")
    for res in (listed, detail, doc):
        assert res.status_code == 200
        assert res.headers["cache-control"] == "no-store"
    [feature] = listed.json()["features"]
    assert set(feature) == {"name", "title", "updated_at"}
    assert {"name", "title", "documents", "changes"} <= set(detail.json())
    assert doc.json() == {"name": "design.md", "text": "# 役割\n\n## 概要\n"}


@pytest.mark.parametrize(
    "path",
    [
        "alpha/baseline/agent-roles/documents/..%2F..%2F..%2F.env",
        "alpha/baseline/agent-roles/documents/..%2Fother%2Fdesign.md",
        "alpha/baseline/..%2F..%2F.env",
    ],
)
def test_encoded_slash_in_names_reaches_the_same_404(workspace, path):
    # `{feature:path}`・`{name:path}` なので、経路の 404(「Not Found」)にならず、検証の 404 になる
    res = client.get(f"{BASE}/{path}")
    assert res.status_code == 404
    assert res.json() == {"detail": "Not found"}
    assert res.headers["cache-control"] == "no-store"


def test_only_get_is_routed(workspace):
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert client.request(method, f"{BASE}/alpha/baseline/agent-roles").status_code == 405


def test_agent_query_reads_the_agent_worktree(workspace):
    a = start_chat("alpha")
    put_feature(Path(a["worktree"]), "tree-only", "写しの題")
    q = f"?agent={a['id']}"
    res = client.get(f"{BASE}/alpha/baseline/tree-only/documents/design.md{q}")
    assert res.status_code == 200
    assert res.json()["text"] == "# 写しの題\n\n## 概要\n"
    assert client.get(f"{BASE}/alpha/baseline/tree-only").status_code == 404


def test_spec_detail_keeps_baseline_reflected(workspace):
    # スペックの詳細の型に欄が無いと、応答から消える
    spec = {"phase": "tasks-generated", "approvals": {}, "baseline_reflected": {"web-chat": 1}}
    put(workspace / "alpha", ".kiro/specs/demo/spec.json", json.dumps(spec))
    res = client.get(f"{BASE}/alpha/specs/demo")
    assert res.status_code == 200
    assert res.json()["baseline_reflected"] == ["web-chat"]
