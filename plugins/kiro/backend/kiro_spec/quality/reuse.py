"""計測の結果の使い回し。使ってよい結果を選び、終わった計測の結果を残す。"""

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

# いま動いている kiro_spec のフォルダ
PACKAGE = Path(__file__).resolve().parents[1]
# ロックを待つ間の待機(秒)
_PAUSE = 0.2


class Clock(Protocol):
    """時刻、かかった時間、ロックを待つ間の待機。"""

    def now(self) -> datetime: ...  # UTC のいまの時刻
    def elapsed(self) -> float: ...  # 増え続ける秒。差で時間をはかる
    def pause(self) -> None: ...  # ロックを待つ間の、短い待機


class SystemClock:
    """本物の時計。"""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def elapsed(self) -> float:
        return time.monotonic()

    def pause(self) -> None:
        time.sleep(_PAUSE)


@dataclass(frozen=True)
class Deps:
    """入口が使う、外とのやり取り。テストが差し替える。"""

    clock: Clock = SystemClock()
    code: Path = PACKAGE  # コマンド自身のコードのフォルダ
