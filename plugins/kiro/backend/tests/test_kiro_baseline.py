"""反映の道具 kiro-baseline のコマンド(spec-baseline の要件 1.1, 1.3〜1.5, 2.1〜2.5, 3.1, 5.2)。

一時のプロジェクトに正の書類とスペックを書き、カレントディレクトリをそこにして
コマンドの入口(`baseline.main`)を動かす(利用者の操作と同じ道)。git の口と式の写しの道具の口は
偽物にする(本物は test_kiro_boundary_baseline_git.py・test_kiro_boundary_baseline_formulas.py)。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from baseline_project import Project, requirements
from kiro_spec import baseline, files


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    p = Project(mem_dir / "project", monkeypatch)
    files.FILES.chdir(p.root)
    return p


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = baseline.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


# --- plan(3.1) -------------------------------------------------------------------------------


def test_plan_non_target_spec_is_skipped(project: Project, capsys) -> None:
    project.write(".kiro/specs/old/spec.json", '{"feature_name": "old"}')
    project.write(".kiro/specs/old/requirements.md", "# r\n")
    code, out, _ = run(capsys, "plan", "old")
    assert code == 0
    assert "対象外" in out
    assert project.changed() == [".kiro/specs/old/requirements.md", ".kiro/specs/old/spec.json"]


def test_plan_shows_diff_and_revisions(project: Project, capsys) -> None:
    project.baseline("agent-roles", [(1, "a"), (2, "b"), (3, "c")])
    project.commit("baseline")
    project.spec(
        "s",
        requirements(
            ("agent-roles new", "足す"),
            ("agent-roles R-2", "書き換え"),
            removals=["agent-roles R-3: いらない"],
        ),
    )
    before = project.changed()
    code, out, err = run(capsys, "plan", "s")
    assert (code, err) == (0, "")
    assert "agent-roles" in out
    assert "足す 1" in out
    assert "書き換える R-2" in out
    assert "消す R-3" in out
    assert "始まったときの回数 1" in out and "今の回数 1" in out
    assert project.changed() == before  # 何も書かない


def test_plan_reads_start_revision_from_start_commit(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    start = project.commit("rev 1")
    project.baseline("f", [(1, "a")], revision=2, specs=["first", "other-spec"])
    project.commit("rev 2 by other-spec")
    project.spec("s", requirements(("f R-1", "書き換え")), start=start)
    code, _, err = run(capsys, "plan", "s")
    assert code == 1
    assert "f" in err and "始まったときの回数 1" in err and "今の回数 2" in err
    assert "other-spec" in err


def test_plan_start_commit_without_record_means_zero(project: Project, capsys) -> None:
    start = project.head()
    project.baseline("f", [(1, "a")])
    project.commit("rev 1 after start")
    project.spec("s", requirements(("f new", "足す")), start=start)
    code, _, err = run(capsys, "plan", "s")
    assert code == 1
    assert "始まったときの回数 0" in err and "今の回数 1" in err


def test_plan_acknowledged_takes_priority(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    start = project.commit("rev 1")
    project.baseline("f", [(1, "a")], revision=2)
    project.commit("rev 2")
    project.spec(
        "s", requirements(("f R-1", "書き換え")), start=start, baseline_acknowledged={"f": 2}
    )
    code, out, err = run(capsys, "plan", "s")
    assert (code, err) == (0, "")
    assert "始まったときの回数 2" in out


def test_plan_unreadable_start_commit_is_2(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")), start="0" * 40)
    code, _, err = run(capsys, "plan", "s")
    assert code == 2
    assert "0" * 40 in err


@pytest.mark.parametrize(
    ("start", "acknowledged", "place"),
    [
        (3, None, "baseline_start"),
        ("0" * 40, None, "baseline_start"),
        ("0" * 40, {"f": "2"}, "baseline_acknowledged.f"),
    ],
)
def test_plan_names_the_file_of_a_broken_record(
    project: Project, capsys, start, acknowledged, place
) -> None:
    more = {} if acknowledged is None else {"baseline_acknowledged": acknowledged}
    project.spec("s", requirements(("f new", "足す")), start=start, **more)
    code, _, err = run(capsys, "plan", "s")
    assert code == 2
    assert f".kiro/specs/s/spec.json の {place}" in err


def test_plan_lists_features_needing_seed(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    code, out, _ = run(capsys, "plan", "s")
    assert code == 0
    assert "まとめ" in out and ".kiro/specs/s/baseline-seed/f.md" in out


def test_plan_with_seed_does_not_ask_for_it(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    project.write(
        ".kiro/specs/s/baseline-seed/f.md", "### Requirement 1: 前\n_From: old 要件 1_\n本文\n"
    )
    code, out, _ = run(capsys, "plan", "s")
    assert code == 0
    assert "baseline-seed/f.md" not in out
    assert "足す 2" in out  # まとめの 1 つとこのスペックの 1 つ


def test_plan_duplicate_is_1(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f R-1", "x"), ("f R-1", "y")))
    code, _, err = run(capsys, "plan", "s")
    assert code == 1
    assert "R-1" in err and "要件 1" in err and "要件 2" in err


def test_plan_unknown_is_1(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f R-7", "x")))
    code, _, err = run(capsys, "plan", "s")
    assert code == 1
    assert "R-7" in err


def test_plan_broken_marks_is_2(project: Project, capsys) -> None:
    project.spec("s", "## Requirements\n\n### Requirement 1: a\n_Baseline: f nope_\n")
    code, _, err = run(capsys, "plan", "s")
    assert code == 2
    assert ".kiro/specs/s/requirements.md" in err


def test_plan_broken_seed_is_2_with_its_place(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    project.write(".kiro/specs/s/baseline-seed/f.md", "### Requirement 1: 前\n本文\n")
    code, _, err = run(capsys, "plan", "s")
    assert code == 2
    assert ".kiro/specs/s/baseline-seed/f.md: 1 行" in err


def test_plan_missing_spec_is_2(project: Project, capsys) -> None:
    code, _, err = run(capsys, "plan", "nothing")
    assert code == 2
    assert "nothing" in err


# --- apply(3.2) ------------------------------------------------------------------------------


def _blocks(project: Project, feature: str) -> list[str]:
    """正の要件の文書の `## R-` の塊の文字(見出しから次の見出しの前まで)。"""
    text = project.read(f".kiro/baseline/{feature}/requirements.md")
    parts = text.split("\n## ")
    return ["## " + p for p in parts[1:] if p.startswith("R-")]


def test_apply_adds_replaces_removes_and_keeps_untouched(project: Project, capsys) -> None:
    project.baseline("f", [(1, "一\n_From: old 要件 1_\n本文 1"), (2, "二\n本文 2"), (3, "三")])
    project.commit("rev 1")
    before = _blocks(project, "f")
    project.spec(
        "s",
        requirements(("f new", "足す"), ("f R-2", "書き換え"), removals=["f R-3: いらない"]),
    )
    code, out, err = run(capsys, "apply", "s")
    assert (code, err) == (0, "")
    b = baseline.load_feature(project.root, "f")
    assert b is not None
    assert [e.id for e in b.entries] == [1, 2, 4]
    assert b.entries[1].body.startswith("書き換え\n_From: s 要件 2_\n")
    assert b.entries[2].body.startswith("足す\n_From: s 要件 1_\n")
    assert (b.revision, b.next_id) == (2, 5)
    # 触らない塊は 1 文字も変わらない
    assert _blocks(project, "f")[0] == before[0]
    last = b.changes[-1]
    assert (last.revision, last.spec, last.added, last.replaced, last.removed) == (
        2,
        "s",
        (4,),
        (2,),
        (3,),
    )
    assert project.spec_json("s")["baseline_reflected"] == {"f": 2}
    text = project.read(".kiro/baseline/f/requirements.md")
    assert "| 2 | s | R-4 | R-2 | R-3 |" in text
    assert "f@2" in out


def test_apply_stale_refuses_and_writes_nothing(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    start = project.commit("rev 1")
    project.baseline("f", [(1, "a")], revision=2, specs=["first", "between"])
    project.spec("s", requirements(("f R-1", "書き換え")), start=start)
    project.commit("rev 2 and spec")
    code, _, err = run(capsys, "apply", "s")
    assert code == 1
    assert "始まったときの回数 1" in err and "今の回数 2" in err and "between" in err
    assert project.changed() == []


def test_apply_with_acknowledged_passes(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    start = project.commit("rev 1")
    project.baseline("f", [(1, "a")], revision=2)
    project.spec(
        "s", requirements(("f R-1", "書き換え")), start=start, baseline_acknowledged={"f": 2}
    )
    project.commit("rev 2 and spec")
    code, _, err = run(capsys, "apply", "s")
    assert (code, err) == (0, "")
    assert project.spec_json("s")["baseline_reflected"] == {"f": 3}


def test_apply_refusal_in_one_feature_writes_neither(project: Project, capsys) -> None:
    project.baseline("a-feature", [(1, "a")])
    project.baseline("z-feature", [(1, "z")])
    project.commit("baselines")
    project.spec("s", requirements(("a-feature new", "足す"), ("z-feature R-9", "無い")))
    project.commit("start")
    code, _, err = run(capsys, "apply", "s")
    assert code == 1
    assert "z-feature" in err and "R-9" in err
    assert "s: 反映を断りました" in err
    assert project.changed() == []


def test_apply_without_seed_is_2_with_path(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    project.commit("start")
    code, _, err = run(capsys, "apply", "s")
    assert code == 2
    assert ".kiro/specs/s/baseline-seed/f.md" in err
    assert project.changed() == []


def test_apply_seed_then_new(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    project.write(
        ".kiro/specs/s/baseline-seed/f.md",
        "### Requirement 1: 前の 1\n_From: old-a 要件 1_\n本文\n\n"
        "### Requirement 2: 前の 2\n_From: old-b 要件 4_\n本文\n",
    )
    project.commit("start")
    code, _, err = run(capsys, "apply", "s")
    assert (code, err) == (0, "")
    b = baseline.load_feature(project.root, "f")
    assert b is not None
    assert [(e.id, e.body.split("\n")[0]) for e in b.entries] == [
        (1, "前の 1"),
        (2, "前の 2"),
        (3, "足す"),
    ]
    assert b.changes[0].seeded_from == ("old-a", "old-b")
    assert b.changes[0].added == (1, 2, 3)
    assert files.exists(project.root / ".kiro/baseline/f/design.md") is False  # 設計書は手順で書く


def test_apply_again_does_nothing(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f new", "足す")))
    project.commit("start")
    assert run(capsys, "apply", "s")[0] == 0
    project.commit("reflected")
    code, out, _ = run(capsys, "apply", "s")
    assert code == 0
    assert "反映済み" in out and '{"f": 2}' in out
    assert project.changed() == []


def test_apply_reports_every_reflected_feature(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.baseline("g", [(1, "a")], revision=2)
    project.commit("baselines")
    project.spec("s", requirements(("f new", "足す"), ("g new", "足す")))
    assert run(capsys, "apply", "s") == (0, "s: 反映しました: f@2, g@3\n", "")
    project.spec("none", "# Requirements Document\n\n## Requirements\n")
    assert run(capsys, "apply", "none") == (0, "none: 反映しました: なし\n", "")


def test_apply_non_target_is_skipped(project: Project, capsys) -> None:
    project.write(".kiro/specs/old/spec.json", '{"feature_name": "old"}')
    project.commit("old")
    code, out, _ = run(capsys, "apply", "old")
    assert code == 0 and "対象外" in out
    assert project.changed() == []


def test_apply_keeps_other_spec_json_keys(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f new", "足す")), phase="implementation-complete")
    project.commit("start")
    assert run(capsys, "apply", "s")[0] == 0
    data = project.spec_json("s")
    assert data["phase"] == "implementation-complete"
    assert data["baseline"] is True


def test_apply_writes_spec_json_as_people_read_it(project: Project, capsys) -> None:
    project.write(".kiro/specs/s/requirements.md", "# Requirements Document\n\n## Requirements\n")
    project.write(".kiro/specs/s/spec.json", '{"feature_name": "題", "baseline": true}')
    assert run(capsys, "apply", "s")[0] == 0
    assert project.read(".kiro/specs/s/spec.json") == (
        '{\n  "feature_name": "題",\n  "baseline": true,\n  "baseline_reflected": {}\n}\n'
    )


@pytest.mark.parametrize(
    ("argv", "told"),
    [
        (["--help"], "正の書類を検査する"),
        (["check", "--help"], "終了コード: 0 = 誤りなし、1 = 誤りがある、2 = 読めない。"),
    ],
)
def test_help_tells_what_the_command_does(argv, told, capsys) -> None:
    with pytest.raises(SystemExit) as stopped:
        baseline.main(argv)
    assert stopped.value.code == 0
    assert told in capsys.readouterr().out


def test_the_command_reads_its_own_arguments(project: Project, capsys, monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["kiro-baseline", "plan", "nothing"])
    assert baseline.main() == 2
    assert "nothing" in capsys.readouterr().err
    monkeypatch.setattr("sys.argv", ["kiro-baseline"])
    with pytest.raises(SystemExit) as stopped:
        baseline.main()
    assert stopped.value.code == 2


# --- check(3.3) ------------------------------------------------------------------------------

FRAME = "<!-- lean-formulas:begin model=BaselineReflect -->\n<!-- lean-formulas:end -->\n"


class FakeFormulas:
    """式の写しの道具の口(`baseline.check_formulas`)の偽物。呼ばれた設計書を残し、決めた終了コードで
    終わる。食い違うときは、本物と同じく違う式の名前を出す。"""

    def __init__(self, code: int) -> None:
        self.code = code
        self.calls: list[str] = []

    def __call__(self, project: Path, design: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(design)
        out = "違う: keeps_untouched\n" if self.code else ""
        return subprocess.CompletedProcess(["lean/formulas", "check", design], self.code, out, "")


def fake_formulas(project: Project, monkeypatch: pytest.MonkeyPatch, code: int) -> FakeFormulas:
    """プロジェクトに道具のファイルを置き(有る無しは道具が見る)、起動の口を偽物にする。"""
    project.write("lean/formulas", "#!/usr/bin/env bash\n")
    fake = FakeFormulas(code)
    monkeypatch.setattr(baseline, "check_formulas", fake)
    return fake


def test_check_all_features_pass(project: Project, capsys) -> None:
    project.baseline("a", [(1, "x")])
    project.baseline("b", [(1, "y"), (2, "z")])
    code, out, err = run(capsys, "check")
    assert (code, err) == (0, "")
    assert "a" in out and "b" in out


def test_check_no_baseline_is_0(project: Project, capsys) -> None:
    code, out, _ = run(capsys, "check")
    assert code == 0
    assert "正の書類" in out


@pytest.mark.parametrize("missing", ["requirements.md", "baseline.json", "design.md"])
def test_check_missing_file_fails(project: Project, capsys, missing: str) -> None:
    project.baseline("a", [(1, "x")])
    files.remove(project.root / ".kiro/baseline/a" / missing)
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert missing in err


def test_check_unknown_feature_fails(project: Project, capsys) -> None:
    code, _, err = run(capsys, "check", "nothing")
    assert code == 1
    assert "nothing" in err


def test_check_design_without_title_fails(project: Project, capsys) -> None:
    project.baseline("a", [(1, "x")], design="概要だけ\n")
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert "design.md" in err and "1 行目" in err


def test_check_inconsistent_record_fails(project: Project, capsys) -> None:
    project.baseline("a", [(1, "x"), (5, "y")], next_id=3)
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert "R-5" in err


def test_check_broken_document_is_2(project: Project, capsys) -> None:
    project.baseline("a", [(1, "x")])
    project.write(".kiro/baseline/a/requirements.md", "# a\n\n## R-x: 壊れた\n")
    code, _, err = run(capsys, "check", "a")
    assert code == 2
    assert "requirements.md" in err


def test_check_without_frame_does_not_call_formulas(project: Project, capsys, monkeypatch) -> None:
    formulas = fake_formulas(project, monkeypatch, 1)
    project.baseline("a", [(1, "x")])
    assert run(capsys, "check", "a")[0] == 0
    assert formulas.calls == []


def test_check_frame_same_passes(project: Project, capsys, monkeypatch) -> None:
    formulas = fake_formulas(project, monkeypatch, 0)
    project.baseline("a", [(1, "x")], design="# a\n\n## Lean Model\n" + FRAME)
    assert run(capsys, "check", "a")[0] == 0
    assert formulas.calls == [".kiro/baseline/a/design.md"]


def test_check_frame_different_fails_with_tool_output(
    project: Project, capsys, monkeypatch
) -> None:
    fake_formulas(project, monkeypatch, 1)
    project.baseline("a", [(1, "x")], design="# a\n\n## Lean Model\n" + FRAME)
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert "終了コード 1" in err and "keeps_untouched" in err


def test_check_frame_tool_that_cannot_start_fails(project: Project, capsys, monkeypatch) -> None:
    """道具のファイルはあっても起動できない(OSError)ときは、落ちた理由を誤りとして出す。"""
    project.write("lean/formulas", "")

    def cannot_start(project: Path, design: str) -> subprocess.CompletedProcess[str]:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(baseline, "check_formulas", cannot_start)
    project.baseline("a", [(1, "x")], design="# a\n\n## Lean Model\n" + FRAME)
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert "lean/formulas を動かせません" in err


def test_check_frame_without_tool_fails(project: Project, capsys) -> None:
    project.baseline("a", [(1, "x")], design="# a\n\n## Lean Model\n" + FRAME)
    code, _, err = run(capsys, "check", "a")
    assert code == 1
    assert "lean/formulas" in err


def test_check_unreadable_feature_name_is_not_opened(project: Project, capsys) -> None:
    """機能の名前の形でない引数は、フォルダがあっても開かない。無い機能は、理由だけを出す。"""
    project.baseline("Upper", [(1, "x")])
    assert run(capsys, "check", "Upper", "nothing") == (
        1,
        "",
        "Upper: 正の書類に誤りがあります。\n"
        ".kiro/baseline/Upper: 正の書類のフォルダがありません\n"
        "nothing: 正の書類に誤りがあります。\n"
        ".kiro/baseline/nothing: 正の書類のフォルダがありません\n",
    )


def test_check_goes_on_after_a_broken_feature(project: Project, capsys) -> None:
    """誤りのある機能のあとも残りを検査し、終了コードは 1 のまま。"""
    project.baseline("a", [(1, "x"), (3, "y")], next_id=3, design="# \n\n本文\n")
    project.baseline("b", [(1, "x")])
    assert run(capsys, "check") == (
        1,
        "b: 誤りはありません。\n",
        "a: 正の書類に誤りがあります。\n"
        ".kiro/baseline/a: R-3 が next_id (3) より小さくありません\n"
        ".kiro/baseline/a/design.md: 1 行目を `# <題>` にしてください\n",
    )


def test_check_reports_name_and_count_mismatch_of_the_record(
    project: Project, capsys, monkeypatch
) -> None:
    """記録の回数の違いと、式の写しの食い違い(道具の標準出力と標準エラーの両方)を続けて出す。"""
    project.baseline("a", [(1, "x")], design="# a\n\n" + FRAME)
    record = project.read(".kiro/baseline/a/baseline.json")
    changed = record.replace('"revision": 1,\n  "next_id"', '"revision": 4,\n  "next_id"')
    assert changed != record
    project.write(".kiro/baseline/a/baseline.json", changed)
    project.write("lean/formulas", "")

    def differs(project: Path, design: str) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess([], 3, "違う: f\n", "詳しくは log\n")

    monkeypatch.setattr(baseline, "check_formulas", differs)
    assert run(capsys, "check", "a") == (
        1,
        "",
        "a: 正の書類に誤りがあります。\n"
        ".kiro/baseline/a: revision (4) が changes の数 (1) と違います\n"
        ".kiro/baseline/a/design.md: lean/formulas check が終了コード 3 で落ちました:\n"
        "違う: f\n詳しくは log\n",
    )


# --- 読めないときの文(終了コード 2) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("rel", "text", "message"),
    [
        (
            ".kiro/baseline/f/requirements.md",
            "## 何か\n",
            ".kiro/baseline/f/requirements.md: 1 行: 正の要件の見出しは `## R-<番号>: <題>` の形に"
            "してください: ## 何か",
        ),
        (
            ".kiro/baseline/f/baseline.json",
            "[]",
            ".kiro/baseline/f/baseline.json: オブジェクトにしてください",
        ),
        (
            ".kiro/specs/s/spec.json",
            "{",
            ".kiro/specs/s/spec.json が JSON として読めません: Expecting property name enclosed in "
            "double quotes: line 1 column 2 (char 1)",
        ),
        (
            ".kiro/specs/s/spec.json",
            "[]",
            ".kiro/specs/s/spec.json はオブジェクトにしてください",
        ),
        (
            ".kiro/specs/s/requirements.md",
            "## Requirements\n\n### Requirement 1: a\n",
            ".kiro/specs/s/requirements.md: 3 行: 要件 1 に `_Baseline:` の印がありません",
        ),
    ],
    ids=["baseline-requirements", "record", "spec-json", "spec-json-list", "spec-marks"],
)
def test_broken_file_is_reported_with_its_path(
    project: Project, capsys, rel: str, text: str, message: str
) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f new", "足す")))
    project.write(rel, text)
    assert run(capsys, "plan", "s") == (2, "", message + "\n")


def test_broken_seed_is_reported_with_its_path(project: Project, capsys) -> None:
    project.spec("s", requirements(("f new", "足す")))
    project.write(".kiro/specs/s/baseline-seed/f.md", "### Requirement 1: 前\n本文\n")
    assert run(capsys, "plan", "s") == (
        2,
        "",
        ".kiro/specs/s/baseline-seed/f.md: 1 行: 要件 1 に `_From: <前のスペック> 要件 <番号>_` の"
        "行がありません\n",
    )


@pytest.mark.parametrize("missing", ["requirements.md", "baseline.json"])
def test_plan_with_half_of_the_baseline_is_2(project: Project, capsys, missing: str) -> None:
    """正の要件と記録の片方だけがあるのは、正の書類が無いのと違って断る。"""
    project.baseline("f", [(1, "a")])
    files.remove(project.root / ".kiro/baseline/f" / missing)
    project.spec("s", requirements(("f new", "足す")))
    assert run(capsys, "plan", "s") == (2, "", f".kiro/baseline/f/{missing} がありません\n")


def test_plan_without_readable_requirements_is_2(project: Project, capsys) -> None:
    project.write(".kiro/specs/s/spec.json", '{"baseline": true}')
    assert run(capsys, "plan", "s") == (
        2,
        "",
        ".kiro/specs/s/requirements.md がありません\n",
    )
    path = project.root / ".kiro/specs/s/requirements.md"
    files.make_dir(path)
    assert run(capsys, "plan", "s") == (2, "", f"{path} が読めません: Is a directory\n")


def test_plan_wrong_spec_name_is_2(project: Project, capsys) -> None:
    assert run(capsys, "plan", "../s") == (2, "", "スペックの名前が正しくありません: ../s\n")


# --- 始まったときの回数 ----------------------------------------------------------------------


@pytest.mark.parametrize("value", ["2", True, -1, None], ids=["string", "bool", "negative", "null"])
def test_acknowledged_that_is_not_a_count_is_2(project: Project, capsys, value: object) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f new", "足す")), baseline_acknowledged={"f": value})
    assert run(capsys, "plan", "s") == (
        2,
        "",
        ".kiro/specs/s/spec.json の baseline_acknowledged.f が整数でありません\n",
    )


@pytest.mark.parametrize("value", ["", 5], ids=["empty", "number"])
def test_start_that_is_not_a_commit_name_is_2(project: Project, capsys, value: object) -> None:
    project.spec("s", requirements(("f new", "足す")), baseline_start=value)
    assert run(capsys, "plan", "s") == (
        2,
        "",
        ".kiro/specs/s/spec.json の baseline_start が文字列でありません\n",
    )


@pytest.mark.parametrize(
    "extra",
    [{"baseline_start": None}, {"baseline_acknowledged": {"f": 0}}],
    ids=["no-start", "acknowledged-zero"],
)
def test_start_revision_zero(project: Project, capsys, extra: dict) -> None:
    """始まりの記録が無いときと、0 回と記録したときは、0 回から始まったと見る。"""
    project.spec("s", requirements(("f new", "足す")), **extra)
    code, out, err = run(capsys, "plan", "s")
    assert (code, err) == (0, "")
    assert out.splitlines()[0] == (
        "f: 足す 1、書き換える なし、消す なし(始まったときの回数 0、今の回数 0)"
    )


def test_broken_record_in_the_start_commit_is_2(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    good = project.read(".kiro/baseline/f/baseline.json")
    project.write(".kiro/baseline/f/baseline.json", "[]")
    start = project.commit("broken")
    project.write(".kiro/baseline/f/baseline.json", good)
    project.spec("s", requirements(("f new", "足す")), start=start)
    assert run(capsys, "plan", "s") == (
        2,
        "",
        f"{start}:.kiro/baseline/f/baseline.json: オブジェクトにしてください\n",
    )


# --- 出す文と書く物の全体 --------------------------------------------------------------------


def test_plan_line_lists_every_number(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a"), (2, "b"), (3, "c"), (4, "d")])
    project.commit("rev 1")
    text = requirements(("f R-1", "A"), ("f R-2", "B"), removals=["f R-3: 不要", "f R-4: 不要"])
    project.spec("s", text)
    assert run(capsys, "plan", "s") == (
        0,
        "f: 足す 0、書き換える R-1, R-2、消す R-3, R-4(始まったときの回数 1、今の回数 1)\n",
        "",
    )


def stale_text(base: int, now: int, names: str) -> str:
    return (
        "f: スペックが始まったあとに、別の変更がこの機能を反映しています"
        f"(始まったときの回数 {base}、今の回数 {now}、間に反映したスペック: {names})。"
        "間の変更を読み、このスペックの差分をそのまま当てられるなら spec.json の "
        f'baseline_acknowledged に "f": {now} を書いてやり直してください。\n'
    )


def test_stale_names_only_the_specs_after_the_start(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")], revision=3, specs=["first", "second", "third"])
    project.commit("rev 3")
    project.spec("s", requirements(("f new", "足す")), baseline_acknowledged={"f": 1})
    project.commit("spec")
    code, _, err = run(capsys, "plan", "s")
    assert (code, err) == (1, stale_text(1, 3, "second、third"))
    assert run(capsys, "apply", "s") == (
        1,
        "",
        stale_text(1, 3, "second、third") + "s: 反映を断りました。何も書いていません。\n",
    )
    assert project.changed() == []


def test_stale_without_a_baseline_does_not_know_the_specs(project: Project, capsys) -> None:
    """読んで進めた記録があるのに正の書類が無い(消えた)ときも、理由を言って断る。"""
    project.spec("s", requirements(("f new", "足す")), baseline_acknowledged={"f": 2})
    code, _, err = run(capsys, "plan", "s")
    assert (code, err) == (1, stale_text(2, 0, "不明"))


def test_duplicate_names_every_place(project: Project, capsys) -> None:
    project.baseline("f", [(1, "a")])
    project.commit("rev 1")
    project.spec("s", requirements(("f R-1", "x"), removals=["f R-1: 不要"]))
    code, _, err = run(capsys, "plan", "s")
    assert (code, err) == (
        1,
        "f: R-1 を 2 度触っています(要件 1、Baseline Removals)。"
        "要件を直してください(承認のやり直しが要ります)。\n",
    )


@pytest.mark.parametrize("command", ["plan", "apply"])
def test_reflected_spec_shows_what_was_reflected(project: Project, capsys, command: str) -> None:
    project.spec("s", requirements(("f new", "足す")), baseline_reflected={"f": 2})
    assert run(capsys, command, "s") == (
        0,
        's: 反映済みです(baseline_reflected: {"f": 2})。\n',
        "",
    )


def test_spec_without_requirements_changes_nothing(project: Project, capsys) -> None:
    project.spec("s", requirements())
    assert run(capsys, "plan", "s") == (0, "s: 正の要件を変える要件がありません。\n", "")
    assert run(capsys, "apply", "s") == (0, "s: 反映しました: なし\n", "")


def test_apply_writes_whole_documents(project: Project, capsys) -> None:
    """新しい機能と今ある機能を 1 度に反映したときに書く物の全体。書いた物は本人だけが読める。"""
    project.baseline("f", [(1, "a")], specs=["first"])
    project.commit("rev 1")
    project.spec("s", requirements(("f new", "足す"), ("g new", "別")), note="覚え書き")
    project.write(".kiro/specs/s/baseline-seed/g.md", "")
    start = project.head()
    assert run(capsys, "apply", "s") == (0, "s: 反映しました: f@2, g@1\n", "")
    assert project.read(".kiro/baseline/g/requirements.md") == (
        "# g の要件\n\n"
        "<!-- kiro-baseline: この文書は kiro-baseline が書きます。"
        "手で直さず、スペックの要件で変えてください。 -->\n\n"
        "## R-1: 別\n_From: s 要件 2_\n**Objective:** 別。\n\n"
        "#### Acceptance Criteria\n1. 別 (brief)\n\n"
        "## 変えたスペック\n\n"
        "| 回数 | スペック | 足した | 書き換えた | 消した |\n"
        "|---|---|---|---|---|\n"
        "| 1 | s | R-1 | — | — |\n"
    )
    f = baseline.load_feature(project.root, "f")
    assert f is not None
    assert [(c.revision, c.spec, c.added) for c in f.changes] == [
        (1, "first", (1,)),
        (2, "s", (2,)),
    ]
    # 今ある機能の文書も、機能の名前を保って書き直す
    assert project.read(".kiro/baseline/f/requirements.md").startswith("# f の要件\n")
    assert '"feature": "f"' in project.read(".kiro/baseline/f/baseline.json")
    assert project.read(".kiro/specs/s/spec.json") == (
        "{\n"
        '  "feature_name": "s",\n'
        '  "baseline": true,\n'
        f'  "baseline_start": "{start}",\n'
        '  "note": "覚え書き",\n'
        '  "baseline_reflected": {\n    "f": 2,\n    "g": 1\n  }\n'
        "}\n"
    )
    written = [
        ".kiro/baseline/g/requirements.md",
        ".kiro/baseline/g/baseline.json",
        ".kiro/specs/s/spec.json",
    ]
    assert [files.stat(project.root / rel).mode for rel in written] == [0o600] * 3


# --- コマンドの使い方 ------------------------------------------------------------------------

HELP_OPTION = "options:\n  -h, --help  show this help message and exit\n"


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (
            ["-h"],
            "usage: kiro-baseline [-h] {plan,apply,check,archive} ...\n\n"
            "正の書類(.kiro/baseline/<機能>/)への反映の道具です。カレントディレクトリを"
            "プロジェクトの場所として扱います。\n\n"
            "positional arguments:\n"
            "  {plan,apply,check,archive}\n"
            "    plan                反映の見込みを示す(何も書かない)\n"
            "    apply               正の要件と記録に反映する\n"
            "    check               正の書類を検査する\n"
            "    archive             取り込みの済んだスペックをアーカイブ済みにする\n\n"
            "options:\n  -h, --help            show this help message and exit\n",
        ),
        (
            ["plan", "-h"],
            "usage: kiro-baseline plan [-h] スペック\n\n"
            "終了コード: 0 = 反映できる見込み、1 = 断る理由がある、2 = 読めない。\n\n"
            "positional arguments:\n  スペック\n\n" + HELP_OPTION,
        ),
        (
            ["apply", "-h"],
            "usage: kiro-baseline apply [-h] スペック\n\n"
            "全部の機能を先に確かめ、1 つでも断れば何も書かない。"
            "終了コード: 0 = 反映した(対象外・反映済みを含む)、1 = 断った、2 = 読めない。\n\n"
            "positional arguments:\n  スペック\n\n" + HELP_OPTION,
        ),
        (
            ["check", "-h"],
            "usage: kiro-baseline check [-h] [機能 ...]\n\n"
            "終了コード: 0 = 誤りなし、1 = 誤りがある、2 = 読めない。\n\n"
            "positional arguments:\n  機能          省くと全部の機能\n\n" + HELP_OPTION,
        ),
        (
            ["archive", "-h"],
            "usage: kiro-baseline archive [-h] スペック\n\n"
            "spec.json に archived_at を書く。すでにあれば書き換えない。"
            "終了コード: 0 = アーカイブ済み、1 = 断った、2 = 読めない。\n\n"
            "positional arguments:\n  スペック\n\n" + HELP_OPTION,
        ),
    ],
    ids=["top", "plan", "apply", "check", "archive"],
)
def test_help_text(capsys, monkeypatch, argv: list[str], expected: str) -> None:
    monkeypatch.setenv("COLUMNS", "200")
    with pytest.raises(SystemExit) as e:
        baseline.main(argv)
    assert e.value.code == 0
    assert capsys.readouterr().out == expected


def test_no_command_is_a_usage_error(project: Project, capsys) -> None:
    with pytest.raises(SystemExit) as e:
        baseline.main([])
    assert e.value.code == 2
    assert capsys.readouterr().err == (
        "usage: kiro-baseline [-h] {plan,apply,check,archive} ...\n"
        "kiro-baseline: error: the following arguments are required: command\n"
    )


def test_arguments_come_from_the_command_line_by_default(
    project: Project, capsys, monkeypatch
) -> None:
    project.baseline("a", [(1, "x")])
    monkeypatch.setattr("sys.argv", ["kiro-baseline", "check", "a"])
    assert baseline.main() == 0
    assert capsys.readouterr().out == "a: 誤りはありません。\n"
