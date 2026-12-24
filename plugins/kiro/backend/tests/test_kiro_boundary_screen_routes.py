"""スペックと QA の画面の口を、本物の HTTP で呼ぶ(kiro_spec.screen_routes.build_router)。

Web チャットの本体を読み込まず、フォルダ 1 つだけの環境(FolderHost)をつないだ小さなサーバーに
要求を送る(要件 10.2)。どの道筋がどの受け口に届くかだけを確かめ、振る舞いは
test_kiro_screen_routes.py が確かめる。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from kiro_spec.screen_routes import ScreenRoutes, build_router
from kiro_spec.screens import FolderHost, ScreenService
from screen_project import NOW_TEXT, PROJECT, Folder, now

pytestmark = [pytest.mark.boundary, pytest.mark.usefixtures("fake_file_sync")]

BASE = f"/projects/{PROJECT}"
TEXT = "requirements.md"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    folder = Folder(tmp_path / PROJECT)
    folder.spec("cart")
    folder.question("cart", 1)
    folder.file("steering/tech.md", "# 技術\n")
    folder.file("baseline/shop/design.md", "# 店\n")
    folder.file("baseline/shop/requirements.md", "# 店の要件\n")
    app = FastAPI()
    app.include_router(build_router(ScreenRoutes(ScreenService(FolderHost(folder.root), now))))
    return TestClient(app)


def test_every_read_path_reaches_its_answer(client) -> None:
    def get(path: str):
        res = client.get(f"{BASE}/{path}")
        assert (res.status_code, res.headers["cache-control"]) == (200, "no-store"), path
        return res.json()

    assert [row["name"] for row in get("specs")["specs"]] == ["cart"]
    assert get("specs/cart")["waits"] == {"approval": True, "questions": ["Q-01"]}
    assert get(f"specs/cart/documents/{TEXT}") == {"name": TEXT, "text": "# 要件\n"}
    assert [row["unanswered"] for row in get("qa")["specs"]] == [1]
    assert get("specs/cart/qa")["path"] == ".kiro/specs/cart/qa"
    assert [row["name"] for row in get("baseline")["features"]] == ["shop"]
    assert get("baseline/shop")["title"] == "店"
    assert get(f"baseline/shop/documents/{TEXT}") == {"name": TEXT, "text": "# 店の要件\n"}
    assert [file["name"] for file in get("steering")["files"]] == ["tech.md"]
    assert get("steering/tech.md") == {"name": "tech.md", "text": "# 技術\n"}


def test_every_write_path_reaches_its_operation(client) -> None:
    rev = client.get(f"{BASE}/specs/cart").json()["requirements_rev"]
    answer = {"answer": "", "selected": ["A"], "base_rev": "1"}
    saved = client.put(f"{BASE}/specs/cart/qa/answers/Q-01", json=answer)
    assert (saved.status_code, saved.json()["rev"]) == (200, "2")
    stale = client.put(f"{BASE}/specs/cart/qa/answers/Q-01", json={**answer, "selected": ["B"]})
    assert (stale.status_code, stale.json()["detail"]) == (409, "conflict")
    approved = client.put(f"{BASE}/specs/cart/approval", json={"requirements_rev": rev})
    assert approved.json()["approvals"]["requirements"] is True
    asked = client.post(
        f"{BASE}/specs/cart/revisions", json={"requirements_rev": rev, "text": "直す。"}
    )
    assert (asked.status_code, asked.json()) == (409, {"detail": "not_waiting"})
    archived = client.put(f"{BASE}/specs/cart/archive", json={"archived": True})
    assert archived.json()["archived_at"] == NOW_TEXT


@pytest.mark.parametrize(
    "path",
    [
        "specs/..%2Fcart/qa",
        "specs/cart/documents/a%2Fb.md",
        "baseline/a%2Fb",
        "baseline/shop/documents/a%2Fb.md",
        "steering/a%2Fb.md",
        "specs/cart?agent=nobody",
    ],
)
def test_names_with_a_slash_get_the_same_404(client, path) -> None:
    res = client.get(f"{BASE}/{path}")
    assert res.status_code == 404
    assert res.json()["detail"] in ("Not found", "QA file not found")
