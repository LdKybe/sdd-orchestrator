"""`ruamel` の無い空の環境で、本物の uv を使って YAML のパッケージを用意する。

qa-check を、パッケージの無い Python で、インストール先を一時フォルダにして走らせる。
"""

import os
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
