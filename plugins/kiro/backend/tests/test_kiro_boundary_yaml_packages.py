"""`ruamel` の無い空の環境で、本物の uv を使って YAML のパッケージを用意する。

qa-check を、パッケージの無い Python で、インストール先を一時フォルダにして走らせる。
もう 1 つは、インストールの途中で止められたときに、残った子がロックを持ち続けることを確かめる。
"""

import fcntl
import os
import select
import subprocess
import sys

import pytest
from kiro_places import PLUGIN
from kiro_spec import qa_yaml

pytestmark = pytest.mark.boundary


def test_qa_check_installs_the_packages_and_checks(tmp_path):
    python = tmp_path / "venv" / "bin" / "python"
    subprocess.run(
        ["uv", "venv", "--quiet", "--python", sys.executable, str(tmp_path / "venv")], check=True
    )
    # qa-check が使う、YAML でないパッケージ
    subprocess.run(
        ["uv", "pip", "install", "--quiet", "--python", str(python), "pydantic"], check=True
    )
    qa = tmp_path / "project" / ".kiro" / "specs" / "demo" / "qa"
    qa.mkdir(parents=True)
    (qa / "interview.yaml").write_text("version: [\n", encoding="utf-8")
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path / "home"),
        "CLAUDE_CONFIG_DIR": str(tmp_path / "claude"),
        "UV_CACHE_DIR": subprocess.run(
            ["uv", "cache", "dir"], check=True, capture_output=True, text=True
        ).stdout.strip(),
        "QA_CHECK_PYTHON": str(python),
    }

    def check() -> subprocess.CompletedProcess[str]:
        command = [str(PLUGIN / "bin" / "qa-check"), "demo"]
        return subprocess.run(
            command, cwd=tmp_path / "project", env=env, capture_output=True, text=True
        )

    first, second = check(), check()

    with pytest.raises(qa_yaml.YamlProblem) as problem:
        qa_yaml.load("version: [\n")
    # インストールしたあとの検査の結果が返る。2 回目はインストールしない
    assert (first.returncode, second.returncode) == (1, 1)
    assert problem.value.message in first.stdout
    assert first.stdout == second.stdout
    assert "インストールしました" in first.stderr
    assert second.stderr == ""
    [folder] = (tmp_path / "claude" / "kiro" / "tools" / "python").iterdir()
    reader = subprocess.run(
        [str(python), "-P", "-c", "from kiro_spec import qa_yaml; print(qa_yaml.reader_in_use())"],
        env={**env, "PYTHONPATH": str(PLUGIN / "backend")},
        capture_output=True,
        text=True,
    )
    assert reader.stdout == "C\n"


def test_a_child_left_by_a_killed_install_keeps_the_lock(tmp_path):
    started, go = tmp_path / "started", tmp_path / "go"
    os.mkfifo(started)
    os.mkfifo(go)
    signal_in = os.open(started, os.O_RDONLY | os.O_NONBLOCK)
    uv = tmp_path / "bin" / "uv"  # 始まったことを知らせ、合図まで終わらない
    uv.parent.mkdir()
    uv.write_text(f"#!/bin/sh\necho x > '{started}'\nread x < '{go}'\n", encoding="utf-8")
    uv.chmod(0o755)
    env = {
        "PATH": f"{uv.parent}:{os.environ['PATH']}",
        "HOME": str(tmp_path / "home"),
        "CLAUDE_CONFIG_DIR": str(tmp_path / "claude"),
        "PYTHONPATH": str(PLUGIN / "backend"),
    }
    # -S は、テストの環境のパッケージを読み込ませない(ruamel が無い状態になる)
    code = "from kiro_spec import yaml_packages; yaml_packages.ensure()"
    parent = subprocess.Popen(
        [sys.executable, "-S", "-P", "-c", code], env=env, stderr=subprocess.DEVNULL
    )
    begun = select.select([signal_in], [], [], 30)[0]  # uv が始まらなければ、待ち続けずに失敗する
    os.close(signal_in)
    parent.kill()
    parent.wait()
    assert begun

    fd = os.open(tmp_path / "claude" / "kiro" / "tools" / "python", os.O_RDONLY)
    try:
        with pytest.raises(BlockingIOError):
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        go.write_text("x\n")
    fcntl.flock(fd, fcntl.LOCK_EX)  # 子が終わると取れる
    os.close(fd)
