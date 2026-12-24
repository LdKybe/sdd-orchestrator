"""QA の質問の書き方の検査(`qa-check lint <質問のファイル>…`)。

質問のファイルを読み、背景の見出し・長さ・問いの数・使わない語の点を返す(3.1〜3.3)。ファイルは
書き換えない。書いた直後のフックからは走らせず、レビュー役が点検の初めに使う(design.md)。

見出しの語・長さの目安・使わない語は、カレントディレクトリのプロジェクトの
`.kiro/settings/rules/qa-style.yaml` から、無ければプラグインの `rules/qa-style.yaml` から読む。
目安と語はプロジェクトで直せるようにするため、ここには持たない。

出力は 1 件 1 行の `<ファイル名>: <欄>: <種類>: <文面>`。終了コードは、点が無ければ 0、あれば 1、
ファイルや設定を読めなければ 2(読めない物を標準エラーに出す)。
"""

import json
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from kiro_spec import files, qa_yaml

STYLE_FILE = ".kiro/settings/rules/qa-style.yaml"
# プロジェクトに設定が無いときに使う、プラグインの中の設定
PLUGIN_STYLE = Path(__file__).resolve().parents[2] / "rules" / "qa-style.yaml"
DEFAULT_LANGUAGE = "ja"
WITHDRAWN = "取り下げ"

HEADING_KEYS = ("decide", "now", "open")
LIMIT_KEYS = ("sentence", "background", "question", "why", "choice", "recommendation")

KIND_HEADING = "見出し"
KIND_LENGTH = "長さ"
KIND_QUESTIONS = "問いの数"
KIND_WORD = "使わない語"

# 箇条の行: `- `・`* `・`・`、または `1. `・`1) `。
_BULLET = re.compile(r"^(?:[-*・]\s*|\d+[.)．]\s+)")
# 文の終わり。日本語の句点・感嘆符・疑問符と、英語の `.` `!` `?` のあとに空白か行の終わり。
# 半角の `!` `?` は、すぐ後に ASCII でない字(日本語の文)が続くときも文の終わりとする。
_SENTENCE_END = re.compile(r"(?<=[。．！？])|(?<=[.!?])(?=\s|$)|(?<=[!?])(?=[^\x00-\x7f])")
# 問いの文: 「か。」「?」「?」で終わる文。
_QUESTION_SENTENCE = re.compile(r"(?:か[。．]|[?？])$")
# 長い文の点で、どの文かを示すために写す先頭の字数。
_HEAD_SIZE = 20


class LintError(Exception):
    """ファイルや設定を読めない(終了コード 2)。message は日本語。"""


@dataclass(frozen=True)
class Word:
    word: str
    instead: str
    why: str


@dataclass(frozen=True)
class Style:
    headings: dict[str, dict[str, str]]
    limits: dict[str, int]
    words: list[Word]

    def headings_for(self, language: str) -> dict[str, str]:
        return self.headings.get(language) or self.headings[DEFAULT_LANGUAGE]


@dataclass(frozen=True)
class Finding:
    file: str
    field: str
    kind: str
    message: str


def format_finding(finding: Finding) -> str:
    message = " ".join(finding.message.splitlines())
    return f"{finding.file}: {finding.field}: {finding.kind}: {message}"


# --- 設定 -------------------------------------------------------------------------------------


def load_style(project: Path) -> Style:
    own = project / STYLE_FILE
    path = own if files.exists(own) or files.is_symlink(own) else PLUGIN_STYLE
    try:
        text = files.read_text(path)
    except (OSError, UnicodeDecodeError) as error:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise LintError(f"{STYLE_FILE}: 設定を読めません({_reason(error)})。") from error
    try:
        data = qa_yaml.load(text)
    except qa_yaml.YamlProblem as problem:
        raise LintError(
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{STYLE_FILE}: 設定を YAML として読めません({problem.message})。"
        ) from problem
    return _style_of(data)


def _style_of(data: dict[str, object]) -> Style:
    def broken(detail: str) -> LintError:
        return LintError(f"{STYLE_FILE}: 設定の形が違います({detail})。")

    headings_data = data.get("headings")
    if not isinstance(headings_data, dict) or DEFAULT_LANGUAGE not in headings_data:
        raise broken(f"headings に {DEFAULT_LANGUAGE} の見出しがありません")
    headings: dict[str, dict[str, str]] = {}
    for language, values in headings_data.items():
        if not isinstance(values, dict) or not all(
            isinstance(values.get(key), str) and values.get(key) for key in HEADING_KEYS
        ):
            raise broken(f"headings.{language} に {'・'.join(HEADING_KEYS)} の語がありません")
        headings[str(language)] = {key: values[key] for key in HEADING_KEYS}

    limits_data = data.get("limits")
    if not isinstance(limits_data, dict):
        raise broken("limits がありません")
    limits: dict[str, int] = {}
    for key in LIMIT_KEYS:
        value = limits_data.get(key)
        if type(value) is not int or value <= 0:
            raise broken(f"limits.{key} が正の整数ではありません")
        limits[key] = value

    words_data = data.get("words", [])
    if not isinstance(words_data, list):
        raise broken("words が一覧ではありません")
    words: list[Word] = []
    for number, item in enumerate(words_data, start=1):
        if not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) and item.get(key) for key in ("word", "instead", "why")
        ):
            raise broken(f"words の {number} 件目に word・instead・why がありません")
        words.append(Word(item["word"], item["instead"], item["why"]))
    return Style(headings=headings, limits=limits, words=words)


def _reason(error: OSError | UnicodeDecodeError) -> str:
    if isinstance(error, FileNotFoundError):
        return "ファイルがありません"
    if isinstance(error, UnicodeDecodeError):
        return "UTF-8 ではありません"
    return error.strerror  # OS の失敗には、いつも番号と文が付く


# --- 質問のファイル ----------------------------------------------------------------------------


def language_of(path: Path) -> str:
    """質問のファイルの面談(`.kiro/specs/<名前>/qa/Q-NN.yaml`)の spec.json の language。"""
    spec_json = path.parent.parent / "spec.json"
    try:
        data = json.loads(files.read_text(spec_json))
    except (OSError, ValueError):
        return DEFAULT_LANGUAGE
    language = data.get("language") if isinstance(data, dict) else None
    return language if isinstance(language, str) and language else DEFAULT_LANGUAGE


def lint_file(path: Path, style: Style) -> list[Finding]:
    try:
        text = files.read_text(path)
    except (OSError, UnicodeDecodeError) as error:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise LintError(f"{path}: 質問のファイルを読めません({_reason(error)})。") from error
    try:
        data = qa_yaml.load(text)
    except qa_yaml.YamlProblem as problem:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise LintError(f"{path}: YAML として読めません({problem.message})。") from problem
    return lint_data(data, path.name, style, language_of(path))


def lint_data(data: dict[str, object], file: str, style: Style, language: str) -> list[Finding]:
    if data.get("status") == WITHDRAWN:
        return []
    findings: list[Finding] = []

    def add(field: str, kind: str, message: str) -> None:
        findings.append(Finding(file, field, kind, message))

    background = _text(data.get("background"))
    if background is not None:
        _check_headings(background, style.headings_for(language), add)
    for field, text in _fields(data):
        limit_key = "choice" if field.startswith("choices[") else field
        limit = style.limits.get(limit_key)
        if limit is not None:
            size = count(text)
            if size > limit:
                label = "本文" if field == "background" else "文"
                add(field, KIND_LENGTH, f"{label}が {size} 字です(目安 {limit} 字まで)")
        if field != "title":
            for sentence in split_sentences(text):
                size = count(sentence)
                if size > style.limits["sentence"]:
                    add(
                        field,
                        KIND_LENGTH,
                        f"1 文が {size} 字です(目安 {style.limits['sentence']} 字まで): "
                        f"{_head(sentence)}",
                    )
        if field == "question":
            questions = [s for s in split_sentences(text) if _QUESTION_SENTENCE.search(s)]
            if len(questions) >= 2:
                add(
                    field,
                    KIND_QUESTIONS,
                    f"問いの文が {len(questions)} つあります。"
                    "1 つの質問では 1 つのことだけを尋ねます",
                )
        for word in style.words:
            if word.word in text:
                add(
                    field,
                    KIND_WORD,
                    f"「{word.word}」は使いません。「{word.instead}」に言い換えます({word.why})",
                )
    return findings


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _fields(data: dict[str, object]) -> Iterator[tuple[str, str]]:
    """調べる欄と文。選択肢は `choices[<記号>]`。"""
    for field in ("title", "background", "question", "why"):
        text = _text(data.get(field))
        if text is not None:
            yield field, text
    choices = data.get("choices")
    if isinstance(choices, list):
        for number, choice in enumerate(choices, start=1):
            if not isinstance(choice, dict):
                continue
            text = _text(choice.get("text"))
            if text is None:
                continue
            key = choice.get("id")
            yield f"choices[{key if isinstance(key, str) else number}]", text
    text = _text(data.get("recommendation"))
    if text is not None:
        yield "recommendation", text


def count(text: str) -> int:
    """空白と改行を除いた字数。"""
    return len("".join(text.split()))


def split_sentences(text: str) -> list[str]:
    """行と文の終わりで区切った文(空の物は除く)。"""
    sentences: list[str] = []
    for line in text.splitlines():
        for part in _SENTENCE_END.split(line):
            part = part.strip()
            if part:
                sentences.append(part)
    return sentences


def _head(sentence: str) -> str:
    return sentence if len(sentence) <= _HEAD_SIZE else sentence[:_HEAD_SIZE] + "…"


def _check_headings(background: str, headings: dict[str, str], add) -> None:
    decide, now, open_ = (headings[key] for key in HEADING_KEYS)
    lines = [line.rstrip() for line in background.splitlines()]
    content = [(number, line) for number, line in enumerate(lines) if line.strip()]
    if not content or not content[0][1].lstrip().startswith(decide):
        add(
            "background",
            KIND_HEADING,
            f"背景は「{decide}」の行で始めます(何を決めるかを 1 文で書く)",
        )
    elif not content[0][1].lstrip()[len(decide) :].strip():
        add("background", KIND_HEADING, f"「{decide}」の後に、何を決めるかを 1 文で書きます")

    found: list[tuple[int, str]] = []  # (行の番号, 見出しの種類)
    for number, line in content:
        stripped = line.lstrip()
        for key, word in (("decide", decide), ("now", now), ("open", open_)):
            if stripped.startswith(word):
                found.append((number, key))
                break
    kinds_found = [key for _, key in found]
    if "now" not in kinds_found:
        add("background", KIND_HEADING, f"「{now}」の見出しと、その下の箇条がありません")
    order = [key for key in HEADING_KEYS if key in kinds_found]
    if kinds_found != order:
        add(
            "background",
            KIND_HEADING,
            f"見出しの順が違います。「{decide}」→「{now}」→「{open_}」の順に書きます",
        )

    # 今の状態・まだ決まっていないことの見出しの下は、次の見出しまで箇条で書く。
    for index, (number, key) in enumerate(found):
        if key == "decide":
            continue
        word = now if key == "now" else open_
        heading_line = lines[number].lstrip()
        end = found[index + 1][0] if index + 1 < len(found) else len(lines)
        body = [line for line in lines[number + 1 : end] if line.strip()]
        rest_of_heading = heading_line[len(word) :].strip()
        not_bullets = [line for line in body if not _is_bullet_or_continuation(line)]
        if rest_of_heading or not body or not_bullets:
            add(
                "background",
                KIND_HEADING,
                f"「{word}」の下は、改行して箇条(- で始まる行)で書きます",
            )


def _is_bullet_or_continuation(line: str) -> bool:
    # 字下げした行は、前の箇条の続き。
    return bool(_BULLET.match(line.lstrip())) or line[:1] in (" ", "\t", "　")


# --- コマンド ---------------------------------------------------------------------------------


def main(paths: Sequence[str]) -> int:
    if not paths:
        print("使い方: qa-check lint <質問のファイル>…", file=sys.stderr)
        return 2
    project = files.cwd()
    try:
        style = load_style(project)
    except LintError as error:
        print(error, file=sys.stderr)
        return 2
    # 読めないファイルがあっても、残りのファイルの点は出す。
    counts = [_print_findings(Path(name), style) for name in paths]
    if None in counts:
        return 2
    total = sum(counts)
    if total:
        print(f"点が {total} 件あります。誤検知でなければ直してください。")
        return 1
    print(f"点はありません({len(paths)} ファイル)。")
    return 0


def _print_findings(path: Path, style: Style) -> int | None:
    """1 つのファイルの点を出し、その件数を返す。読めなければ標準エラーに出して None。"""
    try:
        findings = lint_file(path, style)
    except LintError as error:
        print(error, file=sys.stderr)
        return None
    for finding in findings:
        print(format_finding(finding))
    return len(findings)
