"""Web チャットの起動の道具(mcp__handoff__spawn_agent)の呼び出しを、フックの入口
kiro_spec.guard.main が、エージェントの呼び出しとして判定すること(restore-subsession-nesting 1.4)。

相手は、道具の入力の `agent` から読む。規則そのもの(judge)は test_kiro_guard.py と差分テストが
確かめる。
"""

from __future__ import annotations

import io
import json

import pytest
from kiro_spec import files, guard

PASS, REFUSED = 0, 2
SPAWN = "mcp__handoff__spawn_agent"
TEAM = ["designer", "implementer", "validator"]
ROLES = ["spec-manager", *TEAM, "reflector"]


@pytest.fixture
def spawn(mem_dir):
    """起動の道具を `role`(会話そのものなら None)が `agent` に向けて呼ぶ。コードと理由を返す。"""
    marks = mem_dir / "marks"
    files.make_dir(marks)

    def run(role: str | None, agent: str, *flags: str) -> tuple[int, str]:
        data = {
            "session_id": "0b7c9a52-6f0e-4c0e-9d43-1f1f6f1f2a11",
            "cwd": "/work/app",
            "hook_event_name": "PreToolUse",
            "tool_name": SPAWN,
            "tool_input": {"agent": agent, "message": "頼みます", "summary": "依頼", "job": "x"},
        }
        if role is not None:
            data |= {"agent_id": "a1", "agent_type": role}
        err = io.StringIO()
        deps = guard.Deps(io.StringIO(json.dumps(data)), err, marks)
        return guard.main(["hook", *flags], deps), err.getvalue()

    return run


def test_the_orchestrator_spawns_every_role_and_no_one_else(spawn):
    for role in ROLES:
        assert spawn(None, f"kiro:{role}", "--orchestrator") == (PASS, "")
    assert spawn(None, "other:helper", "--orchestrator")[0] == REFUSED


def test_the_spec_manager_spawns_only_its_three_roles(spawn):
    codes = {role: spawn("kiro:spec-manager", f"kiro:{role}")[0] for role in ROLES}
    assert codes == {role: PASS if role in TEAM else REFUSED for role in ROLES}


def test_the_designer_cannot_spawn_a_role_and_is_told_why(spawn):
    code, reason = spawn("kiro:designer", "kiro:implementer")
    assert code == REFUSED
    assert reason.strip()  # 理由が標準エラーに出る(文は今ある guard の物)
