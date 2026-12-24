"""コマンド kiro-quality check の、文面と細部の試験(Test Interfaces の `kiro-quality check`)。

結果と要約の文面、引数の誤りの伝え方、差分の読み方の細部、道具に渡す引数、同じ起動の使い回しを、
入口 `kiro_spec.quality.cli.main`(土台の `Project.check`・`Project.run`)を通して確かめる。
差分の読み取りは偽のクラス、道具は偽物(本物の形は test_kiro_boundary_quality_*.py が確かめる)。
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files as file_io
from kiro_spec.quality import cli
from quality_project import (
    MUTMUT_DONE,
    Project,
    coverage_json,
    coverage_tool,
    function,
    lines,
    measuring,
    mutating,
    mutation_tool,
    mutmut_meta,
    scopes,
    size_tool,
    sizing,
    spanned,
    stryker_report,
    target,
)

PASSING = {**scopes(), "rules": {"function_size_tool": False}}


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    return Project(mem_dir, monkeypatch)


def shown(fake: Any, *more: str) -> str:
    """理由の文に載る、起動したコマンド(偽の道具と、続けた引数)。"""
    return " ".join([*fake.command, *more])


# --- 引数、使い方の表示、結果の JSON の書き方(8.1〜8.3) ----------------------------------


@pytest.mark.parametrize(
    ("argv", "error"),
    [
        ([], "引数の誤り: the following arguments are required: command"),
        (["check", "--base", "HEAD"], "引数の誤り: the following arguments are required: --phase"),
        (["check", "--phase", "task"], "引数の誤り: the following arguments are required: --base"),
    ],
    ids=["no-command", "no-phase", "no-base"],
)
def test_missing_arguments_are_named(project, argv, error):
    run = project.run(argv)
    assert run.code == 2
    assert run.result["error"] == error
    assert run.summary == f"品質の確認を実行できませんでした: {error}\n"


def test_unknown_phase_is_a_usage_error(project):
    run = project.run(["check", "--phase", "later", "--base", "HEAD"])
    assert run.code == 2
    assert run.result["error"].startswith("引数の誤り: argument --phase: invalid choice: 'later'")


def test_help_shows_the_command_and_what_it_does(project, capsys, monkeypatch):
    file_io.FILES.chdir(project.root)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["--help"])
    assert stopped.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: kiro-quality [-h] {check} ...\n")
    assert "\n品質の確認の合否を表示する\n" in out
    assert re.search(r"\n +check +はかって、設定の基準と比べる\n", out)


def test_result_is_indented_json_with_japanese_as_is(project):
    run = project.run(["check"])
    rows = run.output.splitlines()
    assert rows[0] == "{"
    assert rows[1] == '  "version": 1,'
    assert '  "error": "引数の誤り: the following arguments are required: --phase, --base"' in rows


def test_outside_a_git_repository_says_so(project, mem_dir):
    outside = mem_dir / "plain"
    file_io.make_dir(outside)
    project.root = outside
    run = project.check("HEAD")
    assert run.code == 2
    assert run.result["error"] == "git のリポジトリではありません。"


# --- 要約の文面(8.2、8.3) ---------------------------------------------------------------

SOURCE = "def f(a):\n    if a:\n        return 1\n    return 2\nx = 1  # pragma: no cover\n"


def failing_everything(project: Project) -> Any:
    """4 つの理由と、基準を緩めた変更が、1 つの対象にそろう変更を作って確かめる。"""
    strict = {"task": "diff", "final": "diff", "threshold": 95}
    project.settings({**scopes("diff", "diff"), "coverage": strict})
    base = project.commit()
    project.write("svc/a.py", SOURCE)
    report = coverage_json({"a.py": ([1, 2], [3, 4])})
    covered = project.fake(write={"coverage.json": report})
    mutated = project.fake(
        write={**MUTMUT_DONE, "mutants/a.py.meta": mutmut_meta("a", [(2, 0), (3, 33), (4, 1)])}
    )
    complex_ = {
        "code": "C901",
        "filename": str(project.root / "svc" / "a.py"),
        "location": {"row": 1, "column": 5},
        "message": "`f` is too complex (11 > 10)",
    }
    sized = project.fake(stdout=json.dumps([complex_]), exit=1)
    one = target(
        coverage=coverage_tool(covered),
        mutation=mutation_tool(mutated),
        function_size=size_tool(sized),
    )
    project.settings({**scopes("diff", "diff"), "targets": [one]})
    project.commit()
    return project.check(base)


def test_summary_of_a_failure_lists_each_reason_with_its_details(project):
    run = failing_everything(project)
    assert run.code == 1
    reasons = "coverage_below, survivors, function_too_large, exclusion_without_reason"
    assert run.summary == (
        f"品質の確認(task): 不合格(理由: {reasons})\n"
        f"- svc: {reasons}\n"
        "  - カバレッジが基準を下回りました: 2/4 行(基準 90%)\n"
        "    - svc/a.py: 3, 4\n"
        "  - 見逃したミュータントが 2 個あります\n"
        "    - svc/a.py:2 survived: x_f__mutmut_1\n"
        "    - svc/a.py:3 no_coverage: x_f__mutmut_2\n"
        "  - 変更した関数が、大きさの上限を超えています\n"
        "    - svc/a.py:1 f: complexity 11(上限 10)\n"
        "  - 理由の無い除外コメントが追加されています\n"
        "    - svc/a.py:5 pragma: no cover(coverage)\n"
        "- 基準を緩めた変更: coverage.threshold 95 → 90\n"
        "- svc: ミューテーションテストの範囲は 1 単位\n"
    )


def test_summary_of_a_pass_lists_the_loosened_settings(project):
    project.settings({**PASSING, "function_size": {"arguments": 4}})
    base = project.commit()
    project.settings(PASSING)
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.summary == (
        "品質の確認(task): 合格\n- 基準を緩めた変更: function_size.arguments 4 → 5\n"
    )


def test_summary_names_the_measure_that_has_no_tool(project):
    project.settings(scopes("diff", "diff"))
    base = project.commit()
    project.write("svc/a.py", lines(2))
    missing = project.fake(version=1)
    one = target(mutation=mutation_tool(missing))
    project.settings({**scopes("diff", "diff"), "targets": [one]})
    project.commit()
    run = project.check(base)
    probe = shown(missing, "--version")
    no_setting = "対象に、この計測の設定がありません。"
    not_installed = f"ツールが入っていません(`{probe}` が終了コード 0 で終わりません)。"
    assert run.target("svc")["coverage"]["detail"] == no_setting
    assert run.target("svc")["mutation"]["detail"] == not_installed
    assert run.target("svc")["function_size"] == {
        "status": "tool_missing",
        "detail": no_setting,
        "violations": [],
    }
    reasons = "coverage_tool_missing, mutation_tool_missing, size_tool_missing"
    assert run.summary == (
        f"品質の確認(task): 不合格(理由: {reasons})\n"
        f"- svc: {reasons}\n"
        f"  - カバレッジ(ツールが無い): {no_setting}\n"
        f"  - ミューテーションテスト(ツールが無い): {not_installed}\n"
        f"  - 関数の大きさ(ツールが無い): {no_setting}\n"
    )


# --- 差分の読み方の細部(3.2、3.3) -------------------------------------------------------


def test_file_names_with_spaces_and_japanese_are_read(project):
    base = project.commit()
    project.write("svc/日本 語.py", lines(3))
    fake = project.fake(write={"coverage.json": coverage_json({"日本 語.py": ([1, 2, 3], [])})})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["total"] == 3


def test_uncommitted_changes_are_not_measured(project):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    fake = project.fake(write={"coverage.json": coverage_json({"a.py": ([1, 2, 3, 4], [])})})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    project.write("svc/a.py", lines(4))  # コミットしていない
    run = project.check(base)
    assert run.target("svc")["coverage"]["total"] == 2


def test_added_line_that_looks_like_a_file_header_is_a_line(project):
    # 中身が「++ b/…」の行(差分では「+++ b/…」になる)を、ファイルの見出しと読み違えない
    project.write("svc/a.py", "v1 = 1\n")
    base = project.commit()
    project.write("svc/a.py", "v1 = 1\n++ b/svc/other.py\nv3 = 3\n")
    fake = project.fake(write={"coverage.json": coverage_json({"a.py": ([1, 3], [2])})})
    project.settings({**measuring(threshold=0), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    section = project.check(base).target("svc")["coverage"]
    assert (section["covered"], section["total"]) == (1, 2)
    assert section["missed"] == [{"file": "svc/a.py", "lines": [2]}]


def test_target_at_the_top_of_the_repository(project):
    base = project.commit()
    project.write("src/a.py", lines(2))
    fake = project.fake(write={"coverage.json": coverage_json({"src/a.py": ([1, 2], [])})})
    top = target("all", root=".", include=["src/**/*.py"], coverage=coverage_tool(fake))
    project.settings({**measuring(), "targets": [top]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("all")["coverage"]["total"] == 2


# --- 道具の起動と、確認できなかったときの文面(1.3、4.x、5.x、6.x) ----------------------


def coverage_detail(project: Project, tool: dict[str, Any], files: int = 1) -> str:
    """対象 svc にファイルを足して確かめ、カバレッジの「確認できなかった」理由の文を返す。"""
    base = project.commit()
    for name in ["a.py", "b.py"][:files]:
        project.write(f"svc/{name}", lines(4))
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["coverage_unreadable"]
    return run.target("svc")["coverage"]["detail"]


def test_environment_of_the_settings_reaches_the_tool(project):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    fake = project.fake(
        write={"coverage.json": coverage_json({"a.py": ([1, 2], [])})}, env={"QUALITY_SAMPLE": "1"}
    )
    tool = coverage_tool(fake, env={"QUALITY_SAMPLE": "1"})
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    assert project.check(base).code == 0


def test_missing_report_names_the_command_the_exit_code_and_the_output(project):
    fake = project.fake(stderr="1 行目\n2 行目\n", exit=4)
    detail = coverage_detail(project, coverage_tool(fake))
    report = project.root / "svc" / "coverage.json"
    assert detail == f"報告 {report} がありません(`{shown(fake)}`、終了コード 4)。\n1 行目\n2 行目"


def test_command_that_cannot_start_is_named(project):
    probe = project.fake()
    tool = {
        "tool": "coverage-json",
        "command": ["no-such-coverage-tool", "run"],
        "probe": [*probe.command, "--version"],
    }
    detail = coverage_detail(project, tool)
    assert detail == "`no-such-coverage-tool run` を起動できません(FileNotFoundError)。"


@pytest.mark.parametrize(
    ("tool", "report", "broken", "what"),
    [
        ("coverage-json", "coverage.json", "{こわれた", "を読み込めません。"),
        ("lcov", "coverage/lcov.info", "SF:a.py\nDA:x,1\nend_of_record\n", "を読み込めません。"),
        ("lcov", "coverage/lcov.info", "", "に記録がありません。"),
    ],
    ids=["coverage-json-not-json", "lcov-line-not-a-number", "lcov-empty"],
)
def test_broken_report_at_the_default_place_is_named(project, tool, report, broken, what):
    # 設定に report が無いときの、つなぎごとの既定の場所
    fake = project.fake(write={report: broken})
    detail = coverage_detail(project, coverage_tool(fake, tool))
    assert detail == f"カバレッジの報告 {project.root / 'svc' / report} {what}"


def test_old_report_that_cannot_be_removed_is_named(project):
    # 前の報告を消せない(ここでは、フォルダになっている)なら、道具を走らせない
    project.write("svc/coverage.json/keep.txt", "残す\n")
    fake = project.fake()
    detail = coverage_detail(project, coverage_tool(fake))
    assert detail == f"前の報告 {project.root / 'svc' / 'coverage.json'} を削除できません。"
    assert fake.calls == []


def test_files_missing_from_the_report_are_all_named(project):
    fake = project.fake(write={"coverage.json": coverage_json({"c.py": ([1], [])})})
    detail = coverage_detail(project, coverage_tool(fake), files=2)
    assert detail == "範囲のファイル svc/a.py、svc/b.py が、カバレッジの報告に載っていません。"


def test_lcov_records_outside_the_repository_and_extra_fields_are_skipped(project):
    base = project.commit()
    project.write("svc/a:b.py", lines(2))
    report = (
        "DA:9,1\n"  # どのファイルの記録でもない行
        "SF:/elsewhere/x.py\nDA:1,0\nend_of_record\n"  # リポジトリの外のファイル
        "SF:a:b.py\nDA:1,1,abc\nDA:2,1\nend_of_record\n"  # 名前に「:」、行の終わりにチェックサム
    )
    fake = project.fake(write={"coverage/lcov.info": report})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake, "lcov"))]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    section = run.target("svc")["coverage"]
    assert (section["covered"], section["total"]) == (2, 2)


# --- ミューテーションテストの細部(5.x) ---------------------------------------------------


def mutation_detail(project: Project, tool: dict[str, Any]) -> str:
    """対象 svc に m.py を足して確かめ、「確認できなかった」理由の文を返す。"""
    base = project.commit()
    project.write("svc/m.py", function(3))
    # TypeScript の範囲は、oxlint の関数の範囲で決める
    spans = spanned(project, {"m.py": [[1, 3, "f"]]})
    one = target(mutation=tool, function_size=spans)
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["mutation_unreadable"]
    assert run.target("svc")["mutation"]["scope"] == "diff"
    return run.target("svc")["mutation"]["detail"]


def test_mutmut_folder_that_is_not_its_own_is_named(project):
    project.write("svc/pkg/keep.py", lines(1))
    detail = mutation_detail(project, mutation_tool(project.fake(), report="pkg"))
    assert detail == (
        f"mutmut の結果のフォルダ {project.root / 'svc' / 'pkg'} は、mutmut が作ったフォルダでは"
        "ないので削除しません。設定の report を確認してください。"
    )


def test_missing_mutmut_result_is_named(project):
    fake = project.fake(write=MUTMUT_DONE)
    detail = mutation_detail(project, mutation_tool(fake))
    meta = project.root / "svc" / "mutants" / "m.py.meta"
    command = shown(fake, "run", "m.x_f__mutmut_*")
    assert detail == f"mutmut の結果 {meta} を読み込めません(`{command}`、終了コード 0)。"


def test_mutant_in_range_without_a_result_is_named(project):
    meta = mutmut_meta("m", [(1, 1), (2, None)])
    fake = project.fake(write={**MUTMUT_DONE, "mutants/m.py.meta": meta})
    detail = mutation_detail(project, mutation_tool(fake))
    assert detail == "範囲の書き換えのうち、道具の結果が付いていない(走らなかった)物があります。"


def test_mutmut_patterns_of_a_nested_package_file(project):
    base = project.commit()
    project.write("svc/pkg/sub/__init__.py", function(2))
    fake = project.fake(write=MUTMUT_DONE)
    one = target(mutation=mutation_tool(fake))
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    project.check(base)
    # 範囲が「差分」なら、関数の名前の型を、名前に __init__ が入る形と入らない形の両方で渡す
    assert fake.calls == [["run", "pkg.sub.__init__.x_f__mutmut_*", "pkg.sub.x_f__mutmut_*"]]


def test_stryker_gets_the_line_ranges_joined_with_commas(project):
    # 範囲の単位の行の範囲を、ファイルをまたいでカンマで並べて渡す
    base = project.commit()
    project.write("svc/a.py", lines(1))
    project.write("svc/b.py", lines(3))
    report = stryker_report({"a.py": [(1, 1, "Killed")], "b.py": [(1, 1, "Killed")]})
    fake = project.fake(write={"reports/mutation/mutation.json": report})
    spans = spanned(project, {"b.py": [[2, 3, "f"]]})
    one = target(mutation=mutation_tool(fake, "stryker"), function_size=spans)
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert fake.calls == [["--mutate", "a.py:1-1,b.py:1-1,b.py:2-3", "--reporters", "json"]]


def test_stryker_mutant_without_a_replacement_is_described_by_its_mutator(project):
    base = project.commit()
    project.write("svc/a.py", lines(1))
    place = {"start": {"line": 1, "column": 1}, "end": {"line": 1, "column": 2}}
    mutant = {"id": "0", "mutatorName": "BlockStatement", "status": "Survived", "location": place}
    report = json.dumps({"files": {"a.py": {"mutants": [mutant]}}})
    fake = project.fake(write={"reports/mutation/mutation.json": report})
    one = target(mutation=mutation_tool(fake, "stryker"), function_size=spanned(project))
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    [survivor] = project.check(base).target("svc")["mutation"]["survivors"]
    assert survivor["description"] == "BlockStatement: "


def test_broken_stryker_report_is_named(project):
    fake = project.fake(write={"reports/mutation/mutation.json": "{こわれた"})
    detail = mutation_detail(project, mutation_tool(fake, "stryker"))
    report = project.root / "svc" / "reports" / "mutation" / "mutation.json"
    command = shown(fake, "--mutate", "m.py:1-3", "--reporters", "json")
    assert detail == f"StrykerJS の報告 {report} を読み込めません(`{command}`、終了コード 0)。"


def test_old_stryker_report_that_cannot_be_removed_is_named(project):
    project.write("svc/reports/mutation/mutation.json/keep.txt", "残す\n")
    fake = project.fake()
    detail = mutation_detail(project, mutation_tool(fake, "stryker"))
    report = project.root / "svc" / "reports" / "mutation" / "mutation.json"
    assert detail == f"前の報告 {report} を削除できません。"
    assert fake.calls == []


# --- 関数の大きさの細部(6.x) -------------------------------------------------------------

FUNCTION = "def f(a):\n    return a\n"


def sized(project: Project, tool: dict[str, Any], text: str = FUNCTION, path: str = "a.py") -> Any:
    """対象 svc に 1 ファイルを足して確かめる(関数の大きさだけをはかる設定)。"""
    base = project.commit()
    project.write(f"svc/{path}", text)
    project.settings({**sizing(), "targets": [target(function_size=tool)]})
    project.commit()
    return project.check(base)


def ruff_item(project: Project, code: str, row: int, message: str, path: str = "") -> dict:
    return {
        "code": code,
        "filename": path or str(project.root / "svc" / "a.py"),
        "location": {"row": row, "column": 1},
        "message": message,
    }


def test_ruff_is_started_without_the_project_settings_and_cache(project):
    fake = project.fake(stdout="[]")
    sized(project, size_tool(fake))
    [args] = fake.calls
    assert args[:5] == ["check", "--isolated", "--preview", "--no-cache", "--select"]


def test_ruff_failure_is_named(project):
    fake = project.fake(stdout="", stderr="設定を読み込めません\n", exit=2)
    run = sized(project, size_tool(fake))
    command = shown(fake, *fake.calls[0])
    assert run.target("svc")["function_size"]["detail"] == (
        f"ruff が失敗で終わりました(`{command}`、終了コード 2)。\n設定を読み込めません"
    )


def test_broken_ruff_output_is_named(project):
    fake = project.fake(stdout="こわれた出力")
    run = sized(project, size_tool(fake))
    command = shown(fake, *fake.calls[0])
    assert run.target("svc")["function_size"]["detail"] == (
        f"ruff の出力か、対象のファイルを読み込めません(`{command}`、終了コード 0)。\nこわれた出力"
    )


def test_ruff_items_of_other_rules_are_skipped(project):
    items = [
        ruff_item(project, "E501", 1, "Line too long (120 > 100)"),
        ruff_item(project, "E501", 1, "Line too long", "/elsewhere/x.py"),
    ]
    run = sized(project, size_tool(project.fake(stdout=json.dumps(items), exit=1)))
    assert run.code == 0
    assert run.target("svc")["function_size"] == {"status": "measured", "violations": []}


@pytest.mark.parametrize(
    ("message", "path"),
    [
        ("`f` is too complex", ""),  # 数が無い
        ("`g` is too complex (11 > 10)", "/elsewhere/x.py"),  # リポジトリの外のファイル
    ],
)
def test_ruff_size_violation_that_cannot_be_read_cannot_be_confirmed(project, message, path):
    # 見ている規則の違反を読めないときに、違反なしとして合格にしない
    item = ruff_item(project, "C901", 1, message, path)
    run = sized(project, size_tool(project.fake(stdout=json.dumps([item]), exit=1)))
    assert run.code == 1
    assert run.result["reasons"] == ["size_unreadable"]


def test_violation_on_the_last_line_belongs_to_the_function(project):
    item = ruff_item(project, "PLR1702", 2, "Too many nested blocks (6 > 5)")
    run = sized(project, size_tool(project.fake(stdout=json.dumps([item]), exit=1)))
    [violation] = run.target("svc")["function_size"]["violations"]
    assert (violation["function"], violation["line"]) == ("f", 2)


def test_violation_outside_any_function_is_kept_as_the_module(project):
    item = ruff_item(project, "PLR1702", 3, "Too many nested blocks (6 > 5)")
    tool = size_tool(project.fake(stdout=json.dumps([item]), exit=1))
    run = sized(project, tool, text=FUNCTION + "if True:\n    pass\n")
    assert run.result["reasons"] == ["function_too_large"]
    assert run.target("svc")["function_size"]["violations"] == [
        {
            "file": "svc/a.py",
            "function": "(module)",
            "line": 3,
            "metric": "nesting",
            "value": 6,
            "limit": 5,
        }
    ]


def test_function_changed_only_on_its_first_line_counts_as_changed(project):
    project.write("svc/a.py", FUNCTION)
    item = ruff_item(project, "C901", 1, "`f` is too complex (11 > 10)")
    fake = project.fake(stdout=json.dumps([item]), exit=1)
    project.settings({**sizing(), "targets": [target(function_size=size_tool(fake))]})
    base = project.commit()
    project.write("svc/a.py", "def f(b):\n    return a\n")
    project.commit()
    assert project.check(base).result["reasons"] == ["function_too_large"]


def oxlint_item(code: str, message: str, path: str = "a.ts") -> dict:
    span = {"offset": 0, "length": 10, "line": 1, "column": 1}
    return {"code": code, "message": message, "filename": path, "labels": [{"span": span}]}


def oxlint_outputs(*items: dict) -> list[str]:
    """oxlint の 2 回の出力(上限つきの違反と、関数の範囲の一覧。一覧は空)。"""
    return [
        json.dumps({"diagnostics": list(items), "number_of_files": 1}),
        json.dumps({"diagnostics": [], "number_of_files": 1}),
    ]


TYPESCRIPT = "function f() {\n  return 1\n}\n"


def test_oxlint_gets_a_temporary_settings_file_that_is_removed(project):
    detail, fake = oxlint_detail(project, stdout="こわれた出力")
    assert len(fake.calls) == 2
    for args in fake.calls:
        assert args[0] == "-c"
        # --no-ignore: プロジェクトの無視の設定(.eslintignore など)で、変えたファイルを飛ばさせない
        assert args[2:] == ["--format", "json", "--no-ignore", "a.ts"]
        config = Path(args[1])
        assert config.name == "oxlint.json"
        assert config.parent.name.startswith("kiro-quality-")
        assert not file_io.exists(config.parent)


FULL = "Function `f` has a complexity of 12. Maximum allowed is 10."


@pytest.mark.parametrize(
    ("message", "path"),
    [
        ("Maximum allowed is 10.", "a.ts"),  # 値が無い
        ("Function `f` has a complexity of 12.", "a.ts"),  # 上限が無い
        (FULL, "/elsewhere/x.ts"),  # リポジトリの外のファイル
    ],
)
def test_oxlint_size_violation_that_cannot_be_read_cannot_be_confirmed(project, message, path):
    # 見ている規則の違反を読めないときに、違反なしとして合格にしない
    item = oxlint_item("eslint(complexity)", message, path)
    detail, _ = oxlint_detail(project, stdouts=oxlint_outputs(item), exit=1)
    assert detail == "oxlint の出力か、対象のファイルを読み込めません。"


def test_oxlint_items_of_other_rules_are_skipped(project):
    items = [
        oxlint_item("typescript-eslint(max-params)", FULL),  # 見ている規則の形でない
        oxlint_item("eslint(no-unused-vars)", FULL),  # 別の規則
        oxlint_item("eslint(no-unused-vars)", "x", "/elsewhere/x.ts"),
    ]
    fake = project.fake(stdouts=oxlint_outputs(*items), exit=1)
    one = target(include=["**/*.ts"], function_size=size_tool(fake, "oxlint"))
    base = project.commit()
    project.write("svc/a.ts", TYPESCRIPT)
    project.settings({**sizing(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["function_size"] == {"status": "measured", "violations": []}


def oxlint_detail(project: Project, **spec: Any) -> tuple[str, Any]:
    fake = project.fake(**spec)
    one = target(include=["**/*.ts"], function_size=size_tool(fake, "oxlint"))
    base = project.commit()
    project.write("svc/a.ts", TYPESCRIPT)
    project.settings({**sizing(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["size_unreadable"]
    return run.target("svc")["function_size"]["detail"], fake


def test_oxlint_failure_is_named(project):
    detail, fake = oxlint_detail(project, stdout="", stderr="設定を読み込めません\n", exit=2)
    command = shown(fake, *fake.calls[0])
    assert detail == (
        f"oxlint が失敗で終わりました(`{command}`、終了コード 2)。\n設定を読み込めません"
    )


def test_broken_oxlint_output_is_named(project):
    detail, fake = oxlint_detail(project, stdout="こわれた出力")
    command = shown(fake, *fake.calls[0])
    assert detail == f"oxlint の出力を読み込めません(`{command}`、終了コード 0)。\nこわれた出力"


def test_broken_oxlint_item_is_named(project):
    item = {"code": "eslint(complexity)", "filename": "a.ts"}
    broken = json.dumps({"diagnostics": [item], "number_of_files": 1})
    detail, _ = oxlint_detail(project, stdout=broken)
    assert detail == "oxlint の出力か、対象のファイルを読み込めません。"


def test_oxlint_that_skipped_a_file_cannot_be_confirmed(project):
    # 渡したファイルをリンタが飛ばしたら(見たファイルの数が合わない)、違反なしとして合格にしない
    skipped = json.dumps({"diagnostics": [], "number_of_files": 0})
    detail, fake = oxlint_detail(project, stdout=skipped)
    command = shown(fake, *fake.calls[0])
    assert detail == (
        "oxlint が、渡した 1 個のファイルのうち 0 個しか検査しませんでした"
        f"(`{command}`、終了コード 0)。\n{skipped}"
    )


# --- 同じ起動の使い回し(1.3) --------------------------------------------------------------


def test_targets_with_the_same_files_and_different_tools_are_measured_separately(project):
    # 同じファイルを見る 2 つの対象でも、計測の設定が違えば、結果を使い回さない
    base = project.commit()
    project.write("svc/a.py", FUNCTION)
    good = target(
        "good",
        root="svc",
        coverage=coverage_tool(
            project.fake(write={"good.json": coverage_json({"a.py": ([1, 2], [])})}),
            report="good.json",
        ),
        mutation=mutation_tool(
            project.fake(
                write={
                    "good-mutants/mutmut-stats.json": "{}",
                    "good-mutants/a.py.meta": mutmut_meta("a", [(1, 1)]),
                }
            ),
            report="good-mutants",
        ),
        function_size=size_tool(project.fake(stdout="[]")),
    )
    item = ruff_item(project, "C901", 1, "`f` is too complex (11 > 10)")
    bad = target(
        "bad",
        root="svc",
        coverage=coverage_tool(
            project.fake(write={"bad.json": coverage_json({"a.py": ([], [1, 2])})}),
            report="bad.json",
        ),
        mutation=mutation_tool(
            project.fake(
                write={
                    "bad-mutants/mutmut-stats.json": "{}",
                    "bad-mutants/a.py.meta": mutmut_meta("a", [(1, 0)]),
                }
            ),
            report="bad-mutants",
        ),
        function_size=size_tool(project.fake(stdout=json.dumps([item]), exit=1)),
    )
    absent = target(
        "absent",
        root="svc",
        coverage=coverage_tool(project.fake(version=1)),
        mutation=mutation_tool(project.fake(version=1)),
        function_size=size_tool(project.fake(version=1)),
    )
    project.settings({**scopes("diff", "diff"), "targets": [good, bad, absent]})
    project.commit()
    run = project.check(base)
    assert run.target("good")["reasons"] == []
    assert run.target("bad")["reasons"] == ["coverage_below", "survivors", "function_too_large"]
    assert run.target("absent")["reasons"] == [
        "coverage_tool_missing",
        "mutation_tool_missing",
        "size_tool_missing",
    ]


def test_narrowing_of_every_target_is_listed(project):
    # 消した対象のあとに並ぶ対象の変更も、載せる
    first, second = target("first"), target("second")
    project.settings({**PASSING, "targets": [first, second]})
    base = project.commit()
    project.settings({**PASSING, "targets": [{**second, "exclude": ["gen/**"]}]})
    project.commit()
    run = project.check(base)
    assert [entry["key"] for entry in run.result["loosened"]] == [
        "targets.first.target",
        "targets.second.exclude",
    ]


# --- 除外コメントの細部(7.x) -------------------------------------------------------------


def listed(project: Project, path: str, text: str, tool: dict[str, Any]) -> list[tuple[int, Any]]:
    """対象 svc に 1 ファイルを足して確かめ、見つけた除外コメントの (行, 理由) を返す。"""
    base = project.commit()
    project.write(f"svc/{path}", text)
    one = target(include=["**/*"], **tool)
    project.settings({**PASSING, "targets": [one]})
    project.commit()
    found = project.check(base).target("svc")["exclusions"]
    return [(entry["line"], entry["reason"]) for entry in found]


def python_tools(project: Project) -> dict[str, Any]:
    return {"coverage": coverage_tool(project.fake())}


def test_lines_are_counted_like_git_counts_them(project):
    # 改ページの文字は、行の区切りではない
    text = "a = 1\x0cb = 2\nx = 3  # pragma: no cover\n"
    assert listed(project, "a.py", text, python_tools(project)) == [(2, None)]


def test_first_line_has_no_line_above(project):
    # 1 行目の「すぐ上の行」に、ファイルの終わりの行を読まない
    text = "x = 1  # pragma: no cover\ny = 2\n# 理由: 下の行の説明"
    assert listed(project, "a.py", text, python_tools(project)) == [(1, None)]


def test_rule_name_with_a_plugin_prefix_is_read_by_its_last_part(project):
    text = "// eslint-disable-next-line @scope/plugin/max-params\nfunction f() {}\n"
    tool = {"function_size": size_tool(project.fake(stdouts=oxlint_outputs()), "oxlint")}
    assert listed(project, "a.ts", text, tool) == [(1, None)]
