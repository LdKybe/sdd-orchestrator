"""Claude Code のプラグインとして配る物の検査。

機械が読む項目(宣言、フロントマター、フックの設定)と、切れた参照(無いファイル・無いスキル・
旧い呼び方と旧い場所)だけを見る。文の書きぶりは確かめない。
"""

import json
import re
from pathlib import Path

import pytest
from kiro_spec import behavior_check, files
from ruamel.yaml import YAML

from app import handoff_tools

PLUGIN = Path(__file__).resolve().parents[2]
REPO = PLUGIN.parents[2]


def read_json(path: Path) -> dict:
    return json.loads(files.read_text(path))


# --- 宣言 ---


def test_the_plugin_declares_itself_with_the_app_plugins_version():
    declared = read_json(PLUGIN / ".claude-plugin" / "plugin.json")
    assert declared["name"] == "kiro"
    assert declared["version"] == read_json(PLUGIN / "plugin.json")["version"]


def test_the_marketplace_points_at_this_folder():
    market = read_json(REPO / ".claude-plugin" / "marketplace.json")
    (entry,) = [p for p in market["plugins"] if p["name"] == "kiro"]
    assert (REPO / entry["source"]).resolve() == PLUGIN


# --- 決まりとひな形の文 ---

# 前のスキルの名前。文の中の呼び方は `kiro:<名前>` に変わった
OLD_SKILLS = (
    "debug discovery impl review spec-batch spec-design spec-init spec-quick spec-requirements "
    "spec-status spec-tasks steering steering-custom validate-design validate-gap validate-impl "
    "verify-completion"
).split()
OLD_CALL = re.compile(rf"kiro-(?:{'|'.join(OLD_SKILLS)})(?![\w-])")
OLD_PLACES = re.compile(r"\.kiro/settings/(?:rules|templates)|\.claude/skills/")
# QA の書き方の設定は、プロジェクトごとの物を読む(qa-check)
PROJECT_STYLE = ".kiro/settings/rules/qa-style.yaml"


def texts(*folders: str) -> dict[str, str]:
    """プラグインのフォルダの中の、文のファイル(道筋 → 中身)。"""
    return {
        path.relative_to(PLUGIN).as_posix(): files.read_text(path)
        for folder in folders
        for path in files.walk(PLUGIN / folder)
        if path.suffix in {".md", ".yaml", ".json"}
    }


def old_words(named: dict[str, str]) -> list[str]:
    return [
        f"{file}: {found}"
        for file, text in named.items()
        for pattern in (OLD_CALL, OLD_PLACES)
        for found in pattern.findall(text.replace(PROJECT_STYLE, ""))
    ]


def test_the_rules_and_templates_name_no_old_skill_or_place():
    named = texts("rules", "templates")
    assert {"rules/qa-record.md", "rules/revision-requests.md"} <= named.keys()
    assert old_words(named) == []


# --- スキル ---


# プラグインの中のファイルの指し方。Read で読む文では「プラグインの `…`」と書く(1.1)
PLUGIN_FILE = re.compile(
    r"(?:\$\{CLAUDE_PLUGIN_ROOT\}/|the plugin's `|プラグインの `)([\w.-]+(?:/[\w.-]+)+)"
)


def missing_files(named: dict[str, str]) -> list[str]:
    return [
        f"{file}: {target}"
        for file, text in named.items()
        for target in PLUGIN_FILE.findall(text)
        if not files.exists(PLUGIN / target)
    ]


def front_matter(path: Path) -> dict:
    return YAML(typ="safe").load(files.read_text(path).split("---\n")[1])


def skill(name: str) -> dict:
    return front_matter(PLUGIN / "skills" / name / "SKILL.md")


def test_the_reflect_skill_is_there_and_names_existing_files():
    assert skill("reflect")["name"] == "reflect"
    assert missing_files(texts("skills/reflect")) == []


SKILLS = (
    "debug discovery grilling impl review spec-batch spec-design spec-init spec-quick "
    "spec-requirements "
    "spec-status spec-tasks steering steering-custom validate-design validate-gap validate-impl "
    "verify-completion"
).split()
# 「このスキルのフォルダの rules/…」のような、スキルの中の指し方
OWN_FILE = re.compile(r"`((?:rules|templates)/[\w.-]+\.(?:md|yaml|json))`")
NEXT_SKILL = re.compile(r"`\.\./([\w-]+/SKILL\.md)`")


@pytest.mark.parametrize("name", SKILLS)
def test_the_plugin_has_the_skill(name):
    assert skill(name)["name"] == name
    assert skill(name)["description"]


def test_the_skills_name_no_old_skill_or_place():
    assert old_words(texts("skills")) == []


def test_the_files_the_rules_name_exist():
    assert missing_files(texts("rules", "templates")) == []


def test_the_files_the_skills_name_exist():
    named = texts("skills")
    assert missing_files(named) == []
    lost = []
    for file, text in named.items():
        own = PLUGIN / "skills" / file.split("/")[1]
        lost += [
            f"{file}: {target}"
            for target in OWN_FILE.findall(text)
            if not files.exists(own / target) and not files.exists(PLUGIN / target)
        ]
        lost += [
            f"{file}: {target}"
            for target in NEXT_SKILL.findall(text)
            if not files.exists(PLUGIN / "skills" / target)
        ]
    assert lost == []


# --- フック ---

GUARDED = [
    *"Write Edit MultiEdit NotebookEdit Bash Monitor PowerShell Agent Task".split(),
    "mcp__handoff__spawn_agent",
]


def hook_seconds(name: str) -> int:
    """登録した時間の上限(書いていなければ、道具の既定の 60 秒)。"""
    entries = read_json(PLUGIN / "hooks" / "hooks.json")["hooks"].values()
    [found] = [
        hook.get("timeout", 60)
        for entry in entries
        for one in entry
        for hook in one["hooks"]
        if command_file(hook["command"]).name == name
    ]
    return found


def hooks(event: str) -> list[tuple[str, str]]:
    """そのできごとのフック(掛かる道具の書き方、起こすコマンド)。"""
    return [
        (entry["matcher"], hook["command"])
        for entry in read_json(PLUGIN / "hooks" / "hooks.json")["hooks"][event]
        for hook in entry["hooks"]
    ]


def command_file(command: str) -> Path:
    """`"${CLAUDE_PLUGIN_ROOT}/…" 引数` の形のコマンドが指すファイル(1.1: この形だけが起きる)。"""
    found = re.fullmatch(r'"\$\{CLAUDE_PLUGIN_ROOT\}/([^"]+)"( .*)?', command)
    assert found, command
    return PLUGIN / found[1]


def test_the_guard_runs_before_writes_commands_and_spawns():
    checks = {
        command_file(command).name: (matcher, command) for matcher, command in hooks("PreToolUse")
    }
    assert checks.keys() == {"kiro-guard", "behavior-check"}
    matcher, command = checks["kiro-guard"]
    assert set(matcher.split("|")) == set(GUARDED)
    assert command_file(command) == PLUGIN / "bin" / "kiro-guard"
    assert command.endswith(" hook")


def test_the_behavior_check_runs_before_records_are_written():
    [(matcher, command)] = [one for one in hooks("PreToolUse") if "behavior-check" in one[1]]
    assert set(matcher.split("|")) == {"Write", "Edit", "MultiEdit", "Bash"}
    assert command_file(command) == PLUGIN / "hooks" / "behavior-check"
    # 検査が自分の上限で断る前に、時間切れで通らないようにする
    assert hook_seconds("behavior-check") > behavior_check.LIMIT_SECONDS


def test_the_checks_run_after_writes():
    checks = {command_file(command).name: matcher for matcher, command in hooks("PostToolUse")}
    assert checks == {
        "qa-check": "Write|Edit|MultiEdit",
        "requirements-check": "Write|Edit|MultiEdit",
        "wording-check": "Write|Edit|MultiEdit",
    }


def test_the_files_the_hooks_start_can_run():
    for _, command in hooks("PreToolUse") + hooks("PostToolUse"):
        assert files.stat(command_file(command)).mode & 0o111, command


# --- 役のエージェントの定義 ---

# 差分取込みが使える道具。受け渡しの道具は、報告・合否・仕事の記録を読む物の 3 つだけ
REFLECTOR_TOOLS = (
    "Read, Glob, Grep, Bash, Write, Edit, Skill, "
    "mcp__handoff__report, mcp__handoff__verdict, mcp__handoff__read_work"
)
# 役 → (`tools`。書かない役は None、使うスキル、一覧に出す役の名前 `label`)
AGENTS = {
    "spec-manager": (None, "spec-status", "スペック管理者"),
    "designer": (
        None,
        "discovery spec-init spec-requirements validate-gap spec-design validate-design spec-tasks",
        "設計者",
    ),
    "implementer": (None, "impl review debug verify-completion", "実装者"),
    "validator": (None, "validate-impl", "最終検証者"),
    "reflector": (REFLECTOR_TOOLS, "reflect", "差分取込み"),
}
CALLED = re.compile(r"(?<![\w-])kiro:([a-z]+(?:-[a-z]+)*)")


def test_the_plugin_has_the_five_roles():
    assert {path.stem for path in files.list_dir(PLUGIN / "agents")} == AGENTS.keys()


@pytest.mark.parametrize("name", AGENTS)
def test_the_role_has_its_tools_and_skills(name):
    path = PLUGIN / "agents" / f"{name}.md"
    tools, used, label = AGENTS[name]
    head = front_matter(path)
    assert (head["name"], head.get("tools")) == (name, tools)
    assert head.get("label") == label
    assert head["description"]
    called = set(CALLED.findall(files.read_text(path)))
    assert set(used.split()) <= called


def test_the_roles_name_only_existing_files():
    assert missing_files(texts("agents")) == []
    assert old_words(texts("agents")) == []


# --- 統括のスキル ---


def test_only_the_user_starts_orchestrating():
    assert skill("orchestration")["disable-model-invocation"] is True


def test_every_tool_of_the_orchestrator_goes_through_the_guard():
    ((entry,),) = skill("orchestration")["hooks"].values()
    assert entry.get("matcher", "*") in ("", "*")
    ((command,),) = [[hook["command"] for hook in entry["hooks"]]]
    assert command_file(command) == PLUGIN / "bin" / "kiro-guard"
    assert command.endswith(" hook --orchestrator")


def test_every_skill_and_role_the_texts_name_exists():
    known = {path.name for path in files.list_dir(PLUGIN / "skills")} | AGENTS.keys()
    lost = [
        f"{file}: kiro:{name}"
        for file, text in texts("rules", "templates", "skills", "agents").items()
        for name in CALLED.findall(text)
        if name not in known
    ]
    assert lost == []


# --- Web チャットの受け渡しの道具の名前 ---

HANDOFF_TOOL = re.compile(r"mcp__handoff__(\w+)")


def test_every_handoff_tool_the_texts_name_exists():
    named = texts("rules", "templates", "skills", "agents")
    named["README.md"] = files.read_text(PLUGIN / "README.md")
    named["hooks/hooks.json"] = files.read_text(PLUGIN / "hooks" / "hooks.json")
    lost = [
        f"{file}: mcp__handoff__{name}"
        for file, text in named.items()
        for name in HANDOFF_TOOL.findall(text)
        if name not in handoff_tools.TOOLS
    ]
    assert lost == []
