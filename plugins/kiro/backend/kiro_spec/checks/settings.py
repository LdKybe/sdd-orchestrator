"""検査の設定(`.kiro/settings/checks.yaml`)を読み、検査する。書かない。

品質の設定と違い、1 つでも誤りがあれば全体を使わない。`always` の書き間違いを見過ごすと、必ず
走らせるはずの検査が、記録の結果で済んでしまうため。
"""

import re
import shlex
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from kiro_spec import files, qa_yaml
from kiro_spec.checks import rules
from kiro_spec.yaml_packages import PackagesUnavailable

RELATIVE = ".kiro/settings/checks.yaml"
VERSION = 1
_WILD = re.compile(r"(\*\*/|\*\*|\*|\?)")
_SPECIAL = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
_OPTION = re.compile(r"-[^=\s]+(=.+)?")


class BadSettings(Exception):
    """設定を使えない理由。"""

    def __init__(self, reason: str) -> None:
        super().__init__(f"{RELATIVE}: {reason}")


@cache
def _pattern(glob: str) -> re.Pattern[str]:
    """パスのパターン。意味は quality.yaml と同じで、`*` と `?` は `/` を越えない。"""
    body = "".join(_SPECIAL.get(part) or re.escape(part) for part in _WILD.split(glob))
    return re.compile(body, re.DOTALL)


def hits(glob: str, path: str) -> bool:
    return _pattern(glob).fullmatch(path) is not None


def _reaches(glob: str, folder: str) -> bool:
    """パターンが、フォルダ(`/` で終わる)の中の物に合いうるか。迷うときは、合うとみなす。"""
    fixed = _WILD.split(glob)[0]
    return fixed.startswith(folder) or folder.startswith(fixed)


@dataclass(frozen=True)
class Range:
    """名前を付けた入力の範囲。"""

    name: str
    include: Sequence[str]
    exclude: Sequence[str] = ()

    def holds(self, path: str) -> bool:
        return any(hits(glob, path) for glob in self.include) and not self._drops(path)

    def reaches(self, folder: str) -> bool:
        """フォルダ(`/` で終わる)の中の物が、範囲に入りうるか。"""
        dropped = any(glob.endswith("**") and hits(glob, folder) for glob in self.exclude)
        return any(_reaches(glob, folder) for glob in self.include) and not dropped

    def _drops(self, path: str) -> bool:
        return any(hits(glob, path) for glob in self.exclude)


@dataclass(frozen=True)
class Check:
    """検査 1 つの設定。省かれたキーは、既定の値。"""

    command: Sequence[str]
    cwd: str = "."
    env: Mapping[str, str] = field(default_factory=dict)
    inputs: Sequence[str] | None = None
    versions: Sequence[Sequence[str]] = ()
    commits: Sequence[str] | None = None
    makes: Sequence[str] = ()
    verdicts: Sequence[int] = (0, 1)
    no_verdict: Sequence[str] | None = None
    always: bool = False


@dataclass(frozen=True)
class Settings:
    ranges: Mapping[str, Range] = field(default_factory=dict)
    checks: Mapping[str, Check] = field(default_factory=dict)


def read(root: Path) -> Settings:
    """作業フォルダの、いまの設定。無ければ空の設定。誤りがあれば BadSettings。"""
    path = root / RELATIVE
    try:
        if files.kind(path) == "missing":
            return Settings()
        data = files.read_bytes(path)
    except OSError as error:
        raise _unreadable(error) from error
    return parse(data)


def _unreadable(error: Exception) -> BadSettings:
    return BadSettings(f"読めません({type(error).__name__})")


def parse(written: bytes) -> Settings:
    """設定の中身。誤りがあれば BadSettings。"""
    try:
        data = qa_yaml.load(written.decode())
    except UnicodeDecodeError as error:
        raise _unreadable(error) from error
    except qa_yaml.YamlProblem as problem:
        raise BadSettings(f"YAML として読めません: {problem.message}") from problem
    except PackagesUnavailable as error:
        raise BadSettings(str(error)) from error
    read = _fields(data, _TOP, ("version",))
    settings = Settings(read.get("inputs", {}), read.get("checks", {}))
    for name, check in settings.checks.items():
        for wanted in check.inputs or ():
            if wanted not in settings.ranges:
                raise BadSettings(f"checks.{name}.inputs の範囲「{wanted}」が、inputs にありません")
    return settings


# --- 狭めた変更 ----------


def narrowings(old: Settings, new: Settings) -> list[str]:
    """記録の結果で済ませる条件を緩める変更。検査ごとに、`<検査>: <変更>` の形で並べる。

    前の設定に無い検査は、名前の無い検査と同じに、全部のファイルを数えていたとみなす。
    消した検査は、always などの指定ごと無くなるので、終わりに、前の設定に書いてあった順に並べる。
    """
    found = []
    for name, after in new.checks.items():
        before = old.checks.get(name, Check(after.command))
        changes = [
            *_narrowed_inputs(old.ranges, new.ranges, before.inputs, after.inputs),
            *_loosened(before, after),
        ]
        found += [f"{name}: {change}" for change in changes]
    return found + [f"{name}: 検査を消した" for name in old.checks if name not in new.checks]


def _narrowed_inputs(
    old: Mapping[str, Range],
    new: Mapping[str, Range],
    before: Sequence[str] | None,
    after: Sequence[str] | None,
) -> list[str]:
    if after is None:
        return []
    if before is None:
        return [f"入力の範囲を書いた: {'、'.join(after)}"]
    found = [f"範囲「{name}」を外した" for name in before if name not in after]
    for name in [name for name in before if name in after]:
        range_ = f"範囲「{name}」の"
        found += _less(f"{range_}含める物を減らした", old[name].include, new[name].include)
        found += _less(f"{range_}除く物を増やした", new[name].exclude, old[name].exclude)
    return found


def _loosened(old: Check, new: Check) -> list[str]:
    """範囲のほかの条件。"""
    return [
        *(["always を外した"] if old.always and not new.always else []),
        *_less("versions を減らした", _joined(old.versions), _joined(new.versions)),
        *_less("commits を減らした", _commits(old), _commits(new)),
        *_less("makes を減らした", old.makes, new.makes),
        *_less("no_verdict を減らした", _no_verdict(old), _no_verdict(new)),
        *_less("verdicts を増やした", _joined_codes(new), _joined_codes(old)),
    ]


def _less(title: str, more: Sequence[str], less: Sequence[str]) -> list[str]:
    """more にあって less に無い物があれば、その 1 行。"""
    gone = [one for one in more if one not in less]
    return [f"{title}: {'、'.join(gone)}"] if gone else []


def _joined(commands: Sequence[Sequence[str]]) -> list[str]:
    return [shlex.join(command) for command in commands]


def _joined_codes(check: Check) -> list[str]:
    return [str(code) for code in check.verdicts]


def _commits(check: Check) -> Sequence[str]:
    return rules.commit_options(check.command, check.commits)


def _no_verdict(check: Check) -> Sequence[str]:
    return rules.no_verdict(check.command, check.no_verdict)


# --- 値の検査。どれも (値, 場所) を受けて値を返し、誤りがあれば BadSettings ----------

_Reader = Callable[[Any, str], Any]


def _fields(raw: Any, readers: Mapping[str, _Reader], required: Sequence[str], at: str = "") -> Any:
    """決まったキーだけを持つ「キー: 値」の並び。"""
    _need(isinstance(raw, dict), f"{at} は、「キー: 値」の並びで書いてください")
    place = f"{at}." if at else ""
    for key in raw:
        _need(key in readers, f"{f'{at} に、' if at else ''}知らないキーがあります: {key}")
    for key in required:
        _need(key in raw, f"{place}{key} がありません")
    return {key: readers[key](value, f"{place}{key}") for key, value in raw.items()}


def _need(holds: bool, reason: str) -> None:
    if not holds:
        raise BadSettings(reason)


def _named(raw: Any, at: str, build: _Reader) -> Any:
    """名前ごとの設定。"""
    _need(isinstance(raw, dict), f"{at} は、「キー: 値」の並びで書いてください")
    for name in raw:
        _need(name != "", f"{at} に、空の名前があります")
    return {name: build(value, f"{at}.{name}") for name, value in raw.items()}


def _ranges(raw: Any, at: str) -> Any:
    return _named(raw, at, _range)


def _checks(raw: Any, at: str) -> Any:
    return _named(raw, at, _check)


def _range(raw: Any, at: str) -> Range:
    keys = _fields(raw, {"include": _texts, "exclude": _texts}, ("include",), at)
    return Range(at.removeprefix("inputs."), **keys)


def _check(raw: Any, at: str) -> Check:
    return Check(**_fields(raw, _CHECK, ("command",), at))


def _version(raw: Any, at: str) -> int:
    _need(type(raw) is int and raw == VERSION, f"{at} は、1 を書いてください")
    return VERSION


def _is_text(raw: Any) -> bool:
    return isinstance(raw, str) and raw != ""


def _text(raw: Any, at: str) -> str:
    _need(_is_text(raw), f"{at} は、文字で書いてください")
    return raw


def _texts(raw: Any, at: str) -> Sequence[str]:
    good = isinstance(raw, list) and raw and all(_is_text(one) for one in raw)
    _need(good, f"{at} は、文字の並び(`[a, b]`)で、1 つ以上書いてください")
    return tuple(raw)


def _names(raw: Any, at: str) -> Sequence[str]:
    names = _texts(raw, at)
    for name in names:
        _need(names.count(name) == 1, f"{at} に、同じ名前があります: {name}")
    return names


def _commands(raw: Any, at: str) -> Sequence[Sequence[str]]:
    good = isinstance(raw, list) and raw
    _need(good, f"{at} は、コマンドの並び(`[[a, b]]`)で書いてください")
    return tuple(_texts(one, at) for one in raw)


def _env(raw: Any, at: str) -> Mapping[str, str]:
    good = isinstance(raw, dict) and all(isinstance(one, str) for one in (*raw, *raw.values()))
    _need(good, f"{at} は、「名前: 文字」の並びで書いてください")
    return dict(raw)


def _options(raw: Any, at: str) -> Sequence[str]:
    for option in _texts(raw, at):
        good = _OPTION.fullmatch(option) is not None
        _need(good, f"{at} は、`--名前` か `--名前=既定` で書いてください: {option}")
    return tuple(raw)


def _codes(raw: Any, at: str) -> Sequence[int]:
    good = isinstance(raw, list) and raw and all(type(n) is int and 0 <= n <= 255 for n in raw)
    _need(good, f"{at} は、0 から 255 の整数の並びで書いてください")
    return tuple(raw)


def _regexes(raw: Any, at: str) -> Sequence[str]:
    for regex in _texts(raw, at):
        try:
            re.compile(regex)
        except re.error as error:
            raise BadSettings(f"{at} の正規表現が誤っています: {regex}") from error
    return tuple(raw)


def _flag(raw: Any, at: str) -> bool:
    _need(isinstance(raw, bool), f"{at} は、true か false で書いてください")
    return raw


_CHECK: Mapping[str, _Reader] = {
    "command": _texts,
    "cwd": _text,
    "env": _env,
    "inputs": _names,
    "versions": _commands,
    "commits": _options,
    "makes": _texts,
    "verdicts": _codes,
    "no_verdict": _regexes,
    "always": _flag,
}
_TOP: Mapping[str, _Reader] = {
    "version": _version,
    "inputs": _ranges,
    "checks": _checks,
}
