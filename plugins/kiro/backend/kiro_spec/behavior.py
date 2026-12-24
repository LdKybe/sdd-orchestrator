"""既存の動きが勝手に消えていないかの判定(kiro-behavior)。

始める前にあった物(現行仕様の条件、テスト、ファイル、ソースの行)と、今ある物を比べ、無くなった物の
1 つずつに正しい行き先が書かれているかと、消すと決めた項目に根拠があるかを確かめる。Lean のモデル
`lean/Models/BehaviorKeep` の `judge` と同じ決まりで、差分テスト(tests/test_kiro_behavior_lean.py)が
モデルと比べる。

書類も git も読まない。比べる物の作り方は behavior_doc・behavior_diff・behavior_check が受け持つ。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

CRITERION = "criterion"
CODE = "code"
LOST = -1  # 消えた行に、書き換えた先が無い


@dataclass(frozen=True)
class Item:
    """比べる物の 1 つ。key は物を指す名前(重ならない)、name は前と今で同じ物かを見分ける文字列。"""

    kind: str
    key: str
    name: str


@dataclass(frozen=True)
class Moved:
    """書き換えた先か移した先。target は今ある物の key。"""

    target: str


@dataclass(frozen=True)
class Internal:
    """利用者から見える動きではない。"""


@dataclass(frozen=True)
class Foreign:
    """別の変更が消した。confirmed は、そのコミットを確かめられたこと。"""

    confirmed: bool


@dataclass(frozen=True)
class Removed:
    """消すと決めた項目(D-番号)。"""

    id: int


Fate = Moved | Internal | Foreign | Removed


@dataclass(frozen=True)
class Claim:
    """行き先の記録の 1 行。key は無くなった物の名前。"""

    key: str
    fate: Fate


@dataclass(frozen=True)
class Removal:
    """消すと決めた項目。sourced は根拠があること、agreed は承認されたか、回答を根拠に持つこと。"""

    id: int
    sourced: bool
    agreed: bool


@dataclass(frozen=True)
class Line:
    """消えた行。elsewhere は別の場所に移ったこと、others は別のスペックだけが消したこと。"""

    words: tuple[str, ...]
    elsewhere: bool = False
    others: bool = False


@dataclass(frozen=True)
class Piece:
    """続けて消えた行を、空行で区切ったまとまり。"""

    key: str
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Hunk:
    """差分の 1 か所。added は、同じ場所に足された行の 1 つずつの語。"""

    pieces: tuple[Piece, ...]
    added: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Problem:
    """不合格の理由(モデルの Problem)。物の理由は key、消すと決めた項目の理由は id を持つ。"""

    kind: str
    key: str = ""
    id: int = 0


def _unmatched(xs: Sequence[Item], others: Sequence[Item]) -> list[Item]:
    """名前が同じ物を 1 つずつ組にして、組にならなかった xs の物を、xs の順に並べる。

    `_unmatched(before, now)` が無くなった物(モデルの missing)、`_unmatched(now, before)` が
    新しく足した物(モデルの fresh)。
    """
    left = Counter(other.name for other in others)
    found: list[Item] = []
    for x in xs:
        if left[x.name] > 0:
            left[x.name] -= 1
        else:
            found.append(x)
    return found


def settle(hunk: Hunk) -> list[list[int | None]]:
    """まとまりの行ごとの、書き換えた先の足された行の番号。先の無い行は LOST、調べない行は None。

    語が全部残っている最初の足された行を、書き換えた先とする。足された行は、1 か所の中で 1 度しか
    使わない。行の多いファイルでも遅くならないように、いちばん少ない語のある行だけを調べる。
    """
    added = [frozenset(words) for words in hunk.added]
    places: defaultdict[str, list[int]] = defaultdict(list)
    for n, words in enumerate(added):
        for word in words:
            places[word].append(n)
    used = set()

    def cover(line: Line) -> int | None:
        if not line.words or line.elsewhere or line.others:
            return None
        near = min(
            (places[word] for word in line.words),
            key=len,  # pragma: no mutate: どれを選んでも同じ答えになり、速さだけが違う
        )
        fits = (n for n in near if n not in used and added[n].issuperset(line.words))
        found = next(fits, LOST)
        used.add(found)
        return found

    return [[cover(line) for line in piece.lines] for piece in hunk.pieces]


def _lost_pieces(hunks: Iterable[Hunk]) -> list[Item]:
    """書き換えた先の無い行のあるまとまり。"""
    return [
        Item(CODE, piece.key, piece.key)  # pragma: no mutate: 名前は使わない
        for hunk in hunks
        for piece, targets in zip(
            hunk.pieces,
            settle(hunk),
            strict=True,  # pragma: no mutate: 長さはいつも同じ
        )
        if LOST in targets
    ]


def judge(
    before: Sequence[Item],
    now: Sequence[Item],
    hunks: Iterable[Hunk],
    claims: Sequence[Claim],
    removals: Sequence[Removal],
) -> list[Problem]:
    """検査。無くなった物、消えた行のあるまとまり、消すと決めた項目の 1 つずつを確かめ、
    不合格の理由を並べる。空なら合格。"""
    # 同じ物の行き先が 2 つあれば、先に書かれている方を使う
    fates = {claim.key: claim.fate for claim in reversed(claims)}
    targets = {
        # 条件の移した先は、このスペックで新しく書いた条件に限る。前からそのままある条件を指すと、
        # 無くなったことが隠れる
        CRITERION: {item.key for item in _unmatched(now, before)},
        CODE: {item.key for item in now},
    }
    decided = {removal.id for removal in removals}

    def examine(item: Item) -> str | None:
        """無くなった物の 1 つの、不合格の理由。正しい行き先があれば None。"""
        match fates.get(item.key):
            case None:
                return "noFate"
            case Moved(target):
                return None if target in targets[item.kind] else "badTarget"
            case Internal():
                return None if item.kind == CODE else "notInternal"
            case Foreign(confirmed):
                return None if item.kind == CODE and confirmed else "notForeign"
            case Removed(number):
                return None if number in decided else "noRemoval"

    problems = [
        Problem(kind, key=item.key)
        for item in [*_unmatched(before, now), *_lost_pieces(hunks)]
        if (kind := examine(item))
    ]
    for removal in removals:
        if not removal.sourced:
            problems.append(Problem("unsourced", id=removal.id))
        elif not removal.agreed:
            problems.append(Problem("notAgreed", id=removal.id))
    return problems
