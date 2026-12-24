"""検査を子プロセスとして走らせる。"""

import fcntl
import os
import select
import signal
import struct
import subprocess
import sys
import termios
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TextIO

# ラッパー bin/kiro-check が控えた、呼んだ側の値
_PATH, _VIRTUAL_ENV = "KIRO_CHECK_PATH", "KIRO_CHECK_VIRTUAL_ENV"
_INT = struct.Struct("i")  # OS が数を 1 つ返す形
# 検査に渡さない物
_OURS = {_PATH, _VIRTUAL_ENV, "PYTHONPATH"}
# 検査に渡すシグナル
_PASSED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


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
    """kiro-check を呼んだ側の環境変数。ラッパーと uv が変えた物を、もとに戻す。"""
    env = {name: value for name, value in os.environ.items() if name not in _OURS}
    if _PATH in os.environ:
        env["PATH"] = os.environ[_PATH]
        env.pop("VIRTUAL_ENV", None)
    if _VIRTUAL_ENV in os.environ:
        env["VIRTUAL_ENV"] = os.environ[_VIRTUAL_ENV]
    return env


# --- 出力 ----------


def emit(stdout: bytes, stderr: bytes) -> None:
    """検査の出力を、そのまま自分の出力に流す。"""
    _pass(sys.stdout, stdout)
    _pass(sys.stderr, stderr)


def say(text: str) -> None:
    """標準エラーに 1 行を出す。検査の出力と前後しないよう、すぐに流す。"""
    _pass(sys.stderr, _line(f"kiro-check: {text}"))


def show(text: str) -> None:
    """標準出力に 1 行を出す。"""
    _pass(sys.stdout, _line(text))


def _line(text: str) -> bytes:
    """UTF-8 にできない文字は、番号で書く。"""
    return f"{text}\n".encode(errors="backslashreplace")


def _pass(stream: TextIO | None, data: bytes) -> None:
    """流す。流せなくなったら、このあとの出力も捨てて、検査は続ける。"""
    if stream is None:  # 閉じて起動された
        return
    try:
        stream.flush()
        stream.buffer.write(data)
        stream.buffer.flush()
    except BrokenPipeError:  # 読む側がいなくなった
        _discard(stream)
    except OSError as error:
        _discard(stream)
        if stream is not sys.stderr:
            say(f"検査の出力を流しきれませんでした({error.strerror})")


def _discard(stream: TextIO) -> None:
    """このあとの出力を捨てる。"""
    nowhere = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, stream.fileno())
    os.close(nowhere)


# --- 本物の検査 ----------


class _Relay:
    """受けたシグナルを、検査のプロセスグループの全部に渡す。無視しているシグナルは、そのまま。"""

    def __init__(self) -> None:
        self.received: int | None = None
        self._groups: list[int] = []

    def __enter__(self) -> "_Relay":
        found = {number: signal.getsignal(number) for number in _PASSED}
        self._before = {n: handler for n, handler in found.items() if handler != signal.SIG_IGN}
        for number in self._before:
            signal.signal(number, self._receive)
        return self

    def __exit__(self, *_: object) -> None:
        for number, handler in self._before.items():
            signal.signal(number, handler)

    def _receive(self, number: int, _: object) -> None:
        self.received = number
        self._send()

    def _send(self) -> None:
        if self.received is not None:
            for group in self._groups:
                try:
                    os.killpg(group, self.received)
                except ProcessLookupError:  # もう全部終わっている
                    pass

    def to(self, group: int) -> None:
        """渡す先を決める。起動している間に受けた物も、ここで渡す。"""
        self._groups.append(group)
        self._send()


def system_spawn(
    command: Sequence[str], cwd: Path, env: Mapping[str, str], keep: int | None
) -> Finished | Stopped | Unstartable:
    """本物の検査。"""
    with _Relay() as relay:
        try:
            process = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                pass_fds=() if keep is None else (keep,),
                process_group=0,
            )
        except (OSError, ValueError) as error:
            return Unstartable(str(error))
        relay.to(process.pid)
        with process.stdout, process.stderr:
            stdout, stderr = _follow(process)
    stopped = relay.received or -process.returncode
    if stopped > 0:
        return Stopped(stopped, stderr)
    return Finished(process.returncode, stdout, stderr)


def _follow(process: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    """検査が終わるまで、出力を流しながら控える。

    終わったあとは、もう届いている分だけを読む。裏に残ったプロセスが出力を開いたままでも、待たない。
    """
    streams = {process.stdout.fileno(): sys.stdout, process.stderr.fileno(): sys.stderr}
    kept = {fd: bytearray() for fd in streams}
    ended, end = os.pipe()
    waiter = threading.Thread(target=_tell_the_end, args=(process, end))
    waiter.start()
    running = True
    while running:
        ready, _, _ = select.select([ended, *streams], [], [])
        running = ended not in ready
        for fd in [fd for fd in streams if fd in ready or not running]:
            data = os.read(fd, _arrived(fd))
            kept[fd] += data
            _pass(streams[fd], data)
            if not data:  # 閉じられた
                del streams[fd]
    waiter.join()
    os.close(ended)
    stdout, stderr = kept.values()
    return bytes(stdout), bytes(stderr)


def _tell_the_end(process: subprocess.Popen[bytes], end: int) -> None:
    """検査が終わったら、パイプを閉じて知らせる。"""
    process.wait()
    os.close(end)


def _arrived(fd: int) -> int:
    """パイプに届いていて、まだ読んでいないバイト数。"""
    return _INT.unpack(fcntl.ioctl(fd, termios.FIONREAD, bytes(_INT.size)))[0]
