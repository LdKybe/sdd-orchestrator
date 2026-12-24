"""スペックと QA の画面の HTTP の口の関数(kiro_spec.screen_routes.ScreenRoutes)。

Web チャットの本体を読み込まず、受け口の関数を直に呼ぶ。本体と作業用フォルダを持つ環境の偽物で、
作業用フォルダを指定した読み書きと、断ったときの状態コード・本文・見出しを確かめる。道筋との
つなぎは test_kiro_boundary_screen_routes.py が確かめる。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import HTTPException, Response
from fastapi.responses import JSONResponse
from kiro_spec import files
from kiro_spec.screen_routes import (
    ApprovalBody,
    ArchiveBody,
    ProjectQaAnswer,
    RevisionBody,
    ScreenRoutes,
)
from kiro_spec.screens import ScreenService
from pydantic import ValidationError
from screen_project import AGENT, NOW_TEXT, PROJECT, WORK, Folder, TwoFolderHost, now

pytestmark = pytest.mark.usefixtures("fake_file_sync")

NO_STORE = "no-store"
TEXT = "requirements.md"


class Screen:
    """画面が呼ぶ受け口の関数。どちらのフォルダにも、中身の違う同じ名前のスペックがある。"""

    def __init__(self, root: Path) -> None:
        self.main, self.worktree = Folder(root / "main"), Folder(root / "worktree")
        for place, name in ((self.main, "本体"), (self.worktree, "作業用")):
            place.spec("cart", f"# {name}\n", feature_name=name)
            place.question("cart", 1, "確定" if name == "本体" else "未回答")
            place.file("steering/tech.md", f"# {name}\n")
            place.file("baseline/shop/design.md", f"# {name}\n")
            place.file("baseline/shop/requirements.md", f"# {name}の要件\n")
        host = TwoFolderHost(self.main, self.worktree, {"cart"})
        self.api = ScreenRoutes(ScreenService(host, now))

    def call(self, handler: Callable, *args, **query):
        """受け口の関数を呼ぶ。答えを端末に覚えさせない見出しが付いていることも確かめる。"""
        response = Response()
        result = handler(*args, response=response, **query)
        assert response.headers["cache-control"] == NO_STORE
        return result

    def rev(self) -> str:
        return self.call(self.api.get_spec, PROJECT, "cart", agent_id=AGENT)["requirements_rev"]


@pytest.fixture
def screen(mem_dir: Path) -> Screen:
    return Screen(mem_dir)


def refused(call: Callable[[], object]) -> tuple[int, str, str]:
    """断られたときの (状態コード, 本文, 覚えさせない見出し)。"""
    with pytest.raises(HTTPException) as caught:
        call()
    assert caught.value.headers is not None
    return caught.value.status_code, caught.value.detail, caught.value.headers["Cache-Control"]


# --- 読み出し ---


@pytest.mark.parametrize(("agent", "name"), [(None, "本体"), (AGENT, "作業用")])
def test_reads_answer_from_the_opened_folder(screen, agent, name) -> None:
    api = screen.api
    query = {"agent_id": agent}
    detail = screen.call(api.get_spec, PROJECT, "cart", **query)
    assert (detail["name"], detail["work"]) == ("cart", WORK)
    assert detail["waits"]["questions"] == ([] if agent is None else ["Q-01"])
    document = screen.call(api.get_spec_document, PROJECT, "cart", TEXT, **query)
    assert document == {"name": TEXT, "text": f"# {name}\n"}
    record = screen.call(api.get_project_qa, PROJECT, "cart", **query)
    assert record["questions"][0]["status"] == ("確定" if agent is None else "未回答")
    features = screen.call(api.get_baseline_features, PROJECT, **query)["features"]
    assert [(row["name"], row["title"]) for row in features] == [("shop", name)]
    assert screen.call(api.get_baseline_feature, PROJECT, "shop", **query)["title"] == name
    baseline = screen.call(api.get_baseline_document, PROJECT, "shop", TEXT, **query)
    assert baseline == {"name": TEXT, "text": f"# {name}の要件\n"}


def test_lists_answer_the_rows(screen) -> None:
    api = screen.api
    screen.main.spec("other")
    rows = screen.call(api.get_specs, PROJECT)["specs"]
    assert {row["name"] for row in rows} == {"cart", "other"}
    in_worktree = screen.call(api.get_specs, PROJECT, agent_id=AGENT)["specs"]
    assert [row["name"] for row in in_worktree] == ["cart"]
    (qa_row,) = screen.call(api.get_qa_rows, PROJECT)["specs"]
    assert (qa_row["name"], qa_row["unanswered"], qa_row["work"]) == ("cart", 1, WORK)
    files = screen.call(api.get_steering, PROJECT)["files"]
    assert [file["name"] for file in files] == ["tech.md"]
    file = screen.call(api.get_steering_file, PROJECT, "tech.md")
    assert file == {"name": "tech.md", "text": "# 本体\n"}


def test_what_is_missing_is_404_with_the_same_body(screen) -> None:
    api, response = screen.api, Response()
    for call in (
        lambda: api.get_specs("other", response),
        lambda: api.get_spec(PROJECT, "none", response),
        lambda: api.get_spec_document(PROJECT, "cart", "design.md", response),
        lambda: api.get_qa_rows("other", response),
        lambda: api.get_baseline_feature(PROJECT, "none", response),
        lambda: api.get_steering_file(PROJECT, "none.md", response),
        lambda: api.put_archive(PROJECT, "none", ArchiveBody(archived=True), response),
    ):
        assert refused(call) == (404, "Not found", NO_STORE)
    answer = ProjectQaAnswer(answer="x", base_rev="1")
    for call in (
        lambda: api.get_project_qa(PROJECT, "none", response),
        lambda: api.put_project_qa_answer(PROJECT, "cart", "Q-09", answer, AGENT),
    ):
        assert refused(call) == (404, "QA file not found", NO_STORE)


# --- 書き込み ---


def test_the_approval_and_the_request_carry_the_text_that_was_read(screen) -> None:
    api, rev = screen.api, screen.rev()
    asked = screen.call(
        api.post_revision,
        PROJECT,
        "cart",
        RevisionBody(requirements_rev=rev, text="直す。"),
        agent_id=AGENT,
    )
    assert (asked["revision"]["text"], asked["waits"]["approval"]) == ("直す。\n", False)
    files.remove(screen.worktree.path("cart", "revisions/RR-01.yaml"))
    body = ApprovalBody(requirements_rev=rev)
    approved = screen.call(api.put_approval, PROJECT, "cart", body, agent_id=AGENT)
    assert approved["approvals"]["requirements"] is True
    assert screen.main.read_json("cart")["approvals"]["requirements"]["approved"] is False


def test_the_archive_is_recorded_and_undone(screen) -> None:
    for archived, at in ((True, NOW_TEXT), (False, None)):
        body = ArchiveBody(archived=archived)
        detail = screen.call(screen.api.put_archive, PROJECT, "cart", body, agent_id=AGENT)
        assert detail["archived_at"] == at
        assert screen.worktree.read_json("cart").get("archived_at") == at


def test_an_answer_is_saved_and_a_stale_one_gets_the_current_question(screen) -> None:
    def put(**body):
        answer = ProjectQaAnswer(**body)
        return screen.api.put_project_qa_answer(PROJECT, "cart", "Q-01", answer, AGENT)

    saved = put(answer="補足。", selected=["B"], base_rev="1")
    assert (saved["answer"], saved["rev"]) == ("補足。", "2")
    assert [choice["selected"] for choice in saved["choices"]] == [False, True]
    stale = put(answer="後", base_rev="1")
    assert isinstance(stale, JSONResponse)
    assert stale.status_code == 409
    body = json.loads(stale.body)
    assert (body["detail"], body["current"]["answer"]) == ("conflict", "補足。")
    kept = put(answer="直した。", base_rev="2")
    assert [choice["selected"] for choice in kept["choices"]] == [False, True]


def test_what_cannot_be_accepted_now_is_409_with_the_reason(screen) -> None:
    api, response = screen.api, Response()
    body, archive = ApprovalBody(requirements_rev="old"), ArchiveBody(archived=True)
    changed = refused(lambda: api.put_approval(PROJECT, "cart", body, response, AGENT))
    assert changed == (409, "changed", NO_STORE)
    moved = refused(lambda: api.put_archive(PROJECT, "cart", archive, response))
    assert moved == (409, "moved", NO_STORE)


def test_what_does_not_fit_is_422_with_a_message(screen) -> None:
    api, response = screen.api, Response()
    revision = RevisionBody(requirements_rev=screen.rev(), text=" ")
    status, message, cache = refused(
        lambda: api.post_revision(PROJECT, "cart", revision, response, AGENT)
    )
    assert (status, message, cache) == (422, "修正してほしい点を書いてください。", NO_STORE)


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (ApprovalBody, {"requirements_rev": "a" * 201}),
        (ApprovalBody, {"requirements_rev": "a", "other": 1}),
        (RevisionBody, {"requirements_rev": "a", "text": ""}),
        (RevisionBody, {"requirements_rev": "a", "text": "あ" * 20_001}),
        (ArchiveBody, {"archived": "true"}),
        (ProjectQaAnswer, {"answer": "あ" * 20_001, "base_rev": "1"}),
        (ProjectQaAnswer, {"answer": "", "base_rev": "1", "selected": ["A"] * 28}),
    ],
)
def test_bodies_out_of_shape_are_not_read(model, body) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)
