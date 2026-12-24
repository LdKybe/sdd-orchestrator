"""コマンド kiro-wording(プラグインの bin/kiro-wording)と、その Hook の台本を本物に起動する試験。

スペック spec-japanese-check の design.md の Test Boundaries の本物の確かめ:
- ほかのプロセスの起動: Hook の台本(hooks/wording-check)に Hook の入力を渡すと、一覧の言葉を
  含む書類では 2 と指摘が返り(test_wrapper_reports_words_through_the_command)、対象でないファイル
  では何も出さず 0 で終わる(test_wrapper_is_silent_for_other_files)
- ファイルの書き出し: 既定の保存先(スペックのフォルダの wording-review.json)に `reviewed` が書いた
  記録を、別の起動の `status` が読める(test_reviewed_record_is_read_by_another_status)。加えて、
  プロセスの中から既定の保存先を使い、書いた記録の形(キー・字下げ・並び・日本語のまま)、崩れた
  記録を読んだとき、書けないフォルダのときを確かめる(test_default_store_*)。記録のファイルの形は
  設計の「設定と記録の形」の約束で、ハッシュの取り方を変えると前の記録が読み直し済みでなくなるので、
  それも固定する

ほかの試験は `kiro_spec.wording.cli.main` を直に呼び、記録はメモリに持つ保存先に替える
(test_kiro_wording.py)。
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]
COMMAND = BACKEND.parent / "bin" / "kiro-wording"
WRAPPER = BACKEND.parent / "hooks" / "wording-check"
SPEC = "demo"


def run(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    environment = {
        **os.environ,
        "KIRO_WORDING_BACKEND": str(BACKEND),
        "KIRO_WORDING_PYTHON": sys.executable,
    }
    return subprocess.run(
        [str(COMMAND), *args],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_reviewed_record_is_read_by_another_status(tmp_path: Path):
    folder = tmp_path / ".kiro" / "specs" / SPEC
    folder.mkdir(parents=True)
    (folder / "spec.json").write_text('{"feature_name": "demo", "wording_review": true}', "utf-8")
    (folder / "design.md").write_text("# 設計\n\n本文。\n", "utf-8")
    assert run(tmp_path, "status", SPEC).returncode == 1

    written = run(tmp_path, "reviewed", f".kiro/specs/{SPEC}/design.md", "--findings", "0")

    assert written.returncode == 0, written.stderr
    assert (folder / "wording-review.json").is_file()
    read = run(tmp_path, "status", SPEC)
    assert read.returncode == 0, read.stdout + read.stderr
    assert "design.md: 読み直し済み" in read.stdout


def hook_input(file_path: str) -> str:
    payload = {
        "hook_event_name": "PostToolUse",
        "cwd": "/nowhere",
        "tool_name": "Write",
        "tool_input": {"file_path": file_path, "content": "…"},
        "tool_response": {"filePath": file_path},
    }
    return json.dumps(payload, ensure_ascii=False)


def run_wrapper(project: Path, tools: Path, file_path: str) -> subprocess.CompletedProcess[str]:
    environment = {
        "PATH": str(tools),
        "CLAUDE_PROJECT_DIR": str(project),
        "KIRO_WORDING_BACKEND": str(BACKEND),
        "KIRO_WORDING_PYTHON": sys.executable,
    }
    return subprocess.run(
        [str(WRAPPER)],
        input=hook_input(file_path),
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_wrapper_reports_words_through_the_command(tmp_path: Path):
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("bash", "cat", "readlink"):
        found = shutil.which(name)
        assert found, name
        (tools / name).symlink_to(found)
    (tools / "kiro-wording").symlink_to(COMMAND)
    project = tmp_path / "project"
    (project / ".kiro" / "settings").mkdir(parents=True)
    (project / ".kiro" / "settings" / "wording.yaml").write_text(
        "words:\n- word: 足す決まり\n  instead: 加わる決まり\n  why: ふつうは使わない\n", "utf-8"
    )
    folder = project / ".kiro" / "specs" / SPEC
    folder.mkdir(parents=True)
    (folder / "spec.json").write_text('{"wording_review": true}', "utf-8")
    (folder / "design.md").write_text("# 設計\n足す決まり。\n", "utf-8")

    result = run_wrapper(project, tools, str(folder / "design.md"))

    assert result.returncode == 2, result.stderr
    assert "足す決まり" in result.stderr and "加わる決まり" in result.stderr


def test_wrapper_is_silent_for_other_files(tmp_path: Path):
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("bash", "cat", "readlink"):
        found = shutil.which(name)
        assert found, name
        (tools / name).symlink_to(found)
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("足す決まり\n", "utf-8")

    result = run_wrapper(project, tools, str(project / "app.py"))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


# --- 既定の保存先(wording-review.json)を、プロセスの中から本物に読み書きする ------------------


@pytest.fixture
def spec_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / ".kiro" / "specs" / SPEC
    folder.mkdir(parents=True)
    (folder / "spec.json").write_text('{"wording_review": true}', "utf-8")
    monkeypatch.chdir(tmp_path)
    return folder


def test_default_store_writes_the_record_in_its_documented_form(spec_folder: Path):
    from kiro_spec.wording.cli import main

    (spec_folder / "メモ.md").write_text("# メモ\n", "utf-8")
    assert main(["reviewed", f".kiro/specs/{SPEC}/メモ.md", "--findings", "1"]) == 0

    digest = "sha256:" + hashlib.sha256("# メモ".encode()).hexdigest()
    expected = {
        "files": {
            "メモ.md": {
                "by": "reviewer",
                "findings": 1,
                "reviewed": digest,
                "round": 1,
                "settled": None,
            }
        },
        "version": 1,
    }
    text = (spec_folder / "wording-review.json").read_text("utf-8")
    assert text == json.dumps(expected, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    assert sorted(p.name for p in spec_folder.iterdir()) == [
        "spec.json",
        "wording-review.json",
        "メモ.md",
    ]


@pytest.mark.parametrize("content", ["{", "[]", '{"files": []}', '{"version": 1}'])
def test_default_store_refuses_a_broken_record(spec_folder: Path, capsys, content):
    from kiro_spec.wording.cli import main

    (spec_folder / "design.md").write_text("# 設計\n", "utf-8")
    (spec_folder / "wording-review.json").write_text(content, "utf-8")

    assert main(["status", SPEC]) == 2
    err = capsys.readouterr().err
    assert "wording-review.json" in err
    if content == "{":  # 読めないわけ(JSON の誤り)も文面に入る
        assert "Expecting property name" in err


def test_default_store_reports_a_folder_it_cannot_write(spec_folder: Path, capsys):
    from kiro_spec.wording.cli import main

    (spec_folder / "design.md").write_text("# 設計\n", "utf-8")
    spec_folder.chmod(0o500)
    try:
        code = main(["reviewed", f".kiro/specs/{SPEC}/design.md", "--findings", "0"])
    finally:
        spec_folder.chmod(0o700)

    assert code == 2
    err = capsys.readouterr().err
    assert f"{spec_folder / 'wording-review.json'} に書けません(" in err
    assert "Permission denied" in err
