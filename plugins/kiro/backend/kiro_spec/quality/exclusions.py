"""新しく足された除外コメントを、ソースの足した行から見つける。

書き方は、道具とのつなぎが自分の道具の分を持つ(adapters の Marker)。ここは、足した行の
コメントに書き方が合うかを見て、理由を取り出す。理由があると見なすのは、
(a) 同じコメントの中で、除外の書き方とその引数のあとに文字が残る(区切りの記号と空白は除く)、
(b) すぐ上の行が、`理由:` か `reason:` で始まるコメントだけの行、のどちらか。
"""

import re
from collections.abc import Callable, Mapping, Sequence
from typing import TypedDict

from kiro_spec.quality.adapters.base import Marker
from kiro_spec.quality.model import Kind


class Found(TypedDict):
    """見つけた除外コメント。判定に渡す形(kind・is_new・has_reason)を含む。"""

    file: str
    line: int
    kind: Kind
    marker: str  # 書き方(結果に載せる名前)
    reason: str | None
    is_new: bool
    has_reason: bool


# コメントの始まり(Python の `#`、JavaScript・TypeScript の `//` と `/*`)。
# 道具は、行の中のコメントの始まりから先を見るので、同じ見方をする
_COMMENT = re.compile(r"#|//|/\*")
# すぐ上の行の、理由のコメント(コメントだけの行)
_ABOVE = re.compile(
    r"^\s*(?:#|//|\{?/\*+)\s*(?:理由|reason)\s*[::](?P<reason>.*?)(?:\*/\}?)?\s*$", re.IGNORECASE
)
# 理由の前後から除く、区切りの記号と空白
_EDGES = " \t:-—–:#*/}"
_WORD = re.compile(r"\w")
_CODES = re.compile(r"[,\s]+")
# 1 行目の、すぐ上の行(無い)
_NO_LINE = ""


def scan(
    lines: Mapping[str, set[int]],
    read: Callable[[str], str],
    markers: Sequence[Marker],
) -> list[Found]:
    """足した行(ファイルごとの行番号)から、除外コメントを見つける。ファイルと行の順に返す。"""
    found: list[Found] = []
    for path in sorted(lines):
        # 行は、git と同じく改行だけで分ける(splitlines は、改ページなどでも分けてしまう)
        rows = read(path).split("\n")
        for number in sorted(lines[path]):
            above = rows[number - 2] if number >= 2 else _NO_LINE
            for marker, reason in _in_line(rows[number - 1], above, markers):
                found.append(
                    {
                        "file": path,
                        "line": number,
                        "kind": marker.kind,
                        "marker": marker.name,
                        "reason": reason,
                        "is_new": True,
                        "has_reason": reason is not None,
                    }
                )
    return found


def _in_line(row: str, above: str, markers: Sequence[Marker]) -> list[tuple[Marker, str | None]]:
    """1 行の中の除外コメントと、その理由(無ければ None)。"""
    start = _COMMENT.search(row)
    if start is None:
        return []
    comment = row[start.start() :]
    found: list[tuple[Marker, str | None]] = []
    for marker in markers:
        match = marker.pattern.search(comment)
        if match is None or not _counts(marker, match):
            continue
        rest = comment[match.end() :]
        for other in markers:  # 残りが別の除外の書き方だけなら、理由ではない
            rest = other.pattern.sub("", rest)
        found.append((marker, _text(rest) or _reason_above(above)))
    return found


def _counts(marker: Marker, match: re.Match[str]) -> bool:
    """止める規則の並びがあるとき、見分ける規則(only)を含むか。並びが無ければ、全部を止める。"""
    codes = match.groupdict().get("codes")
    if not marker.only or not codes:
        return True
    names = {code.rpartition("/")[2].lower() for code in _CODES.split(codes) if code}
    return bool(names & {name.lower() for name in marker.only})


def _reason_above(above: str) -> str | None:
    match = _ABOVE.match(above)
    return _text(match["reason"]) if match else None


def _text(raw: str) -> str | None:
    """区切りの記号と空白を除いた文。文字が残らなければ None。"""
    text = raw.strip(_EDGES)
    return text if _WORD.search(text) else None
