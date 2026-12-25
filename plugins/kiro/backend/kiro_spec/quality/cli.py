"""コマンド kiro-quality の入口。引数を読み、合否を終了コードと結果の JSON で返す。

    kiro-quality check --phase task|final --base <コミット> [--head <コミット>]

カレントディレクトリをプロジェクトの最上位として読む。標準出力に結果の JSON、標準エラーに要約。
終了コードは、0 が合格、1 が不合格、2 が走らせられなかった。0 だけが合格。
"""

import argparse
import json
import sys
from collections.abc import Sequence
from typing import NoReturn

from kiro_spec import files
from kiro_spec.quality import diff, model, result, reuse, runner
from kiro_spec.yaml_packages import PackagesUnavailable

PASSED, FAILED, NOT_RUN = 0, 1, 2
SKELETON = 97
REAL = reuse.Deps()
# 結果の JSON の書き方(日本語をそのまま、字下げは 2)
_JSON = {"ensure_ascii": False, "indent": 2}


class _UsageError(Exception):
    """引数の誤り。"""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse の既定は、標準エラーに書いて終わる。結果の JSON を出すために、例外にする
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="kiro-quality", description="品質の確認の合否を表示する")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="はかって、設定の基準と比べる")
    check.add_argument("--phase", required=True, choices=model.PHASES)
    check.add_argument("--base", required=True)
    check.add_argument("--head", default="HEAD")
    check.add_argument("--fresh", action="store_true", help="保存した結果を使わず、全部をはかる")
    check.add_argument(
        "--fail-fast",
        action="store_true",
        help="直前に生き残りのあった関数を先にはかり、残っていれば、残りをはからずに不合格を返す",
    )
    return parser


def main(argv: Sequence[str] | None = None, deps: reuse.Deps = REAL) -> int:
    request: result.Request = {"phase": None, "base": None, "head": None}
    try:
        args = _parser().parse_args(argv)
        if args.fresh or args.fail_fast:
            print("kiro-quality: SKELETON", file=sys.stderr)
            return SKELETON
        request = {"phase": args.phase, "base": args.base, "head": args.head}
        repo = diff.Repo(files.cwd())
        request["base"] = repo.resolve(args.base)
        request["head"] = repo.resolve(args.head)
        outcome = runner.check(repo, args.phase, request["base"], request["head"])
    except _UsageError as error:
        return _show(result.stopped(request, f"引数の誤り: {error}"))
    except diff.GitError as error:
        return _show(result.stopped(request, str(error)))
    except PackagesUnavailable as error:
        return _show(result.stopped(request, f"検査できませんでした。{error}"))
    except Exception as error:
        # コマンド自身の不具合。合格にしない
        return _show(result.stopped(request, f"思わぬ誤り({type(error).__name__}: {error})"))
    return _show(result.document(request, outcome))


def _show(shown: dict[str, object]) -> int:
    """結果を標準出力に、要約を標準エラーに出し、終了コードを返す。"""
    print(json.dumps(shown, **_JSON))
    print(result.summary(shown), file=sys.stderr)
    if shown["error"] is not None:
        return NOT_RUN
    return PASSED if shown["passed"] else FAILED


if __name__ == "__main__":
    sys.exit(main())
