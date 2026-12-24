"""既存の動きの検査(kiro-behavior)が読む書類の、切り出し。

- 消すと決めた項目: 要件の書類の `## Behavior Removals` の節。`- D-<番号>: <本文>(<根拠>)` の
  並びか、`- なし`(英語の書類では `- none`)。根拠は、利用者の言葉の引用か、質問の番号。
- 利用者の言葉: `brief.md` の `## 利用者の言葉` の節。brief の無いスペックでは、要件の書類の
  `## Project Description (Input)` の節。

- 現行仕様の無い機能のソースの場所: `behavior.md` の `## Sources` の節。
- 無くなった物の行き先: `behavior.md` の `## Accounts` の節。`- <無くなった物> -> <行き先>` の並び。
- テストの名前: テストのファイルの文から読む。Python は `def test_…`、JavaScript と TypeScript は
  `it` と `test` の最初の文字列。

形の取り決めは、スペック keep-existing-behavior の design.md の「Data Models」と、プラグインの
`rules/behavior.md`。形に合わない行は、行の番号を付けた誤りの文にする。
"""

from __future__ import annotations

import ast
import re
import warnings
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from itertools import accumulate

from kiro_spec.baseline_doc import FEATURE_NAME, MarkScan
from kiro_spec.baseline_doc import REMOVALS_HEADING as MARKED_REMOVALS
from kiro_spec.qa_store import SPEC_NAME, SPECS_DIR

REMOVALS_HEADING = "behavior removals"
WORDS_HEADINGS = ("利用者の言葉", "user's words", "users' words", "user words")
DESCRIPTION_HEADINGS = ("project description (input)",)
SOURCES_HEADING = "sources"
ACCOUNTS_HEADING = "accounts"
NONE = ("なし", "none")
ARROW = " -> "

_HEADING = re.compile(r"##\s+(.*?)\s*#*\s*")
# 要件の区切りになる見出しと、区切りになってしまう Acceptance Criteria
_BLOCK_HEADING = re.compile(r"###? ")
_HIGH_CRITERIA = re.compile(r"##?#?\s+acceptance criteria\s*#*\s*", re.IGNORECASE)
_BASELINE_REMOVALS = re.compile(r"#+\s*baseline[\s_-]*removals?", re.IGNORECASE)
_REMOVED_REQUIREMENT = re.compile(rf"\s*[-*+] {FEATURE_NAME} R-[0-9]+:")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_ITEM = re.compile(r"D-([0-9]+): *(\S.*)", re.DOTALL)
_BRACKET = re.compile(r"[(（]")
_CLOSED = re.compile(r"(.*)[)）]\s*[。.]?", re.DOTALL)
# 根拠の 1 つ。引用の中に括弧や区切りがあってもよいように、次の根拠か終わりの前までを引用と見る
_SOURCE_START = rf"(?:利用者「|user [\"“]|(?:{SPEC_NAME} )?Q-[0-9])"
_SOURCE = re.compile(
    rf"\s*(?:利用者「(?P<words>.+?)」|user [\"“](?P<said>.+?)[\"”]"
    rf"|(?:(?P<spec>{SPEC_NAME}) )?(?P<question>Q-[0-9]{{2,}}))"
    rf"\s*(?:$|[、,](?=\s*{_SOURCE_START}))",
    re.DOTALL,
)
_QA_LINE = re.compile(r"QA:")
_QA_FOLDER = re.compile(rf"{re.escape(SPECS_DIR)}/({SPEC_NAME})/qa\b")
_PLACE = re.compile(rf"- ({FEATURE_NAME}): *(\S.*)", re.DOTALL)
_NO_PLACE = re.compile(r"(?:なし|none) *[(（](.+)[)）]", re.DOTALL)
_TO_REMOVAL = re.compile(r"D-([0-9]+)")
_TO_CRITERION = re.compile(r"[0-9]+\.[0-9]+")
_TO_INTERNAL = re.compile(r"internal: *(\S.*)", re.DOTALL)
_TO_COMMIT = re.compile(r"commit ([0-9a-f]{7,40})")
_QUOTED = re.compile(r"「[^」\n]*」|[\"“][^\"”\n]*[\"”]")
# 項目の途中の、別の項目の始まり(引用の中は除いてから見る)
_NESTED = re.compile(r"\n(?:[-*+]|[0-9]+[.)])\s|(?<!^)(?<!^- )(?<![A-Za-z])D-[0-9]+\s*[:：]")
_HIDDEN = re.compile(
    rf"[(（]\s*{_SOURCE_START}|利用者(?:の言葉)?[\s:：]*「|[(（][^()（）]*user\s*[\"“]"
)
_NOISE = re.compile(r"[\s>]+")

PYTHON = (".py",)
SCRIPT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
_LINE_END = re.compile(r"\r\n|\r|\n")
_PYTHON_TEST = re.compile(r"\s*(?:async\s+)?def\s+(test_\w+)")
# テストを実行しない指定(`skip`・`pytest.mark.skip(…)`)。条件の付いた `skipif` は除かない
_SKIP = re.compile(r"(?:[\w.]+\.)?skip(?:\(.*)?", re.DOTALL)
_SCRIPT_STRING = re.compile(
    r"""\s*("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)""", re.DOTALL
)
# テンプレートの文字列。`${ }` の中の、もう 1 段のテンプレートと波括弧までを 1 つと読む
_INNER = r"`(?:\\.|[^`\\])*+`"
_TEMPLATE = rf"`(?:\\.|\$\{{(?:{_INNER}|\{{[^`{{}}]*+\}}|[^`{{}}])*+\}}|[^`\\])*+`"
_REGEX = r"/(?![*/])(?:\\[^\n]|\[(?:\\[^\n]|[^\]\\\n])*+\]|[^/\\\[\n])++/"
# コメント、正規表現(`_REGEX`)、文字列、テストの始まり、語、ほかの文字の 1 つ。先に合った物から
# 読むので、文字列の中のテストは拾わない。`http://` の `//` は、コメントではない
_NOTE = r"(?P<comment>(?<!:)//[^\n]*|/\*.*?\*/)"
_TOKEN = (
    rf"""|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|{_TEMPLATE}"""
    r"|(?<![\w$.])(?P<test>it|test)(?P<marks>(?:\.\w+)*)(?:<[^()`]*>)?\s*(?=[(`])"
    r"|[\w$]+|\S"
)
# `/` は、値の始まる所では正規表現、値の後ろでは割り算。`)` と `}` の後ろはどちらもあるので、
# 引用符やコメントの印を含む物だけを正規表現と読む。タグ(`</p>`・`/>`)は正規表現ではない
_AT_VALUE = re.compile(rf"{_NOTE}|{_REGEX}{_TOKEN}", re.DOTALL)
_AFTER_VALUE = re.compile(rf"{_NOTE}{_TOKEN}", re.DOTALL)
_AFTER_CLOSE = re.compile(rf"{_NOTE}|(?=/[^/\n]*[\"'`*\[])(?!/>){_REGEX}{_TOKEN}", re.DOTALL)
_BEFORE_REGEX = frozenset(
    "return typeof case in of delete void throw new do else await yield instanceof default".split()
)
_ENDS_VALUE = re.compile(r"[\w$\"'`<\]].*|/.+", re.DOTALL)
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)

REMOVAL_SHAPE = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "{line} 行: `- D-<番号>: <できなくなること>(利用者「<引用>」)` か `(Q-<番号>)` の形に"
    "してください: {text}"
)
REMOVAL_TWICE = "{line} 行: D-{id} が 2 つあります({first} 行と {line} 行)。"
REMOVAL_MIXED = "{line} 行: `- なし` と、消すと決めた項目の両方があります。"
REMOVALS_MISSING = (
    "`## Behavior Removals` の節に、消すと決めた項目がありません。"
    "消す物が無ければ `- なし` と書いてください。"
)
UNREAD_HEADING = (
    "{line} 行: 見出しが `### Requirement <番号>: <題>` の形でないので、下の印が読めません。"
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "この形に直してください: {text}"
)
UNREAD_CRITERIA = "{line} 行: 見出しを `#### Acceptance Criteria` にしてください: {text}"
OUTSIDE_REMOVALS = (
    "{line} 行: 消す現行仕様の要件は、`## Baseline Removals` の節に書いてください"
    "(消すのでなければ、行の頭を違う形にしてください): {text}"
)
UNREAD_REMOVALS = "{line} 行: 見出しを `## Baseline Removals` にしてください: {text}"
SOURCE_SHAPE = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "{line} 行: `- <機能>: <ファイル>、…` の形にしてください: {text}"
)
SOURCE_TWICE = "{line} 行: {feature} が 2 つあります({first} 行と {line} 行)。"
ACCOUNT_SHAPE = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "{line} 行: `- <無くなった物> -> <行き先>` の形にしてください: {text}"
)
ACCOUNT_TWICE = "{line} 行: {key} の行き先が 2 つあります({first} 行と {line} 行)。"
ACCOUNT_STAR = "{line} 行: `*` を使えるのは、行き先が `D-<番号>` のときだけです: {text}"
ACCOUNT_STAR_KEPT = (
    "{line} 行: `*` を使えるのは、ファイルごと無くなった物と、現行仕様の条件だけです: {text}"
)
ACCOUNT_UNUSED = (
    "{line} 行: {key} は、無くなった物ではありません。"
    "検査が挙げた形と違っていないかも確かめてください。"
)


@dataclass(frozen=True)
class Quote:
    """利用者の言葉の引用。"""

    text: str


@dataclass(frozen=True)
class Question:
    """QA の記録の質問。spec は、番号の前に書かれたスペックの名前。"""

    spec: str | None
    id: str

    def __str__(self) -> str:
        return f"{self.spec} {self.id}" if self.spec else self.id


@dataclass(frozen=True)
class Decision:
    """消すと決めた項目の 1 つ。"""

    id: int
    text: str  # 根拠を含む本文
    sources: tuple[Quote | Question, ...]


def section(text: str, headings: tuple[str, ...]) -> list[tuple[int, str]]:
    """`## ` の見出しが headings のどれかである節の (行の番号, 文)。無ければ空。

    HTML のコメントは除く。同じ見出しが 2 つ以上あれば、全部をつなぐ。
    """
    plain = _COMMENT.sub(lambda found: "\n" * found.group().count("\n"), text)
    lines: list[tuple[int, str]] = []
    inside = False  # pragma: no mutate: None でも同じに働く
    for number, line in enumerate(plain.splitlines(), start=1):
        heading = _HEADING.fullmatch(line)
        if heading:
            inside = heading.group(1).lower() in headings
        elif inside:
            lines.append((number, line))
    return lines


def _items(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """節の項目(`- ` を除いた物)。字下げの行は前の項目につなぐ。ほかの行は、頭に印を付けず返す。"""
    found: list[tuple[int, str]] = []
    for number, line in lines:
        if line[:1].isspace() and line.strip() and found:
            found[-1] = (found[-1][0], f"{found[-1][1]}\n{line.strip()}")
        elif line.strip():
            found.append((number, line.rstrip()))
    return found


def _sources(text: str) -> tuple[Quote | Question, ...]:
    """括弧の中の、根拠の並び。形が違えば空。"""
    found: list[Quote | Question] = []
    at = 0
    while at < len(text):
        source = _SOURCE.match(text, at)
        if source is None:
            return ()
        words = source["words"] or source["said"]
        found.append(Quote(words) if words else Question(source["spec"], source["question"]))
        at = source.end()
    return tuple(found)


def _decision(item: str) -> Decision | None:
    """`- D-<番号>: <本文>(<根拠>)` の 1 つ。根拠の括弧は、中が根拠として読める最後の括弧。

    中に別の項目があるか、本文の途中に根拠の括弧の始まりがあれば、形が違うと見る。確かめない
    根拠が残るのを防ぐため。
    """
    found = _ITEM.fullmatch(item.removeprefix("- "))
    closed = _CLOSED.fullmatch(found[2]) if found else None
    nested = _NESTED.search(_QUOTED.sub("", item))
    if found is None or closed is None or not item.startswith("- ") or nested:
        return None
    brackets = [bracket.start() for bracket in _BRACKET.finditer(closed[1])]
    for at in reversed(brackets):
        sources = _sources(closed[1][at + 1 :])
        if sources:
            hidden = _HIDDEN.search(closed[1][:at])
            return None if at == 0 or hidden else Decision(int(found[1]), found[2], sources)
    return None


def read_removals(requirements_md: str) -> tuple[list[Decision], list[str]]:
    """消すと決めた項目と、書き方の誤り。"""
    items = _items(section(requirements_md, (REMOVALS_HEADING,)))
    if not items:
        return [], [REMOVALS_MISSING]
    none = [number for number, item in items if item.removeprefix("- ") in NONE]
    if none and len(items) == 1:
        return [], []
    decisions: dict[int, Decision] = {}
    places: dict[int, int] = {}
    errors: list[str] = []
    for number, item in items:
        decision = _decision(item)
        if number in none:
            continue
        if decision is None:
            errors.append(REMOVAL_SHAPE.format(line=number, text=item))
        elif decision.id in decisions:
            errors.append(
                REMOVAL_TWICE.format(line=number, id=decision.id, first=places[decision.id])
            )
        else:
            decisions[decision.id], places[decision.id] = decision, number
    errors += [REMOVAL_MIXED.format(line=number) for number in none]
    return list(decisions.values()), errors


def unread_parts(requirements_md: str, scan: MarkScan) -> list[str]:
    """形か場所が違うために、取り込みの手順(baseline_doc.scan_marks)が読み飛ばす所。

    読み飛ばしたまま比べると、書き換えるか消す現行仕様の条件が無くなっても、見つからない。
    """
    errors: dict[int, str] = {}
    requirements = {requirement.line for requirement in scan.requirements}
    removals = {removal.line for removal in scan.removals}
    at, heading = 1, ""
    for number, line in enumerate(requirements_md.splitlines(), start=1):
        if _BASELINE_REMOVALS.match(line) and line.rstrip() != MARKED_REMOVALS:
            errors[number] = UNREAD_REMOVALS.format(line=number, text=line)
        elif _HIGH_CRITERIA.fullmatch(line):
            errors[number] = UNREAD_CRITERIA.format(line=number, text=line)
        elif _REMOVED_REQUIREMENT.match(line) and number not in removals:
            errors[number] = OUTSIDE_REMOVALS.format(line=number, text=line)
        if _BLOCK_HEADING.match(line):
            at, heading = number, line
        elif line.startswith("_Baseline:") and at not in requirements:
            errors[at] = UNREAD_HEADING.format(line=at, text=heading)
    return list(errors.values())


def squeeze(text: str) -> str:
    """空白と引用の印(`>`)を除いた文。引用が同じ文かを比べるため。"""
    return _NOISE.sub("", text)


def user_words(document: str, headings: tuple[str, ...]) -> str:
    """利用者の言葉の節の文(空白を除いた形)。節が無ければ空。"""
    return squeeze("\n".join(line for _, line in section(document, headings)))


def qa_folders(spec: str, requirements_md: str) -> list[str]:
    """質問を探すスペックの名前。自分と、要件の書類の `QA:` の行にある物(出た順、重なりなし)。"""
    lines = [line for line in requirements_md.splitlines() if _QA_LINE.search(line)]
    return list(dict.fromkeys([spec, *_QA_FOLDER.findall("\n".join(lines))]))


# --- 現行仕様の無い機能のソースの場所 ---------------------------------------------------------


@dataclass(frozen=True)
class Place:
    """機能の今の動きを作っているファイル。無い機能では、reason に理由がある。"""

    line: int
    feature: str
    paths: tuple[str, ...]
    reason: str = ""


def _place(line: int, item: str) -> Place | None:
    found = _PLACE.fullmatch(item)
    if found is None:
        return None
    if none := _NO_PLACE.fullmatch(found[2]):
        return Place(line, found[1], (), none[1])
    paths = (path.strip(" `\n") for path in re.split("[、,]", found[2]))
    return Place(line, found[1], tuple(paths))


def read_sources(behavior_md: str) -> tuple[dict[str, Place], list[str]]:
    """機能ごとのソースの場所と、書き方の誤り。"""
    places: dict[str, Place] = {}
    errors: list[str] = []
    for line, item in _items(section(behavior_md, (SOURCES_HEADING,))):
        place = _place(line, item)
        if place is None:
            errors.append(SOURCE_SHAPE.format(line=line, text=item))
        elif place.feature in places:
            first = places[place.feature].line
            errors.append(SOURCE_TWICE.format(line=line, feature=place.feature, first=first))
        else:
            places[place.feature] = place
    return places, errors


# --- 無くなった物の行き先 ---------------------------------------------------------------------


@dataclass(frozen=True)
class ToRemoval:
    """消すと決めた項目。"""

    id: int

    def __str__(self) -> str:
        return f"D-{self.id}"


@dataclass(frozen=True)
class ToCriterion:
    """このスペックの要件の条件の番号(`2.3`)。"""

    id: str

    def __str__(self) -> str:
        return self.id


@dataclass(frozen=True)
class ToInternal:
    """利用者から見える動きではない。"""

    reason: str

    def __str__(self) -> str:
        return f"internal: {self.reason}"


@dataclass(frozen=True)
class ToCommit:
    """別の変更が消した。"""

    sha: str

    def __str__(self) -> str:
        return f"commit {self.sha}"


@dataclass(frozen=True)
class ToPlace:
    """今あるファイル・テスト・文字列。"""

    text: str

    def __str__(self) -> str:
        return self.text


Target = ToRemoval | ToCriterion | ToInternal | ToCommit | ToPlace


@dataclass(frozen=True)
class Account:
    """行き先の記録の 1 行。

    テストの名前には ` -> ` が入ることがあり、文だけでは左右の境が決まらない。そこで、ありうる
    分け方を全部持ち、無くなった物の名前と突き合わせるときに決める。
    """

    line: int
    text: str
    splits: tuple[tuple[str, Target], ...]


@dataclass
class Accounts:
    """無くなった物と突き合わせた、行き先の記録。"""

    targets: dict[str, Target] = field(default_factory=dict)
    lines: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    unused: list[Account] = field(default_factory=list)


def _target(text: str) -> Target:
    if found := _TO_REMOVAL.fullmatch(text):
        return ToRemoval(int(found[1]))
    if _TO_CRITERION.fullmatch(text):
        return ToCriterion(text)
    if found := _TO_INTERNAL.fullmatch(text):
        return ToInternal(found[1])
    if found := _TO_COMMIT.fullmatch(text):
        return ToCommit(found[1])
    return ToPlace(text)


def _account(line: int, item: str) -> Account:
    text = item.removeprefix("- ")
    parts = text.split(ARROW) if item.startswith("- ") else []
    splits = (
        (ARROW.join(parts[:at]).strip(), ARROW.join(parts[at:]).strip()) for at in range(len(parts))
    )
    return Account(line, text, tuple((a, _target(b)) for a, b in splits if a and b))


def read_accounts(behavior_md: str) -> list[Account]:
    items = _items(section(behavior_md, (ACCOUNTS_HEADING,)))
    return [_account(line, item) for line, item in items]


def _matches(account: Account, lost: Mapping[str, str]) -> tuple[list[str], Target, bool] | None:
    """行の左が指す無くなった物の名前と、行き先と、`*` でまとめたか。どれも指さなければ None。

    lost は、無くなった物の名前と、まとめて指すときの `*` の前の部分(まとめられない物は空)。
    """
    for left, target in account.splits:
        if left in lost:
            return [left], target, False
    for left, target in account.splits:
        keys = [key for key, group in lost.items() if group and left == f"{group}*"]
        if keys:
            return keys, target, True
    return None


def _stars_kept_file(account: Account, lost: Mapping[str, str]) -> bool:
    """残ったファイルの物を、`*` でまとめているか。"""
    starred = [left.removesuffix("*") for left, _ in account.splits if left.endswith("*")]
    return any(key.startswith(start) for start in starred for key in lost)


def match_accounts(accounts: list[Account], lost: Mapping[str, str]) -> Accounts:
    """行き先の記録の 1 行ずつを、無くなった物と突き合わせる。"""
    found = Accounts()
    for account in accounts:
        matched = _matches(account, lost)
        if not account.splits:
            found.errors.append(ACCOUNT_SHAPE.format(line=account.line, text=account.text))
        elif matched is None and _stars_kept_file(account, lost):
            found.errors.append(ACCOUNT_STAR_KEPT.format(line=account.line, text=account.text))
        elif matched is None:
            found.unused.append(account)
        elif matched[2] and not isinstance(matched[1], ToRemoval):
            found.errors.append(ACCOUNT_STAR.format(line=account.line, text=account.text))
        else:
            _record(found, account, matched[0], matched[1])
    return found


def _record(found: Accounts, account: Account, keys: list[str], target: Target) -> None:
    for key in keys:
        if key in found.targets:
            found.errors.append(
                ACCOUNT_TWICE.format(line=account.line, key=key, first=found.lines[key])
            )
        else:
            found.targets[key], found.lines[key] = target, account.line


# --- テストの名前 -----------------------------------------------------------------------------


@dataclass(frozen=True)
class TestCase:
    """テストのファイルの中の、テスト 1 つ。行の番号は 1 から。"""

    __test__ = False  # pytest に、試験のクラスと間違えさせない

    title: str  # 同じ名前の 2 つ目からは、後ろに `#2` のように番号が付く
    name: str  # ソースに書かれた名前
    line: int  # 名前のある行
    start: int  # 始まりの行(Python では、上に続くデコレーターの最初の行)


def _lines_as_git(text: str) -> list[int]:
    """Python の数え方の行の 1 つずつの、git の数え方の番号。Python は `\\r` だけの改行も数える。"""
    return list(accumulate(("\n" in end for end in _LINE_END.findall(text)), initial=1))


def _python_tests(text: str) -> list[tuple[str, int, int]]:
    """`def test_…` の (名前, 行, 始まりの行)。`skip` の付いた物は除く。"""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # 前の版の書き方への知らせは出さない
            nodes = list(ast.walk(ast.parse(text)))
    except (SyntaxError, ValueError):
        lines = enumerate(text.split("\n"), start=1)
        return [(found[1], n, n) for n, line in lines if (found := _PYTHON_TEST.match(line))]
    rows = _lines_as_git(text)
    return [
        (node.name, rows[node.lineno - 1], rows[min(n.lineno for n in marked) - 1])
        for node in nodes
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test_")
        and not any(_SKIP.fullmatch(ast.unparse(mark)) for mark in node.decorator_list)
        for marked in [(node, *node.decorator_list)]
    ]


def script_tokens(text: str, at: int = 0) -> Iterator[re.Match[str]]:
    """JavaScript・TypeScript の文を、コメント・文字列・正規表現・語・記号に分ける。"""
    before = ""  # コメントでない、1 つ前の物
    while True:
        pattern = _AT_VALUE
        if before in (")", "}"):
            pattern = _AFTER_CLOSE
        elif before not in _BEFORE_REGEX and _ENDS_VALUE.fullmatch(before):
            pattern = _AFTER_VALUE
        token = pattern.search(text, at)
        if token is None:
            return
        yield token
        before = before if token["comment"] else token[0]
        at = token.end()


def _after_group(text: str, at: int) -> int:
    """`(` か `` ` `` で始まる塊の、終わりの次の場所。文字列とコメントの中の括弧は数えない。"""
    depth = 0
    for token in script_tokens(text, at):
        if token[0] in "([{":
            depth += 1
        elif token[0] in ")]}":
            depth -= 1
        if depth == 0:
            return token.end()
    return len(text)


def _script_title(text: str, at: int) -> str | None:
    """`it` か `test` の後ろの、最初の文字列。`.each` の表のように、先に別の塊があれば飛ばす。"""
    while text[at : at + 1] in ("(", "`"):
        if found := _SCRIPT_STRING.match(text, at + 1) if text[at] == "(" else None:
            return " ".join(_ESCAPE.sub(r"\1", found[1][1:-1]).split())
        at = _after_group(text, at)
        at += len(text[at:]) - len(text[at:].lstrip())
    return None


def _script_tests(text: str) -> list[tuple[str, int, int]]:
    """`it('…')`・`test('…')` の (名前, 行, 始まりの行)。`skip` と `todo` の付いた物は除く。"""
    found = []
    for token in script_tokens(text):
        if token["test"] is None or {"skip", "todo"} & set(token["marks"].split(".")):
            continue
        title = _script_title(text, token.end())
        if title is not None:
            line = text[: token.start()].count("\n") + 1
            found.append((title, line, line))
    return found


def readable_tests(path: str) -> bool:
    """テストの名前を読める言語のファイルか。"""
    return path.endswith((*PYTHON, *SCRIPT))


def tests_in(path: str, text: str) -> list[TestCase]:
    """ファイルの中のテスト。ファイルに書かれた順。"""
    if not readable_tests(path):
        return []
    read = _python_tests if path.endswith(PYTHON) else _script_tests
    counts: Counter[str] = Counter()
    found: list[TestCase] = []
    in_order = sorted(
        read(text),
        key=lambda one: one[1],  # pragma: no mutate: 始まりの行で並べても同じ順になる
    )
    for name, line, start in in_order:
        counts[name] += 1
        title = name if counts[name] == 1 else f"{name}#{counts[name]}"
        found.append(TestCase(title, name, line, start))
    return found
