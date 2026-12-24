"""検査の入力: 作業フォルダとコミットの中身、版のコマンドの出力。"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol


class Git(Protocol):
    """git を root で起動し、(終了コード, 標準出力) を返す。起動できなければ、0 でない。"""

    def __call__(self, root: Path, args: Sequence[str]) -> tuple[int, bytes]: ...


class Probe(Protocol):
    """版のコマンドを起動し、(終了コード, 出力) を返す。起動できなければ、0 でない終了コード。"""

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str]
    ) -> tuple[int, bytes]: ...


def system_git(root: Path, args: Sequence[str]) -> tuple[int, bytes]:
    """本物の git。"""
    return 97, b"SKELETON"
