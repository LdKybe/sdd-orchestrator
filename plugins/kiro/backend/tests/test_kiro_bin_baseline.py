"""反映の道具のコマンド(プラグインの bin/kiro-baseline)が呼ぶ入口 `baseline.main` のテスト
(spec-baseline の要件 2.2)。

- 計画・反映・検査が、カレントディレクトリのプロジェクトに対して続けて動く
- 終了コード(2 = 読めない、1 = 断った)をそのまま返す

台本そのもの(カレントディレクトリを変えずにバックエンドの Python で動かす、プロジェクトの中の
同じ名前のモジュールにすり替えられない)は、test_kiro_boundary_bin_baseline.py が本物を起動して
確かめる。
"""

from pathlib import Path

import pytest
from baseline_project import Project, requirements
from kiro_spec import baseline, files


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    p = Project(mem_dir / "project", monkeypatch)
    files.FILES.chdir(p.root)
    p.baseline("f", [(1, "a"), (2, "b")])
    p.commit("rev 1")
    p.spec("s", requirements(("f new", "足す"), ("f R-2", "書き換え")))
    p.commit("spec")
    return p


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = baseline.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_plan_apply_check_run_from_the_entry(project: Project, capsys) -> None:
    code, out, err = run(capsys, "plan", "s")
    assert code == 0, err
    assert "足す 1" in out
    code, _, err = run(capsys, "apply", "s")
    assert code == 0, err
    assert project.spec_json("s")["baseline_reflected"] == {"f": 2}
    code, out, err = run(capsys, "check")
    assert code == 0, err
    assert "f: 誤りはありません" in out


def test_exit_codes_pass_through(project: Project, capsys) -> None:
    project.spec("bad", "## Requirements\n\n### Requirement 1: a\n_Baseline: f nope_\n")
    assert run(capsys, "plan", "bad")[0] == 2
    project.spec("dup", requirements(("f R-1", "x"), ("f R-1", "y")))
    assert run(capsys, "apply", "dup")[0] == 1
