"""コマンド kiro-quality check を通す試験(Test Interfaces の `kiro-quality check`)。

差分の読み取りの偽のクラスと偽の道具で、コマンドを端から端まで走らせる。呼ぶのは入口
`kiro_spec.quality.cli.main` だけ(土台の `Project.check`)。差分・除外コメント・道具とのつなぎ・
進行・結果の組み立ては、どれもここを通して確かめる。
"""

from typing import Any

import pytest
from kiro_spec import files as file_io
from quality_project import (
    MUTMUT_DONE,
    RESULT_KEYS,
    Project,
    coverage_json,
    coverage_tool,
    function,
    lcov,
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

MISSING_ALL = ["coverage_tool_missing", "mutation_tool_missing", "size_tool_missing"]


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    return Project(mem_dir, monkeypatch)


def shaped(result: dict[str, Any]) -> bool:
    """標準出力の JSON が、設計の「結果」のキーを持つ。"""
    return set(result) == RESULT_KEYS and result["version"] == 1


# --- 骨格: 引数、終了コード、結果の JSON、対象が無いとき(1.2、2.1、2.3、2.6、8.1〜8.3) ----------


def test_default_settings_without_targets_fail_with_three_missing_tools(project):
    base = project.commit()
    run = project.check(base)
    assert run.code == 1
    assert shaped(run.result)
    assert run.result["passed"] is False
    assert run.result["reasons"] == MISSING_ALL
    assert run.result["phase"] == "task"
    assert run.result["base"] == base
    assert run.result["head"] == base
    assert run.result["error"] is None
    assert run.result["settings_problems"] == []
    assert run.result["loosened"] == []
    # 既定の設定が、そのまま載る
    assert run.result["settings"]["coverage"] == {"task": "none", "final": "all", "threshold": 90}
    assert run.result["settings"]["mutation"] == {"task": "none", "final": "diff"}
    assert run.result["settings"]["rules"]["function_size_tool"] is True
    [target] = run.result["targets"]
    assert target["name"] == "(none)"
    assert target["reasons"] == MISSING_ALL
    assert target["coverage"]["status"] == "tool_missing"
    assert target["coverage"]["scope"] == "none"
    assert target["mutation"]["status"] == "tool_missing"
    assert target["function_size"]["status"] == "tool_missing"
    assert target["exclusions"] == []


def test_without_scopes_coverage_is_measured_only_at_the_final_phase(project):
    # 範囲を書かなければ、カバレッジはタスクの検証でははからず、最終の検証で全体をはかる(2.3)
    project.write("svc/a.py", lines(10))
    base = project.commit()
    project.write("svc/b.py", lines(2))
    report = coverage_json({"a.py": (list(range(1, 11)), []), "b.py": ([], [1, 2])})
    fake = project.fake(write={"coverage.json": report})
    project.settings(
        {
            "coverage": {"threshold": 80},
            "mutation": {"task": "none", "final": "none"},
            "rules": {"function_size_tool": False},
            "targets": [target(coverage=coverage_tool(fake))],
        }
    )
    project.commit()
    task = project.check(base)
    assert task.code == 0
    section = task.target("svc")["coverage"]
    assert (section["scope"], section["status"]) == ("none", "skipped")
    assert fake.calls == []
    final = project.check(base, phase="final")
    assert final.code == 0
    section = final.target("svc")["coverage"]
    assert (section["scope"], section["status"]) == ("all", "measured")
    assert (section["covered"], section["total"]) == (10, 12)


def test_final_phase_reports_its_own_scope(project):
    base = project.commit()
    run = project.check(base, phase="final")
    assert run.code == 1
    assert run.result["phase"] == "final"
    assert run.result["targets"][0]["coverage"]["scope"] == "all"
    assert run.result["targets"][0]["mutation"]["scope"] == "diff"


def test_all_scopes_none_leaves_only_the_size_tool(project):
    project.settings(scopes())
    base = project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["size_tool_missing"]
    [target] = run.result["targets"]
    assert target["coverage"]["status"] == "unused"
    assert target["mutation"]["status"] == "unused"
    assert target["function_size"]["status"] == "tool_missing"


def test_all_scopes_none_and_size_rule_off_passes(project):
    project.settings({**scopes(), "rules": {"function_size_tool": False}})
    base = project.commit()
    run = project.check(base)
    assert run.code == 0
    assert shaped(run.result)
    assert run.result["passed"] is True
    assert run.result["reasons"] == []
    assert run.result["targets"][0]["reasons"] == []
    assert run.result["targets"][0]["function_size"]["status"] == "tool_missing"


def test_one_phase_none_is_skipped_but_the_missing_tool_still_fails(project):
    # この検証は「なし」でも、もう一方の検証ではかる設定なら、道具が無いことは不合格(8.1)
    project.settings(
        {
            "coverage": {"task": "none", "final": "all"},
            "mutation": {"task": "none", "final": "none"},
            "rules": {"function_size_tool": False},
        }
    )
    base = project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_tool_missing"]
    assert run.result["targets"][0]["coverage"]["status"] == "tool_missing"
    assert run.result["targets"][0]["mutation"]["status"] == "unused"


def test_invalid_settings_fail_without_measuring(project):
    project.settings({"coverage": {"threshold": 101}})
    base = project.commit()
    run = project.check(base)
    assert run.code == 1
    assert shaped(run.result)
    assert run.result["passed"] is False
    assert run.result["reasons"] == ["settings_invalid"]
    assert len(run.result["settings_problems"]) == 1
    assert "threshold" in run.result["settings_problems"][0]
    assert run.result["targets"] == []
    assert run.result["settings_problems"][0] in run.summary


def test_unreadable_settings_file_fails(project):
    project.settings("coverage: [\n")
    base = project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["settings_invalid"]
    assert run.result["settings_problems"]


def test_settings_are_read_from_the_working_tree(project):
    # 設定のファイルは、コミットしていなくても、今の物を読む
    base = project.commit()
    project.settings({**scopes(), "rules": {"function_size_tool": False}})
    assert project.check(base).code == 0


def test_missing_base_commit_cannot_run(project):
    project.commit()
    run = project.check("0123456789abcdef0123456789abcdef01234567")
    assert run.code == 2
    assert shaped(run.result)
    assert run.result["passed"] is False
    assert "0123456789abcdef" in run.result["error"]
    assert run.result["error"] in run.summary
    assert run.result["targets"] == []


def test_missing_head_commit_cannot_run(project):
    base = project.commit()
    run = project.check(base, head="no-such-branch")
    assert run.code == 2
    assert "no-such-branch" in run.result["error"]


def test_revision_that_looks_like_an_option_is_not_passed_to_git(project):
    project.commit()
    run = project.check("--output=/tmp/x")
    assert run.code == 2
    assert run.result["passed"] is False


def test_outside_a_git_repository_cannot_run(project, mem_dir):
    outside = mem_dir / "plain"
    file_io.make_dir(outside)
    project.root = outside
    run = project.check("HEAD")
    assert run.code == 2
    assert shaped(run.result)
    assert "git" in run.result["error"]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["check"],
        ["check", "--phase", "task"],
        ["check", "--phase", "later", "--base", "HEAD"],
        ["check", "--base", "HEAD"],
        ["measure", "--phase", "task", "--base", "HEAD"],
        ["check", "--phase", "task", "--base", "HEAD", "--unknown"],
    ],
)
def test_wrong_arguments_cannot_run(project, argv):
    run = project.run(argv)
    assert run.code == 2
    assert shaped(run.result)
    assert run.result["passed"] is False
    assert run.result["error"]
    assert run.summary.strip()


def test_base_and_head_are_resolved_to_commits(project):
    base = project.commit()
    project.write("docs/a.md", "a\n")
    head = project.commit()
    project.write("docs/b.md", "b\n")
    project.commit()
    run = project.check("HEAD~2", head="HEAD~1")
    assert run.result["base"] == base
    assert run.result["head"] == head


def test_summary_is_written_to_stderr_in_japanese(project):
    base = project.commit()
    failed = project.check(base)
    assert "不合格" in failed.summary
    for reason in MISSING_ALL:
        assert reason in failed.summary
    project.settings({**scopes(), "rules": {"function_size_tool": False}})
    passed = project.check(base)
    assert "合格" in passed.summary
    assert "不合格" not in passed.summary


def test_unexpected_error_cannot_run_and_never_passes(project):
    # コマンド自身の不具合(思わぬ例外)は、終了コード 2。合格にしない
    base = project.commit()
    project.broken = RuntimeError("こわれた")  # 差分の読み取りが、思わぬ例外を出す
    run = project.check(base)
    assert run.code == 2
    assert shaped(run.result)
    assert run.result["passed"] is False
    assert "RuntimeError" in run.result["error"]
    assert "こわれた" in run.result["error"]


# --- カバレッジ: 差分の行、対象のファイル、計測の進め方(3.1〜3.3、4.1、8.1、2.4) ----------


def covered_project(project: Project, report: str, **settings: Any) -> Any:
    """対象 svc に、報告 `report` を書くカバレッジの偽の道具を置いた設定を書く。"""
    fake = project.fake(write={"coverage.json": report})
    data = {**measuring(), **settings}
    data["targets"] = [target(coverage=coverage_tool(fake, report="coverage.json"))]
    project.settings(data)
    return fake


def test_diff_coverage_counts_only_added_and_changed_lines(project):
    project.write("svc/a.py", lines(10))
    base = project.commit()
    text = lines(10).replace("v3 = 3\n", "v3 = 30\n") + lines(2, start=11)
    project.write("svc/a.py", text)
    # 報告では、全部の行が数えられ、3 行目と 12 行目だけが通っていない
    report = coverage_json({"a.py": ([1, 2, *range(4, 12)], [3, 12])})
    fake = covered_project(
        project, report, coverage={"task": "diff", "final": "all", "threshold": 30}
    )
    project.commit()
    run = project.check(base)
    section = run.target("svc")["coverage"]
    assert section == {
        "scope": "diff",
        "status": "measured",
        "covered": 1,  # 11 行目
        "total": 3,  # 3・11・12 行目
        "threshold": 30,
        "missed": [{"file": "svc/a.py", "lines": [3, 12]}],
    }
    assert run.code == 0
    assert len(fake.calls) == 1
    # 同じ入力で範囲を「全体」にすると、全部の行を数える
    whole = project.check(base, phase="final").target("svc")["coverage"]
    assert (whole["scope"], whole["covered"], whole["total"]) == ("all", 10, 12)


def test_diff_coverage_below_the_threshold_fails(project):
    base = project.commit()
    project.write("svc/a.py", lines(10))
    covered_project(project, coverage_json({"a.py": (list(range(1, 9)), [9, 10])}))
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_below"]
    assert run.target("svc")["reasons"] == ["coverage_below"]
    assert run.target("svc")["coverage"]["covered"] == 8
    assert run.target("svc")["coverage"]["total"] == 10
    assert "svc/a.py" in run.summary


def test_diff_coverage_exactly_at_the_threshold_passes(project):
    base = project.commit()
    project.write("svc/a.py", lines(10))
    covered_project(project, coverage_json({"a.py": (list(range(1, 10)), [10])}))
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["missed"] == [{"file": "svc/a.py", "lines": [10]}]


def test_new_deleted_and_renamed_files_in_the_diff(project):
    project.write("svc/gone.py", lines(4))
    project.write("svc/old_name.py", lines(3))
    project.write("svc/trimmed.py", lines(6))
    project.write("svc/kept.py", lines(5))
    base = project.commit()
    project.remove("svc/gone.py")  # 消えたファイル
    project.move("svc/old_name.py", "svc/new_name.py")  # 名前を変えたファイル
    project.write("svc/trimmed.py", lines(4))  # 行を消しただけの変更
    project.write("svc/fresh.py", lines(2))  # 新しいファイル
    report = coverage_json(
        {
            "new_name.py": ([], [1, 2, 3]),
            "trimmed.py": ([], [1, 2, 3, 4]),
            "kept.py": ([], [1, 2, 3, 4, 5]),
            "fresh.py": ([1], [2]),
        }
    )
    covered_project(project, report, coverage={"task": "diff", "final": "all", "threshold": 0})
    project.commit()
    section = project.check(base).target("svc")["coverage"]
    # 数えるのは、新しいファイルの 2 行と、新しい名前のファイルの 3 行
    assert (section["covered"], section["total"]) == (1, 5)
    assert section["missed"] == [
        {"file": "svc/fresh.py", "lines": [2]},
        {"file": "svc/new_name.py", "lines": [1, 2, 3]},
    ]


def test_only_deleted_lines_leave_nothing_to_measure(project):
    project.write("svc/a.py", lines(6))
    base = project.commit()
    project.write("svc/a.py", lines(4))
    fake = covered_project(project, coverage_json({"a.py": ([], [1, 2, 3, 4])}))
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["status"] == "empty"
    assert fake.calls == []


def test_documents_only_change_passes_without_running_the_tool(project):
    project.write("svc/a.py", lines(3))
    fake = covered_project(project, coverage_json({"a.py": ([], [1, 2, 3])}))
    base = project.commit()
    project.write("docs/guide.md", "# 手引き\n")
    project.write("svc/notes.txt", "対象の型に合わないファイル\n")
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"] == {
        "scope": "diff",
        "status": "empty",
        "covered": 0,
        "total": 0,
        "threshold": 90,
        "missed": [],
    }
    assert fake.calls == []


def test_target_files_follow_root_include_and_exclude(project):
    base = project.commit()
    project.write("svc/app/a.py", lines(2))
    project.write("svc/app/deep/b.py", lines(2))
    project.write("svc/app/generated/c.py", lines(2))
    project.write("svc/scripts/d.py", lines(2))
    project.write("other/app/e.py", lines(2))
    report = coverage_json(
        {
            "app/a.py": ([1], [2]),
            "app/deep/b.py": ([1], [2]),
            "app/generated/c.py": ([], [1, 2]),
            "scripts/d.py": ([], [1, 2]),
            "../other/app/e.py": ([], [1, 2]),
        }
    )
    fake = project.fake(write={"coverage.json": report})
    one = target(
        include=["app/**/*.py"],
        exclude=["app/generated/**"],
        coverage=coverage_tool(fake, report="coverage.json"),
    )
    project.settings({**measuring(threshold=0), "targets": [one]})
    project.commit()
    section = project.check(base).target("svc")["coverage"]
    assert (section["covered"], section["total"]) == (2, 4)
    assert [entry["file"] for entry in section["missed"]] == ["svc/app/a.py", "svc/app/deep/b.py"]


def test_skipped_phase_does_not_run_the_tool(project):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    fake = covered_project(
        project,
        coverage_json({"a.py": ([], [1, 2, 3, 4])}),
        coverage={"task": "none", "final": "diff"},
    )
    project.commit()
    skipped = project.check(base, phase="task")
    assert skipped.code == 0
    assert skipped.target("svc")["coverage"]["status"] == "skipped"
    assert skipped.target("svc")["coverage"]["scope"] == "none"
    assert fake.calls == []
    # もう一方の検証では、走らせて数える
    measured = project.check(base, phase="final")
    assert measured.code == 1
    assert measured.result["reasons"] == ["coverage_below"]
    assert len(fake.calls) == 1


def test_unused_measure_is_never_probed(project):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    one = target(
        coverage={"tool": "coverage-json", "command": ["no-such-tool"], "probe": ["no-such-tool"]}
    )
    project.settings({**measuring("none"), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["status"] == "unused"


@pytest.mark.parametrize("phase", ["task", "final"])
def test_missing_coverage_tool_fails_even_in_the_skipped_phase(project, phase):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    probe = project.fake(version=1)  # 入っているかの確かめが、失敗で終わる
    tool = {
        "tool": "coverage-json",
        "command": probe.command,
        "probe": [*probe.command, "--version"],
    }
    data = measuring(threshold=0)
    data["coverage"].update(task="none", final="all")
    project.settings({**data, "targets": [target(coverage=tool)]})
    project.commit()
    run = project.check(base, phase=phase)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_tool_missing"]
    section = run.target("svc")["coverage"]
    assert section["status"] == "tool_missing"
    assert "--version" in section["detail"]
    assert probe.calls == []


def test_probe_command_that_cannot_start_means_the_tool_is_missing(project):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    tool = {"tool": "coverage-json", "command": ["no-such-tool"], "probe": ["no-such-tool", "-V"]}
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["coverage_tool_missing"]
    assert "no-such-tool -V" in run.target("svc")["coverage"]["detail"]


def test_target_without_a_coverage_tool_is_missing_the_tool(project):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    project.settings({**measuring(), "targets": [target()]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["coverage_tool_missing"]
    assert run.target("svc")["coverage"]["status"] == "tool_missing"


def test_missing_report_cannot_be_confirmed(project):
    base = project.commit()
    project.write("svc/a.py", lines(4))
    fake = project.fake(stderr="試験が始まりませんでした\n", exit=4)  # 報告を書かない
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_unreadable"]
    section = run.target("svc")["coverage"]
    assert section["status"] == "unreadable"
    assert "終了コード 4" in section["detail"]
    assert "試験が始まりませんでした" in section["detail"]
    assert section["detail"] in run.summary


def test_stale_report_is_not_read(project):
    # 前の走らせの報告が残っていても、道具が報告を書かなければ、確かめられなかったとする
    base = project.commit()
    project.write("svc/a.py", lines(4))
    project.write("svc/coverage.json", coverage_json({"a.py": ([1, 2, 3, 4], [])}))
    fake = project.fake()
    tool = coverage_tool(fake, report="coverage.json")
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    assert project.check(base).result["reasons"] == ["coverage_unreadable"]


def test_tool_runs_in_cwd_with_env_and_reads_the_report_from_there(project):
    base = project.commit()
    project.write("svc/src/a.py", lines(2))
    report = coverage_json({"src/a.py": ([1, 2], [])})
    fake = project.fake(write={"out/cov.json": report})
    tool = coverage_tool(fake, report="out/cov.json", env={"QUALITY_SAMPLE": "1"})
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert file_io.exists(project.root / "svc" / "out" / "cov.json")
    assert run.target("svc")["coverage"]["total"] == 2


def test_tool_cwd_can_differ_from_the_target_root(project):
    base = project.commit()
    project.write("svc/pkg/a.py", lines(2))
    # 道具はリポジトリの最上位で走り、報告のパスは、そこからの相対
    fake = project.fake(write={"coverage.json": coverage_json({"svc/pkg/a.py": ([1], [2])})})
    one = target(root="svc/pkg", coverage=coverage_tool(fake, cwd="."))
    project.settings({**measuring(threshold=50), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["missed"] == [{"file": "svc/pkg/a.py", "lines": [2]}]
    assert file_io.exists(project.root / "coverage.json")


def test_python_sample_report_paths_are_relative_to_the_repository(project):
    base = project.commit()
    project.copy_golden("python/project")
    fake = project.fake(write={"coverage.json": project.golden("python/coverage.json")})
    one = target(include=["pkg/**/*.py"], coverage=coverage_tool(fake))
    project.settings({**measuring("all"), "targets": [one]})
    project.commit()
    run = project.check(base)
    section = run.target("svc")["coverage"]
    assert section["status"] == "measured"
    assert (section["covered"], section["total"]) == (48, 49)
    # 除外した行(pragma: no cover の 32・33 行目)は、数えられる行に入らない
    assert section["missed"] == [{"file": "svc/pkg/calc.py", "lines": [19]}]
    assert run.code == 0


def test_two_targets_are_measured_separately_and_one_failure_fails_all(project):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    project.write("web/b.py", lines(2))
    good = project.fake(write={"coverage.json": coverage_json({"a.py": ([1, 2], [])})})
    bad = project.fake(write={"coverage.json": coverage_json({"b.py": ([], [1, 2])})})
    project.settings(
        {
            **measuring(),
            "targets": [
                target("svc", coverage=coverage_tool(good)),
                target("web", coverage=coverage_tool(bad)),
            ],
        }
    )
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_below"]
    assert run.target("svc")["reasons"] == []
    assert run.target("web")["reasons"] == ["coverage_below"]
    assert [t["name"] for t in run.result["targets"]] == ["svc", "web"]


# --- カバレッジの残り: lcov、確かめられなかった場合、同じ起動の使い回し(1.1、3.2、4.1) ----------


def test_typescript_sample_report_paths_are_relative_to_the_repository(project):
    base = project.commit()
    project.copy_golden("typescript/project")
    fake = project.fake(write={"coverage/lcov.info": project.golden("typescript/lcov.info")})
    one = target(
        "web",
        include=["src/**/*.ts"],
        exclude=["**/*.test.ts"],
        coverage=coverage_tool(fake, tool="lcov"),
    )
    project.settings({**measuring("all"), "targets": [one]})
    project.commit()
    run = project.check(base)
    section = run.target("web")["coverage"]
    assert section["status"] == "measured"
    assert (section["covered"], section["total"]) == (34, 35)
    assert section["missed"] == [{"file": "web/src/sample/calc.ts", "lines": [21]}]
    assert run.code == 0


def test_lcov_report_counts_the_diff_and_fails_below_the_threshold(project):
    project.write("web/a.ts", "export const a = 1\n")
    base = project.commit()
    project.write("web/a.ts", "export const a = 1\nexport const b = 2\nexport const c = 3\n")
    fake = project.fake(write={"out/lcov.info": lcov({"a.ts": ([1, 2], [3])})})
    one = target(
        "web", include=["**/*.ts"], coverage=coverage_tool(fake, "lcov", report="out/lcov.info")
    )
    project.settings({**measuring(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["coverage_below"]
    section = run.target("web")["coverage"]
    assert (section["covered"], section["total"]) == (1, 2)
    assert section["missed"] == [{"file": "web/a.ts", "lines": [3]}]


def unreadable(project: Project, tool: dict[str, Any]) -> dict[str, Any]:
    """対象 svc の 1 ファイルを足して確かめ、カバレッジの欄を返す(確かめられなかった、のはず)。"""
    base = project.commit()
    project.write("svc/a.py", lines(4))
    project.settings({**measuring(), "targets": [target(coverage=tool)]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_unreadable"]
    section = run.target("svc")["coverage"]
    assert section["status"] == "unreadable"
    assert (section["covered"], section["total"], section["missed"]) == (0, 0, [])
    return section


@pytest.mark.parametrize(
    ("tool", "report"),
    [
        ("coverage-json", coverage_json({"b.py": ([1, 2, 3, 4], [])})),
        ("lcov", lcov({"b.py": ([1, 2, 3, 4], [])})),
    ],
    ids=["coverage-json", "lcov"],
)
def test_file_missing_from_the_report_cannot_be_confirmed(project, tool, report):
    # 範囲のファイルが報告に載っていない(道具が別のフォルダをはかった、など)。100% にしない
    fake = project.fake(write={"report": report})
    section = unreadable(project, coverage_tool(fake, tool, report="report"))
    assert "svc/a.py" in section["detail"]
    assert "載っていません" in section["detail"]


@pytest.mark.parametrize(
    ("tool", "report"),
    [
        ("coverage-json", "{こわれた"),
        ("coverage-json", "[]"),
        ("coverage-json", '{"files": {"a.py": {"executed_lines": [1]}}}'),
        ("coverage-json", '{"files": {"a.py": {"executed_lines": 1, "missing_lines": 2}}}'),
        ("lcov", ""),
        ("lcov", "SF:a.py\nDA:1,1\n"),  # 記録の終わりが無い(書きかけ)
        ("lcov", "SF:a.py\nDA:x,1\nend_of_record\n"),
        ("lcov", "SF:a.py\nDA:1\nend_of_record\n"),
    ],
    ids=[
        "coverage-json-not-json",
        "coverage-json-list",
        "coverage-json-no-missing-lines",
        "coverage-json-lines-not-lists",
        "lcov-empty",
        "lcov-no-end-of-record",
        "lcov-line-not-a-number",
        "lcov-no-hit-count",
    ],
)
def test_broken_report_cannot_be_confirmed(project, tool, report):
    fake = project.fake(write={"report": report})
    section = unreadable(project, coverage_tool(fake, tool, report="report"))
    assert "報告" in section["detail"]


@pytest.mark.parametrize("tool", ["coverage-json", "lcov"])
def test_tool_that_writes_no_report_cannot_be_confirmed(project, tool):
    fake = project.fake(stderr="1 行目\n2 行目\n3 行目\n4 行目\n5 行目\n6 行目\n", exit=3)
    section = unreadable(project, coverage_tool(fake, tool))
    assert "終了コード 3" in section["detail"]
    # 標準エラーの終わりの 5 行を載せる
    assert "2 行目" in section["detail"]
    assert "6 行目" in section["detail"]
    assert "1 行目" not in section["detail"]


def test_failing_tool_with_a_report_is_still_read(project):
    # 試験が落ちても(終了コード 1)、報告が書かれていれば読む。試験の合否は、検証の別の確かめが見る
    base = project.commit()
    project.write("svc/a.py", lines(4))
    fake = project.fake(
        write={"coverage.json": coverage_json({"a.py": ([1, 2, 3, 4], [])})}, exit=1
    )
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["status"] == "measured"


def test_timeout_cannot_be_confirmed(project):
    fake = project.fake(
        hangs=True, write={"coverage.json": coverage_json({"a.py": ([1, 2, 3, 4], [])})}
    )
    section = unreadable(project, coverage_tool(fake, timeout_seconds=1))
    assert "時間切れ" in section["detail"]
    assert "1 秒" in section["detail"]


def test_command_that_cannot_start_cannot_be_confirmed(project):
    probe = project.fake()
    tool = {
        "tool": "coverage-json",
        "command": ["no-such-coverage-tool", "run"],
        "probe": [*probe.command, "--version"],
    }
    section = unreadable(project, tool)
    assert "no-such-coverage-tool run" in section["detail"]
    assert "起動できません" in section["detail"]


def test_same_launch_runs_once_for_several_targets(project):
    base = project.commit()
    project.write("svc/core/a.py", lines(2))
    project.write("svc/api/b.py", lines(2))
    report = coverage_json({"core/a.py": ([1, 2], []), "api/b.py": ([1], [2])})
    fake = project.fake(write={"coverage.json": report})
    tool = coverage_tool(fake, cwd="svc")
    project.settings(
        {
            **measuring(threshold=50),
            "targets": [
                target("core", root="svc", include=["core/**"], coverage=tool),
                target("api", root="svc", include=["api/**"], coverage=tool),
            ],
        }
    )
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("core")["coverage"]["total"] == 2
    assert run.target("api")["coverage"]["missed"] == [{"file": "svc/api/b.py", "lines": [2]}]
    assert len(fake.calls) == 1


@pytest.mark.parametrize("change", [{"env": {"MODE": "b"}}, {"cwd": "."}])
def test_different_launches_run_separately(project, change):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    project.write("svc/b.py", lines(2))
    files = {
        "a.py": ([1, 2], []),
        "b.py": ([1, 2], []),
        "svc/a.py": ([1, 2], []),
        "svc/b.py": ([1, 2], []),
    }
    fake = project.fake(
        write={"coverage.json": coverage_json(files), "other.json": coverage_json(files)}
    )
    tool = coverage_tool(fake, cwd="svc", env={"MODE": "a"})
    project.settings(
        {
            **measuring(),
            "targets": [
                target("one", root="svc", include=["a.py"], coverage=tool),
                target("two", root="svc", include=["b.py"], coverage={**tool, **change}),
            ],
        }
    )
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert len(fake.calls) == 2


def test_unreadable_run_is_also_reused(project):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    project.write("svc/b.py", lines(2))
    fake = project.fake(exit=1)
    tool = coverage_tool(fake, cwd="svc")
    project.settings(
        {
            **measuring(),
            "targets": [
                target("one", root="svc", include=["a.py"], coverage=tool),
                target("two", root="svc", include=["b.py"], coverage=tool),
            ],
        }
    )
    project.commit()
    run = project.check(base)
    assert run.target("one")["reasons"] == ["coverage_unreadable"]
    assert run.target("two")["reasons"] == ["coverage_unreadable"]
    assert len(fake.calls) == 1


# --- ミューテーションテスト(1.1、1.3、3.1、3.2、5.1、5.2) ----------


def mutated_project(project: Project, results: dict[str, str], **settings: Any) -> Any:
    """対象 svc に、結果 `results` を書く mutmut の偽の道具を置いた設定を書く。"""
    fake = project.fake(write={**MUTMUT_DONE, **results})
    one = target(mutation=mutation_tool(fake))
    data = {**mutating(), **settings, "targets": [one]}
    project.settings(data)
    return fake


def test_python_sample_mutants_are_read_by_file_and_line(project):
    base = project.commit()
    project.copy_golden("python/project")
    fake = project.fake(
        write={
            **MUTMUT_DONE,
            "mutants/pkg/calc.py.meta": project.golden("python/mutants/pkg/calc.py.meta"),
            "mutants/pkg/__init__.py.meta": project.golden("python/mutants/pkg/__init__.py.meta"),
        }
    )
    one = target(include=["pkg/**/*.py"], mutation=mutation_tool(fake))
    project.settings({**mutating("all"), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["survivors"]
    section = run.target("svc")["mutation"]
    assert section["scope"] == "all"
    assert section["status"] == "measured"
    assert section["killed"] == 55  # 気づいた 53 個と、時間切れ 2 個
    assert section["survived"] == 8  # 生き残った 5 個と、どの試験も通らない 3 個
    found = [(s["file"], s["line"], s["status"]) for s in section["survivors"]]
    assert found == [
        ("svc/pkg/calc.py", 5, "survived"),
        ("svc/pkg/calc.py", 7, "survived"),
        ("svc/pkg/calc.py", 13, "survived"),
        ("svc/pkg/calc.py", 13, "survived"),
        ("svc/pkg/calc.py", 19, "no_coverage"),
        ("svc/pkg/calc.py", 33, "no_coverage"),
        ("svc/pkg/calc.py", 33, "no_coverage"),
        ("svc/pkg/calc.py", 48, "survived"),
    ]
    # 壊し方は、道具の言葉のまま。除外した箇所(29 行目の pragma: no mutate)は、見逃しに入らない
    assert section["survivors"][0]["description"] == "x_clamp__mutmut_1"
    assert all(s["line"] != 29 for s in section["survivors"])
    # 道具には、範囲のファイルに当たるミュータントの名前の型を渡す
    assert fake.calls == [["run", "pkg.__init__.*", "pkg.x_*", "pkg.xǁ*", "pkg.calc.*"]]
    assert "svc/pkg/calc.py:5" in run.summary


def test_typescript_sample_mutants_are_read_by_file_and_line(project):
    base = project.commit()
    project.copy_golden("typescript/project")
    report = project.golden("typescript/mutation.json")
    fake = project.fake(write={"reports/mutation/mutation.json": report})
    one = target(
        "web",
        include=["src/**/*.ts"],
        exclude=["**/*.test.ts"],
        mutation=mutation_tool(fake, "stryker"),
    )
    project.settings({**mutating("all"), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["survivors"]
    section = run.target("web")["mutation"]
    assert section["status"] == "measured"
    assert section["killed"] == 66  # Killed 64 個と、Timeout 2 個
    assert section["survived"] == 9  # Survived 5 個と、NoCoverage 4 個
    assert [(s["line"], s["status"]) for s in section["survivors"]] == [
        (4, "survived"),
        (7, "survived"),
        (14, "survived"),
        (20, "no_coverage"),
        (21, "no_coverage"),
        (37, "no_coverage"),
        (38, "no_coverage"),
        (50, "survived"),
        (50, "survived"),
    ]
    assert {s["file"] for s in section["survivors"]} == {"web/src/sample/calc.ts"}
    # 除外した箇所(33 行目の Stryker disable。状態は Ignored)は、見逃しに入らない
    assert all(s["line"] != 33 for s in section["survivors"])
    assert fake.calls == [["--mutate", "src/sample/calc.ts", "--reporters", "json"]]


def test_diff_scope_counts_the_mutants_of_the_changed_functions(project):
    # 範囲が「差分」なら、変えた関数 f の書き換えを、変えていない行の物も含めて全部数え、
    # 変えていない関数 g は走らせない(mutation-by-function の 1.1、2.1)
    source = "def f():\n    v2 = 2\n    v3 = 3\n\n\ndef g():\n    v7 = 7\n"
    project.write("svc/m.py", source)
    base = project.commit()
    project.write("svc/m.py", source.replace("v2 = 2", "v2 = 20"))
    mutants = {"m.x_f__mutmut_1": [2, 2, 1], "m.x_f__mutmut_2": [3, 3, 1]}
    fake = project.fake(mutmut={"files": {"m.py": {**mutants, "m.x_g__mutmut_1": [7, 7, 0]}}})
    one = target(mutation=mutation_tool(fake))
    project.settings({**mutating("diff", "all"), "targets": [one]})
    project.commit()
    changed = project.check(base, phase="task")
    assert changed.code == 0
    section = changed.target("svc")["mutation"]
    assert (section["scope"], section["status"]) == ("diff", "measured")
    assert (section["killed"], section["survived"], section["survivors"]) == (2, 0, [])
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]
    # 同じ入力で範囲を「全体」にすると、変えていない関数 g の見逃しで不合格
    whole = project.check(base, phase="final")
    assert whole.code == 1
    assert whole.result["reasons"] == ["survivors"]
    assert whole.target("svc")["mutation"]["killed"] == 2
    assert whole.target("svc")["mutation"]["survivors"] == [
        {"file": "svc/m.py", "line": 7, "status": "survived", "description": "x_g__mutmut_1"}
    ]
    assert fake.calls[1] == ["run", "m.*"]


def test_survivor_on_an_added_line_fails_in_diff_scope(project):
    project.write("svc/m.py", function(3))
    base = project.commit()
    project.write("svc/m.py", function(4))
    mutated_project(project, {"mutants/m.py.meta": mutmut_meta("m", [(1, 1), (4, 0)])})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.target("svc")["reasons"] == ["survivors"]
    assert run.target("svc")["mutation"]["survived"] == 1
    # 変えた関数の、変えていない行(1 行目)の書き換えも数える
    assert run.target("svc")["mutation"]["killed"] == 1


@pytest.mark.parametrize(("added", "counted"), [(1, 0), (2, 1), (5, 1), (7, 1), (8, 0)])
def test_mutant_spanning_lines_counts_when_its_function_changed(project, added, counted):
    # 2〜7 行目の関数 f の中の、3 行目から 6 行目にまたがるミュータント。範囲が「差分」なら、
    # f のどの行を変えても数え、f の外(1・8 行目)だけを変えたら数えない
    text = [f"export const v{number} = {number}\n" for number in range(1, 9)]
    project.write("web/a.ts", "".join(text))
    base = project.commit()
    text[added - 1] = "export const changed = 0\n"
    project.write("web/a.ts", "".join(text))
    fake = project.fake(stryker={"files": {"a.ts": [{"start": 3, "end": 6, "status": "Survived"}]}})
    one = target(
        "web",
        include=["**/*.ts"],
        mutation=mutation_tool(fake, "stryker"),
        function_size=spanned(project, {"a.ts": [[2, 7, "f"]]}),
    )
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    assert project.check(base).target("web")["mutation"]["survived"] == counted


def test_only_files_in_scope_are_given_to_the_tool(project):
    project.write("svc/src/pkg/old.py", function(2))
    base = project.commit()
    project.write("svc/src/pkg/new.py", function(2))
    project.write("svc/top.py", function(2))
    fake = mutated_project(
        project,
        {
            "mutants/src/pkg/new.py.meta": mutmut_meta("pkg.new", [(1, 1)]),
            "mutants/src/pkg/old.py.meta": mutmut_meta("pkg.old", [(1, 0)]),
            "mutants/top.py.meta": mutmut_meta("top", [(2, 1)]),
        },
        **mutating("diff", "all"),
    )
    project.commit()
    assert project.check(base, phase="task").code == 0
    # 範囲が「差分」なら、変えた関数の名前の型だけを渡す。mutmut は、名前の頭の `src.` を落とす
    assert fake.calls == [["run", "pkg.new.x_f__mutmut_*", "top.x_f__mutmut_*"]]
    assert project.check(base, phase="final").code == 1
    assert fake.calls[1] == ["run", "pkg.new.*", "pkg.old.*", "top.*"]


def test_mutmut_exit_codes_are_read_as_six_states(project):
    base = project.commit()
    project.write("svc/m.py", function(20))
    killed = [1, 3, 37, -11, -9]
    timeout = [36, 24, -24, 152, 255]
    codes = [*killed, *timeout, 0, 5, 33, 34, 2]  # 2 は表に無い値
    meta = mutmut_meta("m", [(number, code) for number, code in enumerate(codes, start=1)])
    mutated_project(project, {"mutants/m.py.meta": meta})
    project.commit()
    section = project.check(base).target("svc")["mutation"]
    # 時間切れは「気づいた」に数え、飛ばした物(34)は数えない
    assert section["killed"] == 10
    # 表に無い値は、気づいたと言えないので、見逃しに数える
    assert [(s["line"], s["status"]) for s in section["survivors"]] == [
        (11, "survived"),
        (12, "no_coverage"),
        (13, "no_coverage"),
        (15, "survived"),
    ]
    assert section["survived"] == 4


@pytest.mark.parametrize("scope", ["all", "diff"])
def test_stryker_states_are_read_as_six_states(project, scope):
    base = project.commit()
    project.write("web/a.ts", "export const a = 1\n" * 8)
    states = [
        "Killed",
        "Timeout",
        "Survived",
        "NoCoverage",
        "CompileError",
        "RuntimeError",
        "Ignored",
        "Pending",
    ]
    if scope == "diff":
        # 範囲が「差分」では、Pending は走らなかった物(確かめられなかった)。別の試験で見る
        states = states[:-1]
    mutants = [(number, number, state) for number, state in enumerate(states, start=1)]
    fake = project.fake(write={"out.json": stryker_report({"a.ts": mutants})})
    tool = mutation_tool(fake, "stryker", report="out.json")
    one = target("web", include=["*.ts"], mutation=tool, function_size=spanned(project))
    project.settings({**mutating(scope), "targets": [one]})
    project.commit()
    section = project.check(base).target("web")["mutation"]
    assert section["killed"] == 2
    # 作れなかった物(CompileError・RuntimeError)と除外した物(Ignored)は数えない。
    # 範囲が「全体」では、表に無い状態(Pending)は、見逃しに数える
    assert [(s["line"], s["status"]) for s in section["survivors"]] == [
        (3, "survived"),
        (4, "no_coverage"),
        *([(8, "survived")] if scope == "all" else []),
    ]
    assert section["survivors"][0]["description"] == "ConditionalExpression: true"


def unmeasured(
    project: Project, tool: dict[str, Any], name: str = "svc", scope: str = "diff"
) -> dict[str, Any]:
    """1 ファイル(関数 f)を足して範囲 scope で確かめ、ミューテーションテストの欄
    (確認できなかった)を返す。"""
    base = project.commit()
    project.write(f"{name}/m.py", function(3))
    # TypeScript の範囲は、oxlint の関数の範囲で決める
    spans = spanned(project, {"m.py": [[1, 3, "f"]]}) if tool["tool"] == "stryker" else None
    keys = {"function_size": spans} if spans else {}
    project.settings({**mutating(scope), "targets": [target(name, mutation=tool, **keys)]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    section = run.target(name)["mutation"]
    assert section["status"] == "unreadable"
    assert (section["killed"], section["survived"], section["survivors"]) == (0, 0, [])
    assert section["detail"] in run.summary
    return section


@pytest.mark.parametrize(
    "write",
    [
        {"reports/mutation/mutation.json": stryker_report({"m.py": []})},
        {"reports/mutation/mutation.json": stryker_report({})},
    ],
    ids=["stryker", "stryker-no-files"],
)
def test_no_mutants_at_all_cannot_be_confirmed(project, write):
    # 範囲が「全体」で、範囲にファイルがあるのに、ミュータントが 1 つも無い(道具が別の物を
    # 走らせた、など)。範囲が「差分」は、範囲の書き換えが 0 個なら測れた(4.2)、範囲の単位の
    # ファイルが報告に無ければ確かめられなかった(4.1)。test_kiro_quality_by_function.py で見る
    tool = mutation_tool(project.fake(write=write), "stryker")
    section = unmeasured(project, tool, scope="all")
    assert "0 個" in section["detail"]


def test_mutmut_without_mutants_in_the_changed_function_is_measured(project):
    # mutmut が書き換えを作らない関数(デコレータの付いた関数など)だけを変えたら、範囲に書き換えが
    # 無いので、見逃し 0 で測れた(mutation-by-function の 4.2)
    fake = project.fake(write={**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", [])})
    base = project.commit()
    project.write("svc/m.py", function(3))
    one = target(mutation=mutation_tool(fake))
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    section = run.target("svc")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 0, 0)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]


@pytest.mark.parametrize(
    ("tool", "write"),
    [
        ("mutmut", {}),
        ("mutmut", {**MUTMUT_DONE, "mutants/m.py.meta": "{こわれた"}),
        ("mutmut", {**MUTMUT_DONE, "mutants/m.py.meta": "[]"}),
        ("mutmut", {**MUTMUT_DONE, "mutants/m.py.meta": '{"exit_code_by_key": {"m.x": 1}}'}),
        ("stryker", {}),
        ("stryker", {"reports/mutation/mutation.json": "{こわれた"}),
        ("stryker", {"reports/mutation/mutation.json": '{"files": []}'}),
        ("stryker", {"reports/mutation/mutation.json": '{"files": {"m.py": {"mutants": [{}]}}}'}),
    ],
)
def test_failed_or_broken_mutation_results_cannot_be_confirmed(project, tool, write):
    fake = project.fake(write=write, stderr="道具が落ちました\n", exit=2)
    section = unmeasured(project, mutation_tool(fake, tool))
    assert "終了コード 2" in section["detail"]
    assert "道具が落ちました" in section["detail"]


@pytest.mark.parametrize("tool", ["mutmut", "stryker"])
def test_mutation_timeout_cannot_be_confirmed(project, tool):
    section = unmeasured(project, mutation_tool(project.fake(hangs=True), tool, timeout_seconds=1))
    assert "時間切れ" in section["detail"]


@pytest.mark.parametrize("tool", ["mutmut", "stryker"])
def test_stale_mutation_results_are_removed_before_the_run(project, tool):
    # 前の走らせの結果が残っていても、道具が結果を書かなければ、確認できなかったとする
    project.write("svc/mutants/mutmut-stats.json", "{}")
    project.write("svc/mutants/m.py.meta", mutmut_meta("m", [(1, 1)]))
    old = stryker_report({"m.py": [(1, 1, "Killed")]})
    project.write("svc/reports/mutation/mutation.json", old)
    unmeasured(project, mutation_tool(project.fake(), tool))
    if tool == "mutmut":
        assert not file_io.exists(project.root / "svc" / "mutants")
    else:
        assert not file_io.exists(project.root / "svc" / "reports" / "mutation" / "mutation.json")


def test_an_old_result_is_not_read_when_another_part_of_the_folder_cannot_be_removed(project):
    # 前の結果のフォルダの一部が消せなくても、古い .meta(全部倒した)を今の結果として読まない
    project.write("svc/mutants/mutmut-stats.json", "{}")
    project.write("svc/mutants/a-locked/kept", "x")
    project.write("svc/mutants/m.py.meta", mutmut_meta("m", [(1, 1)]))
    file_io.chmod(project.root / "svc" / "mutants" / "a-locked", 0o500)
    unmeasured(project, mutation_tool(project.fake(), "mutmut"))
    assert not file_io.exists(project.root / "svc" / "mutants" / "m.py.meta")


def test_mutmut_results_folder_can_be_set_with_report(project):
    base = project.commit()
    project.write("svc/m.py", function(2))
    results = {
        "../svc-mutants/mutmut-stats.json": "{}",
        "../svc-mutants/m.py.meta": mutmut_meta("m", [(1, 1), (2, 1)]),
    }
    fake = project.fake(write=results)
    tool = mutation_tool(fake, report="../svc-mutants")
    project.settings({**mutating(), "targets": [target(mutation=tool)]})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["mutation"]["killed"] == 2


def test_mutmut_runs_even_when_the_old_results_cannot_be_removed(project):
    # 前の結果のフォルダがリンクだと削除できない。それでも道具を走らせ、書かれた結果を読む
    old = project.base / "old-mutants"
    file_io.make_dir(old)
    file_io.write_text_atomic(old / "mutmut-stats.json", "{}")
    base = project.commit()
    project.write("svc/m.py", function(2))
    results = {**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", [(1, 1), (2, 1)])}
    tool = mutation_tool(project.fake(write=results))
    project.settings({**mutating(), "targets": [target(mutation=tool)]})
    project.commit()
    file_io.make_symlink(project.root / "svc" / "mutants", old)
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["mutation"]["killed"] == 2


@pytest.mark.parametrize("report", ["../../outside", ".", "..", "pkg"])
@pytest.mark.parametrize("scope", ["all", "diff"])
def test_mutmut_never_removes_a_folder_that_is_not_its_own(project, report, scope):
    # 結果のフォルダは走らせる前に削除するので、mutmut の物と分かるフォルダだけを削除する。
    # 範囲が「全体」(ファイルの単位で走らせる)でも「差分」(関数の単位で走らせる)でも
    project.write("svc/pkg/keep.py", lines(1))
    outside = project.base / "outside"
    file_io.make_dir(outside)
    file_io.write_text_atomic(outside / "keep.txt", "残す\n")
    fake = project.fake(write={**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", [(1, 1)])})
    section = unmeasured(project, mutation_tool(fake, report=report), scope=scope)
    assert "削除しません" in section["detail"]
    assert fake.calls == []
    assert file_io.exists(outside / "keep.txt")
    assert file_io.exists(project.root / "svc" / "pkg" / "keep.py")
    assert file_io.exists(project.root / "svc" / "m.py")


def test_mutation_is_skipped_or_empty_without_running_the_tool(project):
    project.write("svc/m.py", lines(3))
    fake = mutated_project(
        project, {"mutants/m.py.meta": mutmut_meta("m", [(1, 0)])}, **mutating("none", "diff")
    )
    base = project.commit()
    project.write("docs/guide.md", "# 手引き\n")
    project.commit()
    skipped = project.check(base, phase="task")
    assert skipped.code == 0
    assert skipped.target("svc")["mutation"]["status"] == "skipped"
    # 範囲にファイルが無い(文書だけの変更)
    empty = project.check(base, phase="final")
    assert empty.code == 0
    assert empty.target("svc")["mutation"]["status"] == "empty"
    assert fake.calls == []


@pytest.mark.parametrize("phase", ["task", "final"])
def test_missing_mutation_tool_fails_even_in_the_skipped_phase(project, phase):
    base = project.commit()
    project.write("svc/m.py", lines(3))
    fake = project.fake(version=1)
    data = {**mutating("none", "diff"), "targets": [target(mutation=mutation_tool(fake))]}
    project.settings(data)
    project.commit()
    run = project.check(base, phase=phase)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_tool_missing"]
    section = run.target("svc")["mutation"]
    assert section["status"] == "tool_missing"
    assert section["detail"].count("--version") == 1
    assert fake.calls == []


def default_mutation_project(project: Project, fake: Any) -> str:
    """ミューテーションテストの範囲を書かない設定(既定の値)で、svc/m.py を足す。基準を返す。"""
    base = project.commit()
    project.write("svc/m.py", function(3))
    project.settings(
        {
            "coverage": {"task": "none", "final": "none"},
            "rules": {"function_size_tool": False},
            "targets": [target(mutation=mutation_tool(fake))],
        }
    )
    project.commit()
    return base


def test_default_settings_do_not_run_mutation_at_the_task_verification(project):
    # 既定: タスクの検証は「なし」。道具があっても、走らせない
    fake = project.fake(write={**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", [(1, 0)])})
    run = project.check(default_mutation_project(project, fake), phase="task")
    assert run.code == 0
    assert run.result["settings"]["mutation"] == {"task": "none", "final": "diff"}
    section = run.target("svc")["mutation"]
    assert (section["scope"], section["status"]) == ("none", "skipped")
    assert fake.calls == []


def test_default_settings_measure_the_diff_at_the_final_verification(project):
    # 既定: 最終の検証は差分。見逃しがあれば不合格
    fake = project.fake(write={**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", [(1, 0)])})
    run = project.check(default_mutation_project(project, fake), phase="final")
    assert run.code == 1
    assert run.result["reasons"] == ["survivors"]
    section = run.target("svc")["mutation"]
    assert (section["scope"], section["status"]) == ("diff", "measured")
    assert len(fake.calls) == 1


@pytest.mark.parametrize("phase", ["task", "final"])
def test_default_settings_fail_without_the_mutation_tool_in_both_phases(project, phase):
    # 最終の検証ではかる設定なので、道具が無ければ、タスクの検証でも不合格のまま
    fake = project.fake(version=1)
    run = project.check(default_mutation_project(project, fake), phase=phase)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_tool_missing"]
    assert run.target("svc")["mutation"]["status"] == "tool_missing"


def test_each_target_runs_the_mutation_tool_with_its_own_files(project):
    base = project.commit()
    project.write("svc/a.py", function(2))
    project.write("svc/b.py", function(2))
    results = {
        "mutants/a.py.meta": mutmut_meta("a", [(1, 1)]),
        "mutants/b.py.meta": mutmut_meta("b", [(1, 0)]),
    }
    fake = project.fake(write={**MUTMUT_DONE, **results})
    tool = mutation_tool(fake)
    project.settings(
        {
            **mutating(),
            "targets": [
                target("one", root="svc", include=["a.py"], mutation=tool),
                target("two", root="svc", include=["b.py"], mutation=tool),
            ],
        }
    )
    project.commit()
    run = project.check(base)
    assert run.target("one")["reasons"] == []
    assert run.target("two")["reasons"] == ["survivors"]
    assert fake.calls == [["run", "a.x_f__mutmut_*"], ["run", "b.x_f__mutmut_*"]]


# --- 関数の大きさ(2.5、2.6、6.1、6.2、8.3) ----------


def python_sample(project: Project, **settings: Any) -> tuple[str, Any]:
    """Python の見本のプロジェクトを基準のコミットに置き、ruff の見本を出す偽の道具を設定する。"""
    project.copy_golden("python/project")
    fake = project.fake(stdout=project.golden("python/ruff.json"), exit=1)
    one = target(include=["pkg/**/*.py"], function_size=size_tool(fake))
    project.settings({**sizing(**settings), "targets": [one]})
    return project.commit(), fake


def edit_line(project: Project, path: str, number: int, text: str) -> None:
    """ファイルの 1 行を書き換える(行の数は変えない)。"""
    rows = file_io.read_text(project.root / path).splitlines(keepends=True)
    rows[number - 1] = text + "\n"
    project.write(path, "".join(rows))


def violations(run: Any, name: str = "svc") -> list[tuple[str, int, str, int, int]]:
    found = run.target(name)["function_size"]["violations"]
    return [(v["function"], v["line"], v["metric"], v["value"], v["limit"]) for v in found]


@pytest.mark.parametrize("phase", ["task", "final"])
def test_violation_in_a_changed_function_fails(project, phase):
    base, fake = python_sample(project)
    edit_line(project, "svc/pkg/calc.py", 37, "    return a + b + c + d + e + f + 0")
    project.commit()
    # 検証の種類や範囲の設定(ここでは、どれも「なし」)によらず、いつも行う
    run = project.check(base, phase=phase)
    assert run.code == 1
    assert run.result["reasons"] == ["function_too_large"]
    assert run.target("svc")["function_size"] == {
        "status": "measured",
        "violations": [
            {
                "file": "svc/pkg/calc.py",
                "function": "wide",
                "line": 36,
                "metric": "arguments",
                "value": 6,
                "limit": 5,
            }
        ],
    }
    assert "svc/pkg/calc.py:36" in run.summary
    assert "wide" in run.summary


def test_violations_in_unchanged_functions_pass(project):
    base, fake = python_sample(project)
    # 変えたのは、違反の無い関数 label と、関数の外の 1 行目だけ
    edit_line(project, "svc/pkg/calc.py", 1, '"""見本(変えた)。"""')
    edit_line(project, "svc/pkg/calc.py", 15, '    return "tiny"')
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["function_size"] == {"status": "measured", "violations": []}
    assert len(fake.calls) == 1


def test_violation_belongs_to_the_innermost_function(project):
    base, _ = python_sample(project)
    # 45 行目は、メソッド walk の中の、入れ子の関数 visit の中
    edit_line(project, "svc/pkg/calc.py", 45, "                if cell or 0:")
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["function_too_large"]
    # 入れ子の深さ(44 行目)は visit の違反で、walk の違反ではない。walk も変えた関数(範囲が重なる)
    assert violations(run) == [
        ("walk", 41, "complexity", 6, 4),
        ("visit", 42, "complexity", 5, 4),
        ("visit", 44, "nesting", 4, 3),
    ]


def test_outer_function_changed_outside_the_inner_one(project):
    base, _ = python_sample(project)
    # 51 行目は walk の中で、visit の外
    edit_line(project, "svc/pkg/calc.py", 51, "        return [visit(row) for row in rows if row]")
    project.commit()
    assert violations(project.check(base)) == [("walk", 41, "complexity", 6, 4)]


def test_linter_gets_the_limits_and_only_the_changed_target_files(project):
    project.write("svc/pkg/other.py", "def f():\n    return 1\n")
    project.write("svc/scripts/tool.py", "def g():\n    return 1\n")
    limits = {"complexity": 7, "statements": 30, "arguments": 4, "nesting": 2}
    base, fake = python_sample(project, function_size=limits)
    edit_line(project, "svc/pkg/calc.py", 15, '    return "tiny"')
    edit_line(project, "svc/scripts/tool.py", 2, "    return 2")  # 対象の型に合わない
    project.write("docs/a.md", "文書\n")
    project.commit()
    project.check(base)
    [args] = fake.calls
    assert args[0] == "check"
    assert "--isolated" in args  # プロジェクトの lint の設定を読まない
    assert args[args.index("--select") + 1] == "C901,PLR0913,PLR0915,PLR1702"
    assert args[args.index("--output-format") + 1] == "json"
    configs = [args[i + 1] for i, arg in enumerate(args) if arg == "--config"]
    assert configs == [
        "lint.mccabe.max-complexity=7",
        "lint.pylint.max-args=4",
        "lint.pylint.max-statements=30",
        "lint.pylint.max-nested-blocks=2",
    ]
    assert args[-1] == "pkg/calc.py"
    assert "pkg/other.py" not in args
    assert "scripts/tool.py" not in args


def test_no_changed_target_file_runs_no_linter(project):
    base, fake = python_sample(project)
    project.write("docs/a.md", "文書\n")
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["function_size"] == {"status": "empty", "violations": []}
    assert fake.calls == []


def typescript_sample(project: Project) -> tuple[str, Any]:
    """TypeScript の見本を基準のコミットに置き、oxlint の 2 回の出力を出す偽の道具を設定する。"""
    project.copy_golden("typescript/project")
    outputs = [
        project.golden("typescript/oxlint-limits.json"),
        project.golden("typescript/oxlint-zero.json"),
    ]
    fake = project.fake(stdouts=outputs, exit=1)
    one = target(
        "web",
        include=["src/**/*.ts"],
        exclude=["**/*.test.ts"],
        function_size=size_tool(fake, "oxlint"),
    )
    project.settings({**sizing(), "targets": [one]})
    return project.commit(), fake


def test_typescript_violations_belong_to_the_arrow_function(project):
    base, fake = typescript_sample(project)
    # 53 行目は、メソッド walk の中の、名前の無いアロー関数(47〜59 行目)の中
    edit_line(project, "web/src/sample/calc.ts", 53, "              total += 2")
    project.commit()
    run = project.check(base)
    assert run.result["reasons"] == ["function_too_large"]
    assert violations(run, "web") == [
        ("(anonymous)", 47, "complexity", 5, 4),
        ("(anonymous)", 47, "statements", 7, 5),
        ("(anonymous)", 52, "nesting", 4, 3),
    ]
    assert {v["file"] for v in run.target("web")["function_size"]["violations"]} == {
        "web/src/sample/calc.ts"
    }
    # 2 回走らせる(上限つき、複雑度 0)。どちらも、設定のファイルと変えたファイルを渡す
    assert len(fake.calls) == 2
    for args in fake.calls:
        assert args[0] == "-c"
        assert args[2:] == ["--format", "json", "--no-ignore", "src/sample/calc.ts"]


def test_typescript_named_function_and_method(project):
    base, _ = typescript_sample(project)
    edit_line(project, "web/src/sample/calc.ts", 42, "  return a + b + c + d + e + f + 0")
    # 60 行目は、メソッド walk の中(アロー関数 visit の外)。walk 自身に違反は無い
    edit_line(project, "web/src/sample/calc.ts", 60, "    return rows.map((row) => visit(row) + 0)")
    project.commit()
    assert violations(project.check(base), "web") == [("wide", 41, "arguments", 6, 5)]


def test_typescript_function_end_is_counted_in_bytes(project):
    base, _ = typescript_sample(project)
    # long は 72〜80 行目。前の行に全角の文字があっても、関数の終わりの行を読み違えない
    rows = file_io.read_text(project.root / "web/src/sample/calc.ts").splitlines()
    last = next(n for n, row in enumerate(rows, start=1) if n > 72 and row == "}")
    edit_line(project, "web/src/sample/calc.ts", last - 1, rows[last - 2] + " // 変えた")
    project.commit()
    assert violations(project.check(base), "web") == [("long", 72, "statements", 7, 5)]


@pytest.mark.parametrize(
    ("rule", "code", "reasons"), [(True, 1, ["size_tool_missing"]), (False, 0, [])]
)
def test_missing_size_tool_follows_the_rule(project, rule, code, reasons):
    base = project.commit()
    project.write("svc/a.py", lines(2))
    probe = project.fake(version=1)
    one = target(function_size=size_tool(probe))
    project.settings({**sizing(rules={"function_size_tool": rule}), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == code
    assert run.result["reasons"] == reasons
    section = run.target("svc")["function_size"]
    assert section["status"] == "tool_missing"
    assert "--version" in section["detail"]
    assert probe.calls == []


def unsized(project: Project, tool: dict[str, Any], text: str = "def f():\n    return 1\n") -> Any:
    """1 ファイルを足して確かめ、関数の大きさの欄(確認できなかった、のはず)を返す。"""
    base = project.commit()
    project.write("svc/a.py", text)
    # 決まり function_size_tool が無効でも、確認できなかったことは不合格
    data = sizing(rules={"function_size_tool": False})
    project.settings({**data, "targets": [target(function_size=tool)]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["size_unreadable"]
    section = run.target("svc")["function_size"]
    assert section["status"] == "unreadable"
    assert section["violations"] == []
    assert section["detail"] in run.summary
    return section


@pytest.mark.parametrize("tool", ["ruff", "oxlint"])
@pytest.mark.parametrize(
    "spec",
    [
        {"stdout": "[]", "stderr": "設定を読み込めません\n", "exit": 2},
        {"stdout": "こわれた出力"},
        {"stdout": '{"unknown": 1}'},
        {"stdout": '[{"code": "C901"}]'},
    ],
)
def test_linter_failure_or_broken_output_cannot_be_confirmed(project, tool, spec):
    section = unsized(project, size_tool(project.fake(**spec), tool))
    assert tool in section["detail"]


def test_broken_oxlint_diagnostics_cannot_be_confirmed(project):
    broken = '{"diagnostics": [{"code": "eslint(complexity)", "filename": "a.py"}]}'
    section = unsized(project, size_tool(project.fake(stdout=broken), "oxlint"))
    assert "oxlint" in section["detail"]


def test_failed_linter_names_the_exit_code_and_stderr(project):
    fake = project.fake(stdout="", stderr="設定を読み込めません\n", exit=2)
    section = unsized(project, size_tool(fake))
    assert "終了コード 2" in section["detail"]
    assert "設定を読み込めません" in section["detail"]


@pytest.mark.parametrize("tool", ["ruff", "oxlint"])
def test_linter_timeout_cannot_be_confirmed(project, tool):
    fake = project.fake(hangs=True, stdout="[]")
    section = unsized(project, size_tool(fake, tool, timeout_seconds=1))
    assert "時間切れ" in section["detail"]


def test_python_file_that_cannot_be_parsed_cannot_be_confirmed(project):
    # 関数の範囲を取れない
    section = unsized(project, size_tool(project.fake(stdout="[]")), text="def f(:\n")
    assert "svc/a.py" in section["detail"] or "ruff" in section["detail"]


# --- 新しく足された除外コメント(2.6、7.1〜7.6) ----------


def commented(project: Project, name: str = "svc", **settings: Any) -> None:
    """対象に 3 つの計測の道具を設定する(svc は Python の道具、web は TypeScript の道具)。

    範囲はどれも「なし」にして、除外コメントだけを確かめる。リンタは、違反なしを返す偽の道具。
    """
    python = name == "svc"
    lint = project.fake(stdout="[]" if python else '{"diagnostics": [], "number_of_files": 1}')
    other = project.fake()
    one = target(
        name,
        include=["**/*.py" if python else "**/*.ts"],
        coverage=coverage_tool(other, "coverage-json" if python else "lcov"),
        mutation=mutation_tool(other, "mutmut" if python else "stryker"),
        function_size=size_tool(lint, "ruff" if python else "oxlint"),
    )
    project.settings({**scopes(), **settings, "targets": [one]})


def exclusions(project: Project, path: str, text: str, **settings: Any) -> Any:
    """ファイルに中身を足して確かめ、結果を返す。"""
    name = path.split("/")[0]
    commented(project, name, **settings)
    base = project.commit()
    project.write(path, text)
    project.commit()
    return project.check(base)


PYTHON_MARKERS = [
    ("x = 1  # pragma: no cover", "coverage", "pragma: no cover"),
    ("x = 1  # pragma: no branch", "coverage", "pragma: no branch"),
    ("x = 1  # PRAGMA: NO COVER", "coverage", "pragma: no cover"),
    ("x = 1  # pragma: no mutate", "mutation", "pragma: no mutate"),
    ("x = 1  # noqa", "lint", "noqa"),
    ("x = 1  # noqa: C901", "lint", "noqa"),
    ("x = 1  # noqa: E501, PLR0913", "lint", "noqa"),
    ("x = 1  # NOQA:PLR0915", "lint", "noqa"),
    ("# ruff: noqa", "lint", "noqa"),
    ("# ruff: noqa: PLR1702", "lint", "noqa"),
]
TYPESCRIPT_MARKERS = [
    ("/* v8 ignore next */", "coverage", "v8 ignore"),
    ("/* v8 ignore next 3 */", "coverage", "v8 ignore"),
    ("/* v8 ignore start */", "coverage", "v8 ignore"),
    ("/* c8 ignore next */", "coverage", "c8 ignore"),
    ("/* istanbul ignore next */", "coverage", "istanbul ignore"),
    ("const x = 1 /* istanbul ignore if */", "coverage", "istanbul ignore"),
    ("// Stryker disable next-line all", "mutation", "Stryker disable"),
    ("// Stryker disable all", "mutation", "Stryker disable"),
    ("// Stryker disable next-line StringLiteral,BooleanLiteral", "mutation", "Stryker disable"),
    ("// eslint-disable-next-line complexity", "lint", "eslint-disable"),
    ("// oxlint-disable-next-line max-params", "lint", "eslint-disable"),
    ("const x = 1 // eslint-disable-line max-depth, no-console", "lint", "eslint-disable"),
    ("// eslint-disable-next-line eslint/max-statements", "lint", "eslint-disable"),
    ("/* eslint-disable */", "lint", "eslint-disable"),
    ("// eslint-disable-next-line", "lint", "eslint-disable"),
]


@pytest.mark.parametrize(("line", "kind", "marker"), PYTHON_MARKERS)
def test_new_python_exclusion_without_reason_fails_and_is_listed(project, line, kind, marker):
    run = exclusions(project, "svc/a.py", f"y = 0\n{line}\n")
    assert run.code == 1
    assert run.result["reasons"] == ["exclusion_without_reason"]
    assert run.target("svc")["exclusions"] == [
        {"file": "svc/a.py", "line": 2, "kind": kind, "marker": marker, "reason": None}
    ]
    assert "svc/a.py:2" in run.summary
    assert marker in run.summary


@pytest.mark.parametrize(("line", "kind", "marker"), TYPESCRIPT_MARKERS)
def test_new_typescript_exclusion_without_reason_fails_and_is_listed(project, line, kind, marker):
    run = exclusions(project, "web/a.ts", f"export const y = 0\n{line}\n")
    assert run.code == 1
    assert run.result["reasons"] == ["exclusion_without_reason"]
    assert run.target("web")["exclusions"] == [
        {"file": "web/a.ts", "line": 2, "kind": kind, "marker": marker, "reason": None}
    ]


SAME_LINE_REASONS = [
    ("svc/a.py", "x = 1  # pragma: no cover - 起動のときだけ通る", "起動のときだけ通る"),
    ("svc/a.py", "x = 1  # pragma: no cover: 起動のときだけ通る", "起動のときだけ通る"),
    ("svc/a.py", "x = 1  # pragma: no branch — 型の検査のための枝", "型の検査のための枝"),
    ("svc/a.py", "x = 1  # pragma: no mutate: 文面は試験で見ない", "文面は試験で見ない"),
    ("svc/a.py", "x = 1  # pragma: no mutate 文面は試験で見ない", "文面は試験で見ない"),
    (
        "svc/a.py",
        "x = 1  # noqa: PLR0913 -- 約束の形で、引数を減らせない",
        "約束の形で、引数を減らせない",
    ),
    ("svc/a.py", "x = 1  # noqa -- generated code", "generated code"),
    ("web/a.ts", "/* v8 ignore next 3 -- 起動のときだけ通る */", "起動のときだけ通る"),
    ("web/a.ts", "/* istanbul ignore next: 起動のときだけ通る */", "起動のときだけ通る"),
    ("web/a.ts", "// Stryker disable next-line all: 文面は試験で見ない", "文面は試験で見ない"),
    ("web/a.ts", "// eslint-disable-next-line max-params -- 約束の形", "約束の形"),
    ("web/a.ts", "{/* eslint-disable-next-line complexity -- 表の形 */}", "表の形"),
]


SAME_LINE_REASON_IDS = [
    "py-no-cover-dash",
    "py-no-cover-colon",
    "py-no-branch-em-dash",
    "py-no-mutate-colon",
    "py-no-mutate-space",
    "py-noqa-rule-double-dash",
    "py-noqa-english-reason",
    "ts-v8-ignore",
    "ts-istanbul-ignore",
    "ts-stryker-disable",
    "ts-eslint-disable-line",
    "tsx-eslint-disable-in-braces",
]


@pytest.mark.parametrize(("path", "line", "reason"), SAME_LINE_REASONS, ids=SAME_LINE_REASON_IDS)
def test_exclusion_with_a_reason_in_the_same_comment_passes_and_is_listed(
    project, path, line, reason
):
    run = exclusions(project, path, f"{line}\n")
    assert run.code == 0
    [found] = run.target(path.split("/")[0])["exclusions"]
    assert (found["file"], found["line"], found["reason"]) == (path, 1, reason)


ABOVE_LINE_REASONS = [
    ("svc/a.py", "# 理由: 起動のときだけ通る\nx = 1  # pragma: no cover\n", "起動のときだけ通る"),
    ("svc/a.py", "    # reason: only at startup\nx = 1  # pragma: no mutate\n", "only at startup"),
    ("svc/a.py", "# Reason: generated\nx = 1  # noqa: C901\n", "generated"),
    (
        "svc/a.py",
        "# 理由:全角のコロンでも読む\nx = 1  # pragma: no cover\n",
        "全角のコロンでも読む",
    ),
    ("web/a.ts", "// 理由: 起動のときだけ通る\n/* v8 ignore next */\n", "起動のときだけ通る"),
    (
        "web/a.ts",
        "/* 理由: 文面は試験で見ない */\n// Stryker disable next-line all\n",
        "文面は試験で見ない",
    ),
    (
        "web/a.ts",
        "{/* reason: table shape */}\n{/* eslint-disable-next-line complexity */}\n",
        "table shape",
    ),
]


ABOVE_LINE_REASON_IDS = [
    "py-japanese-label",
    "py-indented-english-label",
    "py-capitalized-label",
    "py-full-width-colon",
    "ts-line-comment",
    "ts-block-comment",
    "tsx-comment-in-braces",
]


@pytest.mark.parametrize(("path", "text", "reason"), ABOVE_LINE_REASONS, ids=ABOVE_LINE_REASON_IDS)
def test_exclusion_with_a_reason_on_the_line_above_passes_and_is_listed(
    project, path, text, reason
):
    run = exclusions(project, path, text)
    assert run.code == 0
    [found] = run.target(path.split("/")[0])["exclusions"]
    assert (found["line"], found["reason"]) == (2, reason)


@pytest.mark.parametrize(
    ("path", "text"),
    [
        # 上の行が、理由のコメントでない
        ("svc/a.py", "# 起動のときだけ通る\nx = 1  # pragma: no cover\n"),
        # 理由の中身が無い
        ("svc/a.py", "# 理由:\nx = 1  # pragma: no cover\n"),
        # 理由のコメントが、すぐ上の行でない
        ("svc/a.py", "# 理由: 起動のときだけ通る\n\nx = 1  # pragma: no cover\n"),
        # 上の行が、コメントだけの行でない
        ("svc/a.py", "y = 2  # 理由: 起動のときだけ通る\nx = 1  # pragma: no cover\n"),
        # 同じコメントの残りが、区切りだけ
        ("svc/a.py", "y = 0\nx = 1  # pragma: no cover - \n"),
        ("web/a.ts", "export const y = 0\n/* v8 ignore next -- */\n"),
        # 残りが、別の除外の書き方だけ
        ("svc/a.py", "y = 0\nx = 1  # pragma: no cover  # pragma: no mutate\n"),
    ],
    ids=[
        "py-line-above-not-a-reason",
        "py-empty-reason",
        "py-reason-not-right-above",
        "py-line-above-not-comment-only",
        "py-separator-only",
        "ts-separator-only",
        "py-another-exclusion-only",
    ],
)
def test_reason_must_be_in_the_comment_or_right_above(project, path, text):
    run = exclusions(project, path, text)
    assert run.code == 1
    assert run.result["reasons"] == ["exclusion_without_reason"]
    found = run.target(path.split("/")[0])["exclusions"]
    assert all(one["line"] == text.count("\n") and one["reason"] is None for one in found)


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("svc/a.py", "x = 1  # noqa: E501"),  # 関数の大きさに関わらない規則だけ
        ("svc/a.py", "x = 1  # noqa: E501, F401"),
        ("svc/a.py", 'x = "pragma: no cover"'),  # コメントの中でない
        ("svc/a.py", "x = 1  # type: ignore[assignment]"),
        ("svc/a.py", "x = 1  # 除外はしない(no cover と書いてあるだけ)"),
        ("web/a.ts", "// eslint-disable-next-line no-console"),
        ("web/a.ts", "// eslint-enable complexity"),
        ("web/a.ts", "// Stryker restore all"),
        ("web/a.ts", "/* v8 ignore stop */"),
        ("web/a.ts", "const s = 'v8 ignore next'"),
    ],
    ids=[
        "py-noqa-unrelated-rule",
        "py-noqa-unrelated-rules",
        "py-marker-in-string",
        "py-type-ignore",
        "py-words-in-comment",
        "ts-eslint-unrelated-rule",
        "ts-eslint-enable",
        "ts-stryker-restore",
        "ts-v8-ignore-stop",
        "ts-marker-in-string",
    ],
)
def test_lines_that_are_not_exclusions_are_not_listed(project, path, line):
    run = exclusions(project, path, f"{line}\n")
    assert run.code == 0
    assert run.target(path.split("/")[0])["exclusions"] == []


def test_exclusions_that_were_already_there_are_not_listed(project):
    commented(project)
    project.write("svc/a.py", "x = 1  # pragma: no cover\ny = 2\n")
    base = project.commit()
    # 上に行を足して、前からある除外コメントの行番号がずれても、足した行ではない
    project.write("svc/a.py", "w = 0\nx = 1  # pragma: no cover\ny = 3\n")
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["exclusions"] == []


def test_only_markers_of_the_configured_tools_are_read(project):
    # mutmut と ruff を設定していない対象では、その道具の書き方を除外コメントとして読まない
    fake = project.fake()
    one = target(coverage=coverage_tool(fake))
    project.settings({**scopes(), "rules": {"function_size_tool": False}, "targets": [one]})
    base = project.commit()
    text = "a = 1  # pragma: no mutate\nb = 2  # noqa\nc = 3  # pragma: no cover\n"
    project.write("svc/a.py", text)
    project.write("docs/a.py", "d = 4  # pragma: no cover\n")  # 対象のファイルでない
    project.commit()
    run = project.check(base)
    assert [(e["line"], e["marker"]) for e in run.target("svc")["exclusions"]] == [
        (3, "pragma: no cover")
    ]


def test_lint_suppression_rule_off_does_not_count_lint_comments(project):
    text = "a = 1  # noqa\nb = 2  # pragma: no cover\n"
    run = exclusions(project, "svc/a.py", text, rules={"lint_suppression": False})
    assert run.code == 1
    assert [(e["line"], e["kind"]) for e in run.target("svc")["exclusions"]] == [(2, "coverage")]
    only_lint = exclusions(
        project, "svc/b.py", "a = 1  # noqa: C901\n", rules={"lint_suppression": False}
    )
    assert only_lint.target("svc")["exclusions"] == []


def test_exclusion_reason_rule_off_lists_without_failing(project):
    text = "a = 1  # pragma: no cover\nb = 2  # pragma: no mutate: 文面は試験で見ない\n"
    run = exclusions(project, "svc/a.py", text, rules={"exclusion_reason": False})
    assert run.code == 0
    assert [(e["line"], e["reason"]) for e in run.target("svc")["exclusions"]] == [
        (1, None),
        (2, "文面は試験で見ない"),
    ]


def test_exclusions_are_listed_in_file_and_line_order_for_each_target(project):
    lint = project.fake(stdout="[]")
    other = project.fake()
    tools = {"coverage": coverage_tool(other), "function_size": size_tool(lint)}
    project.settings(
        {
            **scopes(),
            "targets": [target("one", **tools), target("two", **tools)],
        }
    )
    base = project.commit()
    project.write("one/b.py", "x = 1  # pragma: no cover - 理由 1\n")
    project.write(
        "one/a.py", "y = 0\nx = 1  # noqa -- 理由 2\nz = 1  # pragma: no cover - 理由 3\n"
    )
    project.write("two/c.py", "x = 1  # pragma: no cover\n")
    project.commit()
    run = project.check(base)
    assert [(e["file"], e["line"]) for e in run.target("one")["exclusions"]] == [
        ("one/a.py", 2),
        ("one/a.py", 3),
        ("one/b.py", 1),
    ]
    assert run.target("one")["reasons"] == []
    assert run.target("two")["reasons"] == ["exclusion_without_reason"]
    assert run.code == 1


# --- 基準を緩めた変更と、対象を狭めた変更(2.6、7.7) ----------

PASSING = {**scopes(), "rules": {"function_size_tool": False}}


def test_lowered_threshold_is_listed_and_does_not_change_the_verdict(project):
    project.settings({**PASSING, "coverage": {"task": "none", "final": "none", "threshold": 90}})
    base = project.commit()
    project.settings({**PASSING, "coverage": {"task": "none", "final": "none", "threshold": 80}})
    run = project.check(base)
    assert run.code == 0
    assert run.result["passed"] is True
    assert run.result["loosened"] == [{"key": "coverage.threshold", "old": 90, "new": 80}]
    assert "coverage.threshold" in run.summary
    assert "90" in run.summary and "80" in run.summary


def test_writing_the_default_scopes_over_no_settings_file_is_not_loosening(project):
    # 基準のコミットに設定のファイルが無ければ、前も今の既定の値で読む。既定と同じ値を書いても、
    # 緩めた変更には挙がらない(既定より緩い値だけが挙がる)
    base = project.commit()
    project.settings(
        {
            "coverage": {"task": "none", "final": "diff"},
            "mutation": {"task": "none", "final": "diff"},
            "rules": {"function_size_tool": False},
        }
    )
    run = project.check(base)
    assert [(c["key"], c["old"], c["new"]) for c in run.result["loosened"]] == [
        ("coverage.final", "all", "diff"),
        ("rules.function_size_tool", True, False),
    ]


def test_loosened_changes_do_not_rescue_or_cause_a_failure(project):
    base = project.commit()  # 基準のコミットに設定のファイルが無い(既定の値)
    project.settings({"function_size": {"complexity": 30}, "coverage": {"threshold": 50}})
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == MISSING_ALL
    assert run.result["loosened"] == [
        {"key": "coverage.threshold", "old": 90, "new": 50},
        {"key": "function_size.complexity", "old": 10, "new": 30},
    ]
    assert "function_size.complexity" in run.summary


def test_unchanged_or_stricter_settings_list_nothing(project):
    project.settings({**PASSING, "function_size": {"statements": 40}})
    base = project.commit()
    assert project.check(base).result["loosened"] == []
    project.settings({**PASSING, "function_size": {"statements": 30}})
    assert project.check(base).result["loosened"] == []


def test_the_base_is_the_settings_file_of_the_base_commit(project):
    project.settings({**PASSING, "coverage": {"task": "none", "final": "none", "threshold": 70}})
    first = project.commit()
    project.settings({**PASSING, "coverage": {"task": "none", "final": "none", "threshold": 60}})
    second = project.commit()
    project.settings({**PASSING, "coverage": {"task": "none", "final": "none", "threshold": 50}})
    assert project.check(first).result["loosened"] == [
        {"key": "coverage.threshold", "old": 70, "new": 50}
    ]
    assert project.check(second).result["loosened"] == [
        {"key": "coverage.threshold", "old": 60, "new": 50}
    ]


def narrowing(project: Project, before: list[Any], after: list[Any], **rules: Any) -> Any:
    """基準のコミットの対象 `before` を `after` に変えて確かめ、結果を返す。"""
    quiet = {**scopes(), "rules": {"function_size_tool": False, **rules}}
    project.settings({**quiet, "targets": before})
    base = project.commit()
    project.settings({**quiet, "targets": after})
    return project.check(base)


def test_removed_target_is_listed(project):
    run = narrowing(project, [target("svc"), target("web")], [target("web")])
    assert run.code == 0
    assert run.result["loosened"] == [{"key": "targets.svc.target", "old": "svc", "new": None}]
    assert "targets.svc.target" in run.summary


def test_removed_measure_is_listed(project):
    fake = project.fake(stdout="[]")
    tools = {
        "coverage": coverage_tool(fake),
        "mutation": mutation_tool(fake),
        "function_size": size_tool(fake),
    }
    kept = {"mutation": mutation_tool(fake, "stryker")}
    run = narrowing(project, [target(**tools)], [target(**kept)])
    assert run.result["loosened"] == [
        {"key": "targets.svc.coverage", "old": "coverage-json", "new": None},
        {"key": "targets.svc.function_size", "old": "ruff", "new": None},
    ]


def test_removed_include_and_added_exclude_are_listed(project):
    before = target(include=["app/**/*.py", "lib/**/*.py"], exclude=["app/gen/**"])
    after = target(include=["app/**/*.py"], exclude=["app/gen/**", "app/big.py"])
    run = narrowing(project, [before], [after])
    assert run.result["loosened"] == [
        {
            "key": "targets.svc.include",
            "old": ["app/**/*.py", "lib/**/*.py"],
            "new": ["app/**/*.py"],
        },
        {
            "key": "targets.svc.exclude",
            "old": ["app/gen/**"],
            "new": ["app/gen/**", "app/big.py"],
        },
    ]


def test_widened_or_new_targets_list_nothing(project):
    fake = project.fake(stdout="[]")
    before = target(include=["app/**/*.py"], exclude=["app/gen/**", "app/big.py"])
    after = target(
        include=["app/**/*.py", "lib/**/*.py"],
        exclude=["app/gen/**"],
        mutation=mutation_tool(fake),
    )
    run = narrowing(project, [before], [after, target("web")])
    assert run.result["loosened"] == []


def test_disabling_the_rule_is_listed_once_and_then_nothing_is(project):
    project.settings({**PASSING, "targets": [target("svc")]})
    first = project.commit()
    off = {**scopes(), "rules": {"function_size_tool": False, "loosened_settings": False}}
    project.settings(off)
    # 決まりを無効にした回は、その変更も、ほかの変更(対象を消した)も載る
    assert project.check(first).result["loosened"] == [
        {"key": "rules.loosened_settings", "old": True, "new": False},
        {"key": "targets.svc.target", "old": "svc", "new": None},
    ]
    second = project.commit()
    # 次の回は、基準のコミットの側の決まりが無効なので、緩めても狭めても載らない
    project.settings({**off, "function_size": {"nesting": 9}})
    assert project.check(second).result["loosened"] == []


def test_narrowing_is_not_listed_when_the_rule_was_off_at_the_base(project):
    run = narrowing(project, [target("svc")], [], loosened_settings=False)
    assert run.result["loosened"] == []
