"""フックの入口(hooks/qa-check)が qa-check hook に渡す書き込みの、2 段目の判定のテスト。

入口(1 段目)は書いた先のパスを grep で広めに絞り、当たった書き込みを qa-check hook に渡す。
qa-check hook(kiro_spec.qa_check.run_hook)がパスを正規化して判定し直し、QA の記録でない物は
何も伝えずに 0 で終わる(6.4)。ここでは run_hook に同じ入力を渡して、次を確かめる。

- QA の記録でない書き込み(1 段目で外れる物も、1 段目で当たる物も)は、何も伝えずに 0 で終わり、
  一覧も作らない
- QA の記録への書き込みは、正規化していないパス(`..`、`.`、`//`)や相対パスでも取りこぼさず、
  書いた道具(Write・Edit・MultiEdit)によらず検査して、誤りを 2 と標準エラーで伝える(6.2)

台本そのもの(入口の grep、qa-check が無い・動かないときの 2、bin/qa-check の起動の仕方)は、
test_kiro_boundary_bin_qa_check.py が本物のプロセスで確かめる。
"""

import json
from pathlib import Path

import pytest
from kiro_spec import files, qa_check, qa_yaml

pytestmark = pytest.mark.usefixtures("fake_file_sync")

INTERVIEW = "demo"


def qa_rel(name: str, interview: str = INTERVIEW) -> str:
    return f".kiro/specs/{interview}/qa/{name}"


def hook_input(file_path: str, tool_name: str = "Write", content: str = "…") -> str:
    """1.4 で実測した PostToolUse の入力の形(Claude Code が送る 1 行の JSON)。"""
    if tool_name == "Write":
        tool_input = {"file_path": file_path, "content": content}
    elif tool_name == "MultiEdit":
        tool_input = {"file_path": file_path, "edits": [{"old_string": "a", "new_string": "b"}]}
    else:
        tool_input = {"file_path": file_path, "old_string": "a", "new_string": "b"}
    payload = {
        "session_id": "00000000-0000-0000-0000-000000000001",
        "transcript_path": "/tmp/transcript.jsonl",
        "cwd": "/home/node/workspace/project",
        "prompt_id": "p",
        "permission_mode": "default",
        "effort": "medium",
        "hook_event_name": "PostToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": {"filePath": file_path, "originalFile": None},
        "tool_use_id": "toolu_1",
        "duration_ms": 3,
    }
    return json.dumps(payload, ensure_ascii=False)


@pytest.fixture
def project(mem_dir: Path) -> Path:
    """面談のファイルは正しく、質問のファイルが誤っている一時のプロジェクト。"""
    root = mem_dir / "project"
    qa = root / qa_rel("")
    files.make_dir(qa)
    interview = {
        "interview": INTERVIEW,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": [],
        "assumptions": [],
        "version": 1,
    }
    files.write_text_atomic(qa / "interview.yaml", qa_yaml.dump(interview))
    files.write_text_atomic(
        qa / "Q-01.yaml", "id: Q-01\ninterview: demo\ntitle: 件名\nstatus: 済み\nversion: 1\n"
    )
    return root


def run_hook(stdin: str, project: Path) -> tuple[int, str, str]:
    result = qa_check.run_hook(stdin, {"CLAUDE_PROJECT_DIR": str(project)})
    return result.code, result.stdout, result.stderr


def placed(path: str, project: Path) -> str:
    """例のパスの `/p` を、一時のプロジェクトの場所に置き換える。"""
    return path.replace("/p/", f"{project}/", 1) if path.startswith("/p/") else path


# 1 段目(入口の grep)で外れる書き込み。
NOT_QA_PATHS = [
    "/p/app/backend/app/main.py",
    "/p/.kiro/specs/demo/requirements.md",
    "/p/.kiro/specs/demo/qa.md",
    "/p/.kiro/specs/demo/qa/notes.md",
    "/p/.kiro/specs/demo/qa/Q-01.yaml.bak",
    "/p/.kiro/specs/demo/qa/other.yaml",
    "/p/config/qa/settings.yaml",
    "/p/.kiro/specs/demo/Q-01.yaml",
    # QA の記録に似ているが、.kiro の後に specs、その後に /qa/ が無い
    "/p/.kiro/steering/qa/Q-01.yaml",
    "/p/kiro/specs/demo/qa/Q-01.yaml",
    "/p/docs/qa/interview.yaml",
    "/p/qa/myproj/config/index.yaml",
]

# 1 段目では当たって qa-check を起動するが、2 段目で QA の記録でないと分かる書き込み。
NEAR_QA_PATHS = [
    "/p/.kiro/specs/demo/qa/sub/Q-01.yaml",
    "/p/.kiro/specs/Demo/qa/Q-01.yaml",
    "/p/.kiro/specs/demo/qa/../Q-01.yaml",
]


@pytest.mark.parametrize("file_path", NOT_QA_PATHS + NEAR_QA_PATHS)
def test_hook_ignores_writes_that_are_not_qa_records(file_path, project):
    assert run_hook(hook_input(placed(file_path, project)), project) == (0, "", "")  # 6.4
    assert not files.exists(project / qa_rel("index.yaml"))


@pytest.mark.parametrize("tool_name", ["Edit", "MultiEdit"])
def test_hook_ignores_other_files_for_edit_tools(tool_name, project):
    stdin = hook_input(placed(NOT_QA_PATHS[0], project), tool_name)
    assert run_hook(stdin, project) == (0, "", "")


def test_hook_ignores_qa_paths_that_only_appear_in_the_content(project):
    # 書いた内容の中に QA の記録のパスと "file_path" があっても、書いた先でなければ扱わない。
    content = json.dumps({"file_path": f"{project}/{qa_rel('Q-01.yaml')}"})
    stdin = hook_input(f"{project}/docs/notes.md", content=content)
    assert run_hook(stdin, project) == (0, "", "")


QA_PATHS = [
    "/p/.kiro/specs/demo/qa/Q-01.yaml",
    "/p/.kiro/specs/demo/qa/interview.yaml",
    "/p/.kiro/specs/demo/qa/index.yaml",
    ".kiro/specs/demo/qa/Q-01.yaml",
    # 正規化していないパスも取りこぼさない
    "/p/.kiro/specs/demo/qa/../qa/Q-01.yaml",
    "/p/.kiro/specs/demo/./qa/Q-01.yaml",
    "/p/x/../.kiro/specs/demo/qa/Q-01.yaml",
    "/p//.kiro/specs/demo/qa//Q-01.yaml",
    "/p/.kiro/./specs/demo/qa/Q-01.yaml",
    "/p/.kiro//specs/demo/qa/Q-01.yaml",
    "./.kiro/specs/demo/qa/Q-01.yaml",
    "../project/.kiro/specs/demo/qa/index.yaml",
]


@pytest.mark.parametrize("file_path", QA_PATHS)
@pytest.mark.parametrize("tool_name", ["Write", "Edit", "MultiEdit"])
def test_hook_checks_writes_to_qa_records(file_path, tool_name, project):
    code, out, err = run_hook(hook_input(placed(file_path, project), tool_name), project)
    assert code == 2  # 6.2
    assert out == ""
    assert f"{qa_rel('Q-01.yaml')}: status: " in err
