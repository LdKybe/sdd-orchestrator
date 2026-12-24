"""品質の確かめの設定の試験(quality-gate の要件 2.1〜2.6)。

コマンドの入口 `kiro_spec.quality.cli.main` を通し、結果の JSON の `settings`・
`settings_problems` と、対象の道具の起動(偽の道具が受けたフォルダ・環境・時間切れ)を見る。
ファイルが無い・キーが無いときは既定で埋まり、値の誤りは問題の文(日本語)になり、例外は出ない。
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from kiro_spec import files
from kiro_spec.quality import settings
from quality_project import (
    Project,
    coverage_json,
    function,
    mutating,
    mutation_tool,
    target,
    timed_out,
)

DEFAULTS: dict[str, Any] = {
    "coverage": {"task": "none", "final": "all", "threshold": 90},
    "mutation": {"task": "none", "final": "diff"},
    "function_size": {"complexity": 10, "statements": 50, "arguments": 5, "nesting": 5},
    "rules": {
        "exclusion_reason": True,
        "lint_suppression": True,
        "loosened_settings": True,
        "function_size_tool": True,
    },
}
RELATIVE = ".kiro/settings/quality.yaml"

FULL = """\
version: 1
coverage:
  task: all
  final: none
  threshold: 75
mutation:
  task: none
  final: all
function_size:
  complexity: 12
  statements: 40
  arguments: 4
  nesting: 3
rules:
  exclusion_reason: false
  lint_suppression: false
  loosened_settings: false
  function_size_tool: false
targets:
- name: backend
  root: app/backend
  include: ['app/**/*.py']
  exclude: ['app/gen/*.py']
  coverage:
    tool: coverage-json
    command: [uv, run, pytest, --cov=app, '--cov-report=json:coverage.json']
    report: coverage.json
    probe: [uv, run, python, -c, 'import pytest_cov']
  mutation:
    tool: mutmut
    command: [uv, run, mutmut]
    env: {HYPOTHESIS_PROFILE: ci}
    timeout_seconds: 120
  function_size:
    tool: ruff
    command: [uv, run, ruff]
    cwd: app
- name: frontend
  root: app/frontend
  coverage:
    tool: lcov
    command: [npx, vitest, run, --coverage]
    report: coverage/lcov.info
    probe: [node, -e, "require.resolve('@vitest/coverage-v8')"]
  mutation:
    tool: stryker
    command: [npx, stryker, run]
    report: reports/mutation/mutation.json
  function_size:
    tool: oxlint
    command: [npx, oxlint]
"""


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    return Project(mem_dir, monkeypatch)


def checked(project: Project, text: str | None) -> Any:
    """設定のファイルを text にして(None なら置かずに)確かめ、結果の JSON を返す。"""
    if text is not None:
        project.write(RELATIVE, text)
    base = project.commit()
    return project.check(base).result


def one_target(body: str) -> str:
    """対象を 1 つだけ持つ設定。body は、対象の `name` より後の行(字下げ 2 つ)。"""
    return "targets:\n- name: t\n" + body


def missing(command: str) -> str:
    """道具が入っていないときの、計測の理由の文。"""
    return f"ツールが入っていません(`{command}` が終了コード 0 で終わりません)。"


NO_SETTING = "対象に、この計測の設定がありません。"


# --- 既定で埋まる(2.1、2.3、2.4、2.5、2.6) ----------


@pytest.mark.parametrize(
    "text",
    [None, "", "   \n\n", "# コメントだけ\n", "version: 1\n"],
    ids=["no-file", "empty", "blank-lines", "comment-only", "version-only"],
)
def test_missing_or_empty_is_all_defaults(project, text):
    result = checked(project, text)
    assert result["settings"] == DEFAULTS
    assert result["settings_problems"] == []
    assert [one["name"] for one in result["targets"]] == ["(none)"]


def test_full_file_is_read_as_written(project):
    result = checked(project, FULL)
    assert result["settings_problems"] == []
    assert result["settings"] == {
        "coverage": {"task": "all", "final": "none", "threshold": 75},
        "mutation": {"task": "none", "final": "all"},
        "function_size": {"complexity": 12, "statements": 40, "arguments": 4, "nesting": 3},
        "rules": {
            "exclusion_reason": False,
            "lint_suppression": False,
            "loosened_settings": False,
            "function_size_tool": False,
        },
    }
    backend, frontend = result["targets"]
    assert backend["name"] == "backend"
    # 道具は入っていないので、確かめに使ったコマンド(probe、無ければ command と --version)が載る
    assert backend["coverage"]["detail"] == missing("uv run python -c import pytest_cov")
    assert backend["mutation"]["detail"] == missing("uv run mutmut --version")
    assert backend["function_size"]["detail"] == missing("uv run ruff --version")
    assert frontend["name"] == "frontend"
    probe = "node -e require.resolve('@vitest/coverage-v8')"
    assert frontend["coverage"]["detail"] == missing(probe)
    assert frontend["mutation"]["detail"] == missing("npx stryker run --version")
    assert frontend["function_size"]["detail"] == missing("npx oxlint --version")


def test_target_tools_run_with_their_cwd_env_report_and_timeout(project):
    report = coverage_json({"a.py": ([1, 2], [])})
    covered = project.fake(write={"out/cov.json": report}, env={"MODE": "ci"})
    mutated = project.fake(hangs=True)
    sized = project.fake(hangs=True)
    text = f"""\
coverage: {{task: diff, final: diff, threshold: 0}}
mutation: {{task: diff, final: diff}}
targets:
- name: backend
  root: app/backend
  coverage:
    tool: coverage-json
    command: {json.dumps(covered.command)}
    probe: {json.dumps([*covered.command, "--version"])}
    report: out/cov.json
    env: {{MODE: ci}}
  mutation:
    tool: mutmut
    command: {json.dumps(mutated.command)}
    timeout_seconds: 120
  function_size:
    tool: ruff
    command: {json.dumps(sized.command)}
    cwd: app
"""
    base = project.commit()
    project.write("app/backend/a.py", function(2))
    project.write(RELATIVE, text)
    project.commit()
    backend = project.check(base).target("backend")
    # 環境変数が届き、cwd(既定は対象の root)の下の報告を読む
    assert backend["coverage"]["status"] == "measured"
    assert covered.cwds == [project.root / "app" / "backend"]
    # 時間切れは、設定の秒数(無ければ既定の 3600 秒)
    mutation = timed_out([*mutated.command, "run", "a.x_f__mutmut_*"], 120)
    assert backend["mutation"]["detail"] == mutation.detail
    assert "3600 秒で終わりませんでした" in backend["function_size"]["detail"]
    assert sized.cwds == [project.root / "app"]


def test_partial_file_fills_the_rest(project):
    result = checked(project, "coverage:\n  threshold: 80\nrules:\n  lint_suppression: false\n")
    assert result["settings_problems"] == []
    expected = {block: dict(values) for block, values in DEFAULTS.items()}
    expected["coverage"]["threshold"] = 80
    expected["rules"]["lint_suppression"] = False
    assert result["settings"] == expected


@pytest.mark.parametrize("scope", ["all", "diff", "none"])
@pytest.mark.parametrize(
    "key", ["coverage.task", "coverage.final", "mutation.task", "mutation.final"]
)
def test_each_scope_is_chosen_separately(project, key, scope):
    block, name = key.split(".")
    result = checked(project, f"{block}:\n  {name}: {scope}\n")
    assert result["settings_problems"] == []
    expected = {block: dict(values) for block, values in DEFAULTS.items()}
    expected[block][name] = scope
    assert result["settings"] == expected


@pytest.mark.parametrize("value", [0, 1, 90, 100])
def test_threshold_bounds_are_accepted(project, value):
    result = checked(project, f"coverage:\n  threshold: {value}\n")
    assert result["settings_problems"] == []
    assert result["settings"]["coverage"]["threshold"] == value


def test_target_without_measures_has_none(project):
    result = checked(project, one_target("  root: src\n"))
    assert result["settings_problems"] == []
    [one] = result["targets"]
    assert one["name"] == "t"
    assert one["coverage"]["detail"] == NO_SETTING
    assert one["mutation"]["detail"] == NO_SETTING
    assert one["function_size"]["detail"] == NO_SETTING


def test_target_root_and_include_default_to_the_whole_project(project):
    # root の既定はプロジェクトの最上位、include の既定は全部のファイル、cwd の既定は root
    sized = project.fake(stdout="[]")
    body = f"  function_size:\n    tool: ruff\n    command: {json.dumps(sized.command)}\n"
    project.write(RELATIVE, one_target(body))
    base = project.commit()
    project.write("scripts/run", "v1 = 1\n")  # 拡張子の無いファイルも、対象に入る
    project.commit()
    run = project.check(base)
    assert run.result["settings_problems"] == []
    assert run.target("t")["function_size"]["status"] == "measured"
    assert sized.calls[0][-1] == "scripts/run"
    assert sized.cwds == [project.root]


def test_unknown_keys_are_ignored(project):
    text = "future: 1\ncoverage:\n  later: x\n  threshold: 70\n" + one_target(
        "  extra: 1\n  mutation:\n    tool: mutmut\n    command: [mutmut]\n    new: 2\n"
    )
    result = checked(project, text)
    assert result["settings_problems"] == []
    assert result["settings"]["coverage"]["threshold"] == 70


# --- 問題の文(2.1、2.2、2.4、2.5、2.6) ----------


def problems(project: Project, text: str) -> list[str]:
    result = checked(project, text)
    assert all(isinstance(p, str) and p for p in result["settings_problems"])
    if result["settings_problems"]:
        # 問題があれば、はからずに不合格にする
        assert result["reasons"] == ["settings_invalid"]
        assert result["targets"] == []
    return result["settings_problems"]


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("coverage:\n  task: some\n", ["coverage.task", "some", "all・diff・none"]),
        ("coverage:\n  final: 1\n", ["coverage.final"]),
        ("mutation:\n  task: ALL\n", ["mutation.task", "ALL"]),
        ("mutation:\n  final: null\n", ["mutation.final"]),
        ("coverage:\n  threshold: 101\n", ["coverage.threshold", "0 から 100"]),
        ("coverage:\n  threshold: -1\n", ["coverage.threshold"]),
        ("coverage:\n  threshold: 89.5\n", ["coverage.threshold", "整数"]),
        ("coverage:\n  threshold: '90'\n", ["coverage.threshold"]),
        ("coverage:\n  threshold: true\n", ["coverage.threshold"]),
        ("function_size:\n  complexity: 0\n", ["function_size.complexity", "1 以上"]),
        ("function_size:\n  statements: -3\n", ["function_size.statements"]),
        ("function_size:\n  arguments: many\n", ["function_size.arguments"]),
        ("function_size:\n  nesting: false\n", ["function_size.nesting"]),
        ("rules:\n  exclusion_reason: 'yes'\n", ["rules.exclusion_reason", "true か false"]),
        ("rules:\n  lint_suppression: 1\n", ["rules.lint_suppression"]),
        ("rules:\n  loosened_settings: off_\n", ["rules.loosened_settings"]),
        ("rules:\n  function_size_tool: null\n", ["rules.function_size_tool"]),
        ("coverage: 90\n", ["coverage"]),
        ("rules: [a]\n", ["rules"]),
        ("version: 2\n", ["version", "2"]),
        ("targets: backend\n", ["targets"]),
        ("targets:\n- backend\n", ["targets"]),
    ],
    ids=[
        "coverage-task-unknown-scope",
        "coverage-final-number",
        "mutation-task-upper-case",
        "mutation-final-null",
        "threshold-over-100",
        "threshold-negative",
        "threshold-fraction",
        "threshold-string",
        "threshold-boolean",
        "complexity-zero",
        "statements-negative",
        "arguments-word",
        "nesting-boolean",
        "exclusion-reason-string",
        "lint-suppression-number",
        "loosened-settings-word",
        "function-size-tool-null",
        "coverage-not-a-mapping",
        "rules-a-list",
        "version-2",
        "targets-a-string",
        "targets-list-of-strings",
    ],
)
def test_bad_values_are_problems_and_fall_back_to_the_default(project, text, words):
    result = checked(project, text)
    assert len(result["settings_problems"]) == 1
    for word in words:
        assert word in result["settings_problems"][0]
    assert result["settings"] == DEFAULTS


def test_every_bad_value_is_reported_and_good_ones_still_apply(project):
    result = checked(
        project,
        "coverage:\n  task: x\n  threshold: 80\nfunction_size:\n  complexity: 0\n  nesting: 7\n",
    )
    assert len(result["settings_problems"]) == 2
    assert result["settings"]["coverage"] == {"task": "none", "final": "all", "threshold": 80}
    assert result["settings"]["function_size"] == {**DEFAULTS["function_size"], "nesting": 7}


@pytest.mark.parametrize(
    "text",
    [
        "coverage: [unclosed\n",
        "a: 1\na: 2\n",
        "- just\n- a list\n",
        "coverage: &a {task: all}\n",
    ],
    ids=["unclosed-bracket", "duplicate-key", "top-level-list", "anchor"],
)
def test_unreadable_yaml_is_a_problem(project, text):
    result = checked(project, text)
    assert len(result["settings_problems"]) == 1
    assert RELATIVE in result["settings_problems"][0]
    assert result["settings"] == DEFAULTS
    assert result["targets"] == []


def test_unknown_tool_is_a_problem(project):
    for measure, tool in [("coverage", "mutmut"), ("mutation", "ruff"), ("function_size", "lcov")]:
        (problem,) = problems(
            project,
            one_target(f"  {measure}:\n    tool: {tool}\n    command: [x]\n    probe: [x]\n"),
        )
        assert f"targets.t.{measure}.tool" in problem
        assert tool in problem
    (problem,) = problems(project, one_target("  mutation:\n    tool: pitest\n    command: [x]\n"))
    assert "pitest" in problem and "mutmut・stryker" in problem


def test_duplicate_target_names_are_a_problem(project):
    (problem,) = problems(project, "targets:\n- name: a\n- name: b\n- name: a\n")
    assert "a" in problem and "重な" in problem


@pytest.mark.parametrize("tool", ["coverage-json", "lcov"])
def test_coverage_adapter_without_probe_is_a_problem(project, tool):
    body = f"  coverage:\n    tool: {tool}\n    command: [run]\n    report: r\n"
    (problem,) = problems(project, one_target(body))
    assert "targets.t.coverage.probe" in problem
    assert problems(project, one_target(body + "    probe: [check]\n")) == []


@pytest.mark.parametrize(
    ("measure", "tool"),
    [("mutation", "mutmut"), ("mutation", "stryker"), ("function_size", "ruff")],
)
def test_other_adapters_need_no_probe(project, measure, tool):
    assert (
        problems(project, one_target(f"  {measure}:\n    tool: {tool}\n    command: [run]\n")) == []
    )


@pytest.mark.parametrize(
    ("body", "key"),
    [
        ("  root: /abs\n", "targets.t.root"),
        ("  root: ../out\n", "targets.t.root"),
        ("  root: 3\n", "targets.t.root"),
        ("  include: '*.py'\n", "targets.t.include"),
        ("  include: [1]\n", "targets.t.include"),
        ("  exclude: {a: b}\n", "targets.t.exclude"),
        ("  coverage: yes\n", "targets.t.coverage"),
        ("  mutation:\n    command: [x]\n", "targets.t.mutation.tool"),
        ("  mutation:\n    tool: mutmut\n", "targets.t.mutation.command"),
        ("  mutation:\n    tool: mutmut\n    command: []\n", "targets.t.mutation.command"),
        ("  mutation:\n    tool: mutmut\n    command: mutmut run\n", "targets.t.mutation.command"),
        ("  mutation:\n    tool: mutmut\n    command: [x, 1]\n", "targets.t.mutation.command"),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    cwd: /abs\n",
            "targets.t.mutation.cwd",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    cwd: a/../../b\n",
            "targets.t.mutation.cwd",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    env: [A]\n",
            "targets.t.mutation.env",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    env: {A: 1}\n",
            "targets.t.mutation.env",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    report: 1\n",
            "targets.t.mutation.report",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    probe: []\n",
            "targets.t.mutation.probe",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    timeout_seconds: 0\n",
            "targets.t.mutation.timeout_seconds",
        ),
        (
            "  mutation:\n    tool: mutmut\n    command: [x]\n    timeout_seconds: soon\n",
            "targets.t.mutation.timeout_seconds",
        ),
    ],
    ids=[
        "root-absolute",
        "root-outside",
        "root-number",
        "include-string",
        "include-number-list",
        "exclude-mapping",
        "coverage-boolean",
        "mutation-no-tool",
        "mutation-no-command",
        "mutation-empty-command",
        "mutation-command-string",
        "mutation-command-number-item",
        "mutation-cwd-absolute",
        "mutation-cwd-outside",
        "mutation-env-list",
        "mutation-env-number-value",
        "mutation-report-number",
        "mutation-empty-probe",
        "mutation-timeout-zero",
        "mutation-timeout-word",
    ],
)
def test_bad_target_values_are_problems(project, body, key):
    (problem,) = problems(project, one_target(body))
    assert key in problem


@pytest.mark.parametrize(
    "text",
    ["targets:\n- root: a\n", "targets:\n- name: ''\n", "targets:\n- name: 5\n"],
    ids=["no-name", "empty-name", "number-name"],
)
def test_target_needs_a_name(project, text):
    (problem,) = problems(project, text)
    assert "name" in problem


def test_target_with_a_problem_fails_without_being_dropped(project):
    # 問題のある対象を落として、残りだけで合格にしない
    assert problems(project, one_target("  mutation:\n    tool: pitest\n    command: [x]\n"))


def test_removing_a_tool_that_had_a_problem_does_not_narrow(project):
    # 基準のコミットで問題のあった計測の設定(時間切れ 0 秒)は、無かった物として扱う。
    # それを消しても、対象を狭めた変更に載せない
    mutmut = project.fake(mutmut={"files": {}})
    broken = mutation_tool(mutmut, timeout_seconds=0)
    project.settings({**mutating("none"), "targets": [target(mutation=broken)]})
    base = project.commit()
    project.settings({**mutating("none"), "targets": [target()]})
    project.commit()
    run = project.check(base)
    assert [entry["key"] for entry in run.result["loosened"]] == []


# --- ファイルの読み取り(2.1) ----------


def written(project: Project, content: bytes | str) -> Any:
    """コミットのあとに、作業ツリーの設定のファイルを content にして確かめ、結果の JSON を返す。"""
    base = project.commit()
    path = project.root / RELATIVE
    files.make_dir(path.parent)
    if isinstance(content, bytes):
        files.write_atomic(path, content)
    else:
        files.write_text_atomic(path, content)
    return project.check(base).result


def test_read_reports_a_file_that_is_not_utf8(project):
    result = written(project, b"coverage:\n  task: \xff\xfe\n")
    assert result["settings_problems"] == [UNREADABLE + "文字コードが UTF-8 ではありません。"]
    assert result["settings"] == DEFAULTS


def test_read_reports_a_folder_in_place_of_the_file(project):
    base = project.commit()
    files.make_dir(project.root / RELATIVE)
    result = project.check(base).result
    assert result["settings_problems"] == [UNREADABLE + "ファイルではありません。"]


def test_read_reports_a_file_that_is_too_large(project):
    result = written(project, "#" * (256 * 1024) + "\n")
    assert result["settings_problems"] == [UNREADABLE + "ファイルが大きすぎます。"]


def test_read_reports_a_file_that_cannot_be_opened(project):
    base = project.commit()
    path = project.root / RELATIVE
    files.make_dir(path.parent)
    files.make_symlink(path, project.root / "missing")  # 切れたリンク: 在るが開けない
    result = project.check(base).result
    assert result["settings_problems"] == [UNREADABLE + "ファイルを開けません。"]


def test_read_through_a_loop_of_links_is_all_defaults(project):
    base = project.commit()
    folder = (project.root / RELATIVE).parent
    files.remove_tree(folder)
    files.make_dir(folder.parent)
    files.make_symlink(folder, folder)
    result = project.check(base).result
    assert result["settings"] == DEFAULTS
    assert result["settings_problems"] == []


def test_read_accepts_a_file_of_exactly_the_size_limit(project):
    body = "coverage:\n  threshold: 80\n"
    result = written(project, "#" * (256 * 1024 - len(body) - 1) + "\n" + body)
    assert files.stat(project.root / RELATIVE).size == 256 * 1024
    assert result["settings_problems"] == []
    assert result["settings"]["coverage"]["threshold"] == 80


def test_read_reads_japanese_text_as_utf8(project):
    result = written(project, "# 品質の確かめの設定\ntargets:\n- name: 画面\n")
    assert [one["name"] for one in result["targets"]] == ["画面"]


# --- 問題の文と、境目の値(利用者が読む文なので、文面まで確かめる) ----------

UNREADABLE = f"{RELATIVE} を読み込めません。"


@pytest.mark.parametrize(
    ("text", "problems"),
    [
        (
            "coverage:\n  threshold:\n",
            ["coverage.threshold の値(空)は使えません(0 から 100 の整数)。"],
        ),
        (
            "coverage:\n  threshold: true\n",
            ["coverage.threshold の値「true」は使えません(0 から 100 の整数)。"],
        ),
        (
            "coverage:\n  threshold: [1]\n",
            ["coverage.threshold の値は使えません(0 から 100 の整数)。"],
        ),
        (
            "function_size:\n  complexity: 0\n",
            ["function_size.complexity の値「0」は使えません(1 以上の整数)。"],
        ),
        (
            "rules:\n  exclusion_reason: 1\n",
            ["rules.exclusion_reason の値「1」は使えません(true か false)。"],
        ),
        ("targets: 5\n", ["targets は、対象の並び(`- name: …`)で書いてください。"]),
        ("targets:\n- 5\n", ["targets の 1 番目は、「キー: 値」の並びで書いてください。"]),
        (
            "targets:\n- name: a\n- root: x\n",
            ["targets の 2 番目に、対象の名前(name)がありません。"],
        ),
        (
            "targets:\n- name: a\n  root: 5\n",
            ["targets.a.root の値「5」は使えません(プロジェクトの中の相対パス)。"],
        ),
        (
            "targets:\n- name: a\n  mutation:\n    tool: mutmut\n    command: [m]\n    report: 5\n",
            ["targets.a.mutation.report の値「5」は使えません(結果のファイルのパス)。"],
        ),
        (
            "targets:\n- name: a\n  mutation:\n    tool: mutmut\n    command: [m]\n"
            "    timeout_seconds: 0\n",
            ["targets.a.mutation.timeout_seconds の値「0」は使えません(1 以上の整数の秒数)。"],
        ),
    ],
    ids=[
        "threshold-empty",
        "threshold-boolean",
        "threshold-list",
        "complexity-zero",
        "exclusion-reason-number",
        "targets-number",
        "target-number",
        "second-target-no-name",
        "target-root-number",
        "mutation-report-number",
        "mutation-timeout-zero",
    ],
)
def test_problem_sentences(project, text, problems):
    assert checked(project, text)["settings_problems"] == problems


def test_unreadable_yaml_sentence_names_the_file_and_the_cause(project):
    [problem] = checked(project, "coverage: [\n")["settings_problems"]
    assert problem.startswith(UNREADABLE + "YAML として読み込めません。")
    assert problem.endswith("。")
    assert "None" not in problem


def test_smallest_limits_and_timeout_are_accepted(project):
    text = (
        "function_size:\n  complexity: 1\n  statements: 1\n  arguments: 1\n  nesting: 1\n"
        "targets:\n- name: a\n  mutation:\n    tool: mutmut\n    command: [m]\n"
        "    timeout_seconds: 1\n"
    )
    result = checked(project, text)
    assert result["settings_problems"] == []
    assert result["settings"]["function_size"] == dict.fromkeys(DEFAULTS["function_size"], 1)


def test_a_missing_or_bad_key_does_not_hide_the_keys_after_it(project):
    # 前の塊が無い、前の塊の形が違う、前のキーが無い。どの場合も、後ろの値は読む
    assert checked(project, "rules:\n  function_size_tool: false\n")["settings"]["rules"] == {
        **DEFAULTS["rules"],
        "function_size_tool": False,
    }
    result = checked(project, "coverage: 5\nmutation:\n  final: all\n")
    assert result["settings_problems"] == ["coverage は、「キー: 値」の並びで書いてください。"]
    assert result["settings"]["mutation"] == {"task": "none", "final": "all"}


@pytest.mark.parametrize(
    "bad",
    ["- 5\n", "- root: x\n", "- name: a\n"],
    ids=["not-a-mapping", "no-name", "duplicate"],
)
def test_a_bad_target_does_not_hide_the_targets_after_it(project, bad):
    # 後ろの対象 b の誤りも、読んで問題に挙げる
    found = problems(project, f"targets:\n- name: a\n{bad}- name: b\n  root: /abs\n")
    assert len(found) == 2
    assert "targets.b.root" in found[1]


@pytest.mark.parametrize("value", ["[shared/**]", "shared/**", "[1]", "{a: b}"])
def test_the_common_place_left_in_the_settings_is_ignored(value):
    # 前の版の設定に残った共通の置き場(targets[].common)は、どんな形でも読まず、問題にもしない
    loaded = settings.parse(one_target(f"  common: {value}\n"))
    assert loaded["problems"] == []
    assert loaded == settings.parse(one_target("  root: .\n"))
