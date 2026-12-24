"""正の書類の受け口(spec-baseline-screen 1.3)。

一覧・機能の詳細・書類の本文の 3 つと、スペックの詳細の baseline_reflected。失敗はスペックの経路と
同じ 404 と NO_STORE。エージェントを付けると、そのエージェントのワークツリーを読む(git の操作は
偽物、conftest の fake_git)。正の書類の実物はまだ無いので、spec-baseline の Data Models の形を
まねた偽の置き場を書いて試す。
試験は受け口の関数(routes の get_baseline_features など)を直に呼ぶ。経路の読み取り(符号にした
`/`・`?agent=`)・GET だけの経路・応答の型による絞り込みは、test_kiro_boundary_http_baseline.py が
HTTP の口で確かめる。
"""

import json
from pathlib import Path

import pytest
from kiro_spec import files
from test_kiro_api import call, routes

from tests.chat_helpers import start_chat

pytestmark = pytest.mark.usefixtures("fake_git")

SPEC_NOT_FOUND = {"detail": "Not found"}


def features(project: str = "alpha", **query):
    return call(routes.get_baseline_features, project, **query)


def feature(name: str, project: str = "alpha", **query):
    return call(routes.get_baseline_feature, project, name, **query)


def document(name: str, project: str = "alpha", of: str = "agent-roles", **query):
    return call(routes.get_baseline_document, project, of, name, **query)


def put(base: Path, relative: str, text: str) -> Path:
    target = base / relative
    files.make_dir(target.parent)
    files.write_text_atomic(target, text)
    return target


def put_feature(directory: Path, name: str = "agent-roles", title: str = "役割") -> None:
    put(directory, f".kiro/baseline/{name}/requirements.md", f"# {name} の要件\n")
    put(directory, f".kiro/baseline/{name}/design.md", f"# {title}\n\n## 概要\n")
    put(
        directory,
        f".kiro/baseline/{name}/baseline.json",
        json.dumps(
            {
                "feature": name,
                "revision": 2,
                "changes": [
                    {"revision": 1, "spec": "first", "seeded_from": ["old"]},
                    {"revision": 2, "spec": "second", "seeded_from": []},
                ],
            }
        ),
    )


@pytest.fixture
def workspace(isolated_workspace):
    """共通の一時の作業場(conftest の isolated_workspace)に、2 つのプロジェクトを置く。"""
    root = isolated_workspace
    for name in ("alpha", "beta"):
        files.make_dir(root / name)
    put_feature(root / "alpha")
    put(root / "alpha", ".env", "SECRET=1\n")
    put(root / "alpha", ".kiro/baseline/agent-roles/notes.md", "メモ\n")
    return root


def not_found(res) -> bool:
    return (
        res.status_code == 404
        and res.json() == SPEC_NOT_FOUND
        and res.headers.get("cache-control") == "no-store"
    )


def snapshot(base: Path) -> dict[str, tuple[float, bytes]]:
    return {
        path.relative_to(base).as_posix(): (
            files.stat(path, follow=False).mtime,
            files.read_bytes(path),
        )
        for path in sorted(files.walk(base))
        if files.is_file(path)
    }


# --- 3 つの受け口の答え(1.1、2.1、2.2、3.1) ---


def test_list_returns_features(workspace):
    res = features()
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    [found] = res.json()["features"]
    assert found["name"] == "agent-roles"
    assert found["title"] == "役割"
    assert isinstance(found["updated_at"], float)


def test_list_is_empty_without_baseline(workspace):
    res = features("beta")
    assert res.status_code == 200
    assert res.json() == {"features": []}


def test_feature_detail(workspace):
    res = feature("agent-roles")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    body = res.json()
    assert body["name"] == "agent-roles"
    assert body["title"] == "役割"
    assert body["documents"] == ["requirements.md", "design.md"]
    assert body["changes"] == [
        {"revision": 2, "spec": "second", "seeded_from": []},
        {"revision": 1, "spec": "first", "seeded_from": ["old"]},
    ]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("requirements.md", "# agent-roles の要件\n"),
        ("design.md", "# 役割\n\n## 概要\n"),
    ],
    ids=["requirements", "design"],
)
def test_document(workspace, name, text):
    res = document(name)
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    assert res.json() == {"name": name, "text": text}


# --- 同じ 404(4.3、4.4) ---

UP = ".." + "/"


@pytest.mark.parametrize(
    "read",
    [
        lambda: features("nope"),
        lambda: feature("agent-roles", "nope"),
        lambda: document("design.md", "nope"),
        lambda: feature("missing"),
        lambda: feature("Agent-Roles"),
        lambda: document("design.md", of="missing"),
        lambda: document("baseline.json"),
        lambda: document("notes.md"),
        lambda: document("tasks.md"),
        # 書類の名前・機能の名前に上のフォルダへの道が入っていても、同じ 404
        lambda: document(UP * 3 + ".env"),
        lambda: document(UP + "other/design.md"),
        lambda: feature(UP * 2 + ".env"),
    ],
)
def test_failures_are_the_same_404(workspace, read):
    assert not_found(read())


def test_missing_document_is_404(workspace):
    files.remove(workspace / "alpha/.kiro/baseline/agent-roles/design.md")
    assert not_found(document("design.md"))


def test_document_symlink_to_env_is_404(workspace):
    link = workspace / "alpha/.kiro/baseline/agent-roles/design.md"
    files.remove(link)
    files.make_symlink(link, workspace / "alpha/.env")
    assert not_found(document("design.md"))


# --- 書き換えない(4.2。GET だけの経路は test_kiro_boundary_http_baseline.py) ---


def test_reading_does_not_change_files(workspace):
    before = snapshot(workspace / "alpha")
    features()
    feature("agent-roles")
    document("requirements.md")
    document("baseline.json")
    assert snapshot(workspace / "alpha") == before


# --- スペックの詳細の baseline_reflected(3.3) ---


def test_spec_detail_has_baseline_reflected(workspace):
    put(
        workspace / "alpha",
        ".kiro/specs/demo/spec.json",
        json.dumps(
            {
                "phase": "tasks-generated",
                "approvals": {},
                "baseline_reflected": {"web-chat": 1, "agent-roles": 2},
            }
        ),
    )
    res = call(routes.get_spec, "alpha", "demo")
    assert res.status_code == 200
    assert res.json()["baseline_reflected"] == ["agent-roles", "web-chat"]
    [summary] = call(routes.get_specs, "alpha").json()["specs"]
    assert "baseline_reflected" not in summary


# --- ワークツリーの写し(3.5) ---


def test_reads_follow_the_agent_worktree(workspace, fake_git):
    a = start_chat("alpha")
    put_feature(Path(a["worktree"]), "tree-only", "写しの題")
    names = [f["name"] for f in features(agent_id=a["id"]).json()["features"]]
    assert "tree-only" in names
    assert feature("tree-only", agent_id=a["id"]).json()["title"] == "写しの題"
    doc = document("design.md", of="tree-only", agent_id=a["id"])
    assert doc.json()["text"] == "# 写しの題\n\n## 概要\n"
    # 付けなければ本体のまま
    assert not_found(feature("tree-only"))
    # 知らないエージェントは同じ 404
    assert not_found(features(agent_id="nope"))
