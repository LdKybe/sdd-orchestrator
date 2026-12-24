"""要件の文書の検査のコマンド(プラグインの bin/requirements-check)とフックの台本
(プラグインの hooks/requirements-check)が呼ぶ入口のテスト。台本は起動せず、台本が呼ぶ物を直に呼ぶ。

- `requirements-check <名前>` は `requirements_check.main([名前])` を、カレントディレクトリの
  プロジェクトに対して動かす
- フックの台本は書き込みの入力をそのまま `requirements-check hook` に渡す。その入口が使う
  `requirements_check.run_hook` は、Write・Edit・MultiEdit のどの入力でも、誤りを 2 と文面で返す

台本そのものの振る舞い(絞り込み・終了コードの付け替え・すり替えられないこと)は、
test_kiro_boundary_bin_requirements_check.py が本物を起動して確かめる。
"""

import json
from pathlib import Path

import pytest
from kiro_spec import files, requirements_check

FEATURE = "demo"

UNMARKED = """# Requirements Document

## Requirements

### Requirement 1: 一覧

#### Acceptance Criteria

1. The 一覧 shall 名前を出す。
"""


def project(root: Path) -> Path:
    folder = root / ".kiro" / "specs" / FEATURE
    files.make_dir(folder)
    files.write_text_atomic(folder / "requirements.md", UNMARKED)
    data = {"feature_name": FEATURE, "requirement_sources": True}
    files.write_text_atomic(folder / "spec.json", json.dumps(data, indent=2))
    return root


def hook_input(file_path: str, tool_name: str) -> str:
    """フックの台本が受け取り、そのまま渡す入力(PostToolUse の JSON)。"""
    tool_input: dict[str, object] = {"file_path": file_path}
    if tool_name == "Write":
        tool_input["content"] = "…"
    else:
        tool_input.update(old_string="a", new_string="b")
    payload = {
        "hook_event_name": "PostToolUse",
        "cwd": "/home/node/workspace/project",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": {"filePath": file_path},
    }
    return json.dumps(payload, ensure_ascii=False)


def test_command_checks_the_current_directory(mem_dir: Path, monkeypatch, capsys):
    files.FILES.chdir(project(mem_dir / "p"))
    assert requirements_check.main([FEATURE]) == 1
    assert "受け入れ条件 1.1 に出どころの印がありません" in capsys.readouterr().out


@pytest.mark.parametrize("tool_name", ["Write", "Edit", "MultiEdit"])
def test_hook_reports_problems_to_the_writer(tool_name: str, mem_dir: Path):
    root = project(mem_dir / "p")
    written = str(root / ".kiro" / "specs" / FEATURE / "requirements.md")
    result = requirements_check.run_hook(
        hook_input(written, tool_name), {"CLAUDE_PROJECT_DIR": str(root)}
    )
    assert result.code == 2
    assert "受け入れ条件 1.1 に出どころの印がありません" in result.stderr
    assert "「やらないこと」" in result.stderr
