"""起動したコマンドを、その子のプロセスも一緒に止める。標準ライブラリだけに依存する。"""

import contextlib
import os
import signal
import subprocess


def kill_tree(process: subprocess.Popen) -> None:
    """`start_new_session=True` で起動した process を、子のプロセスも一緒に止める。"""
    if hasattr(os, "killpg"):
        os.killpg(process.pid, signal.SIGKILL)
        return
    # Windows にはプロセスのグループを止める口が無い
    with contextlib.suppress(OSError):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    process.kill()  # taskkill が使えなくても、コマンドそのものは止める
