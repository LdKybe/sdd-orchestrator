"""コマンド kiro-check の入口。引数を読み、検査の出力と終了コードをそのまま返す。

終了コード 2 は、検査が 2 を返したときのほか、走らせられなかったとき(標準エラーに理由を出す)。
"""

import argparse
import re
import sys
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import NoReturn

from kiro_spec import files
from kiro_spec.checks import inputs, process, runner, settings, store
from kiro_spec.checks.process import say
from kiro_spec.checks.rules import digest, timestamp
from kiro_spec.checks.runner import CannotRun, Deps, Outcome, Request
from kiro_spec.checks.settings import BadSettings
from kiro_spec.checks.store import Launch, Store
from kiro_spec.checks.turns import FileTurns, SystemClock
from kiro_spec.qa_store import SPEC_NAME

BAD = 2
INTERRUPTED = 130
_DAY = 24 * 60 * 60 * 1_000_000_000
_PROGRAM = {
    "prog": "kiro-check",
    "description": "検査を走らせて記録を残す。入力が同じ検査は、記録の結果を返す",
}
_STRICT = {"allow_abbrev": False}


class _UsageError(Exception):
    """引数の誤り。"""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


class SystemDeps:
    """本物の git・子プロセス・ロック・時計。"""

    git = staticmethod(inputs.system_git)
    probe = staticmethod(inputs.system_probe)
    spawn = staticmethod(process.system_spawn)
    clock = SystemClock()

    def __init__(self, here: Path) -> None:
        self._here = here

    @cached_property
    def turns(self) -> FileTurns:
        """作業フォルダごとの順番。git のリポジトリの中でだけ使う。"""
        root = inputs.top(self.git, self._here)
        shared = inputs.shared_folder(self.git, root)
        return FileTurns(shared / store.RECORDS / "turns" / digest(str(root)), self.clock)


def main(argv: Sequence[str] | None = None, deps: Deps | None = None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    try:
        here = files.resolve(files.cwd())
        args, rest = _read(words)
        return args.act(args, rest, deps or SystemDeps(here), here)
    except _UsageError as error:
        return _refuse(f"引数の誤り: {error}")
    except (BadSettings, CannotRun) as error:
        return _refuse(str(error))
    except KeyboardInterrupt:
        return INTERRUPTED


def _refuse(reason: str) -> int:
    say(reason)
    return BAD


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(**_PROGRAM, **_STRICT)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", **_STRICT)
    run.set_defaults(act=_run)
    run.add_argument("--role", required=True)
    run.add_argument("--spec")
    run.add_argument("--fresh", action="store_true")
    run.add_argument("check", nargs="?")
    listed = commands.add_parser("list", **_STRICT)
    listed.set_defaults(act=_list)
    listed.add_argument("--spec", required=True)
    narrowed = commands.add_parser("narrowed", **_STRICT)
    narrowed.set_defaults(act=_narrowed)
    narrowed.add_argument("--base", required=True)
    prune = commands.add_parser("prune", **_STRICT)
    prune.set_defaults(act=_prune)
    prune.add_argument("--days", type=_days, default=30)
    return parser


def _days(text: str) -> int:
    if not re.fullmatch("[0-9]+", text):
        raise argparse.ArgumentTypeError("0 以上の整数で書いてください")
    return int(text)


def _read(words: Sequence[str]) -> tuple[argparse.Namespace, Sequence[str]]:
    """サブコマンドの引数と、`--` に続けて書かれた物。"""
    end = words.index("--") if "--" in words else len(words)
    args = _parser().parse_args(words[:end])
    spec = getattr(args, "spec", None)
    if spec is not None and not re.fullmatch(SPEC_NAME, spec):
        raise _UsageError(f"スペックの名前が、決まった形ではありません: {spec}")
    return args, words[end + 1 :]


# --- run ----------


def _request(args: argparse.Namespace, rest: Sequence[str]) -> Request:
    if args.check is None and not rest:
        raise _UsageError("検査の名前か、`--` に続けてコマンドを書いてください")
    if not args.role:
        raise _UsageError("役の名前が空です")
    if len(args.role.splitlines()) > 1:
        raise _UsageError("役の名前に、改行は使えません")
    return Request(args.role, args.spec, args.fresh, args.check, rest)


def _run(args: argparse.Namespace, rest: Sequence[str], deps: Deps, here: Path) -> int:
    done = runner.run(_request(args, rest), deps, here)
    if done.stderr and not done.stderr.endswith(b"\n"):  # 知らせを、行の始まりから出す
        process.emit(b"", b"\n")
    say(_notice(done.ran, done.title, done.role, done, done.remarks))
    return done.code


def _notice(
    ran: bool, title: str, role: str, facts: Outcome | Launch, remarks: Sequence[str]
) -> str:
    """検査 1 回の、知らせの文。role は、検査を走らせた役。"""
    how, who = ("走らせた", role) if ran else ("記録の結果", f"記録を作った役 {role}")
    return f"{how}({'、'.join([title, who, _facts(facts), *remarks])})"


def _facts(done: Outcome | Launch) -> str:
    return f"{done.started_at}、{done.seconds:.0f} 秒、終了コード {done.code}"


# --- list ----------


def _list(args: argparse.Namespace, _: Sequence[str], deps: Deps, here: Path) -> int:
    """スペックの検査の、回数と時間。"""
    try:
        launches = _records(deps, here).launches(args.spec)
    except OSError as error:
        raise CannotRun(f"起動の控えを読めません({type(error).__name__})") from error
    if not launches:
        process.show(f"スペック {args.spec} の起動の控えはありません")
        return 0
    for name in dict.fromkeys(one.check for one in launches):
        process.show(f"{name}: {_sum([one for one in launches if one.check == name])}")
    process.show(f"全体: {_sum(launches)}\n")
    for one in launches:
        notice = _notice(one.ran, one.check, one.by, one, _kept(one))
        process.show(f"{timestamp(one.time)} {one.role}: {notice}")
    return 0


def _root(deps: Deps, here: Path) -> Path:
    """作業フォルダの最上位。"""
    try:
        return inputs.top(deps.git, here)
    except inputs.Unreadable as error:
        raise CannotRun(str(error)) from error


def _records(deps: Deps, here: Path) -> Store:
    """作業フォルダの、記録の置き場。"""
    return Store(inputs.shared_folder(deps.git, _root(deps, here)), deps.clock.now)


def _sum(launches: Sequence[Launch]) -> str:
    ran = [one.seconds for one in launches if one.ran]
    saved = [one.seconds for one in launches if not one.ran]
    return (
        f"走らせた {len(ran)} 回({sum(ran):.0f} 秒)、"
        f"記録で省いた {len(saved)} 回({sum(saved):.0f} 秒)"
    )


def _kept(one: Launch) -> Sequence[str]:
    if one.record is None:
        return ["記録なし"]
    return [f"記録 {one.record}", *([] if one.usable else ["次は使わない"])]


# --- narrowed ----------


def _narrowed(args: argparse.Namespace, _: Sequence[str], deps: Deps, here: Path) -> int:
    """コミットのときの設定から、記録の結果で済ませる条件を緩めた変更。"""
    root = _root(deps, here)
    try:
        before = _settings_at(deps, root, args.base)
    except inputs.Unreadable as error:
        raise CannotRun(str(error)) from error
    except BadSettings as error:
        raise CannotRun(f"コミット「{args.base}」の {error}") from error
    found = settings.narrowings(before, settings.read(root))
    for line in found or ["狭めた変更はありません"]:
        process.show(line)
    return 0


def _settings_at(deps: Deps, root: Path, revision: str) -> settings.Settings:
    """コミットの中の設定。ファイルが無ければ、空の設定。"""
    sha = inputs.resolve(deps.git, root, revision)
    code, written = deps.git(root, ["show", f"{sha}:{settings.RELATIVE}"])
    return settings.Settings() if code != 0 else settings.parse(written)


# --- prune ----------


def _prune(args: argparse.Namespace, _: Sequence[str], deps: Deps, here: Path) -> int:
    """古い記録と、起動の控えを消す。"""
    records = _records(deps, here)
    before = deps.clock.now() - args.days * _DAY
    try:
        kept, notes = records.prune(before)
    except OSError as error:
        raise CannotRun(f"記録を消せません({type(error).__name__})") from error
    process.show(
        f"{args.days} 日より前の、記録 {kept} 件と、スペックの起動の控え {notes} 件を消しました"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
