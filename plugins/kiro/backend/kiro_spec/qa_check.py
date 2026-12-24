"""検査のコマンド(qa-check)と、PostToolUse フックからの呼び出しの入口。

- `python -m kiro_spec.qa_check [--check-only] [<面談の名前> …]`: カレントディレクトリを
  プロジェクトとして、面談の QA の記録を検査し、誤りが無ければ一覧のファイルを作り直す(7.1〜7.5)。
- `python -m kiro_spec.qa_check hook`: 標準入力に PostToolUse の JSON を受け、QA の記録の
  ファイルへの書き込みだけを検査する(6.1〜6.4、11.3、11.8)。
- `python -m kiro_spec.qa_check lint <質問のファイル>…`: 質問の書き方(見出し・長さ・使わない語)
  の点を挙げる(qa_lint。3.1〜3.3)。ファイルは書き換えない。書いた直後のフックからは走らせない。

検査の決まりは FileQaStore.list(= Web チャットが読むときと同じ)に任せ、ここでは決まりを持たない
(7.6)。質問のファイルと面談のファイルは書き換えない。書くのは一覧のファイルだけ(5.15、6.9)。

依存は qa_store・qa_model・qa_yaml と標準ライブラリだけ。FastAPI や SDK を import しないので、
フックから呼ばれても起動が軽い(6.7)。
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from kiro_spec import files, qa_model, qa_yaml
from kiro_spec.qa_model import Problem
from kiro_spec.qa_store import (
    INDEX_FILE,
    QA_DIR,
    SPEC_NAME,
    SPECS_DIR,
    Broken,
    FileQaStore,
    Listing,
    NotFound,
)
from kiro_spec.yaml_packages import PackagesUnavailable

# フックが扱うファイル(プロジェクトからの相対パス)。design.md の qa_check の形。
# 質問のファイルの名前の細かい決まり(2 桁以上など)は FileQaStore が誤りとして伝えるので、
# ここでは `Q-` と数字のファイルを広く拾う。ASCII に限るのは、全角の数字を拾わないため。
HOOK_TARGET = re.compile(
    rf"{re.escape(SPECS_DIR)}/({SPEC_NAME})/{QA_DIR}/(interview|index|Q-\d+)\.yaml", re.ASCII
)

# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
NOTICE_PREFIX = "[知らせ] "

ERRORS_HEADER = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "QA の記録に誤りがあります。利用者に質問を知らせる前に、次の誤りを直してください"
    "(書いた内容は保存されています。一覧のファイルは、誤りが無くなるまで作り直しません)。"
)
# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
NOTICES_HEADER = "QA の記録の知らせ(誤りではありません):"
INDEX_WRITTEN_HEADER = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    f"一覧のファイル({INDEX_FILE})は、質問のファイルから機械が作る写しです。"
    "手で書かないでください。"
)

# フックで、書いた後の内容を版の比べのために読むときの上限。これより大きいファイルは、
# 検査(list)が大きすぎる誤りとして伝える。
_READ_LIMIT = qa_model.MAX_RECORD_BYTES


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        return _run(args)
    except PackagesUnavailable as error:  # YAML を読めないので、合否を決められない
        print(f"検査できませんでした。{error}", file=sys.stderr)
        return 2


def _run(args: list[str]) -> int:
    if args[:1] == ["hook"]:
        return hook()
    if args[:1] == ["lint"]:
        # 面談の名前より先に見る。フックの起動を軽く保つため、使うときだけ読み込む。
        from kiro_spec import qa_lint

        return qa_lint.main(args[1:])
    return command(args)


# --- 共通 -------------------------------------------------------------------------------------


def format_problem(problem: Problem) -> str:
    """`ファイル: 項目: 文面` の 1 行。項目の無い(ファイル全体の)誤りは `ファイル: 文面`。"""
    where = f"{problem.file}: {problem.field}" if problem.field else problem.file
    prefix = NOTICE_PREFIX if problem.severity == "notice" else ""
    # 文面に改行があっても 1 件 1 行に保つ。
    message = " ".join(problem.message.splitlines())
    return f"{prefix}{where}: {message}"


def errors_of(listing: Listing) -> list[Problem]:
    """面談の誤り(知らせは含まない)。番号の順。"""
    problems = list(listing.interview_problems)
    for entry in listing.questions:
        if isinstance(entry, Broken):
            problems.extend(entry.problems)
    return problems


# --- コマンド ---------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qa-check",
        description=(
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            "QA の記録(.kiro/specs/<面談の名前>/qa/)を検査し、誤りが無ければ一覧のファイル"
            f"({INDEX_FILE})を質問のファイルから作り直します。カレントディレクトリをプロジェクトの"
            "場所として扱います。"
        ),
        epilog=(
            "終了コード: 0 = 誤りなし、1 = 誤りがある(--check-only では一覧が古いときも)。"
            "`qa-check hook` は Claude Code の PostToolUse フックから呼ぶ入口です"
            "(標準入力にフックの JSON を受けます)。"
            "`qa-check lint <質問のファイル>…` は、質問の書き方"
            "(背景の見出し・長さ・使わない語)の点を挙げます"
            "(.kiro/settings/rules/qa-style.yaml、無ければプラグインの設定を読む。"
            "終了コード: 0 = 点なし、1 = 点あり、2 = ファイルや設定を読めない)。"
        ),
    )
    parser.add_argument(
        "names",
        nargs="*",
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        metavar="面談の名前",
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        help="検査する面談の名前(スペックの名前)。省くと、QA の記録のあるすべての面談",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        help="確かめるだけ。一覧のファイルを書かず、一覧が質問のファイルと合っていなければ失敗にする",
    )
    return parser


def command(argv: Sequence[str]) -> int:
    options = _parser().parse_args(argv)
    store = FileQaStore(files.cwd())
    names: list[str] = list(dict.fromkeys(options.names)) or store.interviews()
    if not names:
        print("QA の記録のある面談がありません(.kiro/specs/<面談の名前>/qa/)。")
        return 0
    # 誤りがあっても残りの面談を検査するので、全部を検査してから見る。
    passed = [_check_one(store, name, check_only=options.check_only) for name in names]
    return 0 if all(passed) else 1


def _check_one(store: FileQaStore, name: str, *, check_only: bool) -> bool:
    """1 つの面談を検査する。成功なら True。"""
    try:
        listing = store.list(name)
    except NotFound:
        print(
            f"面談 `{name}` の QA の記録が見つかりません({SPECS_DIR}/{name}/{QA_DIR}/)。"
            "名前を確かめてください。",
            file=sys.stderr,
        )
        return False
    errors = errors_of(listing)
    for problem in [*errors, *listing.notices]:
        print(format_problem(problem))
    if errors:
        print(f"{name}: 誤りが {len(errors)} 件あります。直してから、もう一度走らせてください。")
        return False
    index = f"{SPECS_DIR}/{name}/{QA_DIR}/{INDEX_FILE}"
    if check_only:
        if store.index_is_current(name):
            print(f"{name}: 誤りはありません。一覧のファイルは最新です。")
            return True
        print(
            f"{index}: 一覧のファイルが無いか、質問のファイルと合っていません。"
            f"--check-only を付けずに qa-check {name} を走らせて、作り直してください。"
        )
        return False
    try:
        result = store.rebuild_index(name)
    except OSError as error:
        print(f"{index}: 一覧のファイルを書けませんでした({error.strerror})。")
        return False
    if result == "skipped":
        # 検査の後に、ほかの書き手が誤りのあるファイルを書いた。
        print(f"{name}: 検査の途中でファイルが変わり、誤りがあるので一覧を作り直せませんでした。")
        return False
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    done = "一覧のファイルを作り直しました" if result == "written" else "一覧のファイルは最新です"
    print(f"{name}: 誤りはありません。{done}。")
    return True


# --- フックの入口 -----------------------------------------------------------------------------


@dataclass
class HookResult:
    code: int = 0
    stdout: str = ""
    stderr: str = ""


def hook() -> int:
    """PostToolUse の入口。何があってもエージェントの作業を止めない。

    入力が読めない、予期しない例外が出たときは、何も出さずに 0 で終わる(design.md の Error
    Handling)。出力は最後にまとめて書くので、途中で失敗しても半端な出力は残らない。
    """
    try:
        result = run_hook(sys.stdin.read(), os.environ)
    except PackagesUnavailable:  # 検査が抜けたことを、入口(main)が伝える
        raise
    except Exception:
        return 0
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result.code


def run_hook(text: str, environ: Mapping[str, str]) -> HookResult:
    """フックの入力の文字列から、出す物と終了コードを決める(書くのは一覧のファイルだけ)。"""
    written = _written_file(text, environ)
    if written is None:
        return HookResult()
    data, project, relative = written
    target = HOOK_TARGET.fullmatch(relative)
    if target is None:  # QA の記録でない書き込み(6.4)
        return HookResult()
    interview, kind = target.group(1), target.group(2)
    store = FileQaStore(project)
    try:
        directory = store.directory(interview)
    except NotFound:  # 置き場所の外を指すリンクなど。QA の記録として扱わない
        return HookResult()
    if kind == "index":
        return _index_written(store, interview)
    bump = _version_not_bumped(directory / f"{kind}.yaml", relative, data.get("tool_response"))
    return _record_written(store, interview, bump)


def _written_file(
    text: str, environ: Mapping[str, str]
) -> tuple[dict[str, object], Path, str] | None:
    """フックの入力から (入力, プロジェクト, 書いたファイルの相対パス)。読めなければ None。"""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return None
    cwd = data.get("cwd")
    project = Path(
        environ.get("CLAUDE_PROJECT_DIR")
        or (cwd if isinstance(cwd, str) and cwd else None)
        or files.cwd()
    )
    relative = _relative_to(Path(file_path), project)
    if relative is None:
        return None
    return data, project, relative


def _record_written(store: FileQaStore, interview: str, bump: Problem | None) -> HookResult:
    """質問か回答のファイルが書かれた: 誤りを伝えるか、一覧を作り直して知らせを渡す。"""
    listing = store.list(interview)
    errors = errors_of(listing)
    if bump is not None:
        errors.append(bump)
    if not errors:
        if store.rebuild_index(interview) == "skipped":
            # 検査の後にほかの書き手が誤りを書いた。今の誤りを伝え直す。
            listing = store.list(interview)
            errors = errors_of(listing)
    if errors:  # 誤り → 一覧を作り直さず、標準エラーと 2 でエージェントに伝える(6.2、3.8)
        lines = [ERRORS_HEADER, *map(format_problem, [*errors, *listing.notices])]
        return HookResult(code=2, stderr="\n".join(lines) + "\n")
    if listing.notices:  # 知らせだけ → 追加の文脈としてエージェントに渡す
        context = "\n".join([NOTICES_HEADER, *map(format_problem, listing.notices)])
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": context,
            }
        }
        line = json.dumps(
            output,
            ensure_ascii=False,  # pragma: no mutate: None は False と同じに働き、見分けられない
        )
        return HookResult(stdout=line + "\n")
    return HookResult()


def _relative_to(path: Path, project: Path) -> str | None:
    """書いたファイルの、プロジェクトからの相対パス(`/` 区切り)。プロジェクトの外なら None。

    まず字面で比べ、合わなければシンボリックリンクを解いて比べる(プロジェクトの場所が
    リンクを通して渡された場合)。相対パスはプロジェクトからの相対として扱う。
    """
    if not path.is_absolute():
        path = project / path
    candidates = [
        (Path(os.path.normpath(path)), Path(os.path.normpath(project))),
        (files.real_path(path.parent) / path.name, files.real_path(project)),
    ]
    for candidate, root in candidates:
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return None


def _index_written(store: FileQaStore, interview: str) -> HookResult:
    """エージェントが一覧のファイルを書いた(規則に反する。11.3)。作り直して 2 で伝える。"""
    result = store.rebuild_index(interview)
    lines = [INDEX_WRITTEN_HEADER]
    if result == "written":
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        lines.append("質問のファイルから一覧を作り直しました(書いた内容は上書きしました)。")
    elif result == "unchanged":
        lines.append("書いた内容は、質問のファイルから作った物と同じだったので、そのままです。")
    else:
        listing = store.list(interview)
        lines.append(
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            "誤りのあるファイルがあるので、一覧を作り直せませんでした。次の誤りを直すと、"
            "自動で作り直されます。"
        )
        lines.extend(format_problem(problem) for problem in errors_of(listing))
    return HookResult(code=2, stderr="\n".join(lines) + "\n")


def _version_not_bumped(path: Path, file: str, tool_response: object) -> Problem | None:
    """内容が変わったのに版の番号が増えていなければ、その誤り(11.8)。確かめられなければ None。

    元の内容は `tool_response.originalFile`(Edit と Write の上書きで元の内容、Write の新規では
    null。1.4 の実測)。版の番号を比べられない(どちらかが YAML として読めない、version が整数で
    ない)ときは、ここでは何も言わない(その誤りは検査が伝える)。内容の比べは YAML として読んだ値
    で行い、version 以外の値が同じなら(コメントや書き方だけの違い)増やさなくてよい。
    """
    if not isinstance(tool_response, dict):
        return None
    original = tool_response.get("originalFile")
    if not isinstance(original, str):
        return None
    written = _read_text(path)
    if written is None or written == original:
        return None
    try:
        before = qa_yaml.load(original)
        after = qa_yaml.load(written)
    except qa_yaml.YamlProblem:
        return None
    old, new = before.get("version"), after.get("version")
    if type(old) is not int or type(new) is not int:
        return None
    if new > old:
        return None
    if {k: v for k, v in before.items() if k != "version"} == {
        k: v for k, v in after.items() if k != "version"
    }:
        return None
    return Problem(
        file=file,
        field="version",
        message=(
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"内容を書き換えましたが、版の番号が増えていません(書き換える前は {old}、今は {new})。"
            f"書き換えるたびに version を 1 つ増やして {old + 1} にしてください"
            "(増やさないと、画面からの回答の保存がこの変更を上書きするおそれがあります)。"
        ),
    )


def _read_text(path: Path) -> str | None:
    """シンボリックリンクでない通常のファイルを UTF-8 で読む。読めなければ None。"""
    try:
        raw = files.read_regular(path, limit=_READ_LIMIT)
    except OSError:
        return None
    if len(raw) > _READ_LIMIT:
        return None
    try:
        return raw.decode()  # bytes.decode の既定は UTF-8
    except UnicodeDecodeError:
        return None


if __name__ == "__main__":
    sys.exit(main())
