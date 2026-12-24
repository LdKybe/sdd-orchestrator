"""bin/kiro-guard を本物のプロセスで起こす試験(kiro-orchestration)。

判定の中身は test_kiro_guard.py が同じプロセスで確かめる。ここでは、フックと同じ起こし方で、
終了コードと理由が届くことと、印が置き場にでき、次の呼び出しで読まれることだけを見る
(guard.py が、直に動かされたときも共通のファイルの口を読み込めることを含む)。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.boundary

GUARD = Path(__file__).resolve().parents[2] / "bin" / "kiro-guard"


def run(tmp_path: Path, session: str, *flags: str) -> subprocess.CompletedProcess[str]:
    data = {
        "session_id": session,
        "cwd": str(tmp_path),
        "tool_name": "Write",
        "tool_input": {"file_path": str(tmp_path / "メモ.md"), "content": "x"},
    }
    return subprocess.run(
        [str(GUARD), "hook", *flags],
        input=json.dumps(data, ensure_ascii=False),
        env={"PATH": "/usr/bin:/bin", "CLAUDE_CONFIG_DIR": str(tmp_path / "config")},
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )


def test_the_command_refuses_the_orchestrators_write_and_leaves_a_mark(tmp_path):
    done = run(tmp_path, "s-1", "--orchestrator")
    assert done.returncode == 2
    assert "スペック管理者" in done.stderr
    assert (tmp_path / "config" / "kiro" / "orchestrating" / "s-1").is_file()
    # 印は、統括のスキルのフックを通らない次の呼び出しでも読まれ、ほかの会話には効かない
    marked, other = run(tmp_path, "s-1"), run(tmp_path, "s-2")
    assert (marked.returncode, "スペック管理者" in marked.stderr) == (2, True)
    assert (other.returncode, other.stderr) == (0, "")
