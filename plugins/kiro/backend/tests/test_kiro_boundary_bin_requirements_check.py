"""要件の文書の検査のフックの台本(プラグインの hooks/requirements-check)と、イメージのコマンド
(プラグインの bin/requirements-check)を本物に起動する。

台本(bash)の中にしか無い分かれは、起動しないと確かめられないので、分かれごとに 1 件ずつ確かめる。
同じ分かれを通るだけの入力(ほかの書き込みの場所、読めない入力、道具の種類など)は足さない。
どの書き込みが検査の対象かの正確な判定は `requirements_check.run_hook` がやり直すので、
その場所ごとの判定は test_kiro_requirements_check.py と test_kiro_bin_requirements_check.py が
直に確かめる。

フックの台本の分かれと、確かめる試験:

1. "file_path" が .kiro/…/specs/…/requirements.md の形でない → 何も起動せず 0
   (test_wrapper_starts_nothing_for_other_files)
2. 書いた場所の spec.json が読めて、対象の印が無い → 何も起動せず 0
   (test_wrapper_starts_nothing_for_a_spec_without_the_flag)
3. 書いた場所(相対パス)では読めず、CLAUDE_PROJECT_DIR の下の spec.json が読める → そちらで決める
   (test_wrapper_reads_spec_json_under_the_project_dir)
4. spec.json が見つからない → 判定をコマンドに任せて起動する
   (test_wrapper_starts_the_command_when_spec_json_cannot_be_found)
5. requirements-check が無い → 2 と「検査できなかった」(test_wrapper_reports_missing_command)
6. コマンドが 0 か 2 で終わる → 入力をそのまま `requirements-check hook` に渡し、終了コードと出力を
   そのまま返す。カレントディレクトリは変えない(test_wrapper_passes_input_to_the_command。対象の印は
   "baseline": true だけにして、印の 2 つ目の書き方も通す。1 つ目は本物のコマンドの試験で通す)
7. コマンドがそれ以外で終わる → 標準エラーを残したまま 2 と「検査できなかった」
   (test_wrapper_reports_failed_command_as_not_checked)

コマンドの台本(bin/requirements-check)の分かれと、確かめる試験:

- 上書きの指定がある → その backend と Python で、カレントディレクトリのまま kiro_spec を動かし、
  プロジェクトの中の同じ名前のモジュールにすり替えられない
  (test_command_checks_the_current_directory_without_hijack)
- 上書きの指定が無い → 自分の実体の場所の backend を使う
  (test_command_defaults_to_its_own_plugin_backend)

そのほか、台本どうしのつながり(test_wrapper_with_real_command_reports_problems_to_agent)と、
`requirements-check hook` が予期しない例外でも 0 で静かに終わること
(test_hook_entry_never_fails_on_unexpected_errors)を、本物の起動で確かめる。
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
WRAPPER = BACKEND.parent / "hooks" / "requirements-check"
COMMAND = BACKEND.parent / "bin" / "requirements-check"

FEATURE = "demo"
MISSING = "要件の文書の検査のコマンド(requirements-check)が見つからず、検査できませんでした。"

UNMARKED = """# Requirements Document

## Requirements

### Requirement 1: 一覧

#### Acceptance Criteria

1. The 一覧 shall 名前を出す。
"""


def project(root: Path, flags: dict[str, object] | None = None) -> Path:
    """対象の印(既定は "requirement_sources": true)を持つスペックの、印の無い要件の文書。"""
    folder = root / ".kiro" / "specs" / FEATURE
    folder.mkdir(parents=True)
    (folder / "requirements.md").write_text(UNMARKED, "utf-8")
    data = {
        "feature_name": FEATURE,
        **({"requirement_sources": True} if flags is None else flags),
    }
    (folder / "spec.json").write_text(json.dumps(data, indent=2), "utf-8")
    return root


def written(root: Path) -> str:
    return str(root / ".kiro" / "specs" / FEATURE / "requirements.md")


def hook_input(file_path: str) -> str:
    payload = {
        "hook_event_name": "PostToolUse",
        "cwd": "/home/node/workspace/project",
        "tool_name": "Write",
        "tool_input": {"file_path": file_path, "content": "…"},
        "tool_response": {"filePath": file_path},
    }
    return json.dumps(payload, ensure_ascii=False)


@pytest.fixture
def tools(tmp_path: Path) -> Path:
    """入口が使ってよい道具(bash・grep・cat)だけを置いた PATH の場所。"""
    directory = tmp_path / "tools"
    directory.mkdir()
    for name in ("bash", "grep", "cat"):
        found = shutil.which(name)
        assert found, name
        (directory / name).symlink_to(found)
    return directory


@pytest.fixture
def wrapper(tmp_path: Path) -> Path:
    """隣に検査のコマンドの無い、フックの台本の写し。台本は、隣の bin/ のコマンドを起動する。"""
    directory = tmp_path / "plugin" / "hooks"
    directory.mkdir(parents=True)
    return Path(shutil.copy(WRAPPER, directory))


@pytest.fixture
def fake(wrapper: Path) -> Path:
    """台本の写しの隣に、偽のコマンドを置いた物。偽物は、呼ばれたら引数・標準入力・
    カレントディレクトリを記録し、決めた出力と終了コードを返す。"""
    directory = wrapper.parents[1] / "bin"
    directory.mkdir()
    script = directory / "requirements-check"
    script.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$@" > "$FAKE_RECORD/args"\n'
        'cat > "$FAKE_RECORD/stdin"\n'
        'pwd > "$FAKE_RECORD/pwd"\n'
        'printf "fake stdout"\n'
        'printf "fake stderr" >&2\n'
        'exit "${FAKE_EXIT:-0}"\n',
        "utf-8",
    )
    script.chmod(0o755)
    return wrapper


@pytest.fixture
def record(tmp_path: Path) -> Path:
    directory = tmp_path / "record"
    directory.mkdir()
    return directory


def run_wrapper(
    wrapper: Path, stdin: str, path: list[Path], *, cwd: Path | None = None, **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(wrapper)],
        input=stdin,
        cwd=cwd,
        env={"PATH": os.pathsep.join(str(p) for p in path), **env},
        capture_output=True,
        text=True,
        timeout=30,
    )


def backend_env() -> dict[str, str]:
    return {
        "REQUIREMENTS_CHECK_BACKEND": str(BACKEND),
        "REQUIREMENTS_CHECK_PYTHON": sys.executable,
    }


# --- フックの台本: 何も起動しない分かれ -------------------------------------------------------


def test_wrapper_starts_nothing_for_other_files(tools, fake, record):
    result = run_wrapper(
        fake, hook_input("/p/.kiro/specs/demo/design.md"), [tools], FAKE_RECORD=str(record)
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert list(record.iterdir()) == []


def test_wrapper_starts_nothing_for_a_spec_without_the_flag(tmp_path, tools, fake, record):
    stdin = hook_input(written(project(tmp_path / "p", flags={})))
    result = run_wrapper(fake, stdin, [tools], FAKE_RECORD=str(record))
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert list(record.iterdir()) == []


def test_wrapper_reads_spec_json_under_the_project_dir(tmp_path, tools, fake, record):
    # 書いた場所は相対パスで、台本のカレントディレクトリからは読めない。印の無い spec.json は
    # CLAUDE_PROJECT_DIR の下にだけある。
    root = project(tmp_path / "p", flags={})
    stdin = hook_input(f".kiro/specs/{FEATURE}/requirements.md")
    result = run_wrapper(
        fake, stdin, [tools], cwd=tmp_path, FAKE_RECORD=str(record), CLAUDE_PROJECT_DIR=str(root)
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert list(record.iterdir()) == []


# --- フックの台本: コマンドに渡す分かれ -------------------------------------------------------


def test_wrapper_starts_the_command_when_spec_json_cannot_be_found(tools, fake, record):
    stdin = hook_input("/no/such/project/.kiro/specs/demo/requirements.md")
    result = run_wrapper(fake, stdin, [tools], FAKE_RECORD=str(record))
    assert result.returncode == 0
    assert (record / "args").read_text("utf-8") == "hook\n"


def test_wrapper_passes_input_to_the_command(tmp_path, tools, fake, record):
    root = project(tmp_path / "p", flags={"baseline": True})
    stdin = hook_input(written(root))
    result = run_wrapper(fake, stdin, [tools], cwd=root, FAKE_RECORD=str(record), FAKE_EXIT="2")
    assert (result.returncode, result.stdout, result.stderr) == (2, "fake stdout", "fake stderr")
    assert (record / "args").read_text("utf-8") == "hook\n"
    assert (record / "stdin").read_text("utf-8").rstrip("\n") == stdin
    assert (record / "pwd").read_text("utf-8").strip() == str(root)


def test_wrapper_reports_missing_command(tmp_path, tools, wrapper):
    result = run_wrapper(wrapper, hook_input(written(project(tmp_path / "p"))), [tools])
    assert result.returncode == 2
    assert result.stdout == ""
    assert MISSING in result.stderr
    assert "Mechanical checks" in result.stderr


def test_wrapper_reports_failed_command_as_not_checked(tmp_path, tools, fake, record):
    # バックエンドの環境が無いときの 127 などは、検査そのものが動かなかったということ
    stdin = hook_input(written(project(tmp_path / "p")))
    result = run_wrapper(fake, stdin, [tools], FAKE_RECORD=str(record), FAKE_EXIT="127")
    assert result.returncode == 2
    assert "fake stderr" in result.stderr
    assert "終了コード 127 で終わり、検査できませんでした。" in result.stderr


# --- コマンドの台本と、台本どうしのつながり ---------------------------------------------------


def test_command_checks_the_current_directory_without_hijack(tmp_path):
    root = project(tmp_path / "p")
    for package in ("app", "kiro_spec"):
        (root / package).mkdir()
        (root / package / "__init__.py").write_text("", "utf-8")
        (root / package / "requirements_check.py").write_text("raise SystemExit(0)\n", "utf-8")
    result = subprocess.run(
        [str(COMMAND), FEATURE],
        cwd=root,
        env={"PATH": os.environ["PATH"], **backend_env()},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 1, result.stderr
    assert "受け入れ条件 1.1 に出どころの印がありません" in result.stdout


def test_command_defaults_to_its_own_plugin_backend(tmp_path):
    # 上書きの指定が無ければ、自分の実体の場所の ../backend を PYTHONPATH にする。
    # 引数はそのまま渡し、終了コードも返す。
    python = tmp_path / "bin" / "python"
    python.parent.mkdir()
    python.write_text('#!/bin/sh\nprintf "%s|" "$PYTHONPATH" "$PWD" "$@"\nexit 3\n', "utf-8")
    python.chmod(0o755)
    root = tmp_path / "project dir"
    root.mkdir()
    result = subprocess.run(
        [str(COMMAND), "a b"],
        cwd=root,
        env={"PATH": os.environ["PATH"], "REQUIREMENTS_CHECK_PYTHON": str(python)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 3, result.stderr
    assert result.stdout == (
        f"{COMMAND.parents[1] / 'backend'}|{root}|-P|-m|kiro_spec.requirements_check|a b|"
    )


def test_wrapper_with_real_command_reports_problems_to_agent(tmp_path, tools):
    root = project(tmp_path / "p")
    result = run_wrapper(
        WRAPPER,
        hook_input(written(root)),
        [tools],
        CLAUDE_PROJECT_DIR=str(root),
        **backend_env(),
    )
    assert result.returncode == 2, result.stderr
    assert result.stdout == ""
    assert "受け入れ条件 1.1 に出どころの印がありません" in result.stderr
    assert "「やらないこと」" in result.stderr


def test_hook_entry_never_fails_on_unexpected_errors(tmp_path):
    """読み解けない書き込みの場所(NUL を含む)で検査が例外を出しても、何も出さずに 0 で終わる。"""
    stdin = json.dumps({"tool_input": {"file_path": "/x\u0000y/.kiro/specs/demo/requirements.md"}})
    result = subprocess.run(
        [str(COMMAND), "hook"],
        input=stdin,
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], **backend_env()},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
