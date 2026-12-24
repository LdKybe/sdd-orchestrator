"""1 回の起動の流れ。"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kiro_spec import files
from kiro_spec.checks import inputs, process, settings
from kiro_spec.checks.inputs import Git, Probe
from kiro_spec.checks.process import Spawn, Stopped, Unstartable
from kiro_spec.checks.rules import timestamp
from kiro_spec.checks.settings import BadSettings, Check
from kiro_spec.checks.turns import Clock, Turns


class CannotRun(Exception):
    """検査を走らせられなかった理由。"""


class Deps(Protocol):
    """外とのやり取り。テストは、偽物に替える。"""

    @property
    def git(self) -> Git: ...
    @property
    def probe(self) -> Probe: ...
    @property
    def spawn(self) -> Spawn: ...
    @property
    def turns(self) -> Turns: ...
    @property
    def clock(self) -> Clock: ...


@dataclass(frozen=True)
class Request:
    """`kiro-check run` の引数。`name` が無ければ、`words` がコマンドの全部。"""

    role: str
    spec: str | None
    fresh: bool
    name: str | None
    words: Sequence[str]


@dataclass(frozen=True)
class Outcome:
    """起動 1 回の結果。"""

    command: Sequence[str]
    started_at: str
    seconds: float
    code: int
    stderr: bytes


@dataclass(frozen=True)
class _Plan:
    """走らせる検査。`argv` と `folder` は、`{root}` を置き換えたあとの物。"""

    check: Check
    command: Sequence[str]
    argv: Sequence[str]
    folder: Path


def run(request: Request, deps: Deps, here: Path) -> Outcome:
    root = _root(deps.git, here)
    plan = _plan(request, root, here)
    started = deps.clock.now()
    begun = deps.clock.elapsed()
    env = {**process.caller_env(), **_expanded_env(plan.check, root)}
    result = deps.spawn(plan.argv, plan.folder, env, None)
    if isinstance(result, Unstartable):
        raise CannotRun(f"検査を起動できません: {result.detail}")
    code = 128 + result.signal if isinstance(result, Stopped) else result.code
    seconds = deps.clock.elapsed() - begun
    return Outcome(plan.command, timestamp(started), seconds, code, result.stderr)


def _root(git: Git, here: Path) -> Path:
    """作業フォルダの最上位。git のリポジトリでなければ、いまのフォルダ。"""
    try:
        return inputs.top(git, here)
    except inputs.Unreadable:
        return here


def _plan(request: Request, root: Path, here: Path) -> _Plan:
    written = settings.read(root).checks  # 名前の無い検査でも、設定の誤りは見過ごさない
    if request.name is None:
        return _Plan(Check(request.words), request.words, request.words, here)
    if request.name not in written:
        raise BadSettings(f"検査「{request.name}」がありません")
    check = written[request.name]
    argv = [*(_expand(word, root) for word in check.command), *request.words]
    folder = files.resolve(root / _expand(check.cwd, root))
    if not folder.is_relative_to(root):
        at = f"checks.{request.name}.cwd"
        raise BadSettings(f"{at} が、作業フォルダの外にあります: {check.cwd}")
    return _Plan(check, [*check.command, *request.words], argv, folder)


def _expand(text: str, root: Path) -> str:
    return text.replace("{root}", str(root))


def _expanded_env(check: Check, root: Path) -> dict[str, str]:
    return {name: _expand(value, root) for name, value in check.env.items()}
