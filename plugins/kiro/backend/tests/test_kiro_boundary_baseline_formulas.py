"""反映の道具の式の写しの道具の口(`baseline.check_formulas`)を、本物のプロセスで動かす。

ふだんの試験(test_kiro_baseline.py)は、この口を決まった結果を返す偽物にする。ここでは、
- 口が `lean/formulas check <設計書>` をプロジェクトの場所で起動し、終了コードと出力を返すこと
- このリポジトリの本物の lean/formulas で、モデルと同じ写しは通り、食い違う写しは落ちること
を、検査の入口(`baseline.main(["check", ...])`)から確かめる。
"""

import subprocess
from pathlib import Path

import pytest
from kiro_spec import baseline
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    render_baseline_json,
    render_requirements,
)

pytestmark = pytest.mark.boundary

FRAME = "<!-- lean-formulas:begin model=BaselineReflect -->\n<!-- lean-formulas:end -->\n"
REPO_LEAN = Path(__file__).resolve().parents[5] / "lean"
DESIGN = ".kiro/baseline/a/design.md"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    b = FeatureBaseline("a", 1, 2, (Entry(1, "x"),), (ChangeRecord(1, "first", (), (1,), (), ()),))
    folder = root / ".kiro/baseline/a"
    folder.mkdir(parents=True)
    (folder / "requirements.md").write_text(render_requirements(b), "utf-8")
    (folder / "baseline.json").write_text(render_baseline_json(b), "utf-8")
    (folder / "design.md").write_text("# a\n\n## Lean Model\n\n" + FRAME, "utf-8")
    monkeypatch.chdir(root)
    return root


def check(capsys) -> tuple[int, str]:
    code = baseline.main(["check", "a"])
    return code, capsys.readouterr().err


def test_port_starts_the_tool_with_check_and_the_design(project: Path, capsys) -> None:
    marker = project / "formulas-called"
    script = project / "lean/formulas"
    script.parent.mkdir()
    script.write_text(
        f'#!/usr/bin/env bash\necho "$PWD $@" >> "{marker}"\n'
        'echo "違う: keeps_untouched"\nexit 1\n',
        "utf-8",
    )
    script.chmod(0o755)
    code, err = check(capsys)
    assert code == 1
    assert "終了コード 1" in err and "keeps_untouched" in err
    assert marker.read_text("utf-8").strip() == f"{project} check {DESIGN}"


def test_real_formulas_pass_the_synced_copy_and_fail_a_different_one(project: Path, capsys):
    (project / "lean").symlink_to(REPO_LEAN)
    synced = subprocess.run(
        [str(project / "lean/formulas"), "sync", DESIGN],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert synced.returncode == 0, synced.stderr
    assert check(capsys)[0] == 0
    text = (project / DESIGN).read_text("utf-8")
    (project / DESIGN).write_text(
        text.replace("反映は、差分が触らない", "反映は、差分が触る", 1), "utf-8"
    )
    code, err = check(capsys)
    assert code == 1
    assert "keeps_untouched" in err
