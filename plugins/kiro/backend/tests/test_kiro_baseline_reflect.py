"""反映の決まり(spec-baseline の要件 2.3〜2.5)を、反映の道具の入口 `kiro-baseline apply` から
確かめる。

モデルは lean/Models/BaselineReflect。断る理由は、始まったときの回数の違い、2 度触り、無い番号の
この順に確かめる。始まったときの回数は、読んで進めた記録(spec.json の baseline_acknowledged)で
与える(git は読まない)。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from baseline_project import Project, requirements
from kiro_spec import baseline, files


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    """正の要件 R-1・R-3・R-4(次の番号 5、回数 2)を持つプロジェクト。"""
    p = Project(mem_dir / "project", monkeypatch)
    files.FILES.chdir(p.root)
    p.baseline("f", [(1, "a"), (3, "c"), (4, "d")], revision=2, next_id=5)
    p.commit("rev 2")
    return p


def apply(project: Project, capsys, text: str, *, base: int = 2) -> tuple[int, str]:
    project.spec("s", text, baseline_acknowledged={"f": base})
    code = baseline.main(["apply", "s"])
    return code, capsys.readouterr().err


def test_replace_remove_and_add(project: Project, capsys) -> None:
    text = requirements(("f R-3", "C"), ("f new", "x"), ("f new", "y"), removals=["f R-1: 不要"])
    code, err = apply(project, capsys, text)
    assert (code, err) == (0, "")
    after = baseline.load_feature(project.root, "f")
    assert after is not None
    assert (after.revision, after.next_id) == (3, 7)
    assert [(e.id, e.body.split("\n")[0]) for e in after.entries] == [
        (3, "C"),
        (4, "d"),
        (5, "x"),
        (6, "y"),
    ]


def test_stale_is_checked_first(project: Project, capsys) -> None:
    code, err = apply(project, capsys, requirements(("f R-9", "z"), ("f R-9", "z")), base=1)
    assert code == 1
    assert "今の回数 2" in err
    assert "2 度触って" not in err and "R-9 は正の要件にありません" not in err
    assert project.changed() == [".kiro/specs/s/requirements.md", ".kiro/specs/s/spec.json"]


def test_duplicate_before_unknown(project: Project, capsys) -> None:
    text = requirements(("f R-9", "z"), removals=["f R-3: 一", "f R-3: 二"])
    code, err = apply(project, capsys, text)
    assert code == 1
    assert "R-3 を 2 度触っています" in err
    assert "R-9 は正の要件にありません" not in err


def test_duplicate_between_replace_and_remove(project: Project, capsys) -> None:
    code, err = apply(project, capsys, requirements(("f R-4", "D"), removals=["f R-4: 不要"]))
    assert code == 1
    assert "R-4 を 2 度触っています" in err


def test_unknown_is_first_untouchable_id_in_touch_order(project: Project, capsys) -> None:
    """書き換え(文書の順)のあとに消す物を見る。最初に見つかった無い番号だけを出す。"""
    text = requirements(("f R-1", "A"), ("f R-8", "z"), removals=["f R-2: 無い"])
    code, err = apply(project, capsys, text)
    assert code == 1
    assert "R-8 は正の要件にありません" in err
    assert "R-2" not in err


def test_empty_baseline_takes_additions(mem_dir: Path, monkeypatch, capsys) -> None:
    """正の書類の無い機能は、空の正の要件(回数 0、次の番号 1)から足す。まとめの書類が空でもよい。"""
    project = Project(mem_dir / "project", monkeypatch)
    files.FILES.chdir(project.root)
    project.spec("s", requirements(("g new", "s1"), ("g new", "s2")))
    project.write(".kiro/specs/s/baseline-seed/g.md", "")
    assert baseline.main(["apply", "s"]) == 0
    after = baseline.load_feature(project.root, "g")
    assert after is not None
    assert (after.revision, after.next_id) == (1, 3)
    assert [(e.id, e.body.split("\n")[0]) for e in after.entries] == [(1, "s1"), (2, "s2")]
