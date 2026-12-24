"""イメージで、プラグインの bin/ の検査のコマンドが PATH から動く(design.md の KiroBin)。

イメージのビルドの 1 段(Dockerfile の、各プラグインの bin/ を /usr/local/bin にリンクする段)を、
置き場とリンクの先を一時のフォルダに替えて走らせ、検査のコマンド(qa-check・requirements-check・
kiro-baseline・kiro-quality)が PATH から見つかって動くことを確かめる。
段は本物の bash で動かすので、マーク boundary を付ける。
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
PLUGINS = BACKEND.parents[1]
REPO = PLUGINS.parents[1]
STEP = re.compile(r"^RUN (.*/opt/app/plugins/\*/bin/\*.*)$", re.M)


def _step() -> str:
    (command,) = STEP.findall((REPO / "Dockerfile").read_text("utf-8"))
    return command


def test_the_image_step_puts_the_commands_on_the_path(tmp_path):
    bin_dir = tmp_path / "usr-local-bin"
    bin_dir.mkdir()
    command = (
        _step().replace("/opt/app/plugins", str(PLUGINS)).replace("/usr/local/bin", str(bin_dir))
    )
    # 置き場の物の権限を変えないよう、chmod は外して走らせる(git が 755 を持っている)
    command = command.replace('chmod 755 "$f"; ', "")
    subprocess.run(["bash", "-c", command], check=True, timeout=30)
    commands = {"qa-check", "requirements-check", "kiro-baseline", "kiro-quality"}
    assert {p.name for p in bin_dir.iterdir()} >= commands
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "QA_CHECK_BACKEND": str(BACKEND),
        "QA_CHECK_PYTHON": sys.executable,
        "REQUIREMENTS_CHECK_BACKEND": str(BACKEND),
        "REQUIREMENTS_CHECK_PYTHON": sys.executable,
        "KIRO_BASELINE_BACKEND": str(BACKEND),
        "KIRO_BASELINE_PYTHON": sys.executable,
        "KIRO_QUALITY_BACKEND": str(BACKEND),
        "KIRO_QUALITY_PYTHON": sys.executable,
    }
    for name in sorted(commands):
        result = subprocess.run(
            [name, "--help"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60
        )
        assert result.returncode == 0, result.stderr
        assert name in result.stdout
