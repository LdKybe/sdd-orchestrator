"""終わらないプロセスの時間切れを、試験の側から起こす補助。

本体がプロセスの終わりを待つ所(`subprocess.Popen` の `communicate`)だけを替える。プロセスの起動と、
止める処理は、本物のまま動く。
"""

import os
import select
import signal
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest

# 誤った本体のときに、試験が待ち続けないための秒数。正しい本体は、ここまで待たない
GIVE_UP = 60


@dataclass
class Expired:
    """時間切れにしたプロセスと、本体が渡した上限の秒数(起きた順)。"""

    processes: list[subprocess.Popen] = field(default_factory=list)
    limits: list[float] = field(default_factory=list)
    groups: list[int] = field(default_factory=list)  # 自分のプロセスグループを持つ物の番号


def has_input(fd: int) -> bool:
    """読めるようになる(中身か EOF が届く)まで待つ。`GIVE_UP` 秒たっても届かなければ False。"""
    return bool(select.select([fd], [], [], GIVE_UP)[0])


@contextmanager
def expired(command: Sequence[str]) -> Iterator[Expired]:
    """`command` で始まるコマンドの終わりを待つと、すぐに時間切れになる。ほかは本物のまま。

    コマンドは、動き始めたことの合図として、標準出力に 1 行を出す物にする。その合図のあとに、
    時間切れを起こす。抜けるときに、残ったプロセスを止める。そのため、本体がプロセスを止めたことは、
    `with` の中で確かめる。
    """
    seen = Expired()
    real_communicate, real_wait = subprocess.Popen.communicate, subprocess.Popen.wait

    def communicate(self: subprocess.Popen, input: Any = None, timeout: float | None = None) -> Any:
        if list(self.args[: len(command)]) != list(command):
            return real_communicate(self, input, timeout)
        seen.processes.append(self)
        if os.getpgid(self.pid) == self.pid:
            seen.groups.append(self.pid)
        if timeout is None:
            pytest.fail(f"終わりを待つ上限が渡されていません: {self.args}")
        seen.limits.append(timeout)
        started = has_input(self.stdout.fileno()) and os.read(self.stdout.fileno(), 1)
        assert started, f"動き始めた合図がありません: {self.args}"
        raise subprocess.TimeoutExpired(self.args, timeout)

    def wait(self: subprocess.Popen, timeout: float | None = None) -> int:
        if self not in seen.processes or timeout is not None:
            return real_wait(self, timeout)
        try:
            return real_wait(self, GIVE_UP)
        except subprocess.TimeoutExpired:
            pytest.fail(f"時間切れのあとも、プロセスが止められていません: {self.args}")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(subprocess.Popen, "communicate", communicate)
        patch.setattr(subprocess.Popen, "wait", wait)
        try:
            yield seen
        finally:
            _stop(seen)


def _stop(seen: Expired) -> None:
    """残ったプロセスを止める。グループを持つ物は、子のプロセスも止める。"""
    for group in seen.groups:
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass  # もう全部止まっている
    for process in seen.processes:
        process.kill()  # 終わったことを受け取り済みなら、何もしない
        process.wait()
