"""コマンド kiro-wording の入口。

呼び方と終了コードは、スペック spec-japanese-check の design.md の「コマンド kiro-wording」の表。
プロジェクトの場所はカレントディレクトリ(`hook` では環境変数と Hook の入力)。
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from kiro_spec import files
from kiro_spec.wording import documents, record
from kiro_spec.wording.documents import Unreadable, passages
from kiro_spec.wording.hook import relative_to, run_hook
from kiro_spec.wording.record import FileRecordStore, RecordError, RecordStore
from kiro_spec.wording.settings import SettingsError, read_settings
from kiro_spec.wording.words import find_words
from kiro_spec.yaml_packages import PackagesUnavailable

CANNOT_READ = 2

# 使い方の表示(argparse の help)だけに出る文。働きは変えない。
PROG = "kiro-wording"
DESCRIPTION = (
    "スペックの書類と QA の質問文の日本語を点検します。言葉の一覧"
    "(.kiro/settings/wording.yaml)の言葉を探し、別の AI の読み直しを記録します。"
)
HELP = {
    "lint": "言葉の一覧の言葉を探す(0 なし、1 あり、2 読めない)",
    "reviewed": "読み直しの結果を記録する",
    "settle": "上限の回数のあとの直しを、読み直し済みにする",
    "status": "読み直し済みかどうかを出す",
    "hook": "PostToolUse フックの入口(標準入力に Hook の入力)",
}
METAVAR_FILE = "ファイル"
METAVAR_COUNT = "数"
METAVAR_SPEC = "スペックの名前"

# 書き手に向けた説明の文。試験は、どのファイルの・どの結果かが分かる語が入ることを確かめる。
NOT_CHECKED = (
    "日本語の点検のコマンド(kiro-wording)で、検査できませんでした。{reason}\n"
    "書いた内容は残っています。わけを直してから、もう一度書き込むか、"
    "kiro-wording lint と kiro-wording status で確かめてください。"
)
UNEXPECTED = "予期しない誤り({kind}: {error})"
NOT_A_TARGET = (
    "{file} は読み直しの対象ではありません。対象は、" + documents.SPECS_DIR + "/<名前>/ の直下の"
    "書類と、qa/Q-<番号>.yaml の質問です。"
)
NEGATIVE_FINDINGS = "--findings には 0 以上の数を書いてください。"
RECORDED_SETTLED = "{file}: 読み直し済みとして記録しました。"
RECORDED_FINDINGS = (
    "{file}: 指摘 {findings} 件を記録しました。直してから、もう一度読み直しを受けてください。"
)
CANNOT_SETTLE = (
    "{file}: 読み直し済みにできません。settle は、指摘のあった読み直しが {max_reviews} 回に達し、"
    "そのあと直したときだけ使えます。もう一度、読み直しを受けてください。"
)
SETTLED = "{file}: 直した中身を、読み直し済みとして記録しました。"
NO_SPEC = "スペック {name} のフォルダ(" + documents.SPECS_DIR + "/{name})がありません。"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description=DESCRIPTION)
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("lint", help=HELP["lint"])
    lint.add_argument("files", nargs="+", metavar=METAVAR_FILE)
    reviewed = commands.add_parser("reviewed", help=HELP["reviewed"])
    reviewed.add_argument("file", metavar=METAVAR_FILE)
    reviewed.add_argument("--findings", type=int, required=True, metavar=METAVAR_COUNT)
    reviewed.add_argument("--self", action="store_true", dest="by_self")
    settle = commands.add_parser("settle", help=HELP["settle"])
    settle.add_argument("file", metavar=METAVAR_FILE)
    status = commands.add_parser("status", help=HELP["status"])
    status.add_argument("name", metavar=METAVAR_SPEC)
    commands.add_parser("hook", help=HELP["hook"])
    return parser


def main(
    argv: Sequence[str] | None = None,
    stdin: TextIO | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    store: RecordStore | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        options = _parser().parse_args(args)
    except SystemExit as exit_:
        return CANNOT_READ if exit_.code else 0
    project = files.cwd()
    store = FileRecordStore() if store is None else store
    if options.command == "hook":
        return _hook(sys.stdin if stdin is None else stdin, environ, store)
    try:
        if options.command == "lint":
            return _lint(project, options.files)
        if options.command == "reviewed":
            return _reviewed(project, options.file, options.findings, options.by_self, store)
        if options.command == "settle":
            return _settle(project, options.file, store)
        return _status(project, options.name, store)
    except (Unreadable, RecordError, SettingsError) as error:
        print(error, file=sys.stderr)
        return CANNOT_READ
    except PackagesUnavailable as error:
        print(f"検査できませんでした。{error}", file=sys.stderr)
        return CANNOT_READ


def _hook(stdin: TextIO, environ: Mapping[str, str] | None, store: RecordStore) -> int:
    """PostToolUse の入口。

    Hook の入力が読めない(JSON でない、file_path が無い)ときは、何も出さずに 0 で終わる。
    設定・spec.json・記録・質問が読めないときと、予期しない例外が出たときは、点検が抜けたことが
    分かるように、わけを添えて「検査できませんでした」を終了コード 2 で書き手に伝える
    (終了コード 2 は書き込みを取り消さない)。
    """
    try:
        result = run_hook(stdin.read(), os.environ if environ is None else environ, store)
    except (Unreadable, RecordError, SettingsError, PackagesUnavailable) as error:
        return _not_checked(str(error))
    except Exception as error:  # 予期しない誤りも、黙って抜けない
        return _not_checked(UNEXPECTED.format(kind=type(error).__name__, error=error))
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    return result.code


def _not_checked(reason: str) -> int:
    print(NOT_CHECKED.format(reason=reason), file=sys.stderr)
    return CANNOT_READ


def _lint(project: Path, given: list[str]) -> int:
    try:
        settings = read_settings(project)
    except SettingsError as error:
        print(error, file=sys.stderr)
        return CANNOT_READ
    found: list[str] = []
    unreadable: list[str] = []
    for file in given:
        try:
            texts = passages(project / file)
        except Unreadable as error:
            unreadable.append(str(error))
            continue
        for passage in texts:
            where = f"{file}: {passage.field}" if passage.field else file
            for hit in find_words(passage.text, settings.words):
                word = hit.word
                found.append(f"{where}:{hit.line}: 「{word.word}」→ {word.instead}({word.why})")
    for line in found:
        print(line)
    for line in unreadable:
        print(line, file=sys.stderr)
    if unreadable:
        return CANNOT_READ
    return 1 if found else 0


def _located(project: Path, file: str) -> documents.Located:
    relative = relative_to(project / file, project)  # 絶対パスなら、つないでもそのまま
    found = documents.locate(relative) if relative is not None else None
    if found is None:
        raise Unreadable(NOT_A_TARGET.format(file=file))
    name, key = found
    return documents.Located(project / documents.SPECS_DIR / name, key)


def _reviewed(project: Path, file: str, findings: int, by_self: bool, store: RecordStore) -> int:
    if findings < 0:
        raise Unreadable(NEGATIVE_FINDINGS)
    target = _located(project, file)
    digest = documents.content_hash(target.path)
    data = store.read(target.folder)
    by = record.BY_SELF if by_self else record.BY_REVIEWER
    record.mark_reviewed(data, target.key, digest, findings, by)
    store.write(target.folder, data)
    if findings == 0:
        print(RECORDED_SETTLED.format(file=file))
    else:
        print(RECORDED_FINDINGS.format(file=file, findings=findings))
    return 0


def _settle(project: Path, file: str, store: RecordStore) -> int:
    target = _located(project, file)
    settings = read_settings(project)
    digest = documents.content_hash(target.path)
    data = store.read(target.folder)
    if not record.settle(data, target.key, digest, settings.max_reviews):
        print(CANNOT_SETTLE.format(file=file, max_reviews=settings.max_reviews))
        return 1
    store.write(target.folder, data)
    print(SETTLED.format(file=file))
    return 0


def _status(project: Path, name: str, store: RecordStore) -> int:
    folder = documents.spec_folder(project, name)
    if folder is None or not files.is_dir(folder):
        raise Unreadable(NO_SPEC.format(name=name))
    if not documents.is_target(documents.read_spec_json(folder)):
        return 0
    settings = read_settings(project)
    data = store.read(folder)
    settled = {
        key: record.is_settled(data, key, documents.content_hash(folder / key))
        for key in documents.review_targets(folder, settings.documents)
    }
    for key, done in settled.items():
        if done:
            by = "(点検は本人)" if record.entry(data, key).get("by") == record.BY_SELF else ""
            print(f"{key}: 読み直し済み{by}")
        else:
            print(f"{key}: まだ読み直しを受けていません")
    return 0 if all(settled.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
