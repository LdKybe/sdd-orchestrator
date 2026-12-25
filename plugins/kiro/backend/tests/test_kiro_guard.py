"""フックの入口 kiro_spec.guard.main のテスト(kiro-orchestration)。

フックの入力の JSON を流し、終了コード(0 = 通す、2 = 断る)と標準エラーの理由を見る。
役ごとの決まり(actor・area・judge)の全部の組は、差分テスト test_kiro_guard_lean.py が Lean の
モデルと比べる。
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from kiro_spec import files, guard

PASS, REFUSED = 0, 2
SESSION = "0b7c9a52-6f0e-4c0e-9d43-1f1f6f1f2a11"
PROJECT = "/work/app"

QA = f"{PROJECT}/.kiro/specs/chat/qa/Q-01.yaml"
MODEL = f"{PROJECT}/lean/Models/Chat/Defs.lean"
CODE = f"{PROJECT}/src/chat.py"

ROLES = ["spec-manager", "designer", "implementer", "validator", "reflector"]
WRITES = [
    ("Write", "file_path"),
    ("Edit", "file_path"),
    ("MultiEdit", "file_path"),
    ("NotebookEdit", "notebook_path"),
]


@dataclass
class Hook:
    """フックを 1 回呼ぶ。`role` は呼んだエージェントの種類(会話そのものなら None)。"""

    marks: Path

    def run(self, text: str, *flags: str, **deps) -> tuple[int, str]:
        err = io.StringIO()
        code = guard.main(["hook", *flags], guard.Deps(io.StringIO(text), err, self.marks, **deps))
        return code, err.getvalue()

    def call(
        self,
        role: str | None,
        tool: str,
        *flags: str,
        cwd: str = PROJECT,
        session: str = SESSION,
        **tool_input,
    ):
        data = {
            "session_id": session,
            "cwd": cwd,
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": tool_input,
        }
        if role is not None:
            data |= {"agent_id": "a1", "agent_type": role}
        return self.run(json.dumps(data), *flags)

    def code(self, role: str | None, tool: str, *flags: str, **kw) -> int:
        return self.call(role, tool, *flags, **kw)[0]


@pytest.fixture
def hook(mem_dir):
    return Hook(mem_dir / "kiro" / "orchestrating")


# --- 統括者 ---


@pytest.mark.parametrize(("tool", "key"), WRITES)
def test_the_orchestrator_cannot_write_anywhere(hook, tool, key):
    for path in (QA, CODE):
        assert hook.code(None, tool, "--orchestrator", **{key: path}) == REFUSED


@pytest.mark.parametrize("tool", ["Bash", "Monitor", "PowerShell"])
def test_the_orchestrator_cannot_run_commands(hook, tool):
    assert hook.code(None, tool, "--orchestrator", command="ls") == REFUSED


@pytest.mark.parametrize("tool", ["Agent", "Task"])
def test_the_orchestrator_calls_every_role_and_no_one_else(hook, tool):
    for role in ROLES:
        assert hook.code(None, tool, "--orchestrator", subagent_type=f"kiro:{role}") == PASS
    assert hook.code(None, tool, "--orchestrator", subagent_type="general-purpose") == REFUSED
    # 相手を省いた呼び出しは、役でない相手
    assert hook.code(None, tool, "--orchestrator", prompt="調べて") == REFUSED


def test_the_orchestrators_hook_does_not_bind_the_agents_it_called(hook):
    assert hook.code("kiro:designer", "Write", "--orchestrator", file_path=CODE) == PASS


# --- 役のエージェント ---


def test_the_spec_manager_writes_only_qa_records(hook):
    assert hook.code("kiro:spec-manager", "Write", file_path=QA) == PASS
    for path in (MODEL, CODE, f"{PROJECT}/.kiro/specs/chat/tasks.md"):
        assert hook.code("kiro:spec-manager", "Write", file_path=path) == REFUSED


def test_the_spec_manager_calls_its_three_roles(hook):
    codes = {r: hook.code("kiro:spec-manager", "Agent", subagent_type=f"kiro:{r}") for r in ROLES}
    assert codes == {
        "spec-manager": REFUSED,
        "designer": PASS,
        "implementer": PASS,
        "validator": PASS,
        "reflector": REFUSED,
    }
    assert hook.code("kiro:spec-manager", "Agent", subagent_type="Explore") == REFUSED


def test_the_designer_writes_everything(hook):
    for path in (QA, MODEL, CODE):
        assert hook.code("kiro:designer", "Edit", file_path=path) == PASS


def test_the_implementer_writes_neither_qa_records_nor_models(hook):
    assert hook.code("kiro:implementer", "Write", file_path=CODE) == PASS
    for tool, key in WRITES:
        assert hook.code("kiro:implementer", tool, **{key: QA}) == REFUSED
        assert hook.code("kiro:implementer", tool, **{key: MODEL}) == REFUSED


@pytest.mark.parametrize("role", ["designer", "implementer", "validator"])
def test_the_team_calls_helpers_but_no_role(hook, role):
    assert hook.code(f"kiro:{role}", "Agent", subagent_type="general-purpose") == PASS
    for target in ROLES:
        assert hook.code(f"kiro:{role}", "Agent", subagent_type=f"kiro:{target}") == REFUSED


@pytest.mark.parametrize("role", ROLES)
def test_every_role_uses_commands_skills_and_reading_tools(hook, role):
    assert hook.code(f"kiro:{role}", "Bash", command="ls") == PASS
    assert hook.code(f"kiro:{role}", "Skill", skill="kiro:impl") == PASS
    assert hook.code(f"kiro:{role}", "Read", file_path=QA) == PASS


def test_the_orchestrator_reads(hook):
    assert hook.code(None, "Read", "--orchestrator", file_path=CODE) == PASS


# --- 道筋 ---


@pytest.mark.parametrize(
    "path",
    [
        "/work/.worktrees/app/chat/.kiro/specs/chat/qa/Q-01.yaml",  # 作業用フォルダの中
        f"{PROJECT}/src/../.kiro/./specs//chat/qa/Q-01.yaml",
        ".kiro/specs/chat/qa/Q-01.yaml",
        "src/../.kiro/specs/chat/qa/Q-01.yaml",
    ],
)
def test_the_implementer_cannot_reach_a_qa_record_by_another_spelling(hook, path):
    assert hook.code("kiro:implementer", "Write", file_path=path) == REFUSED


def test_going_up_leaves_only_the_last_folder(hook):
    path = f"{PROJECT}/.kiro/specs/chat/notes/../qa/Q-01.yaml"
    assert hook.code("kiro:implementer", "Write", file_path=path) == REFUSED


def test_a_path_that_leaves_the_qa_folder_is_not_a_qa_record(hook):
    path = f"{PROJECT}/.kiro/specs/chat/qa/../tasks.md"
    assert hook.code("kiro:implementer", "Write", file_path=path) == PASS
    assert hook.code("kiro:spec-manager", "Write", file_path=path) == REFUSED


def test_a_relative_path_is_read_from_the_callers_folder(hook):
    folder = f"{PROJECT}/.kiro/specs/chat"
    assert hook.code("kiro:implementer", "Write", cwd=folder, file_path="qa/Q-01.yaml") == REFUSED
    assert hook.code("kiro:spec-manager", "Write", cwd=folder, file_path="qa/Q-01.yaml") == PASS


def test_an_absolute_path_is_read_as_it_is(hook):
    folder = f"{PROJECT}/.kiro/specs/chat/qa"
    assert hook.code("kiro:implementer", "Write", cwd=folder, file_path=CODE) == PASS


@pytest.mark.parametrize(
    ("cwd", "path"),
    [
        (r"E:\work\app", r"E:\work\app\.kiro\specs\chat\qa\Q-01.yaml"),
        (r"E:\work\app", "E:/work/app/.kiro/specs/chat/qa/Q-01.yaml"),
        (r"E:\work\app", r".kiro\specs\chat\qa\Q-01.yaml"),
        (r"E:\work\app\.kiro\specs\chat", r"notes\..\qa\Q-01.yaml"),
        (r"\\server\app", r"\\server\app\.kiro\specs\chat\qa\Q-01.yaml"),
    ],
)
def test_a_windows_path_to_a_qa_record_is_found(hook, cwd, path):
    assert hook.code("kiro:implementer", "Write", cwd=cwd, file_path=path) == REFUSED
    assert hook.code("kiro:spec-manager", "Write", cwd=cwd, file_path=path) == PASS


def test_an_absolute_windows_path_is_read_as_it_is(hook):
    folder = r"E:\work\app\.kiro\specs\chat\qa"
    path = r"E:\work\app\src\chat.py"
    assert hook.code("kiro:implementer", "Write", cwd=folder, file_path=path) == PASS
    model = r"E:\work\app\lean\Models\Chat\Defs.lean"
    assert hook.code("kiro:implementer", "Write", cwd=folder, file_path=model) == REFUSED


def test_a_backslash_is_a_part_of_a_name_elsewhere(hook):
    path = PROJECT + r"/.kiro\specs\chat\qa\Q-01.yaml"
    assert hook.code("kiro:implementer", "Write", file_path=path) == PASS


# --- 統括の印 ---


def test_a_conversation_that_started_orchestrating_stays_the_orchestrator(hook):
    assert hook.code(None, "Write", file_path=CODE) == PASS  # 印の無い、ふつうの会話
    assert hook.code(None, "Read", "--orchestrator", file_path=CODE) == PASS
    assert [path.name for path in files.list_dir(hook.marks)] == [SESSION]
    assert hook.code(None, "Write", file_path=CODE) == REFUSED
    # 印は会話そのものだけに効く
    assert hook.code("kiro:designer", "Write", file_path=CODE) == PASS


def test_every_conversation_gets_its_own_mark(hook):
    for session in (SESSION, "Session_B-2"):
        assert hook.code(None, "Read", "--orchestrator", session=session, file_path=CODE) == PASS
        assert hook.code(None, "Write", session=session, file_path=CODE) == REFUSED


def test_marking_again_keeps_the_mark_as_it_is(hook):
    mark = hook.marks / SESSION
    files.write_text_atomic(mark, "前からある中身")
    assert hook.code(None, "Read", "--orchestrator", file_path=CODE) == PASS
    assert files.read_text(mark) == "前からある中身"


def test_the_marks_are_kept_in_the_settings_folder(monkeypatch, mem_dir):
    config = mem_dir / "config"
    assert guard.marks_dir({"CLAUDE_CONFIG_DIR": str(config)}) == config / "kiro/orchestrating"
    monkeypatch.setenv("HOME", str(mem_dir / "home"))
    assert guard.marks_dir({}) == mem_dir / "home/.claude/kiro/orchestrating"


def test_another_conversations_mark_does_not_bind_this_one(hook):
    files.write_text_atomic(hook.marks / "another-session", "")
    assert hook.code(None, "Write", file_path=CODE) == PASS


def test_an_agents_call_does_not_mark_the_conversation(hook):
    assert hook.code("kiro:designer", "Read", "--orchestrator", file_path=CODE) == PASS
    assert hook.code(None, "Write", file_path=CODE) == PASS


def test_the_orchestrator_is_refused_even_when_the_mark_cannot_be_written(hook):
    files.write_text_atomic(hook.marks.parent, "フォルダではない")
    assert hook.code(None, "Write", "--orchestrator", file_path=CODE) == REFUSED


def test_a_write_is_refused_when_the_marks_cannot_be_read(hook):
    # 自分を指すリンク。辿れないので、印があるかどうかを確かめられない
    files.make_dir(hook.marks.parent)
    files.make_symlink(hook.marks, hook.marks)
    code, reason = hook.call(None, "Write", file_path=CODE)
    assert code == REFUSED
    assert "統括の印" in reason


# --- 理由の文 ---


@pytest.mark.parametrize(
    ("role", "tool", "flags", "tool_input", "told"),
    [
        (None, "Bash", ["--orchestrator"], {"command": "ls"}, ["コマンド", "kiro:spec-manager"]),
        (None, "Agent", ["--orchestrator"], {"subagent_type": "Explore"}, ["kiro:reflector"]),
        ("kiro:spec-manager", "Write", [], {"file_path": CODE}, ["QA の記録", "設計者か実装者"]),
        (
            "kiro:spec-manager",
            "Agent",
            [],
            {"subagent_type": "kiro:reflector"},
            ["スペック管理者が呼び出せる"],
        ),
        ("kiro:validator", "Agent", [], {"subagent_type": "kiro:designer"}, ["最終検証者は"]),
        (
            "general-purpose",
            "Agent",
            [],
            {"subagent_type": "kiro:designer"},
            ["サブエージェントは"],
        ),
        ("kiro:implementer", "Write", [], {"file_path": QA}, ["QA", "スペック管理者に上げて"]),
        ("kiro:implementer", "Write", [], {"file_path": MODEL}, ["Lean", "スペック管理者に上げて"]),
    ],
)
def test_a_refusal_says_what_was_refused_and_where_to_go(hook, role, tool, flags, tool_input, told):
    code, reason = hook.call(role, tool, *flags, **tool_input)
    assert code == REFUSED
    for part in told:
        assert part in reason


def test_a_passed_call_says_nothing(hook):
    assert hook.call(None, "Write", file_path=CODE) == (PASS, "")


# --- 読めない入力 ---


@pytest.mark.parametrize(
    ("text", "missing"),
    [
        ("", "JSON で"),
        ("{", "JSON で"),
        ("[]", "JSON の形"),
        ("{}", "session_id"),
        ('{"session_id": "s", "cwd": "/w", "tool_name": "Write"}', "tool_input"),
        ('{"session_id": "s", "cwd": "/w", "tool_name": "Write", "tool_input": {}}', "file_path"),
        (
            '{"session_id": "s", "tool_name": "Write", "tool_input": {"file_path": "a"}}',
            "cwd",
        ),
        (
            '{"session_id": "s", "cwd": "/", "tool_name": "Task",'
            ' "tool_input": {"subagent_type": 1}}',
            "subagent_type",
        ),
        (
            '{"session_id": "s", "cwd": "/w", "agent_type": 1, "tool_name": "Read",'
            ' "tool_input": {}}',
            "agent_type",
        ),
        ('{"cwd": "/w", "tool_name": "Read", "tool_input": {}}', "session_id"),
        ('{"session_id": "../s", "cwd": "/w", "tool_name": "Read", "tool_input": {}}', "形が違い"),
    ],
)
@pytest.mark.parametrize("flags", [[], ["--orchestrator"]])
def test_an_unreadable_input_is_refused_with_a_reason(hook, text, missing, flags):
    code, reason = hook.run(text, *flags)
    assert code == REFUSED
    assert missing in reason


# --- 呼び出しと見る道具の一覧 ---


def test_a_tool_added_to_the_list_is_judged_as_a_spawn(hook):
    data = {
        "session_id": SESSION,
        "cwd": PROJECT,
        "agent_type": "kiro:designer",
        "tool_name": "mcp__desktop__start_session",
        "tool_input": {"subagent_type": "kiro:implementer"},
    }
    text = json.dumps(data)
    assert hook.run(text)[0] == PASS
    tools = {**guard.SPAWN_TOOLS, "mcp__desktop__start_session": "subagent_type"}
    assert hook.run(text, spawn_tools=tools)[0] == REFUSED
