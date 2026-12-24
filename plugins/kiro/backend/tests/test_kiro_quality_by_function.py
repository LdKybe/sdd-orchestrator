"""範囲が「差分」のミューテーションテストを、関数の単位で走らせて数える試験(mutation-by-function)。

コマンド kiro-quality check を通す(Test Interfaces の `kiro-quality check`)。呼ぶのは入口
`kiro_spec.quality.cli.main` だけ(土台の `Project.check`)。道具は偽物で、呼ばれた引数に応じて
結果を書く(土台の `Project.fake` の `mutmut`・`stryker`)。
"""

import json
import posixpath
from typing import Any

import pytest
from kiro_spec import files
from quality_project import (
    Project,
    coverage_tool,
    mutating,
    mutation_tool,
    size_tool,
    target,
)

# 2 つの関数のあるファイル。f は 1〜3 行目、g は 5〜7 行目
SOURCE = """\
def f(a):
    b = a + 1
    return b


def g(a):
    c = a * 2
    return c
"""


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    return Project(mem_dir, monkeypatch)


def python_project(project: Project, mutants: dict[str, dict[str, list[Any]]], **keys: Any) -> Any:
    """対象 svc(Python)に、偽の mutmut を置く。

    mutants は {ファイル: {鍵: [始まりの行, 終わりの行, 終了コード]}}(ファイルは svc からの相対)。
    """
    mutmut = project.fake(mutmut={"files": mutants})
    one = target(mutation=mutation_tool(mutmut), **keys)
    project.settings({**mutating(), "targets": [one]})
    return mutmut


def changed_f(project: Project) -> str:
    """f と g のあるファイルを置き、f の 2 行目だけを変える。基準のコミットを返す。"""
    project.write("svc/m.py", SOURCE)
    base = project.commit()
    project.write("svc/m.py", SOURCE.replace("b = a + 1", "b = a + 2"))
    return base


# --- 関数の単位で走らせる(1.1、1.6) -------------------------------------------------------


def test_only_the_changed_function_is_given_to_mutmut(project):
    base = changed_f(project)
    fake = python_project(
        project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1], "m.x_g__mutmut_1": [7, 7, 0]}}
    )
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]
    # g の書き換えは走らず(null)、範囲の外なので数えない
    assert run.code == 0
    section = run.target("svc")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 1, 0)
    assert section["range"] == [{"file": "svc/m.py", "name": "f", "start": 1, "end": 3}]
    assert "ミューテーションテストの範囲は 1 単位" in run.summary


def test_an_unchanged_function_run_by_the_same_tests_is_not_given(project):
    # 変えていない g は、同じ試験の中で動いても範囲に入らず、見逃しも合否に影響しない(1.2)。
    # 試験と関数の対応を見ないので、カバレッジの道具があっても起動しない
    base = changed_f(project)
    coverage = project.fake()
    mutants = {"m.py": {"m.x_f__mutmut_1": [2, 2, 1], "m.x_g__mutmut_1": [7, 7, 0]}}
    fake = python_project(project, mutants, coverage=coverage_tool(coverage))
    project.commit()
    run = project.check(base)
    assert (run.code, run.result["reasons"]) == (0, [])
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]
    assert coverage.calls == []


def test_changed_functions_of_several_files_are_given_at_once(project):
    # 範囲は、変えたファイルごとに選んで合わせる。道具の起動は 1 回
    project.write("svc/n.py", SOURCE)
    base = changed_f(project)
    project.write("svc/n.py", SOURCE.replace("c = a * 2", "c = a * 3"))
    killed = [2, 2, 1]
    fake = python_project(
        project, {"m.py": {"m.x_f__mutmut_1": killed}, "n.py": {"n.x_g__mutmut_1": killed}}
    )
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*", "n.x_g__mutmut_*"]]
    assert run.target("svc")["mutation"]["killed"] == 2


def test_methods_are_given_by_their_class_and_name(project):
    source = "class C:\n    def m(self):\n        return 1\n\n    def n(self):\n        return 2\n"
    project.write("svc/pkg/k.py", source)
    base = project.commit()
    project.write("svc/pkg/k.py", source.replace("return 1", "return 3"))
    fake = python_project(
        project,
        {"pkg/k.py": {"pkg.k.xǁCǁm__mutmut_1": [3, 3, 1], "pkg.k.xǁCǁn__mutmut_1": [6, 6, 1]}},
    )
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "pkg.k.xǁCǁm__mutmut_*"]]
    assert run.code == 0
    assert [unit["name"] for unit in run.target("svc")["mutation"]["range"]] == ["C.m"]


# --- 範囲の見逃しを数える(2.1) -------------------------------------------------------------


def test_a_survivor_in_the_changed_function_fails(project):
    base = changed_f(project)
    python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 0], "m.x_g__mutmut_1": [7, 7, 0]}})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["survivors"]
    section = run.target("svc")["mutation"]
    assert section["survived"] == 1
    assert section["survivors"] == [
        {"file": "svc/m.py", "line": 2, "status": "survived", "description": "x_f__mutmut_1"}
    ]


def test_a_survivor_on_an_unchanged_line_of_the_changed_function_is_counted(project):
    # 変えたのは 2 行目だけ。生き残った書き換えは、同じ関数の変えていない 3 行目にある
    # (行を動かして見逃しを差分の外に出しても、関数の単位で数える)
    base = changed_f(project)
    python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1], "m.x_f__mutmut_2": [3, 3, 0]}})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["survivors"]
    assert [s["line"] for s in run.target("svc")["mutation"]["survivors"]] == [3]


# --- 範囲に書き換えが無いとき、結果が欠けたとき(4.1、4.2) ----------------------------------


def test_a_change_outside_any_function_is_measured_with_nothing_missed(project):
    project.write("svc/m.py", "X = 1\n\n\n" + SOURCE)
    base = project.commit()
    project.write("svc/m.py", "X = 2\n\n\n" + SOURCE)
    fake = python_project(project, {"m.py": {"m.x_f__mutmut_1": [5, 5, 0]}})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.result["reasons"] == []
    section = run.target("svc")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 0, 0)
    assert section["range"] == []
    # 範囲が空なら、道具は走らせない(名前の型の無い `mutmut run` は全部を走らせる)
    assert fake.calls == []


def test_a_mutant_in_range_that_did_not_run_cannot_be_confirmed(project):
    base = changed_f(project)
    python_project(
        project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1], "m.x_f__mutmut_2": [3, 3, None]}}
    )
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    section = run.target("svc")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("unreadable", 0, 0)
    assert section["detail"] == (
        "範囲の書き換えのうち、道具の結果が付いていない(走らなかった)物があります。"
    )
    assert section["detail"] in run.summary


def test_a_file_whose_syntax_tree_cannot_be_read_cannot_be_confirmed(project):
    # 変えたファイルの構文木が読めなければ、関数の単位が分からないので、範囲を決められない
    project.write("svc/m.py", SOURCE)
    base = project.commit()
    project.write("svc/m.py", SOURCE + "\n\ndef broken(:\n    pass\n")
    fake = python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1]}})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    detail = run.target("svc")["mutation"]["detail"]
    assert "svc/m.py" in detail
    assert detail == "svc/m.py の構文木を読めません(SyntaxError)。"
    assert fake.calls == []


# --- 範囲の関数に書き換えが無いとき ----------------------------------------------------------


def test_a_changed_function_with_no_mutants_is_measured_with_nothing_missed(project):
    # 範囲の関数に書き換えが 1 つも無ければ、見逃し 0 で測れる。
    # 範囲の外の走らなかった物は数えない(4.2)
    base = changed_f(project)
    fake = python_project(project, {"m.py": {"m.x_g__mutmut_1": [7, 7, 0]}})
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]
    assert run.code == 0
    section = run.target("svc")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 0, 0)


# --- TypeScript: 関数と関数の外の行を、行の範囲で走らせる(1.1、1.5、1.6、4.1) ------------------

# f は 1〜3 行目、g は 5〜8 行目(中に入れ子の関数 h が 6 行目)、9・10・11 行目は関数の外
TS = """\
export function f(a: number) {
  return a + 1
}

function g(a: number) {
  const h = () => a * 2
  return h()
}
export const v = 1
export const w = 2
export const x = 3
"""
TS_FUNCTIONS = {"a.ts": [[1, 3, "f"], [5, 8, "g"], [6, 6, "h"]]}


def ts_project(
    project: Project,
    mutants: dict[str, list[dict[str, Any]]],
    functions: dict[str, list[list[Any]]] | None = None,
    **options: Any,
) -> Any:
    """対象 web(TypeScript)に、偽の StrykerJS と、関数の範囲を答える偽の oxlint を置く。

    mutants は {ファイル: [{"start", "end", "status"}]}(ファイルは web からの相対)。
    options は偽の StrykerJS の設定(`omit_empty`・`log`)。
    """
    stryker = project.fake(stryker={"files": mutants, **options})
    oxlint = project.fake(oxlint={"functions": TS_FUNCTIONS if functions is None else functions})
    one = target(
        "web",
        include=["**/*.ts"],
        mutation=mutation_tool(stryker, "stryker"),
        function_size=size_tool(oxlint, "oxlint"),
    )
    project.settings({**mutating(), "targets": [one]})
    return stryker


def changed_ts(project: Project, *changes: tuple[str, str]) -> str:
    """TS を置き、changes の (前, 後) で書き換える。基準のコミットを返す。"""
    project.write("web/a.ts", TS)
    base = project.commit()
    text = TS
    for old, new in changes:
        text = text.replace(old, new)
    project.write("web/a.ts", text)
    return base


def test_typescript_functions_and_outside_lines_are_given_as_line_ranges(project):
    # f の 2 行目と、関数の外の 10・11 行目を変える。入れ子の h は外側の g に入り、g は変えていない
    base = changed_ts(project, ("a + 1", "a + 2"), ("w = 2", "w = 4"), ("x = 3", "x = 5"))
    fake = ts_project(
        project,
        {
            "a.ts": [
                {"start": 2, "end": 2, "status": "Killed"},
                {"start": 6, "end": 6, "status": "Survived"},
                {"start": 10, "end": 10, "status": "Killed"},
                {"start": 11, "end": 11, "status": "Timeout"},
            ]
        },
    )
    project.commit()
    run = project.check(base)
    assert fake.calls == [["--mutate", "a.ts:1-3,a.ts:10-11", "--reporters", "json"]]
    assert run.code == 0
    section = run.target("web")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 3, 0)
    assert section["range"] == [
        {"file": "web/a.ts", "name": "f", "start": 1, "end": 3},
        {"file": "web/a.ts", "name": "(module)", "start": 10, "end": 11},
    ]


def test_an_unchanged_typescript_function_run_by_the_same_tests_is_not_given(project):
    # Python と同じに、変えていない g は範囲に入らず、StrykerJS は 1 回だけ走る(1.2、1.5)
    base = changed_ts(project, ("a + 1", "a + 2"))
    mutants = [
        {"start": 2, "end": 2, "status": "Killed", "coveredBy": ["t1"]},
        {"start": 6, "end": 6, "status": "Survived", "coveredBy": ["t1"]},
    ]
    fake = ts_project(project, {"a.ts": mutants})
    project.commit()
    run = project.check(base)
    assert (run.code, run.result["reasons"]) == (0, [])
    assert fake.calls == [["--mutate", "a.ts:1-3", "--reporters", "json"]]


def test_a_typescript_survivor_in_range_fails(project):
    base = changed_ts(project, ("a * 2", "a * 3"))
    ts_project(
        project,
        {
            "a.ts": [
                {"start": 6, "end": 6, "status": "Killed"},
                {"start": 7, "end": 7, "status": "Survived"},
                {"start": 2, "end": 2, "status": "Survived"},
            ]
        },
    )
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["survivors"]
    section = run.target("web")["mutation"]
    # g の変えていない 7 行目の見逃しも数え、範囲の外の f は数えない
    assert section["survivors"] == [
        {
            "file": "web/a.ts",
            "line": 7,
            "status": "survived",
            "description": "ConditionalExpression: true",
        }
    ]
    assert [unit["name"] for unit in section["range"]] == ["g"]


def test_a_pending_typescript_mutant_in_range_cannot_be_confirmed(project):
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(
        project,
        {
            "a.ts": [
                {"start": 2, "end": 2, "status": "Killed"},
                {"start": 3, "end": 3, "status": "Pending"},
            ]
        },
    )
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    assert "結果が付いていない" in run.target("web")["mutation"]["detail"]


def test_a_range_file_missing_from_the_stryker_report_cannot_be_confirmed(project):
    # 範囲の単位のファイルが報告に無ければ、その単位の書き換えの結果が無い(4.1)
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"other.ts": [{"start": 1, "end": 1, "status": "Killed"}]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    assert "a.ts" in run.target("web")["mutation"]["detail"]


def test_a_range_file_stryker_makes_no_mutant_for_is_measured_with_nothing_missed(project):
    # 型だけのファイルのように、範囲に書き換えが 1 つも作られないと、StrykerJS はそのファイルを
    # 報告に載せない。ログの数(見つけたファイル、作った書き換え)が報告と合えば、0 個として扱う
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"a.ts": [{"start": 6, "end": 6, "status": "Killed"}]}, omit_empty=True)
    project.commit()
    run = project.check(base)
    assert run.code == 0
    section = run.target("web")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 0, 0)


@pytest.mark.parametrize(
    "log",
    [
        "",
        "INFO ProjectReader Found 1 of 9 file(s) to be mutated.\n",
        "INFO Instrumenter Instrumented 1 source file(s) with 0 mutant(s)\n",
        "Found 1 of 9 file(s) to be mutated.\nInstrumented 1 source file(s) with 2 mutant(s)\n",
        "Found 2 of 9 file(s) to be mutated.\nInstrumented 2 source file(s) with 0 mutant(s)\n",
    ],
    ids=["no-log", "no-instrumented", "no-found", "mutants-not-reported", "files-differ"],
)
def test_a_missing_range_file_without_matching_counts_cannot_be_confirmed(project, log):
    # ログが無い、または数が報告と合わなければ、書き換えが 0 個だったと言えない(今までどおり)
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"a.ts": []}, omit_empty=True, log=log)
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    assert "載っていません" in run.target("web")["mutation"]["detail"]


def test_a_typescript_function_without_mutants_is_measured_with_nothing_missed(project):
    # 報告にファイルはあるが、範囲の f に書き換えが無い(4.2)
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"a.ts": []})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    section = run.target("web")["mutation"]
    assert (section["status"], section["killed"], section["survived"]) == ("measured", 0, 0)


def test_typescript_without_oxlint_cannot_be_confirmed(project):
    # 関数の範囲は、対象の関数の大きさの道具(oxlint)で取る。無ければ範囲を決められない
    base = changed_ts(project, ("a + 1", "a + 2"))
    stryker = project.fake(stryker={"files": {"a.ts": []}})
    one = target("web", include=["**/*.ts"], mutation=mutation_tool(stryker, "stryker"))
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["mutation_unreadable"]
    assert run.target("web")["mutation"]["detail"] == (
        "TypeScript の範囲を関数の単位で決めるには、対象に関数の大きさの設定(oxlint)が要ります。"
    )
    assert stryker.calls == []


def test_typescript_whose_function_ranges_cannot_be_read_cannot_be_confirmed(project):
    # oxlint が失敗すると、関数の範囲が分からないので、範囲を決められない
    base = changed_ts(project, ("a + 1", "a + 2"))
    stryker = project.fake(stryker={"files": {"a.ts": []}})
    oxlint = project.fake(stderr="oxlint が落ちました\n", exit=2)
    one = target(
        "web",
        include=["**/*.ts"],
        mutation=mutation_tool(stryker, "stryker"),
        function_size=size_tool(oxlint, "oxlint"),
    )
    project.settings({**mutating(), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert "mutation_unreadable" in run.result["reasons"]
    assert "oxlint が落ちました" in run.target("web")["mutation"]["detail"]
    assert stryker.calls == []


# b.ts の k は 1〜3 行目
TS_B = "export function k(a: number) {\n  return a - 1\n}\n"


def quality_settings(project: Project) -> dict[str, Any]:
    """いま書いてある品質の設定。"""
    return json.loads(files.read_text(project.root / ".kiro/settings/quality.yaml"))


def test_typescript_function_ranges_outside_the_committed_file_cannot_be_confirmed(project):
    # oxlint は作業ツリーを読む。コミットしていない関数があると、行がコミットの中身と合わない
    base = changed_ts(project, ("a + 1", "a + 2"))
    fake = ts_project(project, {}, {"a.ts": [[1, 3, "f"], [20, 22, "later"]]})
    project.commit()
    later = "function later() {\n  return 1\n}\n"
    project.write("web/a.ts", TS.replace("a + 1", "a + 2") + "\n" * 8 + later)
    run = project.check(base)
    assert (run.code, run.result["reasons"]) == (1, ["mutation_unreadable"])
    assert "web/a.ts" in run.target("web")["mutation"]["detail"]
    assert fake.calls == []


def test_a_typescript_function_ending_at_the_end_of_a_file_without_a_newline_is_measured(project):
    # 最後の行に改行が無くても、その行で終わる関数の範囲は、コミットの中身に収まっている
    source = "const add = (a: number) =>\n  a + 1"
    project.write("web/a.ts", source)
    base = project.commit()
    project.write("web/a.ts", source.replace("a + 1", "a + 2"))
    killed = {"start": 2, "end": 2, "status": "Killed"}
    fake = ts_project(project, {"a.ts": [killed]}, {"a.ts": [[1, 2, "add"]]})
    project.commit()
    run = project.check(base)
    assert (run.code, run.result["reasons"]) == (0, [])
    assert fake.calls == [["--mutate", "a.ts:1-2", "--reporters", "json"]]


def test_targets_with_different_oxlint_settings_get_their_own_function_ranges(project):
    # 同じファイルを見る 2 つの対象でも、関数の大きさの設定が違えば、関数の範囲を使い回さない
    base = changed_ts(project, ("a + 1", "a + 2"))
    targets = []
    for name, functions in (("one", [[1, 3, "f"]]), ("two", [[1, 8, "whole"]])):
        stryker = project.fake(
            stryker={"files": {"a.ts": [{"start": 2, "end": 2, "status": "Killed"}]}}
        )
        oxlint = project.fake(oxlint={"functions": {"a.ts": functions}})
        targets.append(
            target(
                name,
                root="web",
                include=["**/*.ts"],
                mutation=mutation_tool(stryker, "stryker"),
                function_size=size_tool(oxlint, "oxlint"),
            )
        )
    project.settings({**mutating(), "targets": targets})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    ranges = [run.target(name)["mutation"]["range"] for name in ("one", "two")]
    assert ranges == [
        [{"file": "web/a.ts", "name": "f", "start": 1, "end": 3}],
        [{"file": "web/a.ts", "name": "whole", "start": 1, "end": 8}],
    ]


# --- 結果の細部(最終検証で見逃しに気づかなかった所) -------------------------------------------


def changed_m(project: Project, scope: str, mutants: dict[str, Any]) -> tuple[str, Any]:
    """f と g のあるファイルの f を変え、範囲 scope で、偽の mutmut だけの対象 svc を置く。"""
    base = changed_f(project)
    mutmut = project.fake(mutmut={"files": mutants})
    project.settings({**mutating(scope), "targets": [target(mutation=mutation_tool(mutmut))]})
    return base, mutmut


def test_no_mutants_in_the_all_scope_cannot_be_confirmed(project):
    base, _ = changed_m(project, "all", {"m.py": {}})
    project.commit()
    run = project.check(base)
    assert run.target("svc")["mutation"] == {
        "scope": "all",
        "status": "unreadable",
        "detail": "範囲のファイルがあるのに、結果のミュータントが 0 個でした。",
        "killed": 0,
        "survived": 0,
        "survivors": [],
    }


def test_an_unknown_mutmut_exit_code_is_counted_as_survived(project):
    base, _ = changed_m(project, "all", {"m.py": {"m.x_f__mutmut_1": [2, 2, 99]}})
    project.commit()
    run = project.check(base)
    assert run.target("svc")["mutation"]["survivors"] == [
        {"file": "svc/m.py", "line": 2, "status": "survived", "description": "x_f__mutmut_1"}
    ]


@pytest.mark.parametrize("scope", ["all", "diff"])
def test_a_missing_mutmut_result_file_is_named(project, scope):
    base = changed_f(project)
    mutmut = python_project(project, {"other.py": {"other.x_o__mutmut_1": [1, 1, 1]}})
    project.settings({**quality_settings(project), **mutating(scope)})
    project.commit()
    run = project.check(base)
    meta = project.root / "svc" / "mutants" / "m.py.meta"
    detail = run.target("svc")["mutation"]["detail"]
    assert detail.startswith(f"mutmut の結果 {meta} を読み込めません(`{mutmut.command[0]} run ")


def test_targets_with_the_same_files_and_different_tools_are_measured_separately(project):
    base = changed_f(project)
    first = project.fake(mutmut={"files": {"m.py": {"m.x_f__mutmut_1": [2, 2, 0]}}})
    second = project.fake(mutmut={"files": {"m.py": {"m.x_f__mutmut_1": [2, 2, 1]}}})
    targets = [
        target(mutation=mutation_tool(first)),
        target("again", root="svc", mutation=mutation_tool(second)),
    ]
    project.settings({**mutating("all"), "targets": targets})
    project.commit()
    run = project.check(base)
    sections = [run.target(name)["mutation"] for name in ("svc", "again")]
    assert [(one["killed"], one["survived"]) for one in sections] == [(0, 1), (1, 0)]


def test_a_survivor_in_a_nested_package_is_described_by_its_function(project):
    source = "class C:\n    def m(self):\n        return 1\n"
    project.write("svc/pkg/k.py", source)
    base = project.commit()
    project.write("svc/pkg/k.py", source.replace("return 1", "return 3"))
    python_project(project, {"pkg/k.py": {"pkg.k.xǁCǁm__mutmut_1": [3, 3, 0]}})
    project.commit()
    run = project.check(base)
    assert [one["description"] for one in run.target("svc")["mutation"]["survivors"]] == [
        "xǁCǁm__mutmut_1"
    ]


def test_a_change_on_the_def_line_changes_the_function(project):
    project.write("svc/m.py", SOURCE)
    base = project.commit()
    project.write("svc/m.py", SOURCE.replace("def f(a):", "def f(a, z=0):"))
    fake = python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1]}})
    project.commit()
    project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]


def test_the_range_of_a_later_target_is_shown_after_one_without_a_range(project):
    # 先の対象 first は構文木を読めず範囲を測れない。後の対象 svc の範囲の数は要約に出る
    base = changed_f(project)
    project.write("first/m.py", "def broken(:\n")
    fake = python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1]}})
    settings = quality_settings(project)
    lone = project.fake(mutmut={"files": {"m.py": {}}})
    settings["targets"] = [target("first", mutation=mutation_tool(lone)), *settings["targets"]]
    project.settings(settings)
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]
    assert "- svc: ミューテーションテストの範囲は 1 単位" in run.summary


def test_typescript_files_of_the_all_scope_are_joined_with_commas(project):
    project.write("web/a.ts", TS)
    project.write("web/b.ts", TS_B)
    base = project.commit()
    project.write("web/a.ts", TS.replace("a + 1", "a + 2"))
    killed = [{"start": 2, "end": 2, "status": "Killed"}]
    stryker = project.fake(stryker={"files": {"a.ts": killed, "b.ts": killed}})
    one = target("web", include=["**/*.ts"], mutation=mutation_tool(stryker, "stryker"))
    project.settings({**mutating("all"), "targets": [one]})
    project.commit()
    run = project.check(base)
    assert stryker.calls == [["--mutate", "a.ts,b.ts", "--reporters", "json"]]
    assert run.target("web")["mutation"]["killed"] == 2


def test_range_files_missing_from_the_stryker_report_are_all_named(project):
    project.write("web/b.ts", TS_B)
    base = changed_ts(project, ("a + 1", "a + 2"))
    project.write("web/b.ts", TS_B.replace("a - 1", "a - 2"))
    ts_project(project, {"other.ts": []}, {**TS_FUNCTIONS, "b.ts": [[1, 3, "k"]]})
    project.commit()
    run = project.check(base)
    assert run.target("web")["mutation"]["detail"] == (
        "範囲の単位のファイル web/a.ts、web/b.ts が、StrykerJS の報告に載っていません。"
    )


def test_a_stryker_report_file_outside_the_repository_is_skipped(project):
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"a.ts": [{"start": 2, "end": 2, "status": "Killed"}]})
    stryker = next(fake for fake in project.fakes if "stryker" in fake.spec)
    # cwd(web)から 2 つ上は、リポジトリの外
    stryker.spec["stryker"]["outside"] = [
        posixpath.join(posixpath.pardir, posixpath.pardir, "x.ts")
    ]
    project.commit()
    run = project.check(base)
    assert run.code == 0
    assert run.target("web")["mutation"]["killed"] == 1


def test_a_typescript_mutant_outside_every_unit_is_not_counted(project):
    base = changed_ts(project, ("a + 1", "a + 2"))
    mutants = [
        {"start": 2, "end": 2, "status": "Killed"},
        {"start": 10, "end": 10, "status": "Survived", "always": True},
    ]
    ts_project(project, {"a.ts": mutants})
    project.commit()
    run = project.check(base)
    assert run.code == 0
    section = run.target("web")["mutation"]
    assert (section["killed"], section["survived"]) == (1, 0)


def test_typescript_function_ranges_that_cannot_be_read_are_named(project):
    base = changed_ts(project, ("a + 1", "a + 2"))
    ts_project(project, {"a.ts": []})
    oxlint = next(fake for fake in project.fakes if "oxlint" in fake.spec)
    oxlint.spec["oxlint"]["broken"] = True
    project.commit()
    run = project.check(base)
    assert run.target("web")["mutation"]["detail"] == (
        "oxlint の出力か、対象のファイルを読み込めません。"
    )


# --- 単位の表の細部 --------------------------------------------------------------------------


def test_a_function_of_a_package_under_src_is_named_without_src(project):
    # mutmut は、名前の頭の `src.` を落とす。パッケージの __init__.py の関数は、名前に __init__ が
    # 入る形と入らない形の両方で渡す
    source = "def f(a):\n    return a + 1\n"
    project.write("svc/src/pkg/__init__.py", source)
    base = project.commit()
    project.write("svc/src/pkg/__init__.py", source.replace("a + 1", "a + 2"))
    fake = python_project(project, {"src/pkg/__init__.py": {"pkg.x_f__mutmut_1": [2, 2, 1]}})
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", "pkg.__init__.x_f__mutmut_*", "pkg.x_f__mutmut_*"]]
    assert run.target("svc")["mutation"]["killed"] == 1


def test_a_function_before_a_class_is_a_unit(project):
    source = "def f(a):\n    return a + 1\n\n\nclass C:\n    def m(self):\n        return 1\n"
    project.write("svc/m.py", source)
    base = project.commit()
    project.write("svc/m.py", source.replace("a + 1", "a + 2"))
    fake = python_project(project, {"m.py": {"m.x_f__mutmut_1": [2, 2, 1]}})
    project.commit()
    project.check(base)
    assert fake.calls == [["run", "m.x_f__mutmut_*"]]


@pytest.mark.parametrize("inner", [[5, 6], [6, 8]], ids=["same-start", "same-end"])
def test_a_function_sharing_a_first_or_last_line_with_its_outer_function_is_inside(project, inner):
    base = changed_ts(project, ("a * 2", "a * 3"))
    functions = {"a.ts": [[1, 3, "f"], [5, 8, "g"], [*inner, "h"]]}
    fake = ts_project(project, {"a.ts": [{"start": 6, "end": 6, "status": "Killed"}]}, functions)
    project.commit()
    project.check(base)
    assert fake.calls == [["--mutate", "a.ts:5-8", "--reporters", "json"]]


# --- 行を消しただけの変更(1.1、1.3、1.5) ------------------------------------------------------

# LIMIT は関数の外。f は途中と終わりの間にコメントがあり、if の中の行は、どの関数にも入らない
CUTS = """\
LIMIT = 9


def f(a):
    b = a + 1
    c = b * 2

    # 終わりに返す
    return c


def g(a):
    d = a - 1
    return d


if LIMIT:
    level = 1
    trace = 2


class C:
    def m(self, a):
        return a + 1

    def n(self, a):
        return a + 2


def h(a):
    e = a * 3
    return e
"""


def cut_only(project: Project, path: str, source: str, gone: str) -> str:
    """source を置いてコミットし、gone の行だけを消す。基準のコミットを返す。"""
    assert source.count(gone) == 1
    project.write(path, source)
    base = project.commit()
    project.write(path, source.replace(gone, ""))
    return base


@pytest.mark.parametrize(
    ("gone", "name"),
    [
        ("    c = b * 2\n", "f"),
        ("    d = a - 1\n", "g"),
        ("    return d\n", "g"),
        ("    return c\n", "f"),
        ("    return e\n", "h"),
    ],
    ids=["inside", "first-statement", "last", "last-after-a-comment", "last-of-the-file"],
)
def test_a_function_that_only_lost_lines_is_in_the_range(project, gone, name):
    base = cut_only(project, "svc/m.py", CUTS, gone)
    mutants = {f"m.x_{one}__mutmut_1": [1, 1, 0] for one in "fgh"}
    fake = python_project(project, {"m.py": mutants})
    project.commit()
    run = project.check(base)
    assert fake.calls == [["run", f"m.x_{name}__mutmut_*"]]
    assert (run.code, run.result["reasons"]) == (1, ["survivors"])
    section = run.target("svc")["mutation"]
    assert [unit["name"] for unit in section["range"]] == [name]
    assert section["survived"] == 1


@pytest.mark.parametrize(
    "gone",
    [
        "LIMIT = 9\n",
        "def g(a):\n    d = a - 1\n    return d\n\n\n",
        "if LIMIT:\n    level = 1\n    trace = 2\n\n\n",
        "    level = 1\n",
        "\n    def n(self, a):\n        return a + 2\n",
        "\n\ndef h(a):\n    e = a * 3\n    return e\n",
    ],
    ids=["first-line", "function", "block", "line-of-a-block", "method", "last-function"],
)
def test_lines_deleted_outside_the_remaining_functions_change_none_of_them(project, gone):
    base = cut_only(project, "svc/m.py", CUTS, gone)
    fake = python_project(project, {"m.py": {}})
    project.commit()
    run = project.check(base)
    assert fake.calls == []
    section = run.target("svc")["mutation"]
    assert (section["status"], section["range"]) == ("measured", [])
    assert (run.code, run.result["reasons"]) == (0, [])


# add は波括弧の無い関数で、終わりの行を消すと、消した所が関数の終わりの行のあとになる
CUTS_TS = """\
function f(a: number) {
  const b = a + 1
  const c = b * 2
  return c
}

function g(a: number) {
  return a - 1
}

const add = (a: number) =>
  a
    + 1

const twice = (a: number) =>
  a

    // 2 倍にする
    * 2

if (DEBUG) {
  setLevel(1)
  setTrace(2)
}
"""


@pytest.mark.parametrize(
    ("gone", "functions", "given"),
    [
        ("  const c = b * 2\n", [[1, 4, "f"], [6, 8, "g"], [10, 12, "add"]], "a.ts:1-4"),
        ("  return c\n", [[1, 4, "f"], [6, 8, "g"], [10, 12, "add"]], "a.ts:1-4"),
        ("    + 1\n", [[1, 5, "f"], [7, 9, "g"], [11, 12, "add"]], "a.ts:11-12"),
        ("    * 2\n", [[1, 5, "f"], [11, 13, "add"], [15, 16, "twice"]], "a.ts:15-16"),
    ],
    ids=["inside", "last-statement", "last-line", "last-line-after-a-comment"],
)
def test_a_typescript_function_that_only_lost_lines_is_in_the_range(
    project, gone, functions, given
):
    base = cut_only(project, "web/a.ts", CUTS_TS, gone)
    line = int(given.split("-")[1])
    survivor = {"start": line, "end": line, "status": "Survived"}
    fake = ts_project(project, {"a.ts": [survivor]}, {"a.ts": functions})
    project.commit()
    run = project.check(base)
    assert fake.calls == [["--mutate", given, "--reporters", "json"]]
    assert (run.code, run.result["reasons"]) == (1, ["survivors"])


@pytest.mark.parametrize(
    ("gone", "functions"),
    [
        ("function g(a: number) {\n  return a - 1\n}\n\n", [[1, 5, "f"], [7, 9, "add"]]),
        ("  setLevel(1)\n", [[1, 5, "f"], [7, 9, "g"], [11, 13, "add"]]),
    ],
    ids=["function", "line-of-a-block"],
)
def test_typescript_lines_deleted_outside_the_remaining_functions_change_none_of_them(
    project, gone, functions
):
    base = cut_only(project, "web/a.ts", CUTS_TS, gone)
    fake = ts_project(project, {}, {"a.ts": functions})
    project.commit()
    run = project.check(base)
    assert fake.calls == []
    section = run.target("web")["mutation"]
    assert (section["status"], section["range"]) == ("measured", [])
    assert run.code == 0


def test_a_file_that_only_lost_lines_is_not_measured_by_the_others(project):
    # カバレッジ・関数の大きさ・除外コメントは、足した行のあるファイルだけを見る
    source = CUTS.replace("e = a * 3", "e = a * 3  # pragma: no mutate")
    base = cut_only(project, "svc/m.py", source, "    d = a - 1\n")
    coverage, size, mutmut = project.fake(), project.fake(), project.fake(mutmut={"files": {}})
    one = target(
        coverage=coverage_tool(coverage),
        mutation=mutation_tool(mutmut),
        function_size=size_tool(size),
    )
    diffs = {"task": "diff", "final": "diff"}
    project.settings({"coverage": diffs, "mutation": diffs, "targets": [one]})
    project.commit()
    found = project.check(base).target("svc")
    assert found["coverage"]["status"] == "empty"
    assert found["function_size"] == {"status": "empty", "violations": []}
    assert found["exclusions"] == []
    assert (coverage.calls, size.calls) == ([], [])
    assert mutmut.calls == [["run", "m.x_g__mutmut_*"]]
