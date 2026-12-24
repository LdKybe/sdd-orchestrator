"""bin/kiro-check を、プロセスとして起動する試験。

別のプロセスで kiro_spec を動かすので、mutmut の写しの中では走らない(setup.cfg で外している)。
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

PLUGIN = Path(__file__).resolve().parents[2]


def test_the_wrapper_gives_the_check_the_environment_of_the_caller(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    # uv で動いたときと同じに、PATH と VIRTUAL_ENV を変えてから python を動かす
    python = tmp_path / "python"
    changed = "PATH=/uv/bin:$PATH VIRTUAL_ENV=/uv PYTHONPATH=/uv/lib"
    python.write_text(f'#!/bin/bash\n{changed} exec {shlex.quote(sys.executable)} "$@"\n')
    python.chmod(0o755)
    env = {
        **os.environ,
        "KIRO_CHECK_BACKEND": str(PLUGIN / "backend"),
        "KIRO_CHECK_PYTHON": str(python),
        "PYTHONPATH": "/caller",
    }
    show = 'echo "$PATH|${VIRTUAL_ENV-none}|${PYTHONPATH-none}"'
    words = ["run", "--role", "実装者", "--", "bash", "-c", show]

    def launch() -> list[str]:
        done = subprocess.run(
            [PLUGIN / "bin/kiro-check", *words], cwd=tmp_path, env=env, capture_output=True
        )
        assert done.returncode == 0
        assert done.stdout.decode() == f"{env['PATH']}|{env.get('VIRTUAL_ENV', 'none')}|none\n"
        return done.stderr.decode().splitlines()

    env["VIRTUAL_ENV"] = "/caller/venv"
    [notice] = launch()
    assert notice.startswith("kiro-check: 走らせた(")
    [notice] = launch()
    assert notice.startswith("kiro-check: 記録の結果(")

    del env["VIRTUAL_ENV"]
    words.insert(1, "--fresh")
    launch()
