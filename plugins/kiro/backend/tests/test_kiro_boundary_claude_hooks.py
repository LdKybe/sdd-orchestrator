"""プラグインの検査の絞り込み(hooks/qa-check・hooks/requirements-check・hooks/wording-check)を、本物のプロセスで起こす試験。

検査の決まりは kiro_spec の試験が確かめる。ここでは、書き換えのあとのフックと同じ起こし方で、
書いた文書が検査に渡ることと、旧いフックのあるプロジェクトで何も伝えないことだけを見る。
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

PLUGIN = Path(__file__).resolve().parents[2]


def run_check(name: str, project: Path, file: Path) -> subprocess.CompletedProcess[str]:
    """絞り込みを、書き換えのあとのフックと同じ起こし方で 1 回起こす。"""
    data = {"cwd": str(project), "tool_name": "Write", "tool_input": {"file_path": str(file)}}
    return subprocess.run(
        [str(PLUGIN / "hooks" / name)],
        input=json.dumps(data, ensure_ascii=False),
        cwd=project,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )


@pytest.fixture
def broken_spec(tmp_path):
    """検査が誤りを伝える QA の記録・要件の文書・設計の文書のあるプロジェクト。"""
    folder = tmp_path / ".kiro" / "specs" / "demo"
    (folder / "qa").mkdir(parents=True)
    (folder / "qa" / "Q-01.yaml").write_text("id: Q-02\n", "utf-8")
    (folder / "spec.json").write_text('{"baseline": true, "wording_review": true}', "utf-8")
    (folder / "requirements.md").write_text(
        "# Requirements\n\n## Requirements\n\n### Requirement 1: 題\n", "utf-8"
    )
    (folder / "design.md").write_text("# 設計\n\n足す決まりを書く。\n", "utf-8")
    settings = tmp_path / ".kiro" / "settings"
    settings.mkdir()
    (settings / "wording.yaml").write_text(
        "words:\n- word: 足す決まり\n  instead: 加わる決まり\n  why: ふつうは使わない\n", "utf-8"
    )
    return tmp_path


CHECKED = [
    ("qa-check", "qa/Q-01.yaml"),
    ("requirements-check", "requirements.md"),
    ("wording-check", "design.md"),
]


@pytest.mark.parametrize(("name", "file"), CHECKED)
def test_a_written_document_is_checked(broken_spec, name, file):
    done = run_check(name, broken_spec, broken_spec / ".kiro/specs/demo" / file)
    assert done.returncode == 2
    assert done.stderr.strip()
    assert "検査できませんでした" not in done.stderr


@pytest.mark.parametrize(("name", "file"), CHECKED)
def test_the_check_stays_silent_where_the_old_hook_is(broken_spec, name, file):
    old = broken_spec / ".claude" / "hooks" / name
    old.parent.mkdir(parents=True)
    old.write_text("", "utf-8")
    done = run_check(name, broken_spec, broken_spec / ".kiro/specs/demo" / file)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
