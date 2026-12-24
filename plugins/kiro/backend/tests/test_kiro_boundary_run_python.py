"""コマンド(bin/)が、上書きの指定なしで自分の場所から backend と python を見つける(run-python)。

コマンドを本物のプロセスで動かす。イメージの python の道筋(/opt/app/backend/.venv/bin/python)は、
プラグインの bin/ と libexec/ を一時フォルダに写した物の中で、試験の道筋に書き換える。
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
PLUGIN = BACKEND.parent
IMAGE_PYTHON = "/opt/app/backend/.venv/bin/python"
NOT_FOUND = "検査できませんでした(python が見つかりません)"
# コマンドの名前 → 動かすモジュール
MODULES = {
    "kiro-baseline": "kiro_spec.baseline",
    "kiro-lean": "kiro_spec.lean_tools",
    "kiro-wording": "kiro_spec.wording.cli",
    "qa-check": "kiro_spec.qa_check",
    "requirements-check": "kiro_spec.requirements_check",
}


def tools(folder: Path, *names: str) -> Path:
    """決めた道具だけを置いた PATH の場所。"""
    folder.mkdir(parents=True)
    for name in ("bash", "readlink", *names):
        found = shutil.which(name)
        assert found, name
        (folder / name).symlink_to(found)
    return folder


def recorder(path: Path, name: str) -> Path:
    """呼ばれたら、自分の名前・PYTHONPATH・作業の場所・引数を出し、終了コード 3 で終わる偽物。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/bin/sh\nprintf "%s|" {name} "$PYTHONPATH" "$PWD" "$@"\nexit 3\n', "utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture
def installed(tmp_path) -> Path:
    """別の場所に入れたプラグイン。イメージの python は無い(道筋だけを試験の場所に替える)。"""
    root = tmp_path / "installed" / "kiro"
    for name in ("bin", "libexec"):
        shutil.copytree(PLUGIN / name, root / name)
    for path in (root / "bin").iterdir():
        text = path.read_text("utf-8").replace(IMAGE_PYTHON, str(tmp_path / "image" / "python"))
        path.write_text(text, "utf-8")
    head = root / "libexec" / "run-python"
    head.write_text(
        head.read_text("utf-8").replace(IMAGE_PYTHON, str(tmp_path / "image" / "python")), "utf-8"
    )
    # mutmut の写し(backend-mutants)で走らせても、コマンドが使うのは元のパッケージ
    (root / "backend").symlink_to(PLUGIN / "backend")
    return root


def run(command: Path, *args: str, path: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(command), *args],
        cwd=cwd,
        env={"PATH": str(path)},
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("name", sorted(MODULES))
def test_commands_use_their_own_backend_and_the_image_python(name, installed, tmp_path):
    recorder(tmp_path / "image" / "python", "image")
    path = tools(tmp_path / "tools")
    project = tmp_path / "project dir"
    project.mkdir()
    done = run(installed / "bin" / name, "a b", path=path, cwd=project)
    assert done.returncode == 3, done.stderr
    assert done.stdout == (f"image|{installed}/backend|{project}|-P|-m|{MODULES[name]}|a b|")


def test_commands_find_their_folder_through_links(installed, tmp_path):
    recorder(tmp_path / "image" / "python", "image")
    path = tools(tmp_path / "tools")
    links = tmp_path / "links"
    links.mkdir()
    (links / "absolute").symlink_to(installed / "bin" / "qa-check")
    (links / "qa-check").symlink_to("absolute")  # 相対のリンクをもう 1 段
    done = run(links / "qa-check", path=path, cwd=tmp_path)
    assert done.stdout.startswith(f"image|{installed}/backend|"), done.stderr
    root = run(installed / "bin" / "kiro-root", path=path, cwd=tmp_path)
    (links / "kiro-root").symlink_to(installed / "bin" / "kiro-root")
    linked = run(links / "kiro-root", path=path, cwd=tmp_path)
    assert (root.returncode, root.stdout) == (0, f"{installed}\n")
    assert linked.stdout == root.stdout


def test_python_is_searched_in_order(installed, tmp_path):
    path = tools(tmp_path / "tools")
    command = installed / "bin" / "qa-check"
    # 何も無い
    for name in ("qa-check", "kiro-quality"):
        done = run(installed / "bin" / name, path=path, cwd=tmp_path)
        assert (done.returncode, done.stdout) == (2, "")
        assert NOT_FOUND in done.stderr
    # python3 だけ
    recorder(path / "python3", "python3")
    assert run(command, path=path, cwd=tmp_path).stdout.startswith("python3|")
    # uv があれば、要る部品を添えて uv で動かす
    recorder(path / "uv", "uv")
    done = run(command, "x", path=path, cwd=tmp_path)
    assert done.stdout == (
        f"uv|{installed}/backend|{tmp_path}|run|--quiet|--no-project|--python|>=3.11|"
        "--with|ruamel.yaml|--with|pydantic|python|-P|-m|kiro_spec.qa_check|x|"
    )
    # イメージの python があれば、それが先
    recorder(tmp_path / "image" / "python", "image")
    assert run(command, path=path, cwd=tmp_path).stdout.startswith("image|")


def test_commands_work_without_overrides(installed, tmp_path):
    # 本物の python で、上書きの指定なしに、カレントディレクトリのプロジェクトを検査する
    path = tools(tmp_path / "tools")
    (tmp_path / "image").mkdir()
    python = tmp_path / "image" / "python"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', "utf-8")
    python.chmod(0o755)
    project = tmp_path / "project"
    (project / ".kiro" / "specs").mkdir(parents=True)
    done = run(installed / "bin" / "qa-check", "--check-only", path=path, cwd=project)
    assert done.returncode == 0, done.stdout + done.stderr
    helped = run(installed / "bin" / "kiro-quality", "--help", path=path, cwd=project)
    assert (helped.returncode, "kiro-quality" in helped.stdout) == (0, True), helped.stderr


def test_lean_tools_are_copied_from_the_same_plugin(installed, tmp_path):
    path = tools(tmp_path / "tools", "git")
    (path / "python3").symlink_to(sys.executable)
    shutil.copytree(PLUGIN / "lean-tools", installed / "lean-tools")
    (installed / "lean-tools" / "README.md").write_text("この場所の道具\n", "utf-8")
    project = tmp_path / "project"
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True, timeout=30)
    done = run(installed / "bin" / "kiro-lean", "init", path=path, cwd=project)
    assert done.returncode == 0, done.stderr
    assert (project / "lean" / "README.md").read_text("utf-8") == "この場所の道具\n"
