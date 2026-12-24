"""同じ作業フォルダの、同じ検査の順番。"""

from collections.abc import Sequence
from contextlib import AbstractContextManager
from typing import Protocol


class Clock(Protocol):
    """時計と休み。"""

    def now(self) -> int: ...  # いまの時刻(UTC の始まりからのナノ秒)
    def elapsed(self) -> float: ...  # かかった時間をはかるための秒。差だけに意味がある
    def sleep(self, seconds: float) -> None: ...


class Run(Protocol):
    """走っている検査 1 回。`end` を呼ぶまで、実行中を示すロックを持つ。"""

    @property
    def number(self) -> str: ...  # 実行番号
    @property
    def lock(self) -> int | None: ...  # 検査に引き継がせるファイル記述子
    def end(self) -> None: ...


class Gate(Protocol):
    """走らせるかどうかを決める間だけ持つロック。"""

    def running(self, key: str) -> list[str]: ...  # いま走っている同じ検査の、実行番号
    def begin(self, key: str) -> Run: ...


class Turns(Protocol):
    """同じ検査の順番。"""

    @property
    def place(self) -> str: ...  # 待ち始めの知らせに出す、ロックのフォルダの場所
    def deciding(self) -> AbstractContextManager[Gate]: ...
    def wait(self, runs: Sequence[str]) -> None: ...  # 実行番号の検査が全部終わるまで待つ
