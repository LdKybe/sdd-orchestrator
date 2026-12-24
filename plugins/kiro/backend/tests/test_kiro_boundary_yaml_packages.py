"""`ruamel` の無い空の環境で、本物の uv を使って YAML のパッケージを用意する。

qa-check を、パッケージの無い Python で、インストール先を一時フォルダにして走らせる。
ほかは、インストールの途中で止められたときに、残った子がロックを持ち続けることと、本物のロックを
待つ間の表示と上限を確かめる。
"""

import fcntl
import os
import select
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from kiro_places import PLUGIN
from kiro_spec import qa_yaml, yaml_packages
from yaml_environment import Clock, install, without_ruamel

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


def fake_uv(command, *, timeout, **options):
    if command[0] == "uv":
        install(Path(command[command.index("--target") + 1]))
    return subprocess.CompletedProcess(command, 0, "", "")


@pytest.fixture
def python_dir(tmp_path, monkeypatch, real_files):
    """`ruamel` を読み込めない環境の、YAML のパッケージのインストール先(本物のファイル)。"""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    folder = tmp_path / "claude" / "kiro" / "tools" / "python"
    folder.mkdir(parents=True)
    with without_ruamel():
        yield folder


def test_a_lock_held_elsewhere_is_waited_for_until_the_limit(python_dir, monkeypatch, capsys):
    clock = Clock(monkeypatch)
    # 別に開いた物からの flock は、同じプロセスの中でも、別のプロセスの物と同じに働く
    held = os.open(python_dir, os.O_RDONLY)
    fcntl.flock(held, fcntl.LOCK_EX)

    with pytest.raises(yaml_packages.PackagesUnavailable, match="30 秒以内に終わりませんでした"):
        yaml_packages.ensure(run=fake_uv)

    assert capsys.readouterr().err.count("待っています") == 1
    assert list(python_dir.iterdir()) == []

    def released(seconds: float) -> None:
        os.close(held)

    monkeypatch.setattr(yaml_packages, "sleep", released)
    yaml_packages.ensure(run=fake_uv)  # 外れたら、待っていた所から続ける
    assert clock.now > 0
    assert len(list(python_dir.iterdir())) == 1

    again = os.open(python_dir, os.O_RDONLY)
    fcntl.flock(again, fcntl.LOCK_EX | fcntl.LOCK_NB)  # 使い終わったロックは残らない
    os.close(again)


def test_an_install_of_another_thread_is_waited_for_until_the_limit(
    python_dir, monkeypatch, capsys
):
    entered, go = threading.Event(), threading.Event()

    def slow_uv(command, **options):
        entered.set()
        assert go.wait(30)
        return fake_uv(command, **options)

    first = threading.Thread(target=lambda: yaml_packages.ensure(run=slow_uv))
    first.start()
    try:
        assert entered.wait(30)
        Clock(monkeypatch)
        with pytest.raises(yaml_packages.PackagesUnavailable, match="30 秒以内"):
            yaml_packages.ensure(run=fake_uv)
    finally:
        go.set()
        first.join(30)

    assert capsys.readouterr().err.count("待っています") == 1
    assert len(list(python_dir.iterdir())) == 1  # 先の方は、最後まで進む
