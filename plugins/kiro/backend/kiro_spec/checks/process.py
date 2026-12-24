"""検査を子プロセスとして走らせる。"""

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
