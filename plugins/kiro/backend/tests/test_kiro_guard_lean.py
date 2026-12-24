"""道具の制限の決まりの差分テスト(kiro-orchestration)。

Lean のモデル OrchestrationGuard の操作 actor・area・judge を、実装の同じ名前の決まりの関数
(`kiro_spec.guard`)に直に比べる。フックの入口(`guard.main`)がこの決まりを使うことは、
test_kiro_guard.py が確かめる。

作った入力が、結果の種類の全部に届いたことも確かめる。Lean が無い・ビルドできない所では、
飛ばさずに失敗する (tests.lean_oracle)。
"""

from __future__ import annotations

from itertools import product

from kiro_places import LEAN_DIR
from kiro_spec import guard

from tests.lean_oracle import session_oracle

lean = session_oracle("orchestration_guard", lean_dir=LEAN_DIR)

ROLES = ["spec-manager", "designer", "implementer", "validator", "reflector"]
ROLE_TYPES = [f"kiro:{role}" for role in ROLES]
# 役でない名前と、役の名前に似た名前
OTHER_TYPES = ["general-purpose", "Explore", "designer", "kiro:Designer", "kiro:designer ", ""]
AGENT_TYPES = [None, *ROLE_TYPES, *OTHER_TYPES]


def test_actor_matches_the_model(lean):
    seen = set()
    for agent_type, marked in product(AGENT_TYPES, [False, True]):
        expected = lean.call("actor", agent_type=agent_type, marked=marked)["actor"]
        assert guard.actor(agent_type, marked) == expected, (agent_type, marked)
        seen.add(expected)
    assert seen == {"orchestrator", "plain", "helper", *ROLES}


def test_area_matches_the_model(lean):
    # QA の記録の形(.kiro/specs/<スペック>/qa)と Lean のモデルの形(lean/Models)の名前を並べ、
    # 形が途中にある物、両方ある物、途中で切れている物、入り組んだ物を作る
    names = [".kiro", "specs", "qa", "lean", "Models", "x"]
    paths = [list(path) for size in range(5) for path in product(names, repeat=size)]
    qa, model = [".kiro", "specs", "chat", "qa"], ["lean", "Models"]
    for before, after in product([[], ["work", "app"]], [[], ["a", "b.md"]]):
        paths += [
            [*before, *qa, *after],
            [*before, *model, *after],
            [*before, *qa, *model, *after],
            [*before, *model, *qa, *after],
        ]
    seen = set()
    for path in paths:
        expected = lean.call("area", path=path)["area"]
        assert guard.area(path) == expected, path
        seen.add(expected)
    assert seen == {"qa", "model", "elsewhere"}


def test_judge_matches_the_model(lean):
    paths = [
        ["app", ".kiro", "specs", "chat", "qa", "Q-01.yaml"],
        ["app", "lean", "Models", "Chat", "Defs.lean"],
        ["app", ".kiro", "specs", "chat", "tasks.md"],
        [],
    ]
    calls = [
        {"kind": "command"},
        {"kind": "other"},
        *({"kind": "write", "path": path} for path in paths),
        *({"kind": "spawn", "target": target} for target in AGENT_TYPES),
    ]
    seen = set()
    for agent_type, marked, call in product(AGENT_TYPES, [False, True], calls):
        expected = lean.call("judge", agent_type=agent_type, marked=marked, call=call)["verdict"]
        assert guard.judge(agent_type, marked, call) == expected, (agent_type, marked, call)
        seen.add(expected)
    assert seen == {"allow", "deny_tool", "deny_path", "deny_target"}
