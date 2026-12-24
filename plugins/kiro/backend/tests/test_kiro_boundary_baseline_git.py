"""反映の道具の git の口(`baseline.git`)を、本物の git で動かす。

ふだんの試験は、この口を baseline_project.FakeBaselineGit にする。ここでは、偽物が答える 2 つの形
(`cat-file -e <コミット>^{commit}` と `show <コミット>:./<パス>`)に本物も同じく答え、入口
(`baseline.main`)が始まりのコミットの記録から回数を読むことを確かめる。
"""

import json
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

RECORD = ".kiro/baseline/f/baseline.json"


def real_git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True, timeout=30
    )
    return done.stdout.strip()


def commit_record(root: Path, revision: int) -> str:
    """回数 revision の記録を書いてコミットし、そのコミットを返す。"""
    changes = tuple(ChangeRecord(r + 1, f"spec-{r + 1}", (), (), (), ()) for r in range(revision))
    b = FeatureBaseline("f", revision, 2, (Entry(1, "a"),), changes)
    (root / RECORD).parent.mkdir(parents=True, exist_ok=True)
    (root / RECORD).write_text(render_baseline_json(b), "utf-8")
    real_git(root, "add", "-A")
    real_git(root, "commit", "-q", "-m", f"rev {revision}")
    return real_git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    real_git(root, "init", "-q", "-b", "main")
    real_git(root, "config", "user.email", "t@example.com")
    real_git(root, "config", "user.name", "t")
    (root / "README.md").write_text("r\n", "utf-8")
    real_git(root, "add", "-A")
    real_git(root, "commit", "-q", "-m", "init")
    return root


def test_git_answers_the_two_shapes_like_the_fake(repo: Path) -> None:
    start = commit_record(repo, 1)
    found = baseline.git(repo, "cat-file", "-e", f"{start}^{{commit}}")
    assert (found.returncode, found.stdout) == (0, "")
    assert baseline.git(repo, "cat-file", "-e", f"{'0' * 40}^{{commit}}").returncode != 0
    shown = baseline.git(repo, "show", f"{start}:./{RECORD}")
    assert shown.returncode == 0
    assert json.loads(shown.stdout)["revision"] == 1
    assert baseline.git(repo, "show", f"{start}:./.kiro/baseline/g/baseline.json").returncode != 0


def test_plan_reads_the_start_revision_from_the_start_commit(repo: Path, monkeypatch, capsys):
    start = commit_record(repo, 1)
    commit_record(repo, 2)
    spec = repo / ".kiro/specs/s"
    spec.mkdir(parents=True)
    (spec / "spec.json").write_text(
        json.dumps({"feature_name": "s", "baseline": True, "baseline_start": start}), "utf-8"
    )
    (spec / "requirements.md").write_text(
        "## Requirements\n\n### Requirement 1: 書き換え\n_Baseline: f R-1_\n", "utf-8"
    )
    # 今の正の要件(回数 2)の文書も置く(記録だけでは読めない)
    changes = tuple(ChangeRecord(r + 1, f"spec-{r + 1}", (), (), (), ()) for r in range(2))
    current = FeatureBaseline("f", 2, 2, (Entry(1, "a"),), changes)
    (repo / ".kiro/baseline/f/requirements.md").write_text(render_requirements(current), "utf-8")
    monkeypatch.chdir(repo)
    assert baseline.main(["plan", "s"]) == 1
    err = capsys.readouterr().err
    assert "始まったときの回数 1" in err and "今の回数 2" in err


def test_plan_says_why_git_could_not_be_started(repo: Path, tmp_path, monkeypatch, capsys):
    start = real_git(repo, "rev-parse", "HEAD")
    spec = repo / ".kiro/specs/s"
    spec.mkdir(parents=True)
    (spec / "spec.json").write_text(
        json.dumps({"feature_name": "s", "baseline": True, "baseline_start": start}), "utf-8"
    )
    (spec / "requirements.md").write_text(
        "## Requirements\n\n### Requirement 1: 足す\n_Baseline: f new_\n", "utf-8"
    )
    without_git = tmp_path / "bin"
    without_git.mkdir()
    monkeypatch.setenv("PATH", str(without_git))
    monkeypatch.chdir(repo)
    assert baseline.main(["plan", "s"]) == 2
    assert capsys.readouterr() == (
        "",
        "git を動かせません: [Errno 2] No such file or directory: 'git'\n",
    )
