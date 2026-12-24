"""kiro の API のワークツリーの写し(`?agent=`)。本体の test_worktree_api.py のスペックと QA の口の
節を、新しい道筋で写した物。受け口の関数を直に呼ぶ(呼び方の助けは test_kiro_api)。ワークツリーの
作り・消しは本体の土台の偽物が受け持つ。`?agent=` の読み取りは
test_kiro_boundary_http_routes.py。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from kiro_spec import files, guard, qa_yaml
from test_kiro_api import (
    QA_INTERVIEW,
    call,
    document_of,
    get_project_qa,
    put_project_qa,
    qa_question,
    routes,
    spec_of,
    specs_of,
)

from app import write_watch
from tests.chat_helpers import change_entry, start_chat

pytestmark = pytest.mark.usefixtures("fake_git", "fake_file_sync")


@pytest.fixture
def workspace(isolated_workspace):
    for name in ("alpha", "beta"):
        files.make_dir(isolated_workspace / name)
    return isolated_workspace


# --- 6.3 スペックと QA の口 ----------

SPEC_SPEC_JSON = '{"phase": "requirements-generated", "approvals": {}}'


def put_spec(directory: Path, name: str = "demo", text: str = "# 要件\n") -> None:
    folder = directory / ".kiro" / "specs" / name
    files.make_dir(folder)
    files.write_text_atomic(folder / "spec.json", SPEC_SPEC_JSON)
    files.write_text_atomic(folder / "requirements.md", text)


def put_qa(directory: Path, name: str = "demo") -> None:
    folder = directory / ".kiro" / "specs" / name / "qa"
    files.make_dir(folder)
    files.write_text_atomic(
        folder / "interview.yaml", qa_yaml.dump({**QA_INTERVIEW, "interview": name})
    )
    files.write_text_atomic(folder / "Q-01.yaml", qa_yaml.dump(qa_question(interview=name)))


def names(res) -> list[str]:
    assert res.status_code == 200, res.json()
    return [s["name"] for s in res.json()["specs"]]


def test_spec_reads_follow_the_agent_worktree(workspace):
    a = start_chat("alpha")
    tree = Path(a["worktree"])
    put_spec(workspace / "alpha", "main-only", "# 本体\n")
    put_spec(tree, "demo", "# ワークツリー\n")
    assert names(specs_of(agent=a["id"])) == ["demo"]
    assert spec_of("demo", agent=a["id"]).status_code == 200
    doc = document_of("demo", "requirements.md", agent=a["id"]).json()
    assert doc["text"] == "# ワークツリー\n"
    # 付けなければ本体のまま
    assert names(specs_of()) == ["main-only"]
    assert spec_of("demo").status_code == 404


def test_spec_qa_reads_and_saves_in_the_agent_worktree(workspace):
    a = start_chat("alpha")
    tree = Path(a["worktree"])
    put_qa(tree)
    record = get_project_qa(agent=a["id"])
    assert record.status_code == 200, record.json()
    rev = next(x["rev"] for x in record.json()["questions"] if x["id"] == "Q-01")
    body = {"answer": "手元で", "selected": ["A"], "base_rev": rev}
    res = put_project_qa(body, agent=a["id"])
    assert res.status_code == 200, res.json()
    saved = files.read_text(tree / ".kiro/specs/demo/qa/Q-01.yaml")
    assert "手元で" in saved
    assert not files.exists(workspace / "alpha" / ".kiro")
    # 付けなければ本体を見る(本体には無い)
    assert get_project_qa().status_code == 404


def test_agent_of_another_project_or_without_worktree_is_404(workspace):
    other = start_chat("beta")
    put_spec(Path(other["worktree"]))
    gone = start_chat("alpha")
    put_spec(Path(gone["worktree"]))
    files.remove_tree(gone["worktree"])
    for aid in (other["id"], gone["id"], "nobody"):
        for res in (
            specs_of(agent=aid),
            spec_of("demo", agent=aid),
            document_of("demo", "requirements.md", agent=aid),
        ):
            assert res.status_code == 404 and res.json() == {"detail": "Not found"}, aid
        res = get_project_qa(agent=aid)
        assert res.status_code == 404 and res.json() == {"detail": "QA file not found"}
        res = put_project_qa({"answer": "x", "base_rev": "r"}, agent=aid)
        assert res.status_code == 404 and res.json() == {"detail": "QA file not found"}


def test_session_qa_reads_and_writes_inside_the_agent_worktree(workspace):
    a = start_chat("alpha")
    tree = Path(a["worktree"])
    put_qa(tree)
    record = call(routes.get_qa, a["id"], str(tree / ".kiro/specs/demo/qa"))
    assert record.status_code == 200, record.json()
    rev = next(x["rev"] for x in record.json()["questions"] if x["id"] == "Q-01")
    body = {"answer": "会話から", "selected": ["A"], "base_rev": rev, "path": ".kiro/specs/demo/qa"}
    res = call(routes.put_qa_answer, a["id"], "Q-01", body=(routes.QaAnswer, body))
    assert res.status_code == 200, res.json()
    assert "会話から" in files.read_text(tree / ".kiro/specs/demo/qa/Q-01.yaml")


# --- 一覧の作業中と、スペックを進めている会話の口 ----------

SPLIT_NAMES = [
    "split-one",
    "split-two",
    "split-three",
    "split-four",
    "split-five",
    "split-six",
    "split-seven",
    "split-eight",
]


def leading(*specs: str, title: str = "カートを作る") -> dict:
    """スペックを進めている会話。"""
    chat = start_chat("alpha", title=title)
    for spec in specs:
        write_watch.wrote(chat["id"], f".kiro/specs/{spec}/spec.json", "Write")
    return chat


def put_split(directory: Path, name: str) -> None:
    """聞き取りの記録だけが残った分割済みのフォルダ(分割の印つき)。"""
    folder = directory / ".kiro" / "specs" / name
    files.make_dir(folder / "qa")
    files.write_text_atomic(folder / "qa" / "interview.yaml", "interview: x\n")
    files.write_text_atomic(
        folder / "split.json", '{"split_into": ["a", "b"], "date": "2026-12-01"}'
    )


def listed(agent: str | None = None) -> list[tuple[str, dict | None]]:
    res = specs_of(agent=agent)
    assert res.status_code == 200, res.json()
    return sorted((s["name"], s["work"]) for s in res.json()["specs"])


def test_split_folders_are_in_neither_list(workspace):
    # 6.1: 分割の印のあるフォルダは、一覧にも会話を指定した一覧にも出ない
    a = leading("split-one")
    tree = Path(a["worktree"])
    for name in SPLIT_NAMES:
        put_split(workspace / "alpha", name)
        put_split(tree, name)
    put_spec(workspace / "alpha", "kept")
    put_spec(tree, "kept")
    assert listed() == [("kept", None)]
    assert listed(a["id"]) == [("kept", None)]


def test_the_chat_copy_without_changes_is_a_work_row(workspace):
    # 進めている会話の写しのスペックは、本体と同じ中身でも作業中の行になる
    a = leading("same", "new-one")
    tree = Path(a["worktree"])
    put_spec(workspace / "alpha", "same")
    put_spec(tree, "same")
    put_spec(workspace / "alpha", "main-only")
    put_spec(tree, "new-one")
    work = {"session": a["id"], "title": "カートを作る", "worktree": True}
    assert listed() == [("main-only", None), ("new-one", work), ("same", work)]
    # 指定のある一覧は今までどおり、そのワークツリーだけを読む(作業中の欄は空)
    assert listed(a["id"]) == [("new-one", None), ("same", None)]


def test_the_row_of_a_chat_without_worktree_reads_the_main_copy(workspace):
    # 作業用フォルダの無くなった会話の行は、本体から読み、写しを開かない印(worktree: false)を付ける
    a = leading("demo")
    put_spec(workspace / "alpha", "demo")
    files.remove_tree(a["worktree"])
    assert listed() == [("demo", {"session": a["id"], "title": "カートを作る", "worktree": False})]


def test_a_worktree_copy_that_cannot_be_read_is_warned(workspace, caplog):
    # 作業用フォルダがあるのに読めないときは、本体から読み、読めなかったフォルダを警告に残す
    a = leading("demo")
    put_spec(workspace / "alpha", "demo")
    assert listed() == [("demo", {"session": a["id"], "title": "カートを作る", "worktree": False})]
    assert a["worktree"] in caplog.text


def test_the_row_of_an_ended_chat_is_the_main_row(workspace):
    # 会話が終了したスペックは本体の行に戻る(本体に無ければ出ない)
    a = leading("shared", "tree-only")
    tree = Path(a["worktree"])
    put_spec(workspace / "alpha", "shared")
    put_spec(tree, "shared", "# 作業中\n")
    put_spec(tree, "tree-only")
    change_entry(a["id"], ended_at=1.0)
    assert listed() == [("shared", None)]


def test_spec_list_row_agent_opens_worktree_documents_and_qa(workspace):
    # 作業中の行の会話の id で、詳細・書類・QA の口がそのワークツリーを返す
    a = leading("shared")
    tree = Path(a["worktree"])
    put_spec(workspace / "alpha", "shared", "# 本体の shared\n")
    put_spec(tree, "shared", "# 作業中の shared\n")
    put_qa(tree, "shared")
    [row] = specs_of().json()["specs"]
    agent = row["work"]["session"]
    assert "qa" in spec_of("shared", agent=agent).json()["documents"]
    doc = document_of("shared", "requirements.md", agent=agent).json()
    assert doc["text"] == "# 作業中の shared\n"
    record = get_project_qa("shared", agent=agent)
    assert record.status_code == 200, record.json()
    # 付けなければ本体のまま
    assert document_of("shared", "requirements.md").json()["text"] == "# 本体の shared\n"


def owner(spec: str, project: str = "alpha", agent: str | None = None):
    return call(routes.get_spec_owner, project, spec, agent_id=agent)


def test_owner_endpoint_returns_the_chat(workspace):
    a = leading("demo")
    put_spec(workspace / "alpha", "demo")
    put_spec(workspace / "alpha", "quiet")
    chat = {"agent": a["id"], "name": "カートを作る", "ended": False, "orchestrating": False}
    res = owner("demo")
    assert res.status_code == 200, res.json()
    assert res.headers["cache-control"] == "no-store"
    assert res.json() == {"owner": chat}
    assert owner("quiet").json() == {"owner": None}
    marks = guard.marks_dir(os.environ)
    files.make_dir(marks)
    files.write_atomic(marks / a["id"], b"")
    assert owner("demo").json() == {"owner": {**chat, "orchestrating": True}}
    # 終了した会話も返す(「会話に戻る」で読める)
    change_entry(a["id"], ended_at=1.0)
    assert owner("demo").json()["owner"]["ended"] is True


def test_owner_endpoint_checks_the_spec_in_the_agent_worktree(workspace):
    a = leading("demo")
    put_spec(Path(a["worktree"]), "demo")
    # 本体には無いスペックなので、指定が無ければほかの口と同じ 404
    for res in (
        owner("demo"),
        owner("demo", "nope"),
        owner("Demo"),
        owner(".."),
        owner("demo", agent=start_chat("beta")["id"]),
    ):
        assert res.status_code == 404 and res.json() == {"detail": "Not found"}
    res = owner("demo", agent=a["id"])
    assert res.status_code == 200, res.json()
    assert res.json()["owner"]["agent"] == a["id"]
