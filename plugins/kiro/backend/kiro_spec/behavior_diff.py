"""スペック開始時点のコミットなどと、今のコミットの差分を読む(kiro-behavior の最終の段階)。

git は自分では起動しない。起動の口は behavior_check が渡す(`Run`)。ファイルの場所は、git からは
リポジトリの一番上のフォルダを基準に受け取り、`Repo.local` の 1 か所で、プロジェクトのフォルダを
基準に直す。プロジェクトのフォルダの外のファイルは扱わない。
"""

from __future__ import annotations

import io
import re
import tokenize
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from itertools import groupby, islice
from pathlib import PurePosixPath
from typing import Any, Protocol

from kiro_spec.baseline import Unreadable
from kiro_spec.behavior import LOST, Hunk, Line, Piece, settle
from kiro_spec.behavior_doc import SCRIPT, readable_tests, script_tokens

EXECUTABLE = "100755"
ABSENT = "000000"
SPECS = ".kiro/specs/"
BASELINES = ".kiro/baseline/"
DOCUMENTS = (SPECS, BASELINES)
# 道具が作るロックファイル(依存ライブラリの版を固定するファイル)
LOCKS = frozenset(
    ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "uv.lock")
    + ("poetry.lock", "Cargo.lock", "lake-manifest.json")
)
DOCS = frozenset((".md", ".mdx", ".markdown", ".rst", ".adoc", ".txt"))
MOVED_LETTERS = 20
SHORT = 7  # コミットの短い SHA の長さ

MOVED = "移動と見なした行: {before} -> {after}「{text}」"
BARE_LINES = "語の無い行として除いた場所: {path}:{lines}"
COMMENT_LINES = "コメントの行を除いた場所: {path}:{lines}"
OTHERS = "別のスペックだけが消したので除いた物: {place}(コミット {commits})"
NOT_IN_RANGE = "スペック開始時点から今までの間のコミットではありません"
OUR_COMMIT = "このスペックのコミットです"
NOT_REMOVED = "この物を消していません"
NOT_REWRITTEN = "このテストの中身を変えていません"
LOCK_CHANGED = "ロックファイルの変更: {path}"
BINARY_CHANGED = "中身を読めないファイルの変更: {path}"
SPACES_CHANGED = "空白だけの変更: {path}:{lines}"
TEST_LINES = "テストのファイルの中で消えた行: {path}:{lines}"
TEST_SKIPPED = "テストを実行しない指定が足されたテストのファイル: {path}:{lines}"
TEST_UNREAD = "名前を読めない言語のテストのファイル: {path}"

# 利用者の設定で出力が変わらないようにする指定
_DIFF = (
    "diff --raw -z --patch -U0 --no-renames --no-abbrev --no-ext-diff --no-textconv --no-color"
    " --diff-algorithm=myers --src-prefix=a/ --dst-prefix=b/ --inter-hunk-context=0"
).split()
_VERIFY = ["rev-parse", "--verify", "--quiet"]
_STATUS = ["status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all"]
_LIST = ["ls-tree", "-r", "-z"]
_STAGED = ["ls-files", "--stage", "-z"]
_READ = ["cat-file", "--batch"]
# 名前の変わったファイルを、前の名前へたどらせない。移した先の行は、移したコミットが足した物と見る。
# 利用者の設定の、飛ばすコミットの一覧(blame.ignoreRevsFile)も使わない
_BLAME = ["blame", "--no-follow", "-w", "--line-porcelain", "--ignore-revs-file="]
_BLAMED = re.compile(r"([0-9a-f]{40,64}) ([0-9]+) [0-9]+(?: [0-9]+)?")
_LOG = (
    "log -c --raw -z --no-renames --no-abbrev --topo-order --full-history"
    " --format=%x01%H%x02%P%x02%s"
).split()
# ブランチ(リモートの物を含む)とタグからたどれるコミット。`git stash` した物は入らない
BRANCHES = "--branches --remotes --tags"

# `--raw -z` の 1 つ。マージでは、親の数だけ `:` と、前の権限・中身が並ぶ
_RAW = re.compile(r"(:+)((?:[0-7]{6} )+)((?:[0-9a-f]{40,64} )+)[A-Z]+\0([^\0]+)\0")
_TREE = re.compile(r"([0-7]{6}) [a-z]+ ([0-9a-f]+)\t([^\0]+)\0")
_ADDED = re.compile(r"([0-7]{6}) ([0-9a-f]+) [0-3]\t([^\0]+)\0")
_HUNK = re.compile(r"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@.*")
# 差分の 1 つのファイルの始まり。引用符・逆斜線・制御文字のある場所は、引用符で囲まれる
_FILE = re.compile(r'diff --git (?:a/(?P<plain>.*)|"a/(?P<quoted>(?:\\.|[^"\\])*)" .*)')
_QUOTED = re.compile(r"\\([0-7]{3}|.)")
_CONTROLS = {"a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r"}
_BINARY = "Binary files "
_BLOB = re.compile(rb"([0-9a-f]+) (?:missing|[a-z]+ ([0-9]+))\n")
# 英数字、かなと漢字、演算子の、それぞれの続き。ほかの文字(括弧や区切り)は語ではない
_JAPANESE = "ぁ-ゖァ-ヺー一-鿿㐀-䶿々〆"
_WORD = re.compile(rf"(?:[^\W{_JAPANESE}]|\$)+|[{_JAPANESE}]+|[-+*/%=<>!&|^~?@]+")
_LETTER = re.compile(rf"[A-Za-z0-9{_JAPANESE}]")
_SKIPPED = re.compile(r"\b(?:skip\w*|importorskip|todo|xfail)\b")
_ONLY_RETURN = re.compile(r"\r(?!\n)")
_NEXT_LINE = re.compile("\n")
_NOT_LINE_END = re.compile(r"[^\n]")
_STRING = r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""
_STYLE_COMMENT = re.compile(rf"(?P<comment>/\*.*?\*/)|{_STRING}", re.DOTALL)
# JSX を書けない種類
_TYPED = (".ts", ".mts", ".cts")
# JSX の本文の中ではなく、文の区切りか式の途中だと分かる物
_IN_CODE = re.compile(r"[;,(\[{)}=&|?:+]?|[\"'].+")
_TELLS = frozenset("<{}();=")
# 何行にもわたる文字列の書き方。これがある設定では、`#` で始まる行もコメントとは限らない
_HASH_COMMENTS = {
    ".sh": re.compile("<<"),
    ".bash": re.compile("<<"),
    ".toml": re.compile("\"\"\"|'''"),
    ".yaml": re.compile(r"[|>][-+0-9]*[ \t]*(?:#.*)?$", re.MULTILINE),
    ".yml": re.compile(r"[|>][-+0-9]*[ \t]*(?:#.*)?$", re.MULTILINE),
}
# コメントと、引用符の文字列。閉じない引用符は 1 文字で合う
_QUOTES = re.compile(
    r"""(?:^|(?<=\s))#[^\n]*|\\.|(?P<text>'[^']*'|"(?:\\.|[^"\\])*"|['"])""",
    re.DOTALL | re.MULTILINE,
)
_HASH_COMMENT = re.compile(r"^(?:[^\"'#\n]*[ \t])?(?P<comment>#[^\n]*)", re.MULTILINE)
_ANY_COMMENT = re.compile(r"(?:^|(?<=\s))(?P<comment>(?://|#|--|<!--|/\*)[^\n]*)", re.MULTILINE)
_COMMIT = re.compile(r"\x01([0-9a-f]+)\x02([^\x02]*)\x02([^\0]*)\0([^\x01]*)")
_SUBJECT = re.compile(r"[a-z]+\(([^()]+)\)!?:")
_TEST_FILE = re.compile(r"(?:.*/)?(?:test_[^/]*\.py|[^/]*(?:_test|\.test|\.spec)\.[^/]*|tests/.*)")


class GitFailed(Unreadable):
    """git が失敗を返した。"""


class Run(Protocol):
    """git の 1 回の呼び出し。失敗したときは例外になる。"""

    def __call__(self, args: Sequence[str], data: bytes = b"") -> bytes: ...


@dataclass(frozen=True)
class Version:
    """1 つのファイルの、1 つの時点の姿。"""

    mode: str
    blob: str

    @property
    def exists(self) -> bool:
        return self.mode != ABSENT


@dataclass(frozen=True)
class Change:
    """1 つのファイルの変更。before は親の数だけある(マージでなければ 1 つ)。"""

    path: str
    before: tuple[Version, ...]
    after: Version


@dataclass(frozen=True)
class Edit:
    """差分の 1 か所。行の番号は 1 から。"""

    start: int  # 消えた行の始まり
    removed: tuple[str, ...]
    at: int  # 足された行の始まり
    added: tuple[str, ...]


@dataclass
class Row:
    """差分の行の 1 つ。words は行の中の語で、行き先を調べない行では空。"""

    number: int
    text: str
    words: tuple[str, ...]
    comment: bool = False  # コメントだけの行
    moved: bool = False  # 別の場所に移った行か、その移した先
    others: bool = False  # 別のスペックだけが消した行
    counted: bool = True  # この起点で数える行


@dataclass
class Block:
    """差分の 1 か所の、消えた行と足された行。"""

    path: str
    removed: list[Row]
    added: list[Row]

    def pieces(self) -> list[tuple[str, list[Row]]]:
        """消えた行を空行で区切ったまとまりと、その場所(`<ファイル>:<初め>-<終わり>`)。"""
        groups = groupby(self.removed, key=lambda row: not row.text.strip())
        found = [list(rows) for is_blank, rows in groups if not is_blank]
        return [(f"{self.path}:{span(rows)}", rows) for rows in found]


def span(rows: Sequence[Row]) -> str:
    """行の番号の範囲。1 行なら番号だけ。"""
    first, last = rows[0].number, rows[-1].number
    return f"{first}" if first == last else f"{first}-{last}"


@dataclass
class Diff:
    """1 つの起点と今の差分。"""

    changes: list[Change]
    edits: dict[str, list[Edit]] = field(default_factory=dict)
    binaries: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Commit:
    """スペック開始時点より後のコミット。"""

    sha: str
    parents: tuple[str, ...]
    spec: str | None  # メッセージの先頭 `<種類>(<スペック>):` にある名前
    changes: tuple[Change, ...]


def decode(data: bytes) -> str:
    """git の出力の文。UTF-8 でない物も、元に戻せる形で受ける。"""
    return data.decode(errors="surrogateescape")


def _versions(found: re.Match[str]) -> list[Version]:
    return list(map(Version, found[2].split(), found[3].split()))


class Repo:
    """git に尋ねた結果。場所は、プロジェクトのフォルダを基準にした物。

    tick は、時間の上限を確かめる口。git を呼ばずに長く続く計算の途中で呼ぶ。
    """

    def __init__(self, run: Run, prefix: str, tick: Callable[[], None]) -> None:
        self.run = run
        self.tick = tick
        self.answers: dict[tuple[Callable, str, str], Any] = {}
        self.prefix = prefix
        self.scope = ["--", prefix] if prefix else []
        self.contents: dict[str, bytes] = {}

    def local(self, path: str) -> str | None:
        """リポジトリの一番上からの場所を、プロジェクトからの場所にする。外の物は None。"""
        return path.removeprefix(self.prefix) if path.startswith(self.prefix) else None

    def changes(self, raw: str) -> list[Change]:
        """`--raw -z` の並び。"""
        found: list[Change] = []
        for entry in _RAW.finditer(raw):
            path = self.local(entry[4])
            if path is not None:
                *before, after = _versions(entry)
                found.append(Change(path, tuple(before), after))
        return found

    def resolve(self, name: str) -> str | None:
        """名前の指すコミット。無ければ None。"""
        try:
            return decode(self.run([*_VERIFY, f"{name}^{{commit}}"])).strip()
        except GitFailed:
            return None

    def uncommitted(self) -> list[str]:
        """コミットしていない変更と、git に加えていない新しいファイル。"""
        entries = decode(self.run([*_STATUS, *self.scope])).split("\0")
        paths = [self.local(entry[3:]) for entry in entries if entry]
        return [path for path in paths if path is not None]

    @cached_property
    def tree(self) -> dict[str, Version]:
        """今のコミットのファイル。"""
        return self.tree_at("HEAD")

    def tree_at(self, commit: str) -> dict[str, Version]:
        """1 つのコミットの時のファイル。"""
        return self._versions(_TREE, [*_LIST, commit])

    def staged(self) -> dict[str, Version]:
        """次のコミットに入るファイル(`git add` した物と、今のコミットから変わらない物)。"""
        return self._versions(_ADDED, _STAGED)

    def _versions(self, entry: re.Pattern[str], args: Sequence[str]) -> dict[str, Version]:
        found = entry.finditer(decode(self.run([*args, *self.scope])))
        places = ((self.local(one[3]), Version(one[1], one[2])) for one in found)
        return {path: version for path, version in places if path is not None}

    def load(self, versions: Iterable[Version]) -> None:
        """ファイルの中身を、まとめて読んでおく。"""
        wanted = {v.blob for v in versions if v.exists} - self.contents.keys()
        out = self.run(_READ, "".join(f"{blob}\n" for blob in sorted(wanted)).encode())
        at = 0
        for _ in wanted:
            found = _BLOB.match(out, at)
            assert found is not None  # 尋ねた物の 1 つずつに、必ず答えがある
            size = int(found[2] or 0)
            self.contents[found[1].decode()] = out[found.end() : found.end() + size]
            at = found.end() + size + (found[2] is not None)

    def text_at(self, commit: str, path: str) -> str:
        """1 つのコミットの時の、ファイルの中身。無ければ空。"""
        out = self.run(_READ, f"{commit}:{self.prefix}{path}\n".encode())
        return decode(out.partition(b"\n")[2][:-1])  # 無いときは、`missing` の行だけが返る

    def text(self, version: Version) -> str:
        """ファイルの中身。無いファイルは空。"""
        if not version.exists:
            return ""  # pragma: no mutate: 行にもテストにも数えない文なら、何でも同じ
        if version.blob not in self.contents:
            self.load([version])
        return decode(self.contents[version.blob])

    def read(self, how: Callable[[str, str], Any], path: str, version: Version) -> Any:
        """ファイルの場所と中身を how に渡した答え。同じ版は 1 度だけ読む。"""
        key = how, path, version.blob
        if key not in self.answers:
            self.answers[key] = how(path, self.text(version))
        return self.answers[key]

    def commits(self, revisions: str, *paths: str) -> list[Commit]:
        """履歴の範囲のコミット。子が親より前に並ぶ。paths を渡すと、その場所を変えた物だけ。"""
        scope = [f"{self.prefix}{path}" for path in paths]
        out = decode(self.run([*_LOG, *revisions.split(), "--", *scope]))
        found = []
        for sha, parents, subject, raw in _COMMIT.findall(out):
            named = _SUBJECT.match(subject)
            changes = tuple(self.changes(raw))
            found.append(Commit(sha, tuple(parents.split()), named and named[1], changes))
        return found

    def diff(self, origin: str, *options: str) -> Diff:
        """起点と今のコミットの差分。"""
        text = decode(self.run([*_DIFF, *options, origin, "HEAD", *self.scope]))
        raw, _, patch = text.partition("\0\0")
        diff = Diff(self.changes(raw + "\0"))
        # 「改行が無い」という知らせは、`\\` で始まる。差分の行は、必ず `-` か `+` で始まる
        self._read_patch((n for n in patch.split("\n") if not n.startswith("\\")), diff)
        return diff

    def _read_patch(self, lines: Iterator[str], diff: Diff) -> None:
        """差分の文。消えた行と足された行は、`@@` の行の数だけ読む(行の中身で見分けない)。"""
        path = ""  # pragma: no mutate: 使う前に、必ず見出しがある
        for line in lines:
            if found := _FILE.fullmatch(line):
                path = _path_in(found).removeprefix(self.prefix)
            elif line.startswith(_BINARY):
                diff.binaries.add(path)
            elif found := _HUNK.fullmatch(line):
                start, removed, start_now, added = (
                    int(number) if number else 1 for number in found.groups()
                )
                minus, plus = _take(lines, removed), _take(lines, added)
                diff.edits.setdefault(path, []).append(Edit(start, minus, start_now, plus))


def _path_in(header: re.Match[str]) -> str:
    """差分の 1 つのファイルの始まりに書かれた場所。"""
    if header["quoted"] is None:
        # `<場所> b/<場所>`。名前は変わらないので、長さの半分で分けられる
        return header["plain"][: (len(header["plain"]) - len(" b/")) // 2]
    return _QUOTED.sub(_unquoted, header["quoted"])


def _unquoted(found: re.Match[str]) -> str:
    """引用符の中の、逆斜線で始まる 1 文字。"""
    text = found[1]
    return chr(int(text, 8)) if text.isdigit() else _CONTROLS.get(text, text)


def _take(lines: Iterator[str], count: int) -> tuple[str, ...]:
    """数えた分の行。"""
    return tuple(line[1:] for line in islice(lines, count))


# --- 履歴 -------------------------------------------------------------------------------------

FILE, MODE = "file", "mode"
# ファイルの 1 つの姿から、数える物の名前を並べる
Names = Callable[[Version], Iterable[str]]


def the_file(version: Version) -> list[str]:
    return [FILE] if version.exists else []


def the_mode(version: Version) -> list[str]:
    return [MODE] if version.mode == EXECUTABLE else []


@dataclass(frozen=True)
class Loss:
    """無くなった物を消したコミットを、場所の履歴から探すときの手がかり。"""

    path: str
    names: Names
    lost: tuple[str, ...]  # 空なら、どの物でもよい(前の版のテスト。途中の版を変えた物も認める)
    before: frozenset[str]  # 起点と、その前のコミット


class History:
    """スペック開始時点より後のコミット。"""

    def __init__(self, repo: Repo, start: str, spec: str) -> None:
        self.repo = repo
        self.start = start
        self.spec = spec
        self.commits = {commit.sha: commit for commit in repo.commits(f"{start}..HEAD")}
        self.specs = {path.split("/")[2] for path in repo.tree if path.startswith(SPECS)}
        self.changes: defaultdict[str, list[tuple[Commit, Change]]] = defaultdict(list)
        for commit in self.commits.values():
            for change in commit.changes:
                self.changes[change.path].append((commit, change))
        # このスペックのブランチに直接入ったコミット(最初の親をたどる)
        self.direct: set[str] = set()
        firsts = list(self.commits)[:1]
        while firsts:
            [at] = firsts
            self.direct.add(at)
            firsts = [one for one in self.commits[at].parents[:1] if one in self.commits]

    def ancestors(self, sha: str) -> set[str]:
        """sha と、その前のコミット。スペック開始時点より後の物だけ。"""
        found = {sha} & self.commits.keys()
        for commit in self.commits.values():  # 子が親より前に並ぶ
            if commit.sha in found:
                found.update(self.commits.keys() & commit.parents)
        return found

    def origins(self, start: str) -> list[Origin]:
        """比べる起点。スペック開始時点と、ほかのスペックの変更が入った所を、古い順に並べる。

        マージの親の全部と、このスペックのコミットか、直接入ったスペックの名前の無いコミットの、
        親のうちこのスペックの物でない物。取り込み方がマージでも早送りでも積み直しでも、起点になる。
        """
        found: set[str] = set()
        for commit in self.commits.values():
            for parent in commit.parents:
                theirs = parent in self.commits and not self.ours(self.commits[parent])
                merged = parent in self.commits and len(commit.parents) > 1
                if merged or (theirs and self._on_branch(commit)):
                    found.add(parent)
        later = [Origin(self, sha, f"{sha[:SHORT]}:") for sha in self.commits if sha in found]
        return [Origin(self, start, ""), *reversed(later)]

    def ours(self, commit: Commit) -> bool:
        return commit.spec == self.spec

    def _on_branch(self, commit: Commit) -> bool:
        """このスペックのコミットか、このブランチに直接入った、スペックの名前の無いコミットか。"""
        return self.ours(commit) or (commit.sha in self.direct and commit.spec not in self.specs)

    def touched(self) -> set[str]:
        """このスペックの側のコミットが変えたファイル。マージは、どの親とも違う中身にした物だけ。"""
        commits = filter(self._on_branch, self.commits.values())
        return {change.path for commit in commits for change in commit.changes}

    def rounds(self) -> Iterable[Origin]:
        """比べる起点を古い順に。前の起点で調べた物を引き継ぐ。"""
        origins = self.origins(self.start)
        pairs = zip(
            [None, *origins],
            origins,
            strict=False,  # pragma: no mutate: 既定と同じ。長さは 1 つ違う
        )
        for earlier, origin in pairs:
            if earlier:
                origin.follow(earlier)
            yield origin

    def _by_another_spec(self, commit: Commit) -> bool:
        """別のスペックが、取り込まれた側で作ったコミットか。"""
        return (
            not self.ours(commit)
            and commit.spec in self.specs
            and commit.sha not in self.direct
            and len(commit.parents) == 1
        )

    def removals(
        self, path: str, names: Names, before: frozenset[str]
    ) -> list[tuple[Commit, Counter[str]]]:
        """場所 path の物を減らしたコミットと、減らした数。

        before は、数えないコミット(起点と、その前の物)。マージは、どの親よりも少なくなった数だけを
        数える。取り込んだだけの物は、消していない。
        """
        found = []
        for commit, change in self.changes[path]:
            self.repo.tick()
            if commit.sha in before:
                continue
            least, *others = (Counter(names(version)) for version in change.before)
            for one in others:
                least &= one
            if lost := least - Counter(names(change.after)):
                found.append((commit, lost))
        return found

    def refuses(self, sha: str, loss: Loss) -> str | None:
        """行き先の `commit <SHA>` を認めない理由。"""
        found = [commit for name, commit in self.commits.items() if name.startswith(sha)]
        if len(found) != 1:
            return NOT_IN_RANGE
        if self.ours(found[0]):
            return OUR_COMMIT
        removed = [
            n
            for commit, n in self.removals(loss.path, loss.names, loss.before)
            if commit is found[0]
        ]
        if removed and Counter(loss.lost) <= removed[0]:
            return None
        return NOT_REMOVED if loss.lost else NOT_REWRITTEN

    def by_another_spec(self, loss: Loss) -> list[str]:
        """無くなった物の 1 つずつの、消した別のスペックのコミット。数える物は空。

        別のスペックだけが消した物は、消した数までを除く。
        """
        removals = self.removals(loss.path, loss.names, loss.before)
        left: Counter[str] = Counter()
        makers: dict[str, str] = {}
        for name in set(loss.lost):
            commits = [commit for commit, counts in removals if counts[name]]
            if all(self._by_another_spec(commit) for commit in commits):
                left[name] = sum(counts[name] for _, counts in removals)
                makers[name] = "、".join(commit.sha[:SHORT] for commit in commits)
        found = []
        for name in loss.lost:
            found.append(makers[name] if left[name] > 0 else "")
            left[name] -= 1
        return found


# 数えるかを調べた物: 足したコミット、場所、行の番号かファイル全体の物
Examined = tuple[str, str, object]


class Origin:
    """比べる起点の 1 つ。

    スペック開始時点より後の起点では、ほかのコミットが、開始時点より後に足した物だけを数える。
    だれが足したかは履歴で調べ、文が同じかどうかでは決めない。前の起点で調べた物は、除く。
    """

    def __init__(self, history: History, sha: str, label: str) -> None:
        self.history = history
        self.sha = sha
        self.label = label  # 無くなった物の名前の頭に付ける、短い SHA
        self.before = frozenset(history.ancestors(sha))
        self.blamed: dict[str, list[tuple[str, str]]] = {}
        self.examined: set[Examined] = set()  # この起点と、前の起点で調べた物
        self.seen: frozenset[Examined] = frozenset()  # pragma: no mutate: 初めの起点では見ない

    def follow(self, earlier: Origin) -> None:
        """前の起点で調べた物を引き継ぐ。"""
        self.examined = set(earlier.examined)
        self.seen = frozenset(self.examined)

    def _counts(self, commit: Commit | None, path: str, what: object) -> bool:
        if commit is None or self.history.ours(commit):
            return False
        self.examined.add((commit.sha, path, what))
        return (commit.sha, path, what) not in self.seen

    def _added_by(self, path: str, names: Names) -> Commit | None:
        """起点までで、その物を最後に足したコミット。開始時点より前なら None。"""
        added = (
            commit
            for commit, change in self.history.changes[path]
            if commit.sha in self.before
            and names(change.after)
            and not any(names(version) for version in change.before)
        )
        return next(added, None)

    def counts_file(self, path: str) -> bool:
        return self._counts_whole(path, the_file)

    def counts_mode(self, path: str) -> bool:
        return self._counts_whole(path, the_mode)

    def _counts_whole(self, path: str, names: Names) -> bool:
        return not self.label or self._counts(self._added_by(path, names), path, names)

    def lines(self, path: str, numbers: Iterable[int]) -> list[int]:
        """数える行の番号。"""
        if not self.label:
            return list(numbers)
        makers = [commit for commit, _ in self.history.changes[path] if commit.sha in self.before]
        if all(self.history.ours(commit) for commit in makers):
            return []
        found = []
        for number in numbers:
            sha, line = self._blame(path)[number - 1]
            if self._counts(self.history.commits.get(sha), path, line):
                found.append(number)
        return found

    def written_by_us(self, path: str, numbers: Iterable[int]) -> bool:
        """行を最後に変えたコミット(いちばん新しい物)が、このスペックの物か。"""
        if not self.label:
            return False
        blamed = self._blame(path)
        makers = {blamed[number - 1][0] for number in numbers if number <= len(blamed)}
        newest = next(
            (one for sha, one in self.history.commits.items() if sha in makers),
            None,  # pragma: no mutate: 開始時点から変わらない物は、前の起点で調べ終えている
        )
        return newest is not None and self.history.ours(newest)

    def _blame(self, path: str) -> list[tuple[str, str]]:
        """起点の行ごとの、足したコミットと、その時の行の番号。"""
        if path not in self.blamed:
            start = self.history.start
            repo = self.history.repo
            out = repo.run([*_BLAME, f"{start}..{self.sha}", "--", f"{repo.prefix}{path}"])
            lines = decode(out).split("\n")
            self.blamed[path] = [
                (found[1], found[2]) for line in lines if (found := _BLAMED.fullmatch(line))
            ]
        return self.blamed[path]


# --- コードとコメントを分ける -----------------------------------------------------------------


def words_of(text: str) -> tuple[str, ...]:
    """行を語に分ける。"""
    return tuple(_WORD.findall(text))


def _python_comments(text: str) -> list[tuple[int, int]] | None:
    """Python のコメントの範囲。読めなければ None。"""
    # Python は `\r` だけの改行も行の終わりと見る。長さを変えずに、`\n` にそろえる
    source = _ONLY_RETURN.sub("\n", text)
    starts = [0, *(found.end() for found in _NEXT_LINE.finditer(source))]
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError, ValueError):
        return None
    return [
        (starts[row - 1] + column, starts[row - 1] + column + len(token.string))
        for token in tokens
        if token.type == tokenize.COMMENT
        for row, column in [token.start]
    ]


def _script_comments(suffix: str, text: str) -> list[tuple[int, int]]:
    """JavaScript・TypeScript のコメントの範囲。JSX の本文かもしれない物は、入れない。"""
    tokens = list(script_tokens(text))
    return [
        token.span()
        for at, token in enumerate(tokens)
        if token["comment"] and (suffix in _TYPED or _in_code(tokens, at))
    ]


def _in_code(tokens: Sequence[re.Match[str]], at: int) -> bool:
    """コメントに見える物が、JSX の本文の中ではないか。前と後ろの記号で見分ける。"""
    before = [one[0] for one in islice(_without_comments(reversed(tokens[:at])), 2)]
    last = before[0] if before else ""
    if not _IN_CODE.fullmatch(last) and before != [">", "="]:
        return False
    after = (one[0] for one in _without_comments(islice(tokens, at, None)))
    tell = next(
        (one for one in after if one in _TELLS),
        "",  # pragma: no mutate: `<` でなければ何でも同じ
    )
    return tell != "<"


def _without_comments(tokens: Iterable[re.Match[str]]) -> Iterator[re.Match[str]]:
    return (token for token in tokens if not token["comment"])


def _open_text(text: str) -> bool:
    """引用符の文字列が、行をまたいでいるか、閉じていないか。"""
    texts = [one["text"] for one in _QUOTES.finditer(text) if one["text"]]
    return any("\n" in one or len(one) == 1 for one in texts)


def _comments(path: str, text: str) -> tuple[bool, list[tuple[int, int]]]:
    """コメントの範囲と、それが確かか(コメントだけの行を、数えずに除いてよいか)。

    文字列の中の印をコメントと間違えないように、種類ごとに読む。何行にもわたる文字列を持つ設定と、
    知らない種類のファイルでは、確かとは見ない。文書では、どの行も本文と見る。
    """
    suffix = PurePosixPath(path).suffix
    if suffix in DOCS:
        return False, []  # pragma: no mutate: 範囲が無いので、確かかどうかは使われない
    if suffix == ".py" and (spans := _python_comments(text)) is not None:
        return True, spans
    if suffix in SCRIPT:
        return True, _script_comments(suffix, text)
    if suffix == ".css":
        found = _STYLE_COMMENT.finditer(text)
        return True, [one.span() for one in found if one["comment"]]
    many = _HASH_COMMENTS.get(suffix)
    known = many is not None and not many.search(text) and not _open_text(text)
    pattern = _HASH_COMMENT if known else _ANY_COMMENT
    return known, [found.span("comment") for found in pattern.finditer(text)]


def _split_comments(path: str, text: str) -> tuple[bool, list[str], list[str]]:
    """コメントを除いた行と、コメントだけを残した行。どちらも行の数は変わらない。"""
    known, spans = _comments(path, text)
    code, comments = [], []
    at = 0  # pragma: no mutate: None でも先頭からになる
    for start, end in spans:
        # 1 行目の `#!` は、動きを決めるのでコードと見る
        end = start if text.startswith("#!") and start == 0 else end
        code += [text[at:start], _NOT_LINE_END.sub(" ", text[start:end])]
        comments += [_NOT_LINE_END.sub(" ", text[at:start]), text[start:end]]
        at = end
    code.append(text[at:])
    comments.append(_NOT_LINE_END.sub(" ", text[at:]))
    return known, "".join(code).split("\n"), "".join(comments).split("\n")


# --- 差分の行 ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Move:
    """まとまって別の場所に移った行。"""

    path: str
    before: list[Row]
    place: str
    after: list[Row]


@dataclass
class Reading:
    """1 つの起点と今のコミットの、差分の行の読み取り。"""

    origin: Origin
    diff: Diff
    plain: Diff  # 空白の違いも出す差分
    blocks: list[Block]
    moves: list[Move]

    def notes(self) -> list[str]:
        """数えないが、読んで確かめる物。"""
        return [
            *self._moves(),
            *self._rows(BARE_LINES, lambda row: not (row.words or row.comment or row.moved)),
            *self._rows(COMMENT_LINES, lambda row: row.comment),
            *self._files(),
            *self._spaces(),
            *self._tests(),
        ]

    def _moves(self) -> list[str]:
        label = self.origin.label
        return [
            MOVED.format(
                before=f"{label}{move.path}:{span(move.before)}",
                after=f"{move.place}:{span(move.after)}",
                text=move.before[0].text.strip(),
            )
            for move in self.moves
            if any(row.counted for row in move.before)
        ]

    def _listed(self, text: str, numbers: Mapping[str, Iterable[int]]) -> list[str]:
        """ファイルごとの行の番号。行の無いファイルは除く。"""
        label = self.origin.label
        found = {path: ranges(lines) for path, lines in numbers.items()}
        return [
            text.format(path=f"{label}{path}", lines=lines)
            for path, lines in found.items()
            if lines
        ]

    def _rows(self, text: str, wanted: Callable[[Row], bool]) -> list[str]:
        rows: defaultdict[str, list[int]] = defaultdict(list)
        for block in self.blocks:
            rows[block.path] += [
                row.number
                for row in block.removed
                if row.counted and row.text.strip() and wanted(row)
            ]
        return self._listed(text, rows)

    def _files(self) -> list[str]:
        """ロックファイルと、中身を読めないファイル。"""
        changed = [c for c in self.diff.changes if counted(c.path) and c.before[0].exists]
        kept = {change.path for change in changes_kept(changed)}
        texts = {
            change.path: LOCK_CHANGED if is_lock(change.path) else BINARY_CHANGED
            for change in changed
            if is_lock(change.path) or change.path in self.diff.binaries & kept
        }
        return [
            text.format(path=f"{self.origin.label}{path}")
            for path, text in sorted(texts.items(), key=lambda one: one[1] == BINARY_CHANGED)
            if self.origin.counts_file(path)
        ]

    def _spaces(self) -> list[str]:
        """空白だけの変更。空白の違いも出す差分だけに、消えた行として出る。"""
        numbers = {
            path: self.origin.lines(
                path, sorted(_removed(edits) - _removed(self.diff.edits.get(path, [])))
            )
            for path, edits in self.plain.edits.items()
            if counts_lines(path)
        }
        return self._listed(SPACES_CHANGED, numbers)

    def _tests(self) -> list[str]:
        """テストのファイルの中で消えた行と、足された実行しない指定と、名前を読めないファイル。"""
        paths = [change.path for change in self.diff.changes if counted(change.path)]
        tests = {path: self.diff.edits.get(path, []) for path in paths if is_test(path)}
        lost = {
            path: self.origin.lines(path, sorted(_removed(edits))) for path, edits in tests.items()
        }
        found = self._listed(TEST_LINES, lost)
        if self.origin.label:
            return found
        skips = {path: _skips(edits) for path, edits in tests.items()}
        unread = [TEST_UNREAD.format(path=path) for path in tests if not readable_tests(path)]
        return [*found, *self._listed(TEST_SKIPPED, skips), *unread]


def changes_kept(changes: Iterable[Change]) -> list[Change]:
    """前も後もあるファイル。"""
    return [change for change in changes if change.before[0].exists and change.after.exists]


def read(origin: Origin) -> Reading:
    """起点と今のコミットを比べ、行き先を調べる行のある所を並べる。"""
    repo = origin.history.repo
    diff = repo.diff(origin.sha, "-w")
    repo.load(version for c in diff.changes for version in (*c.before, c.after))
    blocks: list[Block] = []
    for change in diff.changes:
        repo.tick()
        if change.path in diff.edits and counts_lines(change.path):
            blocks += _blocks(change, diff.edits[change.path], repo)
    moves = _mark_moves(blocks, repo.tick)
    for block in blocks:
        repo.tick()
        _leave_out(block, origin)
    return Reading(origin, diff, repo.diff(origin.sha), blocks, moves)


def _leave_out(block: Block, origin: Origin) -> None:
    """数えない行に印を付け、その書き換えた先を、数える行の書き換えた先にしないようにする。"""
    numbers = set(origin.lines(block.path, [row.number for row in block.removed]))
    for row in block.removed:
        row.counted = row.number in numbers
    lines = tuple(Line(row.words, row.moved) for row in block.removed if not row.counted)
    piece = Piece("", lines)  # pragma: no mutate: 名前は使わない
    [targets] = settle(Hunk((piece,), tuple(row.words for row in block.added)))
    for target in targets:
        if target is not None and target != LOST:
            block.added[target].words = ()


def line_names(repo: Repo) -> Names:
    """空白の違いを除いた、ファイルの行。"""
    return lambda version: [_squeezed(line) for line in repo.text(version).split("\n")]


def lost_lines(origin: Origin, path: str, rows: Iterable[Row]) -> Loss:
    names = line_names(origin.history.repo)
    return Loss(path, names, tuple(_squeezed(row.text) for row in rows), origin.before)


def mark_others(reading: Reading) -> list[str]:
    """別のスペックだけが消した行に印を付け、場所とコミットを返す。"""
    origin = reading.origin
    rows: defaultdict[str, list[Row]] = defaultdict(list)
    for block in reading.blocks:
        rows[block.path] += [r for r in block.removed if r.counted and r.words and not r.moved]
    notes = []
    for path, lost in rows.items():
        origin.history.repo.tick()
        makers = origin.history.by_another_spec(lost_lines(origin, path, lost))
        numbers: defaultdict[str, list[int]] = defaultdict(list)
        pairs = zip(lost, makers, strict=True)  # pragma: no mutate: 長さはいつも同じ
        for row, commits in pairs:
            if commits:
                row.others = True
                numbers[commits].append(row.number)
        for commits, found in numbers.items():
            place = f"{origin.label}{path}:{ranges(found)}"
            notes.append(OTHERS.format(place=place, commits=commits))
    return notes


def counts_lines(path: str) -> bool:
    """行のまとまりで数えるファイルか。テストは名前で数え、ロックファイルは数えない。"""
    return counted(path) and not is_test(path) and not is_lock(path)


def is_lock(path: str) -> bool:
    return PurePosixPath(path).name in LOCKS


def _blocks(change: Change, edits: Sequence[Edit], repo: Repo) -> list[Block]:
    before = repo.read(_split_comments, change.path, change.before[0])
    after = repo.read(_split_comments, change.path, change.after)
    return [
        Block(
            change.path,
            _rows(edit.start, edit.removed, before),
            _rows(edit.at, edit.added, after),
        )
        for edit in edits
    ]


def _rows(start: int, texts: Sequence[str], parts: tuple[bool, list[str], list[str]]) -> list[Row]:
    known, code, comments = parts
    rows = []
    for number, text in enumerate(texts, start=start):
        words = words_of(code[number - 1])
        noted = words_of(comments[number - 1])
        comment = known and not words and bool(comments[number - 1].strip())
        # コメントの中の語には印を付け、コードの語がコメントに残っていても、残ったと見ない
        marked = () if comment else (*words, *(f"#{word}" for word in noted))
        rows.append(Row(number, text, marked, comment))
    return rows


# --- 移動 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Spot:
    """足された行の場所(並びの番号と、その中の順)。"""

    run: int
    at: int


def _mark_moves(blocks: Sequence[Block], tick: Callable[[], None]) -> list[Move]:
    """まとまって別の場所に移った行に印を付ける。

    続いた行が、同じ並びのまま足されている所を探し、いちばん長い並びを移した先とする。空行と
    コメントは並びに入れない。短い並びは、偶然の一致と見分けられないので、移動と見ない。
    """
    runs = [(block.path, _solid(block.added)) for block in blocks]
    spots: defaultdict[tuple[bool, str], list[_Spot]] = defaultdict(list)
    for number, (path, rows) in enumerate(runs):
        for at, row in enumerate(rows):
            spots[is_document(path), _squeezed(row.text)].append(_Spot(number, at))
    moves: list[Move] = []
    for block in blocks:
        rows, at = _solid(block.removed), 0
        while at < len(rows):
            places = spots[is_document(block.path), _squeezed(rows[at].text)]
            matches = []
            for spot in places:
                tick()
                matches.append(_common(rows, at, runs[spot.run][1], spot.at))
            best = max(matches, key=_letters, default=[])
            if rows[at].words and _letters(best) >= MOVED_LETTERS:
                before, after = rows[at : at + len(best)], best
                place = runs[places[matches.index(best)].run][0]
                pairs = zip(before, after, strict=True)  # pragma: no mutate: 長さはいつも同じ
                for old, new in pairs:
                    old.moved, new.words, new.moved = True, (), True
                moves.append(Move(block.path, before, place, after))
            at += max(1, len(best) if rows[at].moved else 1)
    return moves


def _solid(rows: Iterable[Row]) -> list[Row]:
    """空行とコメントを除いた行。"""
    return [row for row in rows if row.text.strip() and not row.comment]


def _squeezed(text: str) -> str:
    return "".join(text.split())


def _common(old: Sequence[Row], at: int, new: Sequence[Row], to: int) -> list[Row]:
    """old の at と new の to から、同じ並びの続く間の、足された行。前に使った行で止まる。"""
    end = to
    for row in islice(old, at, None):
        if end == len(new) or new[end].moved or _squeezed(row.text) != _squeezed(new[end].text):
            break
        end += 1
    return list(new[to:end])


def _letters(rows: Iterable[Row]) -> int:
    """英数字と日本語の文字の数。"""
    return sum(len(_LETTER.findall(row.text)) for row in rows)


# --- 数えない物 -------------------------------------------------------------------------------


def ranges(numbers: Iterable[int]) -> str:
    """行の番号の並び(`3-5、9`)。"""
    found: list[list[int]] = []
    for number in sorted(numbers):
        if found and found[-1][-1] == number - 1:
            found[-1].append(number)
        else:
            found.append([number])
    return "、".join(f"{r[0]}-{r[-1]}" if len(r) > 1 else f"{r[0]}" for r in found)


def _removed(edits: Iterable[Edit]) -> set[int]:
    """消えた行の番号。空行は除く。"""
    return {
        number
        for edit in edits
        for number, text in enumerate(edit.removed, start=edit.start)
        if text.strip()
    }


def _skips(edits: Iterable[Edit]) -> list[int]:
    """足された行のうち、テストを実行しない指定のある物の番号。"""
    return [
        number
        for edit in edits
        for number, text in enumerate(edit.added, start=edit.at)
        if _SKIPPED.search(text)
    ]


# --- 消えたファイルと、実行の権限 -------------------------------------------------------------


def counted(path: str) -> bool:
    """無くなった物に数えるファイルか。仕様の書類と現行仕様は数えない。"""
    return not path.startswith(DOCUMENTS)


def is_document(path: str) -> bool:
    return PurePosixPath(path).suffix in DOCS  # pragma: no mutate: 2 つに分けるだけで、逆でも同じ


def is_test(path: str) -> bool:
    """テストのファイルか(名前の形か、`tests` のフォルダ)。"""
    return _TEST_FILE.fullmatch(path) is not None


def lost_modes(changes: Iterable[Change]) -> list[str]:
    """実行の権限が外れたファイル。"""
    return [
        change.path
        for change in changes
        if counted(change.path)
        and change.before[0].mode == EXECUTABLE
        and change.after.exists
        and change.after.mode != EXECUTABLE
    ]


def deleted(changes: Iterable[Change]) -> list[Change]:
    """無くなったファイル。"""
    return [
        change
        for change in changes
        if counted(change.path) and change.before[0].exists and not change.after.exists
    ]


def moved_files(changes: Sequence[Change], lost: Sequence[Change]) -> dict[str, str]:
    """中身を変えずに場所か名前が変わったファイルの、前と後の場所。移した先は 1 度しか使わない。"""
    added: defaultdict[str, list[str]] = defaultdict(list)
    for change in changes:
        if counted(change.path) and not change.before[0].exists:
            added[change.after.blob].append(change.path)
    found: dict[str, str] = {}
    for change in lost:
        if places := added[change.before[0].blob]:
            found[change.path] = places.pop(0)
    return found
