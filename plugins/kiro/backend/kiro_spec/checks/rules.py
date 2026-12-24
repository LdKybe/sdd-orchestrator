"""検査の記録の決まり。値だけを受け取って、値を返す。"""

import base64
import hashlib
import json
import re
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath

QUALITY = "kiro-quality"
# 設定に書いていなくても、kiro-quality はコミットを読む
QUALITY_COMMITS = ("--base", "--head=HEAD")
# kiro-quality が、道具が無いなどで確かめられなかったときに、結果の JSON の `reasons` に出す名前
QUALITY_NO_VERDICT = (r'^\s*"(\w+_tool_missing|\w+_unreadable|settings_invalid)",?$',)


@dataclass(frozen=True)
class Unknown:
    """入力の中身や置き場が分からない理由。"""

    detail: str


def digest(value: object) -> str:
    """値のハッシュ。キーの順をそろえた JSON から作る。"""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def timestamp(nanoseconds: int) -> str:
    """時刻(UTC)。秒まで。"""
    moment = datetime.fromtimestamp(nanoseconds // 1_000_000_000, UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def packed(output: bytes) -> str:
    """出力の控え。"""
    return base64.b64encode(zlib.compress(output)).decode()


# --- 合否の判定まで進んだか ----------


def is_quality(command: Sequence[str]) -> bool:
    """コマンドの中に、kiro-quality が単独の引数としてある。"""
    return any(PurePosixPath(word).name == QUALITY for word in command)


def judged(code: int, output: bytes, verdicts: Sequence[int], no_verdict: Sequence[str]) -> bool:
    """終了コードと出力の両方で決める。"""
    lines = output.decode(errors="replace").splitlines()
    return code in verdicts and not any(
        re.search(regex, line) for regex in no_verdict for line in lines
    )


# --- 検査が読むコミット ----------


@dataclass(frozen=True)
class Commits:
    """コミットの指定を分けたコマンド。`words` からは、指定の値を除いてある。"""

    words: Sequence[str]
    revisions: Sequence[str]


def read_commits(command: Sequence[str], written: Sequence[str] | None) -> Commits | Unknown:
    """コマンドから、コミットの指定の値を分ける。見落としそうな書き方があれば Unknown。

    written は、設定に書いた、コミットを渡すオプション。書いていなければ None。
    """
    if written is not None:
        return _split(command, written)
    for word in command:
        if QUALITY in word and PurePosixPath(word).name != QUALITY:
            return _unseen(word)
    return _split(command, QUALITY_COMMITS if is_quality(command) else ())


def _unseen(word: str) -> Unknown:
    return Unknown(f"コミットの指定を読み取れません: {word}")


def _split(command: Sequence[str], options: Sequence[str]) -> Commits | Unknown:
    words = list(command)
    revisions: list[str] = []
    for option in options:
        name, _, default = option.partition("=")
        for word in words:
            if _hides(word, name):
                return _unseen(word)
        words, given = _take(words, name)
        revisions += given or ([default] if default else [])
    return Commits(words, revisions)


def _take(words: Sequence[str], name: str) -> tuple[list[str], list[str]]:
    """`--名前 値` と `--名前=値` の値を抜き出す。"""
    kept: list[str] = []
    values: list[str] = []
    for word in words:
        if kept and kept[-1] == name and len(values) < kept.count(name):
            values.append(word)
        elif word.startswith(f"{name}="):
            kept.append(name)
            values.append(word.removeprefix(f"{name}="))
        else:
            kept.append(word)
    return kept, values


def _hides(word: str, name: str) -> bool:
    """名前を縮めた形、値をつなげた形、シェルの文字列の中など、値を抜き出せない指定か。"""
    if name.startswith("--"):
        short = word.partition("=")[0]
        cut = len(short) > 2 and short != name and name.startswith(short)
    else:
        cut = word.startswith(name) and word[len(name) :][:1] not in ("", "=")
    return cut or re.search(rf"[\s'\"]{re.escape(name)}([\s=]|$)", word) is not None
