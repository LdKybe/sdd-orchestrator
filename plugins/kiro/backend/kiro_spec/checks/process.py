"""検査を子プロセスとして走らせる。"""

import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Finished:
    """終わりまで走った。"""

    code: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True)
class Stopped:
    """シグナルで止まった。"""

    signal: int
    stderr: bytes = b""


@dataclass(frozen=True)
class Unstartable:
    """起動できなかった理由。検査は走っていない。"""

    detail: str


class Spawn(Protocol):
    """検査を起動し、出力を自分の標準出力と標準エラーに流しながら控える。

    `keep` は、検査に引き継がせるロックのファイル記述子(無ければ None)。
    """

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str], keep: int | None
    ) -> Finished | Stopped | Unstartable: ...


def caller_env() -> dict[str, str]:
    """kiro-check を呼んだ側の環境変数。"""
    return dict(os.environ)


def emit(stdout: bytes, stderr: bytes) -> None:
    """検査の出力を、そのまま自分の出力に流す。"""
    for stream, data in ((sys.stdout, stdout), (sys.stderr, stderr)):
        stream.buffer.write(data)
        stream.buffer.flush()


def say(text: str) -> None:
    """標準エラーに 1 行を出す。検査の出力と前後しないよう、すぐに流す。"""
    print(f"kiro-check: {text}", file=sys.stderr, flush=True)
