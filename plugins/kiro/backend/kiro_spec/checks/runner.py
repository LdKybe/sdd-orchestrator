"""1 回の起動の流れ。"""

import shlex
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kiro_spec import files
from kiro_spec.checks import inputs, process, rules, settings
from kiro_spec.checks.inputs import Git, Probe
from kiro_spec.checks.parts import open_parts
from kiro_spec.checks.process import Finished, Spawn, Stopped, Unstartable
from kiro_spec.checks.rules import Past, Unknown, Waited, timestamp
from kiro_spec.checks.settings import BadSettings, Check
from kiro_spec.checks.turns import Clock, Run, Turns

# 記録の置き場の、kiro-check の名前
AREA = "checks"
# 検査が作る物が無いか、読めなかった記録の `made`。いまの作業フォルダの、どの値とも違う
NO_PRODUCT = "無い"
# いまの作業フォルダの、検査が作る物が読めない。どの記録の `made` とも違う
UNREADABLE = "読めない"
_UNREAD = Unknown(UNREADABLE)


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
    """起動 1 回の結果。`role` は、検査を走らせた役。`remarks` は、知らせの行の終わりに並べる文。"""

    title: str
    role: str
    started_at: str
    seconds: float
    code: int
    stderr: bytes
    remarks: Sequence[str]
    ran: bool = False


@dataclass(frozen=True)
class _Values:
    """鍵に入れる物。1 つでも違えば、別の検査とみなす。"""

    command: Sequence[str]
    literal: Sequence[str]  # 引数にそのまま書かれた {root}。設定の {root} と分ける
    cwd: str
    env: Mapping[str, str]
    verdicts: Sequence[int]
    no_verdict: Sequence[str] | None
    inputs: str
    tools: Sequence[object]


@dataclass(frozen=True)
class _Seen:
    """起動した検査の、いまの様子。鍵と、鍵に入れた物。"""

    key: str
    inputs: str
    tools: Sequence[object]


@dataclass(frozen=True)
class _Step:
    """決めたこと。`running` があれば待つ、`past` があれば記録の結果を返す、無ければ走らせる。"""

    seen: _Seen | Unknown | None = None
    past: Past | None = None
    turn: Run | None = None
    running: Sequence[str] = ()
    waited: Waited | None = None


@dataclass(frozen=True)
class _Saved:
    """走らせた結果を残したか。"""

    number: str | None
    usable: bool
    remarks: Sequence[str]


def run(request: Request, deps: Deps, here: Path) -> Outcome:
    return _Launch(request, deps, here).run()


def _root(git: Git, here: Path) -> Path:
    """作業フォルダの最上位。git のリポジトリでなければ、いまのフォルダ。"""
    try:
        return inputs.top(git, here)
    except inputs.Unreadable:
        return here


class _Launch:
    """1 回の起動。"""

    def __init__(self, request: Request, deps: Deps, here: Path) -> None:
        self.request = request
        self.deps = deps
        self.root = _root(deps.git, here)
        self.check, self.folder = self._check(here)
        self.command = [*self.check.command, *request.words]
        self.title = request.name or " ".join(shlex.join(self.command).split())
        self.caller = process.caller_env()
        self.env = {
            **self.caller,
            **{name: self._expand(value) for name, value in self.check.env.items()},
        }
        self.argv = [*(self._expand(word) for word in self.check.command), *request.words]
        self.parts = open_parts(self.root, deps.git, deps.clock.now)

    def _check(self, here: Path) -> tuple[Check, Path]:
        """走らせる検査と、フォルダ。"""
        written = settings.read(self.root).checks  # 名前の無い検査でも、誤りは見過ごさない
        name = self.request.name
        if name is None:
            return Check(()), here
        if name not in written:
            raise BadSettings(f"検査「{name}」がありません")
        check = written[name]
        folder = files.resolve(self.root / self._expand(check.cwd))
        if not folder.is_relative_to(self.root):
            at = f"checks.{name}.cwd"
            raise BadSettings(f"{at} が、作業フォルダの外にあります: {check.cwd}")
        return check, folder

    def _expand(self, text: str) -> str:
        return text.replace("{root}", str(self.root))

    def run(self) -> Outcome:
        try:
            step = self._settle()
            remarks = []
        except OSError as error:  # ロックを使えない。ほかの失敗は、起きた所で扱っている
            step = _Step(self._look())
            remarks = [f"順番を待たずに走らせた: ロックを使えません({type(error).__name__})"]
        if step.past is not None:
            return self._reuse(step.seen, step.past)
        try:
            return self._launch(step.seen, step.turn, remarks)
        finally:
            if step.turn is not None:
                step.turn.end()

    # --- 走らせるか、待つか、記録の結果を使うか ----------

    def _settle(self) -> _Step:
        """走っている同じ検査があれば、終わるのを待って決め直す。"""
        seen = self._look()
        waited: Waited | None = None
        while not isinstance(seen, Unknown):
            step = self._decide(seen, waited)
            if not step.running:
                return step
            if waited is None:
                place = self.deps.turns.place
                process.say(f"同じ検査が終わるのを待っています(ロックの場所: {place})")
            waited = step.waited
            self.deps.turns.wait(step.running)
            after = self._look()
            if after != seen:  # 中身が変わったので、初めから決め直す
                waited = None
            seen = after
        return _Step(seen)

    def _decide(self, seen: _Seen, waited: Waited | None) -> _Step:
        """決める間のロックを持って、1 回決める。"""
        with self.deps.turns.deciding() as gate:
            if self._forced():
                return _Step(seen, turn=gate.begin(seen.key))
            running = gate.running(seen.key)
            pasts = self._pasts(seen)
            if running:
                known = frozenset(past.number for past in pasts)
                before = waited or Waited(frozenset(), known)
                runs = before.runs.union(running)
                return _Step(running=running, waited=Waited(runs, before.known))
            if waited is not None:
                pasts = [past for past in pasts if waited.left(past)]
            past = rules.pick(pasts, self._made_now())
            return _Step(seen, past, None if past else gate.begin(seen.key))

    def _forced(self) -> bool:
        return self.request.fresh or self.check.always

    # --- 記録の結果を使う ----------

    def _pasts(self, seen: _Seen) -> list[Past]:
        """残っている記録。古い順。"""
        found = self.parts.store.find(AREA, seen.key)
        pasts = [rules.read_past(one.number, one.data) for one in found]
        return [past for past in pasts if past is not None]

    def _reuse(self, seen: _Seen, past: Past) -> Outcome:
        """検査を走らせずに、記録の結果を返す。"""
        process.emit(past.stdout, past.stderr)
        facts = {
            "started_at": past.started_at,
            "seconds": past.seconds,
            "code": past.code,
        }
        launch = {
            **facts,
            "role": self.request.role,
            "time": self.deps.clock.now(),
            "check": self.title,
            "ran": False,
            "by": past.role,
            "record": past.number,
            "key": seen.key,
            "usable": True,
        }
        said = [f"記録 {past.number}", *self._note(launch)]
        return Outcome(self.title, past.role, **facts, stderr=past.stderr, remarks=said)

    # --- 走らせる ----------

    def _launch(self, seen: _Seen | Unknown, turn: Run | None, remarks: Sequence[str]) -> Outcome:
        commit = inputs.head(self.deps.git, self.root)
        started = self.deps.clock.now()
        begun = self.deps.clock.elapsed()
        lock = None if turn is None else turn.lock
        result = self.deps.spawn(self.argv, self.folder, self.env, lock)
        seconds = self.deps.clock.elapsed() - begun
        if isinstance(result, Unstartable):
            raise CannotRun(f"検査を起動できません: {result.detail}")
        facts = {
            "started_at": timestamp(started),
            "seconds": round(seconds, 3),
            "code": 128 + result.signal if isinstance(result, Stopped) else result.code,
        }
        about = {
            **facts,
            "role": self.request.role,
            "commit": commit,
            "run": None if turn is None else turn.number,
        }
        saved = self._save(seen, result, about)
        launch = {
            **facts,
            "role": self.request.role,
            "time": started,
            "check": self.title,
            "ran": True,
            "by": self.request.role,
            "record": saved.number,
            "key": None if isinstance(seen, Unknown) else seen.key,
            "usable": saved.usable,
        }
        said = [*saved.remarks, *remarks, *self._note(launch)]
        return Outcome(
            self.title,
            self.request.role,
            **facts,
            stderr=result.stderr,
            remarks=said,
            ran=True,
        )

    def _save(
        self, seen: _Seen | Unknown, result: Finished | Stopped, about: Mapping[str, object]
    ) -> _Saved:
        """走り終わった検査の記録を残す。"""
        reason = self._reason_to_drop(seen, result)
        if reason is not None:
            return _Saved(None, False, [f"記録なし: {reason}"])
        no_verdict = rules.no_verdict(self.command, self.check.no_verdict)
        output = result.stdout + b"\n" + result.stderr
        judged = rules.judged(result.code, output, self.check.verdicts, no_verdict)
        made = self._made(result.code)
        data = {
            **about,
            "check": self.request.name,
            "command": self.command,
            "cwd": self._cwd(),
            "inputs": seen.inputs,
            "tools": seen.tools,
            "spec": self.request.spec,
            "judged": judged,
            "made": made,
            "stdout": rules.packed(result.stdout),
            "stderr": rules.packed(result.stderr),
        }
        number = self.parts.add(AREA, seen.key, data)
        if isinstance(number, Unknown):
            return _Saved(None, False, [f"記録なし: {number.detail}"])
        remarks = [f"記録 {number}"]
        if not judged:
            remarks.append("次は使わない: 合否の判定まで進んでいない")
        elif made == NO_PRODUCT:
            remarks.append("次は使わない: 検査が作る物が無いか、読めない")
        return _Saved(number, len(remarks) == 1, remarks)

    def _reason_to_drop(self, seen: _Seen | Unknown, result: Finished | Stopped) -> str | None:
        if isinstance(result, Stopped):
            return "途中で止まった"
        if isinstance(seen, Unknown):
            return seen.detail
        after = self._look()
        if isinstance(after, Unknown):
            return after.detail
        return None if after.key == seen.key else "走っている間に入力が変わった"

    def _made(self, code: int) -> str | None:
        """記録に付ける、検査が作った物のハッシュ。設定に書いていなければ None。"""
        found = self._products()
        if found is None:
            return None
        missing = isinstance(found, Unknown) or (code == 0 and not found.whole)
        return NO_PRODUCT if missing else found.digest

    def _made_now(self) -> str | None:
        """いまの作業フォルダの、検査が作る物のハッシュ。設定に書いていなければ None。"""
        found = self._products()
        if found is None:
            return None
        return UNREADABLE if isinstance(found, Unknown) else found.digest

    def _products(self) -> inputs.Made | Unknown | None:
        if not self.check.makes:
            return None
        try:
            return inputs.made(self.root, [self._expand(path) for path in self.check.makes])
        except (inputs.Unreadable, OSError):
            return _UNREAD

    def _note(self, launch: Mapping[str, object]) -> Sequence[str]:
        """スペックの起動の控えに書く。"""
        if self.request.spec is None or isinstance(self.parts, Unknown):
            return []
        try:
            self.parts.store.note(self.request.spec, launch)
        except OSError as error:
            return [f"起動の控えを書けません({type(error).__name__})"]
        return []

    # --- 鍵 ----------

    def _look(self) -> _Seen | Unknown:
        """いまの中身から、鍵を作る。"""
        if isinstance(self.parts, Unknown):
            return self.parts
        commits = rules.read_commits(self.command, self.check.commits)
        if isinstance(commits, Unknown):
            return commits
        counted = self.parts.fingerprint(self.check.inputs, commits.revisions)
        if isinstance(counted, Unknown):
            return counted
        launch = (self.argv[0], self.folder, self.env)
        try:
            versions = [[self._expand(word) for word in line] for line in self.check.versions]
            tools = inputs.tools(launch, versions, self.deps.probe, self.root, self.caller)
        except (inputs.Unreadable, OSError) as error:
            return Unknown(str(error))
        values = _Values(
            command=commits.words,
            literal=[word for word in self.request.words if "{root}" in word],
            cwd=self._cwd(),
            env=self.check.env,
            verdicts=self.check.verdicts,
            no_verdict=self.check.no_verdict,
            inputs=counted,
            tools=tools,
        )
        key = self.parts.key(vars(values))
        return _Seen(key, counted, tools)

    def _cwd(self) -> str:
        return str(self.folder.relative_to(self.root))
