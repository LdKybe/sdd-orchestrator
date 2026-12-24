"""フックの入口(hooks/qa-check)と、イメージの検査のコマンド(プラグインの bin/qa-check)を、
本物のプロセスで動かす。

ふだんの試験は台本を起動せず、qa-check hook が呼ぶ kiro_spec.qa_check.run_hook と、
qa-check が呼ぶ kiro_spec.qa_check.main を直に呼ぶ。ここでは台本そのものを確かめる。
台本(bash)の中にしか無い分かれは、分かれごとに 1 件ずつ確かめ、同じ分かれを通るだけの入力は
足さない。

入口(hooks/qa-check)の分かれと、確かめる試験:

1. 1 段目の grep で外れる(.kiro/…/specs/…/qa/ の QA の記録の名前でない) → 何も起動せず 0(6.4)
   (test_wrapper_starts_nothing_for_other_files)
2. qa-check が無い → QA の記録への書き込みに限って 2 と「検査できなかった」(6.8)
   (test_wrapper_reports_missing_command)
3. qa-check が 0 か 2 で終わる → 引数 hook と入力をそのまま渡し、カレントディレクトリを変えず、
   終了コードと出力をそのまま返す(6.1、6.2)(test_wrapper_passes_input_to_the_command)
4. qa-check がそれ以外で終わる → 標準エラーを残したまま 2 と「検査できなかった」(6.8)
   (test_wrapper_reports_failed_command_as_not_checked)

1 段目の名前の 3 つの書き方は、2 で index、3 で interview、本物のつながりの試験で Q-<番号> を通す。

bin/qa-check: 上書きの指定があれば、カレントディレクトリを変えずにその backend と Python で
kiro_spec.qa_check を動かし、プロジェクトの中の同じ名前のモジュールにすり替えられない。
指定が無ければ自分の実体の場所の backend を使う。
qa-check hook は予期しない誤りでも何も出さずに 0 で終わる
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from kiro_spec import qa_yaml

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
WRAPPER = BACKEND.parent / "hooks" / "qa-check"
COMMAND = BACKEND.parent / "bin" / "qa-check"

INTERVIEW = "demo"

MISSING_MESSAGE = (
    "QA の記録の検査のコマンド(qa-check)が見つからず、検査できませんでした。"
    "書いた内容は残っています。"
)


def failed_message(code: int) -> str:
    return (
        f"QA の記録の検査のコマンド(qa-check)が終了コード {code} で終わり、検査できませんでした。"
        "書いた内容は残っています。"
    )


def qa_rel(name: str) -> str:
    return f".kiro/specs/{INTERVIEW}/qa/{name}"


def hook_input(file_path: str) -> str:
    """1.4 で実測した PostToolUse の入力の形(Claude Code が送る 1 行の JSON)。"""
    return json.dumps(
        {
            "session_id": "00000000-0000-0000-0000-000000000001",
            "cwd": "/home/node/workspace/project",
            "hook_event_name": "PostToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": file_path, "content": "…"},
            "tool_response": {"filePath": file_path, "originalFile": None},
        },
        ensure_ascii=False,
    )


@pytest.fixture
def tools(tmp_path: Path) -> Path:
    """入口が使ってよい道具(bash・grep・cat)だけを置いた PATH の場所。python も qa-check も無い。"""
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
    script = directory / "qa-check"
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


def hijacking_project(root: Path) -> Path:
    """質問のファイルが誤っていて、バックエンドと同じ名前のモジュールを置いた一時のプロジェクト。

    FastAPI や Flask のプロジェクトには app/ がよくある。プロジェクトの直下の kiro_spec/・
    ruamel.py・json.py は、検査のパッケージ・使うライブラリ・標準ライブラリと同じ名前になる。
    """
    qa = root / qa_rel("")
    qa.mkdir(parents=True)
    interview = {
        "interview": INTERVIEW,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": [],
        "assumptions": [],
        "version": 1,
    }
    (qa / "interview.yaml").write_text(qa_yaml.dump(interview), "utf-8")
    (qa / "Q-01.yaml").write_text(
        "id: Q-01\ninterview: demo\ntitle: 件名\nstatus: 済み\nversion: 1\n", "utf-8"
    )
    hijack = 'print("HIJACKED")\nraise SystemExit(0)\n'
    for package in ("app", "kiro_spec"):
        (root / package).mkdir()
        (root / package / "__init__.py").write_text("", "utf-8")
        (root / package / "qa_check.py").write_text(hijack, "utf-8")
    for name in ("ruamel.py", "json.py", "re.py", "argparse.py"):
        (root / name).write_text(hijack, "utf-8")
    return root


def backend_env() -> dict[str, str]:
    # 開発用の環境では、イメージの置き場の代わりにこのリポジトリのプラグインの backend を使う。
    return {"QA_CHECK_BACKEND": str(BACKEND), "QA_CHECK_PYTHON": sys.executable}


def run(
    argv: list[str], stdin: str, path: list[Path], *, cwd: Path | None = None, **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        input=stdin,
        cwd=cwd,
        env={"PATH": os.pathsep.join(str(p) for p in path), **env},
        capture_output=True,
        text=True,
        timeout=60,
    )


# --- 入口(hooks/qa-check) -------------------------------------------------------------


def test_wrapper_passes_qa_writes_to_the_real_command(tmp_path, tools):
    # 入口 → プラグインの bin/qa-check → kiro_spec.qa_check hook のつながり。正規化していないパスで
    # 書いても、誤りは 2 と標準エラーで届き(6.2)、プロジェクトのモジュールにすり替えられない。
    project = hijacking_project(tmp_path / "project")
    written = f"{project}/.kiro/specs/{INTERVIEW}/qa/../qa/Q-01.yaml"
    result = run(
        [str(WRAPPER)],
        hook_input(written),
        [tools],
        cwd=project,
        CLAUDE_PROJECT_DIR=str(project),
        **backend_env(),
    )
    assert "HIJACKED" not in result.stdout + result.stderr
    assert result.returncode == 2, result.stderr
    assert result.stdout == ""
    assert "直して" in result.stderr
    assert f"{qa_rel('Q-01.yaml')}: status: " in result.stderr


def test_wrapper_starts_nothing_for_other_files(tools, fake, record):
    # QA の記録の名前でも、.kiro/…/specs/…/qa/ の下でなければ 1 段目で外れ、Python を起動しない
    result = run(
        [str(fake)],
        hook_input("/p/.kiro/steering/qa/Q-01.yaml"),
        [tools],
        FAKE_RECORD=str(record),
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert list(record.iterdir()) == []  # qa-check を起動していない


def test_wrapper_reports_missing_command(tools, wrapper):
    result = run([str(wrapper)], hook_input(f"/p/{qa_rel('index.yaml')}"), [tools])
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr.startswith(MISSING_MESSAGE)
    assert "`qa-check <面談の名前>`" in result.stderr  # 手で検査する方法も添える


def test_wrapper_passes_input_to_the_command(tmp_path, tools, fake, record):
    project = tmp_path / "project"
    project.mkdir()
    stdin = hook_input(f"{project}/{qa_rel('interview.yaml')}")
    result = run([str(fake)], stdin, [tools], cwd=project, FAKE_RECORD=str(record), FAKE_EXIT="2")
    # 終了コード・追加の文脈(標準出力)・誤りの文面(標準エラー)をそのまま返す
    assert (result.returncode, result.stdout, result.stderr) == (2, "fake stdout", "fake stderr")
    assert (record / "args").read_text("utf-8") == "hook\n"
    assert (record / "stdin").read_text("utf-8").rstrip("\n") == stdin
    assert (record / "pwd").read_text("utf-8").strip() == str(project)


def test_wrapper_reports_failed_command_as_not_checked(tools, fake, record):
    # import の失敗やバックエンドの環境が無いときの 127 などは、検査が動かなかったということ。
    # PostToolUse の 2 以外はエージェントに届かないので、2 にして伝え、qa-check の標準エラーも残す。
    result = run(
        [str(fake)],
        hook_input(f"/p/{qa_rel('Q-01.yaml')}"),
        [tools],
        FAKE_RECORD=str(record),
        FAKE_EXIT="127",
    )
    assert result.returncode == 2
    assert "fake stderr" in result.stderr
    assert failed_message(127) in result.stderr


# --- プラグインの bin/qa-check ----------------------------------------------------------------


def test_command_checks_the_current_directory_without_hijack(tmp_path):
    # 検査の決まりはイメージの中に置き、プロジェクトの中のコードには差し替えさせない
    # (設計の Security Considerations)。カレントディレクトリはプロジェクトのまま。
    project = hijacking_project(tmp_path / "project")
    path = [Path(p) for p in os.environ["PATH"].split(os.pathsep)]
    result = run([str(COMMAND), INTERVIEW], "", path, cwd=project, **backend_env())
    assert "HIJACKED" not in result.stdout + result.stderr
    assert result.returncode == 1, result.stdout + result.stderr  # 7.3
    assert f"{qa_rel('Q-01.yaml')}: status: " in result.stdout + result.stderr
    assert not (project / qa_rel("index.yaml")).exists()
    # qa-check hook は、予期しない誤り(QA の記録のフォルダが読めない)でも何も出さずに 0
    folder = project / qa_rel("")
    folder.chmod(0o000)
    try:
        hooked = run(
            [str(COMMAND), "hook"],
            hook_input(str(project / qa_rel("Q-01.yaml"))),
            path,
            cwd=project,
            CLAUDE_PROJECT_DIR=str(project),
            **backend_env(),
        )
    finally:
        folder.chmod(0o755)
    assert (hooked.returncode, hooked.stdout, hooked.stderr) == (0, "", "")


def test_command_defaults_to_its_own_plugin_backend(tmp_path):
    # 上書きの指定が無ければ、自分の実体の場所の ../backend を PYTHONPATH にする。
    # カレントディレクトリは変えず(= プロジェクト)、引数はそのまま渡し、終了コードも返す。
    python = tmp_path / "bin" / "python"
    python.parent.mkdir()
    python.write_text('#!/bin/sh\nprintf "%s|" "$PYTHONPATH" "$PWD" "$@"\nexit 3\n', "utf-8")
    python.chmod(0o755)
    project = tmp_path / "project dir"
    project.mkdir()
    path = [Path(p) for p in os.environ["PATH"].split(os.pathsep)]
    result = run(
        [str(COMMAND), "--check-only", "a b"], "", path, cwd=project, QA_CHECK_PYTHON=str(python)
    )
    assert result.returncode == 3, result.stderr
    assert result.stdout == (
        f"{COMMAND.parents[1] / 'backend'}|{project}|-P|-m|kiro_spec.qa_check|--check-only|a b|"
    )
