"""文から、言葉の一覧の言葉を探す。

かぎ括弧「」の中、コードの囲み(``` の囲みと ` の囲み)、`allow` に書いた形の中の言葉は数えない
(design.md の「引用の中の言葉は検査しない」)。数えない所は同じ長さの埋め草に替えてから探すので、
行の番号は元の文と同じになる。
"""

import re
from dataclasses import dataclass

from kiro_spec.wording.settings import Word

_FILL = "\0"
_FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]+`")


@dataclass(frozen=True)
class Hit:
    line: int
    word: Word


def find_words(text: str, words: tuple[Word, ...]) -> list[Hit]:
    """一覧の言葉が現れる所を、行の順に返す(同じ行は一覧の順)。"""
    masked = _mask_quotes(_mask(_mask(text, _FENCE), _INLINE_CODE))
    hits: list[Hit] = []
    for number, line in enumerate(masked.split("\n"), start=1):
        for word in words:
            current = line
            for allowed in word.allow:
                current = current.replace(allowed, _FILL * len(allowed))
            hits.extend(Hit(number, word) for _ in range(current.count(word.word)))
    return hits


def _mask(text: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda m: re.sub(r"[^\n]", _FILL, m.group()), text)


def _mask_quotes(text: str) -> str:
    """「」の中を埋め草に替える。入れ子の「」も数える。閉じない「は、そこから最後までを引用とする。"""
    out: list[str] = []
    depth = 0
    for char in text:
        if char == "「":
            depth += 1
            out.append(_FILL)
        elif char == "」" and depth:
            depth -= 1
            out.append(_FILL)
        else:
            out.append(_FILL if depth and char != "\n" else char)
    return "".join(out)
