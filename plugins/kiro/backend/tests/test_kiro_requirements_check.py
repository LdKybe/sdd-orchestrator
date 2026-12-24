"""requirements_check.py のテスト。要件の文書の機械の検査を、コマンドの入口
(`requirements_check.main`)とフックの入口(`requirements_check.run_hook`)から確かめる。

- 検査の決まり: 出どころの印の無い受け入れ条件(5.1)、印の形(1.2)、「やらないこと」の欠け(5.2)、
  対象外のスペック(5.4)
- コマンド: 終了コード(誤り無しと対象外は 0、誤りありは 1)
- フックの入口: 要件の文書でない書き込み・対象外は何も出さず 0、誤りは 2 と文面、壊れた入力は 0
"""

import io
import json
import sys
from pathlib import Path

import pytest
from kiro_spec import files, requirements_check

FEATURE = "sample-feature"

DOC = """# Requirements Document

## Introduction

説明。

## Boundary Context

- **In scope**:
  - 一覧を出すこと
- **Out of scope**:
  - 並べ替え(Q-02)
- **Adjacent expectations**: なし

## Requirements

### Requirement 1: 一覧

**Objective:** As a 利用者, I want 一覧, so that 見られる

#### Acceptance Criteria

1. The 一覧 shall 名前を出す。(依頼)
2. When 開いたとき, the 一覧 shall 新しい順に並べる。(Q-01)

### Requirement 2: 絞り込み

#### Acceptance Criteria

1. If 条件に合う物が無いとき, the 一覧 shall 「ありません」と出す。(Q-01、Q-03)
"""


AC = "#### Acceptance Criteria"
OUT_OF_SCOPE = "## Boundary Context\n\n- **Out of scope**: 並べ替え\n\n"


def spec(mem_dir: Path, text: str = DOC, flag: object = True, name: str = FEATURE) -> Path:
    folder = mem_dir / ".kiro" / "specs" / name
    files.make_dir(folder)
    files.write_text_atomic(folder / "requirements.md", text)
    data: dict[str, object] = {"feature_name": name}
    if flag is not None:
        data["requirement_sources"] = flag
    files.write_text_atomic(folder / "spec.json", json.dumps(data))
    return mem_dir


class Checker:
    """スペックを一時のプロジェクトに書き、コマンドの入口で検査して、誤りの文面を返す。"""

    def __init__(self, mem_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
        self.mem_dir = mem_dir
        self.monkeypatch = monkeypatch
        self.capsys = capsys
        self.count = 0

    def project(self) -> Path:
        self.count += 1
        return self.mem_dir / f"p{self.count}"

    def run(self, project: Path, name: str = FEATURE) -> list[str] | None:
        """誤りの文面の並び。対象外なら None。終了コードが誤りの有無と合うことも確かめる。"""
        files.FILES.chdir(project)
        code = requirements_check.main([name])
        out = self.capsys.readouterr().out
        if f"{name}: 対象外です" in out:
            assert code == 0
            return None
        prefix = f".kiro/specs/{name}/requirements.md: "
        errors = [line.removeprefix(prefix) for line in out.splitlines() if line.startswith(prefix)]
        assert code == (1 if errors else 0), out
        return errors

    def __call__(self, text: str) -> list[str]:
        """印の付いたスペック(requirement_sources が true)の文書の誤り。"""
        errors = self.run(spec(self.project(), text))
        assert errors is not None
        return errors


@pytest.fixture
def check(mem_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> Checker:
    return Checker(mem_dir, monkeypatch, capsys)


# --- 印 (5.1、1.2) ----------------------------------------------------------------------------


def test_marked_document_has_no_errors(check: Checker):
    assert check(DOC) == []


def test_criterion_without_mark_is_reported_with_its_number(check: Checker):
    text = DOC.replace("新しい順に並べる。(Q-01)", "新しい順に並べる。")
    errors = check(text)
    assert len(errors) == 1
    assert "受け入れ条件 1.2" in errors[0]
    assert "出どころの印がありません" in errors[0]


def test_every_unmarked_criterion_is_reported(check: Checker):
    text = DOC.replace("(依頼)", "").replace("(Q-01、Q-03)", "")
    errors = check(text)
    assert ["1.1" in errors[0], "2.1" in errors[1], len(errors)] == [True, True, 2]


@pytest.mark.parametrize(
    "mark",
    [
        "(依頼)",
        "(Q-03)",
        "(Q-01、Q-04)",
        "(Q-01, Q-04)",
        "(依頼、Q-12)",
        "（依頼）",
        "（Q-03）",
        "（Q-01、Q-04）",
        "(Q-01,Q-04)",
        "(request)",
        "(brief)",
        "(brief、Q-12)",
        "（brief）",
        "(依頼)。",
        "(Q-03).",
        "  (依頼)  ",
    ],
    ids=[
        "request-ja",
        "one-qa",
        "two-qa-ja-comma",
        "two-qa-comma",
        "request-ja-and-qa",
        "fullwidth-request-ja",
        "fullwidth-one-qa",
        "fullwidth-two-qa",
        "two-qa-no-space",
        "request",
        "brief",
        "brief-and-qa",
        "fullwidth-brief",
        "request-ja-then-ja-period",
        "one-qa-then-period",
        "request-ja-with-spaces",
    ],
)
def test_mark_forms_are_accepted(mark: str, check: Checker):
    text = DOC.replace("名前を出す。(依頼)", f"名前を出す{mark}")
    assert check(text) == []


@pytest.mark.parametrize(
    "tail",
    [
        "(例)",
        "(Q-)",
        "(Q-a1)",
        "(依頼とQ-01)",
        "(依頼) を参照",
        "(Q-01、例)",
        "依頼",
        "(依頼",
    ],
    ids=[
        "example",
        "qa-without-number",
        "qa-with-letter",
        "request-and-qa-without-comma",
        "text-after-mark",
        "qa-and-example",
        "no-parentheses",
        "unclosed",
    ],
)
def test_other_brackets_are_not_marks(tail: str, check: Checker):
    text = DOC.replace("名前を出す。(依頼)", f"名前を出す。{tail}")
    errors = check(text)
    assert len(errors) == 1 and "1.1" in errors[0]


def test_mark_on_a_continuation_line_counts(check: Checker):
    text = DOC.replace(
        "1. The 一覧 shall 名前を出す。(依頼)",
        "1. The 一覧 shall 名前を出す。\n   長い条件の続きの行。(依頼)",
    )
    assert check(text) == []


def test_mark_in_the_middle_of_a_criterion_does_not_count(check: Checker):
    text = DOC.replace(
        "1. The 一覧 shall 名前を出す。(依頼)",
        "1. The 一覧 shall 名前を出す。(依頼)\n   あとから足した続きの行。",
    )
    errors = check(text)
    assert len(errors) == 1 and "1.1" in errors[0]


def test_numbered_lists_outside_acceptance_criteria_are_not_criteria(check: Checker):
    text = DOC.replace("説明。", "説明。\n\n1. 番号付きの説明\n2. もう 1 つ")
    assert check(text) == []


def test_document_without_criteria_is_not_checked(check: Checker):
    text = "# Requirements Document\n\n## Project Description (Input)\n説明\n\n## Requirements\n"
    assert check(text) == []


def no_mark(*ids: str) -> list[str]:
    return [
        f"受け入れ条件 {id} に出どころの印がありません。"
        "末尾に (brief) か (Q-NN) を書いてください(brief の無いスペックでは (依頼))。"
        for id in ids
    ]


@pytest.mark.parametrize(
    ("headings", "ids"),
    [
        (["## Requirements", "### Requirement 7: a", AC], ["7.1"]),
        (["## Requirements", AC], ["0.1"]),
        (["## Requirements", "### a", AC, "### b", AC], ["1.1", "2.1"]),
        (["## Requirements", "### Requirement 4: a", AC, "### b", AC], ["4.1", "5.1"]),
        (["## requirements (続き)", "### 要件 2", "#### acceptance criteria"], ["2.1"]),
        (["## Requirements", "### 1", AC, "## Requirements 2", "### a", AC], ["1.1", "2.1"]),
        (["## Requirements", "### 1", "#### Notes 9", AC], ["1.1"]),
    ],
    ids=[
        "numbered",
        "before-the-first-requirement",
        "without-numbers",
        "number-after-a-numbered-one",
        "lower-case-and-suffix",
        "two-requirements-headings",
        "deeper-heading-is-not-a-requirement",
    ],
)
def test_criteria_are_numbered_by_the_requirement_heading(
    headings: list[str], ids: list[str], check: Checker
):
    lines = [f"{h}\n\n1. 印の無い文\n" if h.lower() == AC.lower() else h for h in headings]
    errors = check(OUT_OF_SCOPE + "\n".join(lines))
    assert errors == no_mark(*ids)


@pytest.mark.parametrize(
    "before",
    ["", "### Requirement 1: a\n", "# Requirements\n### 1\n", "## Notes\n### 1\n"],
    ids=["no-heading", "only-a-deeper-heading", "level-1-requirements", "other-section"],
)
def test_criteria_outside_the_requirements_section_are_not_read(before: str, check: Checker):
    # 印の無い項目が、`## Requirements` の中に無ければ受け入れ条件ではない
    assert check(f"{before}{AC}\n\n1. 印の無い文\n\n{DOC}") == []


def test_list_under_another_heading_in_a_requirement_is_not_criteria(check: Checker):
    text = DOC.replace("### Requirement 2: 絞り込み", "#### Notes\n\n1. 番号の付いた覚え書き\n")
    assert check(text) == []


def test_text_before_the_first_criterion_and_after_a_blank_line_is_ignored(check: Checker):
    text = DOC.replace(
        "\n\n1. The 一覧 shall 名前を出す。(依頼)",
        "\n前置きの文。\n1. The 一覧 shall 名前を出す。(依頼)\n\n空行のあとの文。",
    )
    assert check(text) == []


def test_mark_broken_over_two_lines_counts(check: Checker):
    text = DOC.replace("名前を出す。(依頼)", "名前を出す。(Q-01、\n   Q-02)")
    assert check(text) == []


# --- やらないこと (5.2) -----------------------------------------------------------------------


def test_missing_boundary_context_is_reported(check: Checker):
    text = DOC.replace("## Boundary Context", "## Notes").replace("**Out of scope**", "**Other**")
    errors = check(text)
    assert len(errors) == 1
    assert "やらないこと" in errors[0] and "ありません" in errors[0]


def test_missing_out_of_scope_is_reported(check: Checker):
    text = DOC.replace("- **Out of scope**:\n  - 並べ替え(Q-02)\n", "")
    errors = check(text)
    assert len(errors) == 1 and "ありません" in errors[0]


def test_empty_out_of_scope_is_reported(check: Checker):
    text = DOC.replace("- **Out of scope**:\n  - 並べ替え(Q-02)\n", "- **Out of scope**:\n")
    errors = check(text)
    assert len(errors) == 1 and "空です" in errors[0]


def test_out_of_scope_on_the_same_line_counts(check: Checker):
    text = DOC.replace(
        "- **Out of scope**:\n  - 並べ替え(Q-02)\n", "- **Out of scope**: 並べ替えはしない\n"
    )
    assert check(text) == []


def test_out_of_scope_with_a_note_before_the_colon_counts(check: Checker):
    text = DOC.replace("- **Out of scope**:", "- **Out of scope**(やらないこと):")
    assert check(text) == []


def test_out_of_scope_with_only_a_note_and_no_items_is_empty(check: Checker):
    text = DOC.replace(
        "- **Out of scope**:\n  - 並べ替え(Q-02)\n", "- **Out of scope**(やらないこと)\n"
    )
    errors = check(text)
    assert len(errors) == 1 and "空です" in errors[0]


def test_out_of_scope_outside_boundary_context_does_not_count(check: Checker):
    text = DOC.replace("- **Out of scope**:\n  - 並べ替え(Q-02)\n", "").replace(
        "説明。", "説明。\n\n- **Out of scope**: ここは範囲の節ではない"
    )
    errors = check(text)
    assert len(errors) == 1 and "ありません" in errors[0]


MISSING = ["「やらないこと」(Boundary Context の Out of scope)がありません。"]
EMPTY = ["「やらないこと」(Boundary Context の Out of scope)が空です。"]


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        ("- **Out of scope**: 並べ替え: しない\n", []),
        ("- **Out of scope**: :\n", []),
        ("- **Out of scope**：しない\n", []),
        ("- **Out of scope**:\n\n  - 並べ替え\n", []),
        ("- **Out of scope**:\n  並べ替えはしない\n", []),
        ("- **Out of scope**:\n  - \n  - 並べ替え\n", []),
        ("  - **out of scope**:\n    - 並べ替え\n", []),
        ("- **Out of scope**:\n  - \n", EMPTY),
        ("- **Out of scope**: \n", EMPTY),
        ("- **Out of scope**:\n", EMPTY),
        ("- **Out of scope**:\n- 並べ替え\n", EMPTY),
        ("  - **Out of scope**:\n  - 並べ替え\n", EMPTY),
        ("- **Out of scope**:\n### 続き\n  - 並べ替え\n", EMPTY),
        ("### 続き\n- **Out of scope**: しない\n", MISSING),
        ("- **In scope**: 一覧\n", MISSING),
    ],
    ids=[
        "two-colons",
        "only-a-colon-after-the-colon",
        "fullwidth-colon",
        "blank-line-before-items",
        "nested-text-without-bullet",
        "empty-bullet-then-item",
        "indented-item",
        "only-an-empty-bullet",
        "spaces-after-the-colon",
        "nothing-below",
        "sibling-item",
        "indented-sibling-item",
        "items-under-another-heading",
        "under-another-heading",
        "no-out-of-scope",
    ],
)
def test_out_of_scope_content(section: str, expected: list[str], check: Checker):
    text = (
        "# 題\n\n## Boundary Context (範囲)\n\n"
        f"{section}\n## Requirements\n\n### 1\n\n{AC}\n\n1. 文(依頼)\n"
    )
    assert check(text) == expected


def test_boundary_context_must_be_a_second_level_heading(check: Checker):
    text = DOC.replace("## Boundary Context", "# Boundary Context")
    assert check(text) == MISSING


# --- 対象 (5.4) -------------------------------------------------------------------------------

UNMARKED = DOC.replace("(依頼)", "").replace("(Q-01)", "").replace("(Q-01、Q-03)", "")


def test_spec_with_flag_is_checked(check: Checker):
    assert len(check(UNMARKED)) == 3


@pytest.mark.parametrize("flag", [None, False, "true", 1])
def test_spec_without_true_flag_is_not_a_target(flag: object, check: Checker):
    assert check.run(spec(check.project(), UNMARKED, flag=flag)) is None


def test_unreadable_spec_json_is_not_a_target(check: Checker):
    project = spec(check.project(), UNMARKED)
    files.write_text_atomic(project / ".kiro/specs" / FEATURE / "spec.json", "{ broken")
    assert check.run(project) is None


def test_missing_files_are_not_a_target(check: Checker):
    project = spec(check.project(), UNMARKED)
    files.remove(project / ".kiro/specs" / FEATURE / "requirements.md")
    assert check.run(project) is None
    assert check.run(project, "no-such-spec") is None
    assert check.run(project, "../outside") is None


# --- コマンド ---------------------------------------------------------------------------------


def run_command(project: Path, monkeypatch, capsys, *names: str) -> tuple[int, str]:
    files.FILES.chdir(project)
    code = requirements_check.main(list(names))
    return code, capsys.readouterr().out


def test_command_returns_0_without_errors(mem_dir: Path, monkeypatch, capsys):
    code, out = run_command(spec(mem_dir), monkeypatch, capsys, FEATURE)
    assert code == 0
    assert "誤りはありません" in out


def test_command_returns_1_and_lists_errors(mem_dir: Path, monkeypatch, capsys):
    code, out = run_command(spec(mem_dir, UNMARKED), monkeypatch, capsys, FEATURE)
    assert code == 1
    assert out.count("出どころの印がありません") == 3
    assert f".kiro/specs/{FEATURE}/requirements.md" in out


def test_command_returns_0_for_a_spec_that_is_not_a_target(mem_dir: Path, monkeypatch, capsys):
    code, out = run_command(spec(mem_dir, UNMARKED, flag=None), monkeypatch, capsys, FEATURE)
    assert code == 0
    assert "対象外" in out


def test_command_checks_every_named_spec(mem_dir: Path, monkeypatch, capsys):
    spec(mem_dir)
    spec(mem_dir, UNMARKED, name="other-feature")
    code, out = run_command(mem_dir, monkeypatch, capsys, FEATURE, "other-feature")
    assert code == 1
    assert "誤りはありません" in out and "other-feature" in out


def test_command_without_names_checks_every_spec_with_requirements(
    mem_dir: Path, monkeypatch, capsys
):
    spec(mem_dir, name="b-bad", text=DOC.replace("名前を出す。(依頼)", "名前を出す。"))
    spec(mem_dir, name="c-good")
    spec(mem_dir, name="a-old", flag=None)
    files.make_dir(mem_dir / ".kiro/specs/d-no-document")
    code, out = run_command(mem_dir, monkeypatch, capsys)
    assert code == 1
    assert out.splitlines() == [
        "a-old: 対象外です(spec.json に requirement_sources の印が無いか、文書が読めません)。",
        "b-bad: 要件の文書に誤りがあります。",
        *(f".kiro/specs/b-bad/requirements.md: {error}" for error in no_mark("1.1")),
        "c-good: 誤りはありません。",
    ]


def test_command_without_any_spec_says_so(mem_dir: Path, monkeypatch, capsys):
    nothing = "要件の文書のあるスペックがありません(.kiro/specs/<名前>/requirements.md)。\n"
    assert run_command(mem_dir, monkeypatch, capsys) == (0, nothing)
    files.make_dir(mem_dir / ".kiro/specs/empty")
    assert run_command(mem_dir, monkeypatch, capsys) == (0, nothing)


def test_command_help_tells_what_is_checked(monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "1000")  # 途中で折り返させない
    with pytest.raises(SystemExit) as finished:
        requirements_check.main(["--help"])
    assert finished.value.code == 0
    assert capsys.readouterr().out.splitlines() == [
        "usage: requirements-check [-h] [スペックの名前 ...]",
        "",
        "スペックの要件の文書(.kiro/specs/<名前>/requirements.md)を検査します。"
        "受け入れ条件の末尾の出どころの印と、「やらないこと」(Boundary Context の Out of scope)"
        "があるかを見ます。カレントディレクトリをプロジェクトの場所として扱います。",
        "",
        "positional arguments:",
        "  スペックの名前     検査するスペックの名前。省くと、要件の文書のあるすべてのスペック",
        "",
        "options:",
        "  -h, --help  show this help message and exit",
        "",
        "終了コード: 0 = 誤りなし(対象外を含む)、1 = 誤りがある。対象は、spec.json に "
        '"requirement_sources": true があるスペックです。`requirements-check hook` は '
        "Claude Code の PostToolUse フックから呼ぶ入口です(標準入力にフックの JSON を受けます)。",
    ]


def test_arguments_come_from_the_command_line_when_not_given(mem_dir: Path, monkeypatch, capsys):
    spec(mem_dir, UNMARKED)
    spec(mem_dir, name="other-feature")
    files.FILES.chdir(mem_dir)
    monkeypatch.setattr(sys, "argv", ["requirements-check", "other-feature"])
    assert requirements_check.main() == 0
    assert capsys.readouterr().out == "other-feature: 誤りはありません。\n"


# --- フックの入口 -----------------------------------------------------------------------------


def hook_input(file_path: str, cwd: str = "/somewhere/else") -> str:
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "cwd": cwd,
        "tool_input": {"file_path": file_path, "content": "…"},
        "tool_response": {"filePath": file_path},
    }
    return json.dumps(payload, ensure_ascii=False)


def run_hook(project: Path, file_path: str) -> requirements_check.HookResult:
    return requirements_check.run_hook(hook_input(file_path), {"CLAUDE_PROJECT_DIR": str(project)})


def requirements_path(project: Path, name: str = FEATURE) -> str:
    return str(project / ".kiro" / "specs" / name / "requirements.md")


def test_hook_reports_errors_with_exit_code_2(mem_dir: Path):
    project = spec(mem_dir, UNMARKED)
    result = run_hook(project, requirements_path(project))
    assert result.code == 2
    assert result.stderr.count("出どころの印がありません") == 3
    assert "承認を求める前に" in result.stderr
    assert f".kiro/specs/{FEATURE}/requirements.md: " in result.stderr


def test_hook_is_silent_without_errors(mem_dir: Path):
    project = spec(mem_dir)
    result = run_hook(project, requirements_path(project))
    assert (result.code, result.stderr) == (0, "")


def test_hook_is_silent_for_a_spec_that_is_not_a_target(mem_dir: Path):
    project = spec(mem_dir, UNMARKED, flag=None)
    result = run_hook(project, requirements_path(project))
    assert (result.code, result.stderr) == (0, "")


@pytest.mark.parametrize(
    "relative",
    [
        "app/backend/app/main.py",
        f".kiro/specs/{FEATURE}/design.md",
        f".kiro/specs/{FEATURE}/sub/requirements.md",
        f".kiro/specs/{FEATURE}/qa/Q-01.yaml",
        f".kiro/specs/{FEATURE}/requirements.md.bak",
        "app/plugins/kiro/templates/specs/requirements.md",
        "docs/requirements.md",
        f"kiro/specs/{FEATURE}/requirements.md",
    ],
)
def test_hook_ignores_other_files(mem_dir: Path, monkeypatch, capsys, relative: str):
    project = spec(mem_dir, UNMARKED)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))

    def run(path: str) -> tuple[int, str]:
        monkeypatch.setattr(sys, "stdin", io.StringIO(hook_input(path)))
        return requirements_check.main(["hook"]), capsys.readouterr().err

    assert run(str(project / relative)) == (0, "")
    assert run(requirements_path(project))[0] == 2  # 同じ用意で、要件の文書なら誤りを知らせる


def test_hook_ignores_paths_that_only_appear_in_the_content(mem_dir: Path):
    # 書いた内容の中に要件の文書のパスと "file_path" があっても、書いた先でなければ扱わない
    project = spec(mem_dir, UNMARKED)
    payload = {
        "tool_input": {
            "file_path": str(project / "notes.md"),
            "content": json.dumps({"file_path": requirements_path(project)}),
        }
    }
    text = json.dumps(payload)
    result = requirements_check.run_hook(text, {"CLAUDE_PROJECT_DIR": str(project)})
    assert (result.code, result.stderr) == (0, "")


def test_hook_ignores_files_outside_the_project(mem_dir: Path):
    project = spec(mem_dir / "project", UNMARKED)
    other = spec(mem_dir / "other", UNMARKED)
    result = run_hook(project, requirements_path(other))
    assert (result.code, result.stderr) == (0, "")


def test_hook_accepts_relative_and_unnormalized_paths(mem_dir: Path):
    project = spec(mem_dir, UNMARKED)
    for written in (
        f".kiro/specs/{FEATURE}/requirements.md",
        f"{project}/.kiro/specs/{FEATURE}/../{FEATURE}/./requirements.md",
    ):
        assert run_hook(project, written).code == 2, written


def test_hook_uses_cwd_when_the_project_is_not_given(mem_dir: Path):
    project = spec(mem_dir, UNMARKED)
    text = hook_input(requirements_path(project), cwd=str(project))
    assert requirements_check.run_hook(text, {}).code == 2


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        "{}",
        '{"tool_input": 1}',
        '{"tool_input": {"file_path": 3}}',
    ],
    ids=[
        "empty",
        "not-json",
        "list",
        "no-tool-input",
        "tool-input-number",
        "file-path-number",
    ],
)
def test_hook_ignores_unreadable_input(text: str):
    result = requirements_check.run_hook(text, {})
    assert (result.code, result.stderr) == (0, "")


HOOK_REPORT = "".join(
    f"{line}\n"
    for line in [
        "要件の文書に誤りがあります。利用者に承認を求める前に、次の誤りを直してください"
        "(書いた内容は保存されています)。",
        *(
            f".kiro/specs/{FEATURE}/requirements.md: {error}"
            for error in no_mark("1.1", "1.2", "2.1")
        ),
    ]
)


def test_hook_command_reads_stdin_and_writes_the_report(mem_dir: Path, monkeypatch, capsys):
    project = spec(mem_dir / "p", UNMARKED)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setattr(sys, "stdin", io.StringIO(hook_input(requirements_path(project))))
    # hook のあとに引数が続いても、フックの入口として動く
    assert requirements_check.main(["hook", "extra"]) == 2
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", HOOK_REPORT)


@pytest.mark.parametrize("cwd", ["p", None, "", 3], ids=["given", "none", "empty", "number"])
def test_hook_takes_the_project_from_cwd_or_the_current_directory(mem_dir: Path, cwd: object):
    # 入力の cwd が使えれば、ほかの場所で動いていてもそこをプロジェクトにする。使えなければ今の場所
    project = spec(mem_dir / "p", UNMARKED)
    files.make_dir(mem_dir / "elsewhere")
    files.FILES.chdir(mem_dir / "elsewhere" if cwd == "p" else project)
    given = str(project) if cwd == "p" else cwd
    text = json.dumps({"cwd": given, "tool_input": {"file_path": requirements_path(project)}})
    result = requirements_check.run_hook(text, {})
    assert (result.code, result.stderr) == (2, HOOK_REPORT)


def test_hook_reads_a_relative_path_from_the_project(mem_dir: Path):
    project = spec(mem_dir / "p", UNMARKED)
    files.make_dir(mem_dir / "elsewhere")
    files.FILES.chdir(mem_dir / "elsewhere")
    assert run_hook(project, f".kiro/specs/{FEATURE}/requirements.md").stderr == HOOK_REPORT


def test_hook_finds_the_document_through_a_symlinked_project(mem_dir: Path):
    # プロジェクトがリンクの名前で、書いたパスがその先の名前で渡っても、同じ場所と分かる
    real = spec(mem_dir / "real", UNMARKED)
    files.make_symlink(mem_dir / "link", real)
    assert run_hook(mem_dir / "link", requirements_path(real)).stderr == HOOK_REPORT


# 予期しない例外でもフックの入口が 0 で静かに終わることは、標準入力を渡す本物の起動で確かめる
# (test_kiro_boundary_bin_requirements_check.py)。


# --- 正の書類への印(spec-baseline の要件 2.2) ------------------------------------------------

BASELINE_DOC = """# Requirements Document

## Boundary Context

- **Out of scope**:
  - 並べ替え(Q-02)

## Requirements

### Requirement 1: 一覧
_Baseline: agent-roles new_
**Objective:** 一覧

#### Acceptance Criteria

1. The 一覧 shall 名前を出す。(brief)

### Requirement 2: 絞り込み
_Baseline: agent-roles R-2_

#### Acceptance Criteria

1. The 一覧 shall 絞り込む。(Q-01)

## Baseline Removals
- agent-roles R-1: 要件 2 に入った
"""

CURRENT = (
    "# agent-roles の要件\n\n## R-1: 古い\n本文\n\n## R-2: 今の\n本文\n\n"
    "## 変えたスペック\n| 回数 | スペック | 足した | 書き換えた | 消した |\n"
)


def baseline_spec(mem_dir: Path, text: str = BASELINE_DOC, *, sources: bool = True) -> Path:
    project = spec(mem_dir, text, flag=True if sources else None)
    path = project / ".kiro/specs" / FEATURE / "spec.json"
    data = json.loads(files.read_text(path))
    data["baseline"] = True
    files.write_text_atomic(path, json.dumps(data))
    current = project / ".kiro/baseline/agent-roles/requirements.md"
    files.make_dir(current.parent)
    files.write_text_atomic(current, CURRENT)
    return project


def test_baseline_marks_without_errors(check: Checker):
    assert check.run(baseline_spec(check.project())) == []


def test_baseline_spec_without_sources_flag_is_still_checked(check: Checker):
    text = BASELINE_DOC.replace("_Baseline: agent-roles new_\n", "")
    errors = check.run(baseline_spec(check.project(), text, sources=False))
    assert errors is not None
    assert len(errors) == 1 and "要件 1" in errors[0]


def test_requirement_without_baseline_mark_is_reported(check: Checker):
    text = BASELINE_DOC.replace("_Baseline: agent-roles R-2_\n", "")
    errors = check.run(baseline_spec(check.project(), text))
    assert errors is not None
    assert len(errors) == 1
    assert "要件 2" in errors[0] and "_Baseline:" in errors[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("_Baseline: agent-roles R-2_", "_Baseline: agent-roles 2_"),
        ("_Baseline: agent-roles new_", "_Baseline: AgentRoles new_"),
        ("- agent-roles R-1: 要件 2 に入った", "- agent-roles R-1"),
        ("_Baseline: agent-roles new_", "_Baseline: agent-roles new_\n_Baseline: agent-roles R-1_"),
    ],
    ids=[
        "number-without-r",
        "upper-case-feature",
        "removal-without-reason",
        "two-marks",
    ],
)
def test_wrong_baseline_forms_are_reported(old: str, new: str, check: Checker):
    errors = check.run(baseline_spec(check.project(), BASELINE_DOC.replace(old, new)))
    assert errors is not None
    assert len(errors) == 1
    assert "行" in errors[0]


def test_reference_to_missing_current_requirement_is_reported(check: Checker):
    text = BASELINE_DOC.replace("agent-roles R-2_", "agent-roles R-9_").replace(
        "- agent-roles R-1:", "- unit-runtime R-1:"
    )
    errors = check.run(baseline_spec(check.project(), text))
    assert errors is not None
    assert len(errors) == 2
    assert any("agent-roles R-9" in e for e in errors)
    assert any("unit-runtime R-1" in e and "正の書類" in e for e in errors)


def test_new_mark_for_feature_without_baseline_is_fine(check: Checker):
    text = BASELINE_DOC.replace("_Baseline: agent-roles new_", "_Baseline: brand-new new_")
    assert check.run(baseline_spec(check.project(), text)) == []


def test_spec_without_baseline_flag_does_not_check_marks(check: Checker):
    # 印の無いスペックは今のまま(出どころの印だけを見る)
    assert check.run(spec(check.project(), DOC)) == []


def test_baseline_document_before_requirements_is_not_checked(check: Checker):
    text = "# Requirements Document\n\n## Project Description (Input)\n説明\n"
    assert check.run(baseline_spec(check.project(), text)) == []


def test_baseline_spec_without_sources_flag_does_not_need_source_marks(check: Checker):
    text = BASELINE_DOC.replace("(brief)", "").replace("(Q-01)", "")
    assert check.run(baseline_spec(check.project(), text, sources=False)) == []


def test_baseline_errors_start_with_the_line_and_tell_the_reason(check: Checker):
    text = (
        BASELINE_DOC.replace("_Baseline: agent-roles new_\n", "")
        .replace("agent-roles R-2_", "agent-roles R-9_")
        .replace("- agent-roles R-1:", "- unit-runtime R-1:")
    )
    assert check.run(baseline_spec(check.project(), text)) == [
        "10 行: 要件 1 に `_Baseline:` の印がありません",
        "17 行: agent-roles R-9 は正の要件"
        "(.kiro/baseline/agent-roles/requirements.md)にありません。",
        "25 行: unit-runtime R-1 を指していますが、.kiro/baseline/unit-runtime/ に"
        "正の書類がありません。",
    ]


def test_broken_baseline_document_is_reported_with_its_place(check: Checker):
    project = baseline_spec(check.project())
    path = project / ".kiro/baseline/agent-roles/requirements.md"
    files.write_text_atomic(path, "# 要件\n\n## 番号の無い見出し\n")
    why = (
        f"正の書類が読めません({path}: 3 行: 正の要件の見出しは `## R-<番号>: <題>` の形に"
        "してください: ## 番号の無い見出し)"
    )
    assert check.run(project) == [
        f"18 行: agent-roles R-2 を指していますが、{why}。",
        f"26 行: agent-roles R-1 を指していますが、{why}。",
    ]


def test_hook_command_writes_the_report_on_stderr_only(mem_dir: Path, monkeypatch, capsys):
    project = spec(mem_dir, UNMARKED)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setattr(sys, "stdin", io.StringIO(hook_input(requirements_path(project))))
    assert requirements_check.main(["hook"]) == 2
    assert capsys.readouterr() == ("", HOOK_REPORT)


def test_hook_command_lets_the_writer_go_on_when_the_input_is_not_text(monkeypatch, capsys):
    broken = io.TextIOWrapper(io.BytesIO(b"\xff"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", broken)
    assert requirements_check.main(["hook"]) == 0
    assert capsys.readouterr() == ("", "")
