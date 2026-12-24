"""検査の実行コマンドの決まりの差分テスト(verification-record)。

Lean のモデル VerificationRecord の操作 start・resume・record・narrowings と、コマンドの入口
(`checks.cli.main`)に、Hypothesis で作った同じ入力を流して比べる。設定・ファイル・コミット・版・
走っている検査は、checks_project の偽物で作る。

作った入力が、結果の種類の全部に届いたことも確かめる。Lean が無い・ビルドできない所では、
飛ばさずに失敗する(tests.lean_oracle)。
"""

from __future__ import annotations

import base64
import itertools
import re
import zlib
from collections import Counter
from dataclasses import dataclass
from typing import Any

import pytest
from checks_project import Done, Project
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec import files
from kiro_spec.checks.process import Finished, Stopped

from tests.lean_oracle import LeanOracle, session_oracle

lean = session_oracle("verification_record", lean_dir=LEAN_DIR)

# 入力は毎回同じ(derandomize)。乱数のせいで、まれに落ちることは無い
FIXED = settings(
    max_examples=100,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
RANGES = {
    "code": {"include": ["src/**"], "exclude": ["src/b"]},
    "docs": {"include": ["docs/**", "src/b"]},
}
PRODUCT = "out/made"
BAD = b"BAD\n"  # 合否の判定まで進んでいないことを示す出力


@dataclass(frozen=True)
class State:
    """作業フォルダの様子。None は、ファイルが無い。版が None なら、版のコマンドが失敗する。"""

    a: str | None
    b: str
    doc: str
    committed: str
    version: str | None
    made: str | None

    def files(self) -> list[list[str]]:
        found = {"docs/d": self.doc, "src/a": self.a, "src/b": self.b, "src/keep": "x"}
        return [[path, text] for path, text in sorted(found.items()) if text is not None]


@dataclass(frozen=True)
class Kind:
    """設定に書いた検査。"""

    word: str
    names: tuple[str, ...] | None
    makes: bool
    always: bool

    def settings(self) -> dict[str, Any]:
        written = {
            "command": ["tool", self.word],
            "commits": ["--base"],
            "versions": [["v"]],
            "no_verdict": ["BAD"],
            "always": self.always,
            **({} if self.names is None else {"inputs": list(self.names)}),
        }
        return {**written, "makes": [PRODUCT]} if self.makes else written

    def model(self) -> dict[str, Any]:
        ranges = [{"name": name, "exclude": [], **one} for name, one in RANGES.items()]
        names = None if self.names is None else list(self.names)
        command = f"{self.word} {self.makes}"  # 検査ごとに違う起動の仕方
        return {"command": command, "ranges": ranges, "names": names, "always": self.always}

    def view(self, state: State, made: str | None = None) -> dict[str, Any]:
        committed = [["src/a", state.committed], ["src/b", "x"]]
        return {
            "files": state.files(),
            "commits": [committed],
            "tools": state.version or "",
            "made": made or (state.made or "無い" if self.makes else ""),
            "known": state.version is not None,
        }


@dataclass(frozen=True)
class Event:
    """起きたこと 1 つ。検査が 1 回走った。code が None なら、途中で止まった。"""

    check: int
    before: State
    after: State
    code: int | None
    bad: bool


states = st.builds(
    State,
    a=st.sampled_from(["0", "0", "1", None]),
    b=st.sampled_from(["0", "0", "1"]),
    doc=st.sampled_from(["0", "0", "1"]),
    committed=st.sampled_from(["0", "0", "0", "1"]),
    version=st.sampled_from(["1", "1", "1", "1", "2", None]),
    made=st.sampled_from(["0", "0", "1", None]),
)
kinds = st.builds(
    Kind,
    word=st.just("x"),
    names=st.sampled_from([None, ("code",), ("docs",), ("code", "docs")]),
    makes=st.booleans(),
    always=st.sampled_from([False, False, False, True]),
)
other_kinds = kinds.map(lambda kind: Kind("y", kind.names, kind.makes, kind.always))
checks = st.tuples(kinds, other_kinds)


@st.composite
def events_in(draw: st.DrawFn, places: st.SearchStrategy[State], most: int = 4) -> list[Event]:
    """起きたことの並び。始まりと終わりの様子は、同じことが多い。"""
    found = []
    for _ in range(draw(st.integers(0, most))):
        before = draw(places)
        after = before if draw(st.integers(0, 3)) else draw(places)
        check = draw(st.sampled_from([0, 0, 0, 1]))
        code = draw(st.sampled_from([0, 0, 1, 2, None]))
        found.append(Event(check, before, after, code, draw(st.integers(0, 4)) == 0))
    return found


@st.composite
def cases(draw: st.DrawFn) -> dict[str, Any]:
    """1 つの例。様子は少ない種類から選び、同じ様子が何度も出るようにする。"""
    places = st.sampled_from(draw(st.lists(states, min_size=1, max_size=3)))
    return {
        "checks": draw(checks),
        "events": draw(events_in(places)),
        "waited": draw(events_in(places, 2)),
        "before": draw(places),
        "view": draw(places),
        "running": draw(st.lists(places, max_size=2)),
        "fresh": draw(st.sampled_from([False, False, False, True])),
    }


class World:
    """1 つの例の、プロジェクトと、モデルに渡す起きたことの並び。"""

    def __init__(self, project: Project, checks: tuple[Kind, Kind]) -> None:
        self.project = project
        self.checks = checks
        self._ids = itertools.count(1)
        project.git.ignored = ("out",)
        project.write("src/keep")
        written = {f"c{index}": check.settings() for index, check in enumerate(checks)}
        project.settings({"inputs": RANGES, "checks": written})

    def enter(self, state: State) -> None:
        """作業フォルダなどを、その様子にする。"""
        project = self.project
        places = {"docs/d": state.doc, "src/a": state.a, "src/b": state.b, PRODUCT: state.made}
        for path, text in places.items():
            if text is None:
                files.remove(project.root / path, missing_ok=True)
            else:
                project.write(path, text)
        committed = {"src/a": state.committed, "src/b": "x"}
        project.git.commits["base"] = {
            path: ("100644", text.encode()) for path, text in committed.items()
        }
        failed = state.version is None
        project.probe.answers[("v",)] = (1, b"") if failed else (0, state.version.encode())

    def launch(self, check: int, *options: str) -> Done:
        return self.project.run(*options, f"c{check}", "--", "--base", "base")

    def happen(self, event: Event) -> dict[str, Any]:
        """1 つのことを起こし、モデルに渡す形を返す。"""
        number, spawn, check = next(self._ids), self.project.spawn, self.checks[event.check]
        self.enter(event.before)
        if event.code is None:
            spawn.result = Stopped(9)
        else:
            spawn.result = Finished(event.code, str(number).encode(), BAD if event.bad else b"")
        spawn.during = lambda: self.enter(event.after)
        self.launch(event.check, "--fresh")
        spawn.during = lambda: None
        told = {"check": check.model(), "before": check.view(event.before)}
        if event.code is None:
            return {**told, "kind": "killed"}
        # 合格したのに作る物が無い記録は、ほかのどの値とも違う値を持つ
        lost = check.makes and event.code == 0 and event.after.made is None
        return {
            **told,
            "kind": "finished",
            "id": number,
            "after": check.view(event.after, f"無い {number}" if lost else None),
            "code": event.code,
            "judged": event.code < 2 and not event.bad,
        }

    def key(self, state: State) -> str | None:
        """その様子で起動した検査 c0 の鍵。鍵が作れなければ None。"""
        begun = self.project.turns.begun
        before = len(begun)
        self.enter(state)
        self.project.spawn.result = Stopped(9)
        self.launch(0, "--fresh")
        return begun[-1].key if len(begun) > before else None

    def run_elsewhere(self, running: list[State]) -> None:
        """同じ検査が、それぞれの様子で走っていることにする。"""
        for state in running:
            key = self.key(state)
            if key is not None:
                self.project.turns.runs[f"other-{next(self._ids)}"] = key

    def act(self, *options: str) -> tuple[dict[str, Any], int]:
        """検査 c0 を起動したときの、最後の結果と、待った回数。"""
        project = self.project
        project.spawn.result = Finished(0, b"new", b"")
        launched = len(project.spawn.calls)
        project.turns.log.clear()
        done = self.launch(0, *options)
        waits = project.turns.log.count("wait")
        if done.out == b"new":
            assert len(project.spawn.calls) > launched
            return {"action": "run"}, waits
        return {"action": "reuse", "id": int(done.out), "code": done.code}, waits


@pytest.fixture
def world(tmp_path, monkeypatch):
    """例ごとに、新しいプロジェクトを作る関数。"""
    numbers = itertools.count()

    def build(checks: tuple[Kind, Kind]) -> World:
        return World(Project(tmp_path / str(next(numbers)), monkeypatch), checks)

    return build


def test_start_matches_the_model(lean: LeanOracle, world) -> None:
    seen: Counter[str] = Counter()

    @FIXED
    @given(case=cases())
    def compare(case: dict[str, Any]) -> None:
        here = world(case["checks"])
        check = here.checks[0]
        told = [here.happen(event) for event in case["events"]]
        here.run_elsewhere(case["running"])
        here.enter(case["view"])
        expected = lean.call(
            "start",
            check=check.model(),
            fresh=case["fresh"],
            view=check.view(case["view"]),
            running=[check.view(state) for state in case["running"]],
            events=told,
        )
        found, waits = here.act(*(["--fresh"] if case["fresh"] else []))
        assert ({"action": "wait"} if waits else found) == expected
        seen[expected["action"]] += 1

    compare()
    assert set(seen) == {"run", "wait", "reuse"}, seen


def test_resume_matches_the_model(lean: LeanOracle, world) -> None:
    seen: Counter[tuple[str, bool]] = Counter()

    @settings(FIXED, max_examples=250)  # 起きにくい場合が多い
    @given(case=cases())
    def compare(case: dict[str, Any]) -> None:
        here = world(case["checks"])
        check, turns = here.checks[0], here.project.turns
        before, after = case["before"], case["view"]
        if check.always or before.version is None:  # 待つことの無い起動
            return
        old = [here.happen(event) for event in case["events"]]
        first = here.key(before)
        told: list[dict[str, Any]] = []

        def meanwhile() -> None:
            told.extend(here.happen(event) for event in case["waited"])
            here.run_elsewhere(case["running"])
            here.keys = (first, here.key(after))
            here.enter(after)
            here.project.spawn.result = Finished(0, b"new", b"")

        turns.runs["first"] = first
        turns.waiting = [meanwhile]
        here.enter(before)
        found, waits = here.act()
        changed = here.keys[0] != here.keys[1]
        expected = lean.call(
            "resume",
            check=check.model(),
            before=check.view(before),
            view=check.view(after),
            running=[check.view(state) for state in case["running"]],
            events=old,
            waited=told,
        )
        # 様子が同じまま、別の同じ検査がまだ走っていれば、それも待つ。決め方は、待つ前と同じ
        waited_again = waits > 1 and changed
        assert ({"action": "wait"} if waited_again else found) == expected
        seen[(expected["action"], changed)] += 1

    compare()
    assert set(seen) == {
        ("run", False),
        ("reuse", False),
        ("run", True),
        ("reuse", True),
        ("wait", True),
    }, seen


def test_record_matches_the_model(lean: LeanOracle, world) -> None:
    seen: Counter[bool] = Counter()

    @FIXED
    @given(case=cases())
    def compare(case: dict[str, Any]) -> None:
        here = world(case["checks"])
        told = [here.happen(event) for event in case["events"]]
        expected = lean.call("record", events=told)["ids"]
        records = here.project.records()
        assert [
            int(zlib.decompress(base64.b64decode(one["stdout"]))) for one in records
        ] == expected
        seen.update(one.get("id") in expected for one in told)

    compare()
    assert set(seen) == {True, False}, seen


# --- narrowings ----------

GLOBS = ["src/**", "docs/**", "src/a", "src/b"]
NAMES = ["p", "q"]


@st.composite
def scopes(draw: st.DrawFn) -> tuple[list[dict[str, Any]], list[str] | None]:
    """範囲の並びと、検査に書いた名前。検査に書ける名前は、範囲にある物だけ。"""
    names = draw(st.lists(st.sampled_from(NAMES), unique=True, max_size=2))
    some = st.lists(st.sampled_from(GLOBS), unique=True, min_size=1, max_size=3)
    ranges = [
        {"name": name, "include": draw(some), "exclude": draw(st.one_of(st.just([]), some))}
        for name in names
    ]
    used = st.lists(st.sampled_from(names), unique=True, min_size=1) if names else st.none()
    return ranges, draw(st.one_of(st.none(), used, used))


LINES = {
    "scoped": re.compile("c: 入力の範囲を書いた: .+()"),
    "dropped": re.compile("c: 範囲「(.+)」を外した"),
    "lessInclude": re.compile("c: 範囲「(.+)」の含める物を減らした: .+"),
    "moreExclude": re.compile("c: 範囲「(.+)」の除く物を増やした: .+"),
}


def narrowing(line: str) -> dict[str, Any]:
    """出た 1 行を、モデルの形に直す。"""
    [(kind, found)] = [(k, m) for k, one in LINES.items() if (m := one.fullmatch(line))]
    return {"kind": kind, "name": found[1] or None}


def test_narrowings_match_the_model(lean: LeanOracle, world) -> None:
    seen: Counter[str] = Counter()

    @FIXED
    @given(old=scopes(), new=scopes())
    def compare(old: Any, new: Any) -> None:
        project = world((Kind("x", None, False, False), Kind("y", None, False, False))).project
        for ranges, names in (old, new):
            inputs = {
                one["name"]: {key: value for key, value in one.items() if key != "name" and value}
                for one in ranges
            }
            check = {"command": ["tool"], **({} if names is None else {"inputs": names})}
            project.settings({"inputs": inputs, "checks": {"c": check}})
            if "old" not in project.git.commits:
                project.git.commit("old")
        done = project.main("narrowed", "--base", "old")
        assert done.code == 0
        lines = done.out.decode().splitlines()
        found = [] if lines == ["狭めた変更はありません"] else [narrowing(one) for one in lines]
        expected = lean.call(
            "narrowings", old=old[0], new=new[0], old_names=old[1], new_names=new[1]
        )["narrowings"]
        assert found == expected
        seen.update([one["kind"] for one in expected] or ["無い"])

    compare()
    assert set(seen) == {*LINES, "無い"}, seen
