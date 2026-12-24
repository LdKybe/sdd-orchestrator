"""コマンド kiro-check の入口。引数を読み、検査の出力と終了コードをそのまま返す。

終了コード 2 は、検査が 2 を返したときのほか、走らせられなかったとき(標準エラーに理由を出す)。
"""

import argparse
import re
import sys
from collections.abc import Sequence
from typing import NoReturn

from kiro_spec import files
from kiro_spec.checks import runner
from kiro_spec.checks.runner import CannotRun, Deps, Outcome, Request
from kiro_spec.checks.settings import BadSettings
from kiro_spec.qa_store import SPEC_NAME

BAD = 2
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


def main(argv: Sequence[str] | None = None, deps: Deps | None = None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    assert deps is not None
    try:
        return _run(_request(words), deps)
    except _UsageError as error:
        return _refuse(f"引数の誤り: {error}")
    except (BadSettings, CannotRun) as error:
        return _refuse(str(error))


def _refuse(reason: str) -> int:
    _say(reason)
    return BAD


def _say(text: str) -> None:
    """標準エラーに 1 行を出す。検査の出力のあとに出るよう、すぐに流す。"""
    print(f"kiro-check: {text}", file=sys.stderr, flush=True)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(**_PROGRAM, **_STRICT)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", **_STRICT)
    run.add_argument("--role", required=True)
    run.add_argument("--spec")
    run.add_argument("--fresh", action="store_true")
    run.add_argument("check", nargs="?")
    return parser


def _request(words: list[str]) -> Request:
    end = words.index("--") if "--" in words else len(words)
    args = _parser().parse_args(words[:end])
    rest = words[end + 1 :]
    if args.check is None and not rest:
        raise _UsageError("検査の名前か、`--` に続けてコマンドを書いてください")
    if not args.role:
        raise _UsageError("役の名前が空です")
    if len(args.role.splitlines()) > 1:
        raise _UsageError("役の名前に、改行は使えません")
    if args.spec is not None and not re.fullmatch(SPEC_NAME, args.spec):
        raise _UsageError(f"スペックの名前が、決まった形ではありません: {args.spec}")
    return Request(args.role, args.spec, args.fresh, args.check, rest)


def _run(request: Request, deps: Deps) -> int:
    done = runner.run(request, deps, files.resolve(files.cwd()))
    if done.stderr and not done.stderr.endswith(b"\n"):  # 知らせを、行の始まりから出す
        print(file=sys.stderr)
    how, role = (
        ("走らせた", done.role) if done.ran else ("記録の結果", f"記録を作った役 {done.role}")
    )
    _say(f"{how}({'、'.join([done.title, role, _facts(done), *done.remarks])})")
    return done.code


def _facts(done: Outcome) -> str:
    return f"{done.started_at}、{done.seconds:.0f} 秒、終了コード {done.code}"


if __name__ == "__main__":
    sys.exit(main())
