"""kiro の API(/api/plugins/kiro の下)の振る舞い。本体の test_api.py の QA・スペック・ステアリング・
実装の流れの節を、新しい道筋で写した物(design.md の KiroRoutes)。

試験は受け口の関数(routes の get_qa・put_qa_answer など)を直に呼び、返り値・状態コード・本文・
見出しを確かめる。経路の読み取り(`{spec:path}`・`?agent=`・質問の番号の形)と、応答の型による
絞り込みは、test_kiro_boundary_http_routes.py が HTTP の口で確かめる。
"""

from __future__ import annotations

import importlib
import inspect
import json
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi import HTTPException, Response
from fastapi.responses import JSONResponse
from kiro_spec import files as file_io
from kiro_spec import qa_yaml
from pydantic import ValidationError

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, sessions

pytestmark = pytest.mark.usefixtures("fake_git")

routes = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.routes")


@pytest.fixture
def anyio_backend():
    return "asyncio"


# --- 受け口の関数を呼ぶ助け ---


@dataclass
class Answer:
    """受け口の関数の答えを、HTTP の応答と同じ見方(状態・本文・見出し)にした物。"""

    status_code: int
    body: Any
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return self.body


def call(handler, *args, body: tuple[type, dict] | None = None, **kwargs) -> Answer:
    """受け口の関数を呼ぶ。本文は FastAPI と同じく型で読み、読めなければ 422。

    HTTPException は状態と本文 {"detail": ...} に、JSONResponse はそのまま写す。
    """
    if body is not None:
        model, data = body
        try:
            kwargs["body"] = model.model_validate(data)
        except ValidationError as exc:
            return Answer(422, {"detail": exc.errors()})
    response = Response()
    if "response" in inspect.signature(handler).parameters:
        kwargs["response"] = response
    try:
        result = handler(*args, **kwargs)
    except HTTPException as exc:
        headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
        return Answer(exc.status_code, {"detail": exc.detail}, headers)
    if isinstance(result, JSONResponse):
        return Answer(result.status_code, json.loads(result.body))
    return Answer(200, result, {k.lower(): v for k, v in response.headers.items()})


# --- QA の記録(`.kiro/specs/<name>/qa/`)の読み書き ---

SID = "11111111-2222-3333-4444-555555555555"
QA_PATH = ".kiro/specs/demo/qa"
QA_INTERVIEW = {
    "interview": "demo",
    "purpose": "保存の仕方を決める。",
    "how_to_answer": "選んで送信してください。",
    "findings": ["今はローカルに保存している。"],
    "assumptions": [],
    "version": 1,
}


def qa_question(qid="Q-01", **changes):
    data = {
        "id": qid,
        "interview": "demo",
        "title": "保存先",
        "status": "未回答",
        "select": "1 つだけ",
        "background": "保存先が決まっていない。\n",
        "question": "どこに保存しますか。",
        "why": "作り方が変わるため。",
        "choices": [
            {"id": "A", "recommended": True, "text": "手元に置く。"},
            {"id": "B", "recommended": False, "text": "外部に置く。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


def qa_write(root, name, data, project="alpha", spec="demo"):
    path = root / project / ".kiro" / "specs" / spec / "qa" / name
    file_io.make_dir(path.parent)
    file_io.write_text_atomic(path, data if isinstance(data, str) else qa_yaml.dump(data))
    return path


def qa_files(root, project="alpha"):
    """QA の記録のフォルダの中身。保存を断ったときに何も変わらないことを確かめる。"""
    directory = root / project / ".kiro" / "specs" / "demo" / "qa"
    return {entry.name: file_io.read_bytes(entry) for entry in sorted(file_io.list_dir(directory))}


def qa_saved(root, name="Q-01.yaml"):
    return qa_yaml.load(file_io.read_text(root / "alpha" / QA_PATH / name))


@pytest.fixture
def qa_workspace(isolated_workspace):
    root = isolated_workspace
    for name in ("alpha", "beta"):
        file_io.make_dir(root / name)
    sessions.remember(SID, "alpha")
    qa_write(root, "interview.yaml", QA_INTERVIEW)
    qa_write(root, "Q-01.yaml", qa_question())
    qa_write(
        root,
        "Q-02.yaml",
        qa_question("Q-02", title="古い案", status="取り下げ", conclusion="要らなくなった。"),
    )
    return root


def get_qa(path=QA_PATH, sid=SID) -> Answer:
    return call(routes.get_qa, sid, path)


def put_qa(data: dict, question_id="Q-01", sid=SID) -> Answer:
    return call(routes.put_qa_answer, sid, question_id, body=(routes.QaAnswer, data))


def current_rev(question_id="Q-01"):
    doc = get_qa().json()
    return next(q["rev"] for q in doc["questions"] if q["id"] == question_id)


def qa_not_found(res) -> bool:
    """経路が無いときの 404({"detail": "Not Found"})と区別するため、本文まで確かめる。"""
    return res.status_code == 404 and res.json() == {"detail": "QA file not found"}


QA_QUESTION_KEYS = {
    "kind",
    "id",
    "title",
    "status",
    "select",
    "background",
    "question",
    "why",
    "choices",
    "recommendation",
    "answer",
    "conclusion",
    "history",
    "rev",
}


def test_qa_returns_structured_record_of_session_directory(qa_workspace):
    res = get_qa()

    assert res.status_code == 200
    doc = res.json()
    assert set(doc) == {"path", "interview", "interview_problems", "questions"}
    assert doc["path"] == QA_PATH
    assert doc["interview"] == {
        "purpose": "保存の仕方を決める。",
        "how_to_answer": "選んで送信してください。",
        "findings": ["今はローカルに保存している。"],
        "assumptions": [],
    }
    assert doc["interview_problems"] == []
    assert [(q["kind"], q["id"], q["status"]) for q in doc["questions"]] == [
        ("question", "Q-01", "未回答"),
        ("question", "Q-02", "取り下げ"),
    ]
    first = doc["questions"][0]
    assert set(first) == QA_QUESTION_KEYS
    assert first["select"] == "single"
    assert first["choices"][0] == {
        "id": "A",
        "text": "手元に置く。",
        "recommended": True,
        "selected": False,
    }
    assert first["background"] == "保存先が決まっていない。\n"
    assert first["answer"] == ""
    assert first["history"] == []
    assert first["rev"] == "1"


def test_qa_returns_broken_question_and_missing_interview(qa_workspace):
    file_io.remove(qa_workspace / "alpha" / QA_PATH / "interview.yaml")
    qa_write(qa_workspace, "Q-02.yaml", "id: Q-02\nstatus: [\n")

    res = get_qa()

    assert res.status_code == 200
    doc = res.json()
    assert doc["interview"] is None
    assert doc["interview_problems"][0]["severity"] == "error"
    assert doc["questions"][0]["kind"] == "question"
    broken = doc["questions"][1]
    assert set(broken) == {"kind", "id", "file", "problems", "text"}
    assert broken["kind"] == "broken"
    assert broken["id"] == "Q-02"
    assert broken["file"] == f"{QA_PATH}/Q-02.yaml"
    assert broken["text"] == "id: Q-02\nstatus: [\n"
    assert set(broken["problems"][0]) == {"file", "field", "message", "severity"}


def test_qa_rejects_other_project_path(qa_workspace):
    qa_write(qa_workspace, "interview.yaml", QA_INTERVIEW, project="beta")
    other = qa_workspace / "beta" / QA_PATH

    assert qa_not_found(get_qa(str(other)))
    assert qa_not_found(get_qa(f"../beta/{QA_PATH}"))


def test_qa_missing_record_and_bad_paths_are_404(qa_workspace):
    file_io.make_dir(qa_workspace / "alpha" / ".kiro" / "specs" / "noqa")
    for path in (
        ".kiro/specs/none/qa",
        ".kiro/specs/noqa/qa",
        "../../etc/passwd",
        ".kiro/specs/demo/qa.md",
        ".kiro/specs/demo/qa/",
        ".kiro/specs/demo/qa/Q-01.yaml",
        "./.kiro/specs/demo/qa",
        ".kiro/specs/Demo/qa",
        f"{qa_workspace / 'alpha'}/./.kiro/specs/demo/qa",
        f"{qa_workspace / 'alpha'}/.kiro/specs/demo/qa/",
    ):
        assert qa_not_found(get_qa(path)), path


def test_qa_accepts_absolute_path_inside_session_directory(qa_workspace):
    absolute = str(qa_workspace / "alpha" / QA_PATH)

    res = get_qa(absolute)

    assert res.status_code == 200
    assert res.json()["path"] == QA_PATH
    put = put_qa({"path": absolute, "answer": "S3 に置く", "base_rev": current_rev()})
    assert put.status_code == 200
    assert qa_saved(qa_workspace)["answer"]["text"] == "S3 に置く"


def test_qa_accepts_absolute_path_through_linked_session_directory(qa_workspace):
    # 会話の作業ディレクトリがリンクでも、書いたままの形と辿った先の形のどちらの絶対パスも受ける。
    link = qa_workspace / "alpha-link"
    file_io.make_symlink(link, qa_workspace / "alpha")
    sessions.remember(SID, "alpha", link)

    for base in (link, file_io.resolve(qa_workspace / "alpha")):
        res = get_qa(str(base / QA_PATH))
        assert res.status_code == 200, base
        assert res.json()["path"] == QA_PATH


def test_qa_absolute_path_in_nested_worktree_is_404_not_main_record(qa_workspace):
    # 作業ツリーの中の worktree に書かれた QA を、本体の同じ名前の記録と取り違えない。
    nested = qa_workspace / "alpha" / ".claude" / "worktrees" / "x" / QA_PATH
    file_io.make_dir(nested)
    file_io.write_text_atomic(nested / "interview.yaml", qa_yaml.dump(QA_INTERVIEW))
    file_io.write_text_atomic(
        nested / "Q-01.yaml", qa_yaml.dump(qa_question(title="worktree の質問"))
    )
    before = qa_files(qa_workspace)
    body = {"answer": "x", "base_rev": current_rev()}

    for path in (str(nested), f".claude/worktrees/x/{QA_PATH}"):
        res = get_qa(path)
        assert qa_not_found(res), path
        assert "保存先" not in json.dumps(res.json(), ensure_ascii=False)
        assert qa_not_found(put_qa({**body, "path": path})), path
    assert qa_files(qa_workspace) == before


def test_qa_absolute_path_outside_session_directory_or_with_dots_is_404(qa_workspace):
    qa_write(qa_workspace, "interview.yaml", QA_INTERVIEW, project="beta")
    qa_write(qa_workspace, "Q-01.yaml", qa_question(), project="beta")
    alpha = qa_workspace / "alpha"
    body = {"answer": "x", "base_rev": current_rev()}

    for path in (
        str(qa_workspace / "beta" / QA_PATH),
        f"{alpha}/../beta/{QA_PATH}",
        f"{alpha}/.kiro/specs/../specs/demo/qa",
        f"{alpha}/.kiro/../.kiro/specs/demo/qa",
        f"{alpha}-other/{QA_PATH}",
        f"/{QA_PATH}",
        f"../alpha/{QA_PATH}",
        ".kiro/specs/../specs/demo/qa",
    ):
        assert qa_not_found(get_qa(path)), path
        assert qa_not_found(put_qa({**body, "path": path})), path


def test_qa_symlink_outside_is_404(qa_workspace):
    outside = qa_workspace / "beta" / "elsewhere"
    file_io.make_dir(outside)
    file_io.make_dir(qa_workspace / "alpha" / ".kiro" / "specs" / "linked")
    file_io.make_symlink(qa_workspace / "alpha" / ".kiro" / "specs" / "linked" / "qa", outside)

    assert qa_not_found(get_qa(".kiro/specs/linked/qa"))


def test_qa_404_does_not_echo_path(qa_workspace):
    res = get_qa("../secret-name")

    assert res.status_code == 404
    assert "secret-name" not in json.dumps(res.json())


def test_qa_invalid_session_id_is_404(qa_workspace):
    assert qa_not_found(get_qa(sid="not-a-uuid"))


def test_qa_save_answer_returns_question_and_rebuilds_index(qa_workspace):
    res = put_qa({"path": QA_PATH, "answer": "S3 に置く", "base_rev": current_rev()})

    assert res.status_code == 200
    question = res.json()
    assert set(question) == QA_QUESTION_KEYS
    assert question["kind"] == "question"
    assert question["status"] == "回答済"
    assert question["answer"] == "S3 に置く"
    assert question["rev"] == "2"
    saved = qa_saved(qa_workspace)
    assert saved["answer"] == {"selected": [], "text": "S3 に置く"}
    assert saved["version"] == 2
    index = qa_saved(qa_workspace, "index.yaml")
    assert [(q["id"], q["status"]) for q in index["questions"]] == [
        ("Q-01", "回答済"),
        ("Q-02", "取り下げ"),
    ]


def test_qa_hides_if_no_answer_and_save_keeps_it_in_the_file(qa_workspace):
    # これまでの質問のファイルの「回答が無い場合」は、API には出さず、回答を保存しても
    # ファイルに残す(short-labels 2.5、3.1)
    qa_write(qa_workspace, "Q-01.yaml", qa_question(if_no_answer="A として進めます。"))

    listed = get_qa().json()["questions"]
    assert all("if_no_answer" not in q for q in listed)

    res = put_qa({"path": QA_PATH, "answer": "S3 に置く", "base_rev": current_rev()})
    assert res.status_code == 200
    assert "if_no_answer" not in res.json()
    saved = qa_saved(qa_workspace)
    assert saved["answer"] == {"selected": [], "text": "S3 に置く"}
    assert saved["if_no_answer"] == "A として進めます。"


def test_qa_save_with_stale_rev_is_409_with_current(qa_workspace):
    # 会話が作業中でも同じ(受け口は会話の状態を見ず、版の食い違いだけで止める。要件 9.1、9.3)
    stale = current_rev()
    put_qa({"path": QA_PATH, "answer": "先の回答", "base_rev": stale})
    before = qa_files(qa_workspace)

    res = put_qa({"path": QA_PATH, "answer": "後の回答", "base_rev": stale})

    assert res.status_code == 409
    body = res.json()
    assert body["detail"] == "conflict"
    assert set(body["current"]) == QA_QUESTION_KEYS
    assert body["current"]["id"] == "Q-01"
    assert body["current"]["answer"] == "先の回答"
    assert body["current"]["rev"] == "2"
    assert qa_files(qa_workspace) == before


def test_qa_save_rejects_withdrawn_and_broken_questions(qa_workspace):
    qa_write(qa_workspace, "Q-03.yaml", "id: Q-03\n")
    before = qa_files(qa_workspace)

    for question_id in ("Q-02", "Q-03"):
        res = put_qa({"path": QA_PATH, "answer": "x", "base_rev": "1"}, question_id)
        assert res.status_code == 422, question_id
    assert qa_files(qa_workspace) == before


def test_qa_save_to_missing_question_is_404(qa_workspace):
    res = put_qa({"path": QA_PATH, "answer": "x", "base_rev": "1"}, "Q-09")

    assert qa_not_found(res)


def test_qa_save_rejects_unwritable_and_too_long_answer(qa_workspace):
    rev = current_rev()
    before = qa_files(qa_workspace)
    for answer in ("a\u2028b", "\x00", "あ" * 20_001):
        res = put_qa({"path": QA_PATH, "answer": answer, "base_rev": rev})
        assert res.status_code == 422, repr(answer[:3])
    assert qa_files(qa_workspace) == before


def test_qa_save_bad_path_or_session_is_404(qa_workspace):
    body = {"answer": "x", "base_rev": "1"}
    for path in ("../x/qa", ".kiro/specs/none/qa", ".kiro/specs/demo/qa.md"):
        assert qa_not_found(put_qa({**body, "path": path})), path
    assert qa_not_found(put_qa({**body, "path": QA_PATH}, sid="nope"))


def test_qa_save_with_selection(qa_workspace):
    res = put_qa({"path": QA_PATH, "answer": "", "selected": ["B"], "base_rev": current_rev()})

    assert res.status_code == 200
    assert res.json()["status"] == "回答済"
    assert [c["id"] for c in res.json()["choices"] if c["selected"]] == ["B"]
    assert qa_saved(qa_workspace)["answer"] == {"selected": ["B"], "text": ""}


def test_qa_save_without_selection_keeps_choices(qa_workspace):
    qa_write(qa_workspace, "Q-01.yaml", qa_question(status="回答済", answer={"selected": ["A"]}))

    res = put_qa({"path": QA_PATH, "answer": "補足", "base_rev": current_rev()})

    assert res.status_code == 200
    assert [c["id"] for c in res.json()["choices"] if c["selected"]] == ["A"]
    assert res.json()["answer"] == "補足"


def test_qa_save_rejects_invalid_selections(qa_workspace):
    rev = current_rev()
    before = qa_files(qa_workspace)
    for selected in (["Z"], ["A", "B"], ["A", "A"], ["A"] * 28, ["A" * 17]):
        body = {"path": QA_PATH, "answer": "", "selected": selected, "base_rev": rev}
        assert put_qa(body).status_code == 422, selected
    assert qa_files(qa_workspace) == before


# --- プロジェクト単位の QA の読み書き(スペックの画面から) ---


def get_project_qa(spec="demo", project="alpha", agent=None) -> Answer:
    return call(routes.get_project_qa, project, spec, agent_id=agent)


def put_project_qa(data: dict, question_id="Q-01", spec="demo", project="alpha", agent=None):
    return call(
        routes.put_project_qa_answer,
        project,
        spec,
        question_id,
        body=(routes.ProjectQaAnswer, data),
        agent_id=agent,
    )


def project_rev(question_id="Q-01"):
    doc = get_project_qa().json()
    return next(q["rev"] for q in doc["questions"] if q["id"] == question_id)


def test_project_qa_reads_structured_record(qa_workspace):
    res = get_project_qa()

    assert res.status_code == 200
    assert res.headers.get("cache-control") == "no-store"
    doc = res.json()
    assert doc["path"] == QA_PATH
    assert doc["interview"]["purpose"] == "保存の仕方を決める。"
    assert [q["id"] for q in doc["questions"]] == ["Q-01", "Q-02"]
    assert [c["id"] for c in doc["questions"][0]["choices"]] == ["A", "B"]
    # 会話の経路と同じ内容を返す。
    assert doc == get_qa().json()


def test_project_qa_read_returns_same_404_for_every_failure(qa_workspace):
    file_io.make_dir(qa_workspace / "alpha" / ".kiro" / "specs" / "noqa")
    for project, spec in (
        ("nope", "demo"),
        ("alpha", "none"),
        ("alpha", "noqa"),
        ("alpha", "Bad_Name"),
        ("alpha", "../demo"),
        ("alpha", "demo/../demo"),
        ("alpha", ".."),
    ):
        res = get_project_qa(spec, project)
        assert qa_not_found(res), (project, spec)
        assert res.headers.get("cache-control") == "no-store"


def test_project_qa_saves_answer_and_rebuilds_index(qa_workspace):
    res = put_project_qa({"answer": "S3 に置く", "selected": ["A"], "base_rev": project_rev()})

    assert res.status_code == 200
    assert res.json()["status"] == "回答済"
    assert res.json()["answer"] == "S3 に置く"
    assert [c["id"] for c in res.json()["choices"] if c["selected"]] == ["A"]
    assert qa_saved(qa_workspace)["answer"] == {"selected": ["A"], "text": "S3 に置く"}
    assert qa_saved(qa_workspace, "index.yaml")["questions"][0]["status"] == "回答済"


def test_project_qa_save_with_stale_rev_is_409_with_current(qa_workspace):
    # 会話が作業中でも同じ(受け口は会話の状態を見ない)
    stale = project_rev()
    put_project_qa({"answer": "先の回答", "base_rev": stale})
    before = qa_files(qa_workspace)

    res = put_project_qa({"answer": "後の回答", "base_rev": stale})

    assert res.status_code == 409
    assert res.json()["detail"] == "conflict"
    assert res.json()["current"]["answer"] == "先の回答"
    assert qa_files(qa_workspace) == before


def test_project_qa_save_rejects_refused_rewrites(qa_workspace):
    qa_write(qa_workspace, "Q-03.yaml", "id: Q-03\n")
    rev = project_rev()
    before = qa_files(qa_workspace)
    for question_id, selected in (
        ("Q-02", None),
        ("Q-03", None),
        ("Q-01", ["Z"]),
        ("Q-01", ["A", "B"]),
        ("Q-01", ["A"] * 28),
        ("Q-01", ["A" * 17]),
    ):
        res = put_project_qa({"answer": "", "selected": selected, "base_rev": rev}, question_id)
        assert res.status_code == 422, (question_id, selected)
    assert qa_files(qa_workspace) == before


def test_project_qa_save_returns_same_404_and_keeps_files(qa_workspace):
    qa_write(qa_workspace, "interview.yaml", QA_INTERVIEW, project="beta")
    qa_write(qa_workspace, "Q-01.yaml", qa_question(), project="beta")
    before = (qa_files(qa_workspace), qa_files(qa_workspace, "beta"))
    body = {"answer": "x", "base_rev": "1"}
    for question_id, spec, project in (
        ("Q-01", "demo", "nope"),
        ("Q-01", "none", "alpha"),
        ("Q-09", "demo", "alpha"),
        ("Q-01", "../../beta/.kiro/specs/demo", "alpha"),
        ("Q-01", "demo/../demo", "alpha"),
        ("Q-01", "..", "alpha"),
    ):
        res = put_project_qa(body, question_id, spec, project)
        assert qa_not_found(res), (question_id, spec, project)
    assert (qa_files(qa_workspace), qa_files(qa_workspace, "beta")) == before
    assert not file_io.exists(qa_workspace / "alpha" / ".kiro" / "specs" / "none")


def test_project_qa_save_ignores_path_in_body(qa_workspace):
    qa_write(qa_workspace, "interview.yaml", QA_INTERVIEW, project="beta")
    qa_write(qa_workspace, "Q-01.yaml", qa_question(), project="beta")
    before = qa_files(qa_workspace, "beta")
    body = {"path": f"../beta/{QA_PATH}", "answer": "x", "base_rev": project_rev()}

    assert put_project_qa(body).status_code == 200
    assert qa_files(qa_workspace, "beta") == before


# --- スペックと steering の読み出し ---

SPEC_NOT_FOUND = {"detail": "Not found"}
SPEC_TASKS = "# Tasks\n\n- [x] 1. one\n- [ ] 2. two\n"


@pytest.fixture
def spec_workspace(isolated_workspace):
    root = isolated_workspace
    for name in ("alpha", "beta"):
        file_io.make_dir(root / name)
    spec = root / "alpha" / ".kiro" / "specs" / "demo"
    file_io.make_dir(spec)
    file_io.write_text_atomic(
        spec / "spec.json",
        '{"phase": "tasks-generated", "approvals": {"requirements": {"approved": true},'
        ' "design": {"approved": true}, "tasks": {"approved": false}}}',
    )
    file_io.write_text_atomic(spec / "requirements.md", "# Requirements\n")
    file_io.write_text_atomic(spec / "tasks.md", SPEC_TASKS)
    steering = root / "alpha" / ".kiro" / "steering"
    file_io.make_dir(steering)
    file_io.write_text_atomic(steering / "product.md", "# Product\n")
    file_io.write_text_atomic(root / "alpha" / "secret.md", "secret")
    return root


def spec_not_found(res) -> bool:
    """経路が無いときの 404({"detail": "Not Found"})と区別するため、本文まで確かめる。"""
    return res.status_code == 404 and res.json() == SPEC_NOT_FOUND


def no_store(res) -> bool:
    return res.headers.get("cache-control") == "no-store"


def specs_of(project="alpha", agent=None) -> Answer:
    return call(routes.get_specs, project, agent_id=agent)


def spec_of(spec, project="alpha", agent=None) -> Answer:
    return call(routes.get_spec, project, spec, agent_id=agent)


def document_of(spec, name, project="alpha", agent=None) -> Answer:
    return call(routes.get_spec_document, project, spec, name, agent_id=agent)


def test_specs_list_returns_specs_of_project(spec_workspace):
    res = specs_of()

    assert res.status_code == 200
    assert no_store(res)
    [demo] = res.json()["specs"]
    assert demo["name"] == "demo"
    assert demo["phase"] == "tasks-generated"
    assert demo["tasks"] == {"state": "counted", "done": 1, "total": 2}
    assert "documents" not in demo


def test_specs_list_is_empty_without_specs_directory(spec_workspace):
    res = specs_of("beta")

    assert res.status_code == 200
    assert res.json() == {"specs": []}


def test_spec_detail_returns_progress_and_documents(spec_workspace):
    res = spec_of("demo")

    assert res.status_code == 200
    assert no_store(res)
    body = res.json()
    assert body["name"] == "demo"
    assert body["approvals"] == {"requirements": True, "design": True, "tasks": False}
    assert body["documents"] == ["requirements.md", "tasks.md"]


def test_specs_list_and_detail_return_change_size(spec_workspace):
    demo_json = spec_workspace / "alpha" / ".kiro" / "specs" / "demo" / "spec.json"

    [demo] = specs_of().json()["specs"]
    detail = spec_of("demo").json()
    assert ("change_size" in demo, demo.get("change_size")) == (True, None)
    assert ("change_size" in detail, detail.get("change_size")) == (True, None)

    data = json.loads(file_io.read_text(demo_json))
    data["change_size"] = "small"
    file_io.write_text_atomic(demo_json, json.dumps(data))

    [demo] = specs_of().json()["specs"]
    detail = spec_of("demo").json()
    assert demo.get("change_size") == "small"
    assert detail.get("change_size") == "small"


def test_spec_detail_lists_qa_record_and_reads_index(spec_workspace):
    spec = spec_workspace / "alpha" / ".kiro" / "specs" / "demo"
    file_io.make_dir(spec / "qa")
    file_io.write_text_atomic(spec / "qa" / "interview.yaml", "interview: demo\n")
    file_io.write_text_atomic(spec / "qa" / "index.yaml", "questions: []\n")
    file_io.write_text_atomic(spec / "qa.md", "# 旧い QA\n")

    body = spec_of("demo").json()
    assert body["documents"] == ["requirements.md", "tasks.md", "qa", "qa/index.yaml", "qa.md"]

    res = document_of("demo", "qa/index.yaml")
    assert res.status_code == 200
    assert no_store(res)
    assert res.json() == {"name": "qa/index.yaml", "text": "questions: []\n"}
    # 旧い形式の QA ファイルは普通の書類として読める
    assert document_of("demo", "qa.md").json() == {"name": "qa.md", "text": "# 旧い QA\n"}
    # QA の記録を表す名前と、一覧のファイルのほかの QA のファイルは、書類として読めない
    for name in ("qa", "qa/", "qa/interview.yaml", "qa/../qa.md"):
        res = document_of("demo", name)
        assert spec_not_found(res), (name, res.status_code, res.json())


def test_spec_detail_ignores_qa_folder_symlinked_outside(spec_workspace):
    outside = spec_workspace / "outside-qa"
    file_io.make_dir(outside)
    file_io.write_text_atomic(outside / "index.yaml", "外\n")
    file_io.make_symlink(spec_workspace / "alpha" / ".kiro" / "specs" / "demo" / "qa", outside)

    body = spec_of("demo").json()
    assert body["documents"] == ["requirements.md", "tasks.md"]
    res = document_of("demo", "qa/index.yaml")
    assert spec_not_found(res), (res.status_code, res.json())


def test_spec_document_returns_text(spec_workspace):
    res = document_of("demo", "tasks.md")

    assert res.status_code == 200
    assert no_store(res)
    assert res.json() == {"name": "tasks.md", "text": SPEC_TASKS}


def test_steering_list_and_file(spec_workspace):
    files = call(routes.get_steering, "alpha")
    assert files.status_code == 200
    assert no_store(files)
    assert [f["name"] for f in files.json()["files"]] == ["product.md"]

    res = call(routes.get_steering_file, "alpha", "product.md")
    assert res.status_code == 200
    assert no_store(res)
    assert res.json() == {"name": "product.md", "text": "# Product\n"}


def test_steering_list_is_empty_without_steering_directory(spec_workspace):
    assert call(routes.get_steering, "beta").json() == {"files": []}


def test_spec_reads_return_same_404_for_every_failure(spec_workspace):
    file_io.write_atomic(spec_workspace / "alpha" / ".kiro" / "steering" / "binary.md", b"\xff\xfe")
    reads = [
        # 無いプロジェクト
        (routes.get_specs, "nope"),
        (routes.get_spec, "nope", "demo"),
        (routes.get_spec_document, "nope", "demo", "tasks.md"),
        (routes.get_steering, "nope"),
        (routes.get_steering_file, "nope", "product.md"),
        # 無いスペック、無い書類
        (routes.get_spec, "alpha", "none"),
        (routes.get_spec_document, "alpha", "none", "tasks.md"),
        (routes.get_spec_document, "alpha", "demo", "design.md"),
        (routes.get_steering_file, "alpha", "tech.md"),
        # 形の外の名前
        (routes.get_spec, "alpha", "Demo"),
        (routes.get_spec_document, "alpha", "demo", "spec.json"),
        (routes.get_steering_file, "alpha", "notes.txt"),
        # `..` を含む名前
        (routes.get_spec_document, "alpha", "demo", "../../../secret.md"),
        (routes.get_steering_file, "alpha", "../../secret.md"),
        (routes.get_spec, "alpha", ".."),
        (routes.get_spec_document, "alpha", "..", "secret.md"),
        (routes.get_spec, "alpha", "a..b"),
        # 読めない
        (routes.get_steering_file, "alpha", "binary.md"),
    ]
    for handler, *args in reads:
        res = call(handler, *args)
        assert spec_not_found(res), (handler.__name__, args, res.status_code, res.json())
        assert no_store(res), (handler.__name__, args)


def test_spec_reads_return_new_content_after_change(spec_workspace):
    assert document_of("demo", "tasks.md").json()["text"] == SPEC_TASKS

    changed = "# Tasks\n\n- [x] 1. one\n- [x] 2. two\n"
    file_io.write_text_atomic(
        spec_workspace / "alpha" / ".kiro" / "specs" / "demo" / "tasks.md", changed
    )

    assert document_of("demo", "tasks.md").json()["text"] == changed
    assert spec_of("demo").json()["tasks"] == {"state": "counted", "done": 2, "total": 2}
