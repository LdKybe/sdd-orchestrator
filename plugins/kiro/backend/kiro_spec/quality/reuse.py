"""計測の結果の使い回し。使ってよい結果を選び、終わった計測の結果を残す。"""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """時刻、かかった時間、ロックを待つ間の待機。"""

    def now(self) -> datetime: ...  # UTC のいまの時刻
    def elapsed(self) -> float: ...  # 増え続ける秒。差で時間をはかる
    def pause(self) -> None: ...  # ロックを待つ間の、短い待機
