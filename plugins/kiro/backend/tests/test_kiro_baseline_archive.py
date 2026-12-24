"""アーカイブの記録を書く `kiro-baseline archive` のテスト(kiro-orchestration の要件 7.2)。"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from baseline_project import Project, requirements
from kiro_spec import baseline, files

COMPLETE = "implementation-complete"
SPEC_JSON = ".kiro/specs/s/spec.json"
TEXT = requirements(("f new", "x"), ("g new", "y"))


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    p = Project(mem_dir / "project", monkeypatch)
    files.FILES.chdir(p.root)
    return p


def archive(spec: str = "s") -> int:
    return baseline.main(["archive", spec])


def test_a_reflected_complete_spec_is_archived(project: Project, capsys) -> None:
    project.spec("s", TEXT, phase=COMPLETE, baseline_reflected={"f": 1, "g": 3}, title="題")
    before = project.spec_json("s")
    assert archive() == 0
    after = project.spec_json("s")
    archived_at = after.pop("archived_at")
    assert datetime.fromisoformat(archived_at).utcoffset() == timedelta(0)
    assert archived_at in capsys.readouterr().out
    assert after == before


def test_archiving_again_changes_nothing(project: Project, capsys) -> None:
    project.spec("s", TEXT, phase=COMPLETE, archived_at="2026-12-01T00:00:00+00:00")
    before = project.read(SPEC_JSON)
    assert archive() == 0
    assert "2026-12-01T00:00:00+00:00" in capsys.readouterr().out
    assert project.read(SPEC_JSON) == before


def test_a_spec_archived_before_it_was_reflected_can_still_be_reflected(project: Project) -> None:
    # 利用者は、取り込みの前でも画面からアーカイブできる(spec-side-menu の 8.1)
    archived_at = "2026-12-01T00:00:00+00:00"
    project.write_baseline(project.baseline("f", [(1, "前からの要件")]))
    start = project.commit("始まり")
    text = requirements(("f new", "足した要件"))
    project.spec("s", text, start=start, phase=COMPLETE, archived_at=archived_at)
    assert baseline.main(["apply", "s"]) == 0
    assert "足した要件" in project.read(".kiro/baseline/f/requirements.md")
    reflected = project.read(SPEC_JSON)
    assert "baseline_reflected" in project.spec_json("s")
    assert project.spec_json("s")["archived_at"] == archived_at
    assert archive() == 0
    assert project.read(SPEC_JSON) == reflected


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ({"phase": "tasks-generated", "baseline_reflected": {"f": 1, "g": 1}}, "implementation-"),
        ({"baseline_reflected": {"f": 1, "g": 1}}, "implementation-complete"),
        ({"phase": COMPLETE, "baseline_reflected": {"f": 1}}, ": g"),
        ({"phase": COMPLETE}, ": f, g"),
    ],
)
def test_an_unfinished_spec_is_refused(project: Project, capsys, extra, reason) -> None:
    project.spec("s", TEXT, **extra)
    before = project.read(SPEC_JSON)
    assert archive() == 1
    assert reason in capsys.readouterr().err
    assert project.read(SPEC_JSON) == before


def test_a_complete_spec_that_takes_no_part_in_the_baseline_is_archived(project: Project) -> None:
    project.spec("s", TEXT, phase=COMPLETE, baseline=False)
    assert archive() == 0
    assert "archived_at" in project.spec_json("s")


def test_a_spec_that_cannot_be_read_is_reported(project: Project, capsys) -> None:
    assert archive("none") == 2
    project.write(SPEC_JSON, "{")
    assert archive() == 2
    project.spec("s", TEXT, phase=COMPLETE)
    files.remove(project.root / ".kiro/specs/s/requirements.md")
    assert archive() == 2
    assert "requirements.md" in capsys.readouterr().err
