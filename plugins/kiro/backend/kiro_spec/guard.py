"""道具を使う前の判定(kiro-orchestration)。

Claude Code のフック(PreToolUse)の入力 1 つから、その呼び出しを通すか断るかを決める。

- `actor`・`area`・`judge`: 決まりの関数。Lean のモデル `OrchestrationGuard` の同じ名前の定義と
  同じ決まりで、差分テスト(tests/test_kiro_guard_lean.py)がモデルと比べる。
- `main`: フックの入口。プラグインのフックと、統括のスキルのフックの両方から、bin/kiro-guard が
  起こす。

読み込むのは python の標準ライブラリと、同じく標準ライブラリだけで動く `kiro_spec.files`
(ファイルの読み書きの口)だけにする。bin/kiro-guard が、外部のパッケージの無い python で、
このファイルを直に動かすため。
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TextIO

if __name__ == "__main__":
    # 直に動かされたとき(python -I)は、kiro_spec の置き場が読み込みの道に無い。標準ライブラリの
    # 名前を隠さないように、最後に足す
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from kiro_spec import files  # noqa: E402 - 上で読み込みの道を足してから読み込む

Area = Literal["qa", "model", "elsewhere"]
Verdict = Literal["allow", "deny_tool", "deny_path", "deny_target"]

# プラグインのエージェントの種類の名前 → 役
ROLES = {
    "kiro:spec-manager": "spec-manager",
    "kiro:designer": "designer",
    "kiro:implementer": "implementer",
    "kiro:validator": "validator",
    "kiro:reflector": "reflector",
}
# スペック管理者が呼び出せる役
TEAM = frozenset({"designer", "implementer", "validator"})

# 書き換えの道具 → 書き換える場所の入った入力の欄
WRITE_TOOLS = {
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
# コマンドを動かす道具
COMMAND_TOOLS = frozenset({"Bash", "Monitor", "PowerShell"})
# エージェントの呼び出しと見る道具と、相手の入った入力の欄。子のセッションを起こす道具の名前が
# 分かったら、ここに足す(hooks.json の matcher にも)
SPAWN_TOOLS: Mapping[str, str] = {
    "Agent": "subagent_type",
    "Task": "subagent_type",
    "mcp__handoff__spawn_agent": "agent",  # Web チャットの起動の道具
}

REFUSED = 2  # フックの終了コード 2 は、道具の呼び出しを止め、標準エラーの文を呼んだ側に伝える


@dataclass(frozen=True)
class Deps:
    """外とのつなぎ目。"""

    stdin: TextIO
    stderr: TextIO
    marks: Path  # 統括の印の置き場
    spawn_tools: Mapping[str, str] = field(default_factory=lambda: SPAWN_TOOLS)


# --- 決まり(Lean のモデルと同じ) ---


def actor(agent_type: str | None, marked: bool) -> str:
    """呼んだ側: "orchestrator"・"plain"・"helper" か、役の名前。

    `agent_type` はフックの入力にあるエージェントの種類(会話そのものからの呼び出しでは None)、
    `marked` はその会話が統括を始めた印を持つか。
    """
    if agent_type is None:
        return "orchestrator" if marked else "plain"
    return ROLES.get(agent_type, "helper")


def area(parts: Sequence[str]) -> Area:
    """書き換える場所の種類。`parts` は道筋の名前の並び。

    道筋のどこかに `.kiro/specs/<スペック>/qa` があれば QA の記録、無くて `lean/Models` があれば
    Lean のモデル。
    """
    names = list(parts)
    if any(
        names[i : i + 2] == [".kiro", "specs"] and names[i + 3 : i + 4] == ["qa"]
        for i in range(len(names))
    ):
        return "qa"
    if any(names[i : i + 2] == ["lean", "Models"] for i in range(len(names))):
        return "model"
    return "elsewhere"


def judge(agent_type: str | None, marked: bool, call: Mapping[str, object]) -> Verdict:
    """道具の 1 回の呼び出しの判定。

    `call` は {"kind": "write", "path": [名前, ...]}、{"kind": "command"}、
    {"kind": "spawn", "target": エージェントの種類の名前か None}、{"kind": "other"} のどれか。
    """
    who = actor(agent_type, marked)
    kind = call["kind"]
    if kind == "other" or who == "plain":
        return "allow"
    if kind == "spawn":
        return _judge_spawn(who, ROLES.get(str(call["target"])))
    if who == "orchestrator":
        return "deny_tool"
    if kind == "write":
        return _judge_write(who, area(call["path"]))  # type: ignore[arg-type]
    return "allow"


def _judge_spawn(who: str, target: str | None) -> Verdict:
    """エージェントの呼び出し。`target` は相手の役(役でない相手は None)。"""
    if target is None:
        # 役でないサブエージェントを呼び出せないのは、統括者とスペック管理者だけ
        return "deny_target" if who in ("orchestrator", "spec-manager") else "allow"
    if who == "orchestrator" or (who == "spec-manager" and target in TEAM):
        return "allow"
    return "deny_target"


def _judge_write(who: str, where: Area) -> Verdict:
    """役のエージェントと、役でないサブエージェントの書き換え。"""
    if who == "spec-manager" and where != "qa":
        return "deny_path"
    if who == "implementer" and where != "elsewhere":
        return "deny_path"
    return "allow"


# --- 理由の文 ---

_LABELS = {
    "spec-manager": "スペック管理者",
    "designer": "設計者",
    "implementer": "実装者",
    "validator": "最終検証者",
    "reflector": "差分取込み",
    "helper": "サブエージェント",
}


NO_TOOLS = (
    "統括者は、ファイルの書き換えとコマンドの実行ができません。"
    "スペック管理者(kiro:spec-manager)を呼び出して任せてください。"
)
CALLS_ONLY_ROLES = (
    f"統括者が呼び出せるのは、役のエージェント({'・'.join(ROLES)})だけです。"
    "仕事は、スペック管理者(kiro:spec-manager)を呼び出して任せてください。"
)
CALLS_ONLY_TEAM = (
    "スペック管理者が呼び出せるのは、設計者・実装者・最終検証者だけです。"
    "ほかの仕事は、この 3 つの役に任せるか、統括者に上げてください。"
)
CALLS_NO_ROLE = (
    "{who}は、役のエージェントを呼び出せません。"
    "ほかの役の仕事が要るときは、呼んだ側への報告に書いてください。"
)
WRITES_ONLY_QA = (
    "スペック管理者が書けるのは、QA の記録(.kiro/specs/<スペック>/qa/)だけです。"
    "ほかの書き換えは、設計者か実装者を呼び出して任せてください。"
)
# 実装者が書けない場所 → 理由
NOT_THE_IMPLEMENTERS = {
    "qa": "実装者は QA の記録を書けません。質問をスペック管理者に上げてください。",
    "model": (
        "実装者は Lean のモデルを書き換えられません。"
        "変えたい条件と理由をスペック管理者に上げてください。"
    ),
}


def _reason(who: str, verdict: Verdict, call: Mapping[str, object]) -> str:
    """断る理由。何を断ったかと、どうすればよいか。"""
    if verdict == "deny_tool":
        return NO_TOOLS
    if verdict == "deny_path":
        if who == "spec-manager":
            return WRITES_ONLY_QA
        return NOT_THE_IMPLEMENTERS[area(call["path"])]  # type: ignore[arg-type]
    if who == "orchestrator":
        return CALLS_ONLY_ROLES
    if who == "spec-manager":
        return CALLS_ONLY_TEAM
    return CALLS_NO_ROLE.format(who=_LABELS[who])


# --- フックの入口 ---

UNREADABLE = (
    "道具の呼び出しを確かめられないので、止めました({err})。"
    "続けて起きるときは、利用者に伝えてください。"
)
NOT_JSON = "JSON ではありません"
WRONG_JSON = "JSON の形が違います"
NO_INPUT = "tool_input がありません"
BAD_SESSION = "session_id の形が違います"
UNKNOWN_MARK = "統括の印を読めません"

# コマンドを動かす道具の呼び出し(どのコマンドかは判定に使わない)
COMMAND: dict[str, object] = {"kind": "command"}


class Unreadable(Exception):
    """フックの入力が読めない。文は、足りない物。"""


def _text(data: Mapping[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise Unreadable(f"{key} がありません")
    return value


def _optional_text(data: Mapping[str, object], key: str) -> str | None:
    return None if data.get(key) is None else _text(data, key)


def _read(stream: TextIO) -> dict[str, object]:
    try:
        data = json.load(stream)
    except ValueError as err:
        raise Unreadable(NOT_JSON) from err
    if not isinstance(data, dict):
        raise Unreadable(WRONG_JSON)
    return data


def _parts(path: str, cwd: str) -> list[str]:
    """道筋の名前の並び。相対の道筋は、呼んだ側の作業の場所 `cwd` から読む。"""
    absolute = path.startswith("/")
    if not cwd.startswith("/"):  # Windows。区切りは逆向きの物と `/` の両方で、`E:` からも始まる
        path, cwd = path.replace("\\", "/"), cwd.replace("\\", "/")
        absolute = re.match(r"/|[A-Za-z]:/", path) is not None
    names: list[str] = []
    for name in (path if absolute else f"{cwd}/{path}").split("/"):
        if name == "..":
            del names[-1:]
        elif name not in ("", "."):
            names.append(name)
    return names


def _call(data: Mapping[str, object], spawn_tools: Mapping[str, str]) -> dict[str, object]:
    """フックの入力から、判定に渡す呼び出しを作る。"""
    tool, given = _text(data, "tool_name"), data.get("tool_input")
    if not isinstance(given, dict):
        raise Unreadable(NO_INPUT)
    if tool in WRITE_TOOLS:
        path = _text(given, WRITE_TOOLS[tool])
        return {"kind": "write", "path": _parts(path, _text(data, "cwd"))}
    if tool in COMMAND_TOOLS:
        return COMMAND
    if tool in spawn_tools:
        return {"kind": "spawn", "target": _optional_text(given, spawn_tools[tool])}
    return {"kind": "other"}


def _marked(data: Mapping[str, object], orchestrator: bool, marks: Path) -> bool:
    """会話そのものからの呼び出しで、その会話が統括を始めているか。

    印は、置き場の下の、会話の id の名前の空のファイル。統括のスキルのフックからの呼び出しなら印を
    作る(作れなくても、この呼び出しは統括者の物)。印があるかどうかを確かめられないときは Unreadable
    (統括者の制限を、黙って外さない)。
    """
    session = _text(data, "session_id")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", session):
        raise Unreadable(BAD_SESSION)
    mark = marks / session
    if not orchestrator:
        return _exists(mark)
    try:
        files.make_dir(marks)
        files.append(mark, b"")  # 前からある印の中身は変えない
    except OSError:
        pass
    return True


def _exists(mark: Path) -> bool:
    # files.exists は、リンクの輪のように確かめられない物も「無い」と答えるので使わない
    try:
        files.stat(mark)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as err:
        raise Unreadable(UNKNOWN_MARK) from err
    return True


def main(argv: Sequence[str], deps: Deps) -> int:
    """フックの入口。argv は ["hook"] か ["hook", "--orchestrator"]。

    終了コード 0 で通し、2 で断って理由を標準エラーに書く。`--orchestrator` は統括のスキルの
    フックからの呼び出しで、会話そのものからの道具の呼び出しを、統括者の物として判定する。
    """
    try:
        data = _read(deps.stdin)
        agent_type = _optional_text(data, "agent_type")
        marked = agent_type is None and _marked(data, "--orchestrator" in argv, deps.marks)
        call = _call(data, deps.spawn_tools)
    except Unreadable as err:
        print(UNREADABLE.format(err=err), file=deps.stderr)
        return REFUSED
    verdict = judge(agent_type, marked, call)
    if verdict == "allow":
        return 0
    print(_reason(actor(agent_type, marked), verdict, call), file=deps.stderr)
    return REFUSED


def marks_dir(env: Mapping[str, str]) -> Path:
    """統括の印の置き場。"""
    config = env.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "kiro" / "orchestrating"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Deps(sys.stdin, sys.stderr, marks_dir(os.environ))))
