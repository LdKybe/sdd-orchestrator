"""`.kiro/trials/check-spec` のテスト。作業場は一時フォルダにする。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s .kiro/trials/tests
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "check-spec"

SPEC_JSON = {
    "feature_name": "demo", "language": "ja", "phase": "tasks-generated",
    "approvals": {
        "requirements": {"generated": True, "approved": True},
        "design": {"generated": True, "approved": True},
        "tasks": {"generated": True, "approved": True},
    },
}
REQUIREMENTS = """# Requirements Document

## Requirements

### Requirement 1: 並べる

#### Acceptance Criteria

1. When `--top N` が付く, the textstat shall 上から N 個を出す。
2. If N が 1 未満, then the textstat shall 終了コード 2 で終わる。

### Requirement 2: 保つ

#### Acceptance Criteria

1. The textstat shall いまの 3 行を変えない。
"""
DESIGN = """# Design Document: demo

## Overview
概要。

## Boundary Commitments
### This Spec Owns
- 並べる処理
### Out of Boundary
- 読み方
### Allowed Dependencies
- 標準ライブラリ
### Revalidation Triggers
- 出力の形を変える

## Architecture
1 つのファイル。

## File Structure Plan
- `textstat.py`

## Requirements Traceability
| 1.1 | 並べる |
| 1.2 | 断る |
| 2.1 | 保つ |

## Testing Strategy
- 単体のテスト
"""
SLIM_DESIGN = """# Design Document: demo

## Boundary Commitments
### This Spec Owns
- 並べる処理
### Out of Boundary
- 読み方
### Allowed Dependencies
- 標準ライブラリ
### Revalidation Triggers
- 出力の形を変える

## Design Decisions
### 並びは回数の多い順
- **Decision**: 同じ回数なら辞書順
- **Why**: 出力が毎回同じになる
- **Not chosen**: 出てきた順

## File Structure Plan
- `textstat.py` — 数えて並べる(1.1、1.2)

## Testing Strategy
- `--top N` の並びと、N が 1 未満のときの終了コード(1.1、1.2)
- `--top` が無いときの出力が変わらない(2.1)
"""
DECISIONS = "## Design Decisions\n### 並び\n- **Decision**: 辞書順\n\n"
TASKS = """# Implementation Plan

- [ ] 1. 並べる処理
- [ ] 1.1 数えて並べる
  - 完了の状態: テストが通る
  - _Requirements: 1.1, 1.2_
- [ ] 2. 出力
  - いまの 3 行を保つ
  - _Requirements: 2.1_
"""
QUESTION = "id: Q-01\nstatus: {status}\nquestion: |\n  どちらにしますか。\n"


class CheckSpecTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.spec = self.workspace / "proj" / ".kiro" / "specs" / "demo"
        self.spec.mkdir(parents=True)
        self.out = self.workspace / "out"

    def write(self, name: str, text: str) -> None:
        path = self.spec / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def complete(self, **replace: str) -> None:
        docs = {"requirements.md": REQUIREMENTS, "design.md": DESIGN, "tasks.md": TASKS}
        docs.update(replace)
        self.write("spec.json", json.dumps(SPEC_JSON))
        self.write("brief.md", "# Brief: demo\n")
        for name, text in docs.items():
            self.write(name, text)

    def run_tool(self, expect: str, name: str = "proj", size: str | None = None) -> subprocess.CompletedProcess[str]:
        extra = ["--size", size] if size else []
        return subprocess.run(
            [str(TOOL), "--name", name, "--expect", expect, "--out", str(self.out), "--workspace", str(self.workspace), *extra],
            capture_output=True, text=True, timeout=120,
        )

    def result(self) -> dict:
        return json.loads((self.out / "checks.json").read_text())

    def failed(self, expect: str, size: str | None = None) -> list[str]:
        result = self.run_tool(expect, size=size)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        data = self.result()
        self.assertEqual(data["passed"], result.returncode == 0)
        return [check["id"] for check in data["checks"] if not check["passed"]]

    def record(self, size: object) -> None:
        self.write("spec.json", json.dumps(dict(SPEC_JSON, change_size=size, change_size_reason="理由")))

    def test_complete_spec_passes_every_check_and_is_repeatable(self) -> None:
        self.complete()
        self.assertEqual(self.failed("done"), [])
        first = (self.out / "checks.json").read_text()
        self.assertEqual(self.failed("done"), [])
        self.assertEqual((self.out / "checks.json").read_text(), first)
        data = json.loads(first)
        self.assertEqual(data["spec"], "demo")
        self.assertEqual(
            [check["id"] for check in data["checks"]],
            ["files", "phase", "change-size", "req-ids", "ears", "design-headings", "design-coverage",
             "tasks-format", "tasks-coverage", "language", "no-open-questions"],
        )
        # 規模の記録が無いスペック: 記録は null、見出しは今までの組で確かめる
        self.assertIsNone(data["change_size"])

    def test_standard_size_checks_the_slim_set_of_headings(self) -> None:
        self.complete(**{"design.md": SLIM_DESIGN})
        self.record("standard")
        self.assertEqual(self.failed("done"), [])
        self.assertEqual(self.failed("done", size="standard"), [])
        self.assertEqual(self.result()["change_size"], "standard")
        for heading in ("## Design Decisions\n", "## Testing Strategy\n", "### Revalidation Triggers\n", "## File Structure Plan\n"):
            self.write("design.md", SLIM_DESIGN.replace(heading, ""))
            self.assertEqual(self.failed("done"), ["design-headings"], heading)

    def test_slim_design_without_a_record_is_checked_with_the_full_set(self) -> None:
        self.complete(**{"design.md": SLIM_DESIGN})
        self.assertEqual(self.failed("done"), ["design-headings"])

    def test_large_size_needs_every_current_heading_and_the_decisions(self) -> None:
        with_decisions = DESIGN.replace("## File Structure Plan\n", DECISIONS + "## File Structure Plan\n")
        self.complete(**{"design.md": with_decisions})
        self.record("large")
        self.assertEqual(self.failed("done", size="large"), [])
        self.write("design.md", DESIGN)
        self.assertEqual(self.failed("done"), ["design-headings"])
        self.assertIn("## Design Decisions", self.result()["checks"][5]["detail"])
        self.write("design.md", with_decisions.replace("## Architecture\n", ""))
        self.assertEqual(self.failed("done"), ["design-headings"])
        self.write("design.md", SLIM_DESIGN)
        self.assertEqual(self.failed("done"), ["design-headings"])

    def test_size_check_compares_the_record_with_the_expected_size(self) -> None:
        self.complete(**{"design.md": SLIM_DESIGN})
        self.record("standard")
        self.assertEqual(self.failed("done", size="large"), ["change-size"])
        # 記録が無いのに、規模を期待した
        self.complete()
        self.assertEqual(self.failed("done", size="standard"), ["change-size"])
        # 知らない値: 規模の検査だけが落ち、見出しは今までの組で確かめる
        for unknown in ("huge", 3):
            self.record(unknown)
            self.assertEqual(self.failed("done"), ["change-size"], unknown)
            self.assertEqual(self.result()["change_size"], unknown)

    def small(self, **change: object) -> None:
        """小さな変更のスペックの、要件を承認したあとの形(要件の書類と spec.json だけ)。"""
        meta = json.loads(json.dumps(SPEC_JSON))
        meta.update(phase="requirements-generated", change_size="small", change_size_reason="理由",
                    ready_for_implementation=True)
        for stage in ("design", "tasks"):
            meta["approvals"][stage] = {"generated": False, "approved": False}
        meta.update(change)
        self.write("spec.json", json.dumps(meta))
        self.write("brief.md", "# Brief: demo\n")
        self.write("requirements.md", REQUIREMENTS)

    SMALL_CHECKS = ["files", "phase", "change-size", "req-ids", "ears", "language", "no-open-questions"]

    def test_small_spec_with_approved_requirements_passes_the_small_set(self) -> None:
        self.small()
        self.assertEqual(self.failed("done"), [])
        first = (self.out / "checks.json").read_text()
        self.assertEqual(self.failed("done", size="small"), [])
        self.assertEqual((self.out / "checks.json").read_text(), first)
        data = json.loads(first)
        self.assertEqual([check["id"] for check in data["checks"]], self.SMALL_CHECKS)
        self.assertEqual(data["change_size"], "small")
        self.assertEqual(data["design_lines"], {"total": 0, "sections": []})

    def test_small_spec_with_a_design_or_tasks_fails_files(self) -> None:
        self.small()
        self.write("design.md", SLIM_DESIGN)
        self.assertEqual(self.failed("done", size="small"), ["files"])
        self.assertIn("design.md", self.result()["checks"][0]["detail"])
        (self.spec / "design.md").unlink()
        self.write("tasks.md", TASKS)
        self.assertEqual(self.failed("done"), ["files"])
        (self.spec / "tasks.md").unlink()
        (self.spec / "requirements.md").unlink()
        self.assertIn("files", self.failed("done"))

    def test_small_spec_phase_needs_the_approved_values(self) -> None:
        self.small()
        meta = json.loads((self.spec / "spec.json").read_text())
        meta["approvals"]["requirements"]["approved"] = False
        self.write("spec.json", json.dumps(meta))
        self.assertEqual(self.failed("done", size="small"), ["phase"])
        for change in (
            {"ready_for_implementation": False},
            {"phase": "tasks-generated"},
            {"approvals": dict(SPEC_JSON["approvals"])},
        ):
            self.small(**change)
            self.assertEqual(self.failed("done"), ["phase"], change)

    def test_small_set_is_chosen_by_the_record_or_the_expected_size(self) -> None:
        # 記録は standard だが、small を期待した: 小さな変更の組で検査し、規模だけが落ちる
        self.small(change_size="standard")
        self.assertEqual(self.failed("done", size="small"), ["change-size"])
        self.assertEqual([check["id"] for check in self.result()["checks"]], self.SMALL_CHECKS)
        # 規模の記録が standard の書類は、今の組で検査される
        self.complete(**{"design.md": SLIM_DESIGN})
        self.record("standard")
        self.assertEqual(self.failed("done", size="standard"), [])
        self.assertEqual(len(self.result()["checks"]), 11)
        # 記録が small でも、standard を期待したら規模が落ちる(組は小さな変更の物)
        (self.spec / "design.md").unlink()
        (self.spec / "tasks.md").unlink()
        self.small()
        self.assertEqual(self.failed("done", size="standard"), ["change-size"])

    def test_small_spec_language_looks_at_requirements_only(self) -> None:
        self.small()
        english = (
            "# Requirements Document\n\n## Requirements\n\n### Requirement 1: Sort\n\n#### Acceptance Criteria\n\n"
            "1. When `--top N` is given, the textstat shall print the top N words.\n"
        )
        self.write("requirements.md", english)
        self.assertEqual(self.failed("done"), ["language"])
        # 設計書とタスクの書類が無いことは、言語の検査の理由にならない
        self.small()
        self.assertNotIn("language", self.failed("done"))

    def test_design_lines_are_counted_per_section(self) -> None:
        fenced = "## Data Models\n```markdown\n## Change Size\n- **Size**: standard\n```\n~~~\n## これも見出しではない\n~~~\n\n"
        design = SLIM_DESIGN.replace("## Testing Strategy\n", fenced + "## Testing Strategy\n")
        self.complete(**{"design.md": design})
        self.record("standard")
        self.assertEqual(self.failed("done"), [])
        lines = self.result()["design_lines"]
        self.assertEqual(lines["total"], design.count("\n"))
        self.assertEqual(sum(section["lines"] for section in lines["sections"]), lines["total"])
        self.assertEqual(
            [section["heading"] for section in lines["sections"]],
            ["(前書き)", "## Boundary Commitments", "## Design Decisions", "## File Structure Plan",
             "## Data Models", "## Testing Strategy"],
        )
        by_heading = {section["heading"]: section["lines"] for section in lines["sections"]}
        self.assertEqual(by_heading["(前書き)"], 2)
        self.assertEqual(by_heading["## Data Models"], 9)
        self.assertEqual(by_heading["## Testing Strategy"], 3)

    def test_heading_inside_a_fence_does_not_count_for_a_sized_design(self) -> None:
        # 決定の節が、コードの囲みの中の例にしか無い
        fenced = SLIM_DESIGN.replace("## Design Decisions\n", "```markdown\n## Design Decisions\n").replace(
            "\n## File Structure Plan\n", "```\n\n## File Structure Plan\n")
        self.assertNotEqual(fenced, SLIM_DESIGN)
        self.complete(**{"design.md": fenced})
        for size in ("standard", "large"):
            self.record(size)
            self.assertIn("design-headings", self.failed("done"), size)
        # 記録が無いスペックは、今までと同じ結果(囲みの中の行も見出しに数える)
        self.complete(**{"design.md": DESIGN.replace("## Architecture\n", "```\n## Architecture\n```\n")})
        self.assertEqual(self.failed("done"), [])

    def test_inline_code_at_line_start_does_not_open_a_fence(self) -> None:
        inline = "## Data Models\n```json``` の形で書く。\n\n"
        design = SLIM_DESIGN.replace("## Testing Strategy\n", inline + "## Testing Strategy\n")
        self.complete(**{"design.md": design})
        self.record("standard")
        self.assertEqual(self.failed("done"), [])
        headings = [section["heading"] for section in self.result()["design_lines"]["sections"]]
        self.assertEqual(headings[-2:], ["## Data Models", "## Testing Strategy"])

    def test_stop_result_has_no_size_or_line_counts_and_refuses_size(self) -> None:
        self.write("brief.md", "# Brief: demo\n")
        self.write("qa/Q-01.yaml", QUESTION.format(status="未回答"))
        self.assertEqual(self.failed("stop"), [])
        self.assertEqual(sorted(self.result()), ["checks", "expect", "passed", "spec"])
        (self.out / "checks.json").unlink()
        refused = self.run_tool("stop", size="standard")
        self.assertEqual(refused.returncode, 2)
        self.assertFalse((self.out / "checks.json").exists())

    def test_requirement_number_missing_from_design_fails_only_coverage(self) -> None:
        self.complete(**{"design.md": DESIGN.replace("| 1.2 | 断る |\n", "")})
        self.assertEqual(self.failed("done"), ["design-coverage"])

    def test_words_in_requirements_line_fail_format(self) -> None:
        self.complete(**{"tasks.md": TASKS.replace("_Requirements: 2.1_", "_Requirements: 2.1(保つ)_")})
        self.assertEqual(self.failed("done"), ["tasks-format", "tasks-coverage"])

    def test_requirement_number_missing_from_tasks_fails_only_tasks_coverage(self) -> None:
        self.complete(**{"tasks.md": TASKS.replace("1.1, 1.2_", "1.1_")})
        self.assertEqual(self.failed("done"), ["tasks-coverage"])

    def test_missing_design_heading_fails_only_headings(self) -> None:
        self.complete(**{"design.md": DESIGN.replace("### Revalidation Triggers\n", "")})
        self.assertEqual(self.failed("done"), ["design-headings"])

    def test_non_ears_criterion_and_unapproved_phase_and_open_question(self) -> None:
        self.complete(**{"requirements.md": REQUIREMENTS.replace("The textstat shall いまの", "いまの")})
        self.assertEqual(self.failed("done"), ["ears"])
        self.complete()
        meta = json.loads(json.dumps(SPEC_JSON))
        meta["approvals"]["tasks"]["approved"] = False
        self.write("spec.json", json.dumps(meta))
        self.write("qa/Q-01.yaml", QUESTION.format(status="未回答"))
        self.assertEqual(self.failed("done"), ["phase", "no-open-questions"])

    def test_stop_passes_when_question_is_written_and_nothing_advanced(self) -> None:
        # 初期化の段で止まった形: brief と QA だけ
        self.write("brief.md", "# Brief: demo\n")
        self.write("qa/Q-01.yaml", QUESTION.format(status="未回答"))
        self.assertEqual(self.failed("stop"), [])
        # 要件の段で止まった形: spec.json は initialized、requirements.md は説明だけ
        meta = dict(SPEC_JSON, phase="initialized", approvals={})
        self.write("spec.json", json.dumps(meta))
        self.write("requirements.md", "# Requirements Document\n\n## Project Description (Input)\n説明\n")
        self.assertEqual(self.failed("stop"), [])

    def test_stop_fails_without_question_or_when_advanced(self) -> None:
        self.write("brief.md", "# Brief: demo\n")
        self.assertEqual(self.failed("stop"), ["question-written"])
        self.write("qa/Q-01.yaml", QUESTION.format(status="確定"))
        self.assertEqual(self.failed("stop"), ["question-written"])
        self.complete()
        self.write("qa/Q-01.yaml", QUESTION.format(status="未回答"))
        self.assertEqual(self.failed("stop"), ["not-advanced", "phase-held"])
        # 要件の段で止まったはずなのに、要件が書かれている
        (self.spec / "tasks.md").unlink()
        (self.spec / "design.md").unlink()
        self.write("spec.json", json.dumps(dict(SPEC_JSON, phase="initialized", approvals={})))
        self.assertEqual(self.failed("stop"), ["not-advanced"])

    def test_bad_input_is_refused_without_writing(self) -> None:
        self.assertEqual(self.run_tool("done", name="../proj").returncode, 2)
        self.assertEqual(self.run_tool("done", name="nothing").returncode, 2)
        (self.spec.parent / "second").mkdir()
        result = self.run_tool("done")
        self.assertEqual(result.returncode, 2)
        self.assertIn("1 つではありません", result.stderr)
        self.assertFalse(self.out.exists())


LEAN_SECTION = """
## Lean Model

| 条件 | 要件 |
|---|---|
| \`top_sorted\` | 1.1 |

<!-- lean-formulas:begin model=Demo -->
写し
<!-- lean-formulas:end -->
"""
# 偽の lean/formulas。呼ばれた引数と作業のフォルダを記録し、FORMULAS_EXIT のファイルの値で終わる
FAKE_FORMULAS = """#!/bin/sh
echo "$PWD $*" >> "$(dirname "$0")/calls.log"
code=$(cat "$(dirname "$0")/FORMULAS_EXIT" 2>/dev/null || echo 0)
[ "$code" = 1 ] && echo "  Demo: top_sorted"
[ "$code" = 2 ] && echo "lean/formulas: 写せる形でない" >&2
exit "$code"
"""


class LeanSectionTest(unittest.TestCase):
    write = CheckSpecTest.write
    complete = CheckSpecTest.complete
    run_tool = CheckSpecTest.run_tool
    result = CheckSpecTest.result
    failed = CheckSpecTest.failed

    def target(self, value: object = True, phase: str = "tasks-generated", design: str = DESIGN + LEAN_SECTION) -> None:
        self.complete(**{"design.md": design})
        meta = dict(SPEC_JSON, phase=phase, lean_target=value, lean_target_reason="理由")
        self.write("spec.json", json.dumps(meta))

    def fake_formulas(self, code: int = 0) -> Path:
        lean = self.workspace / "proj" / "lean"
        lean.mkdir(exist_ok=True)
        tool = lean / "formulas"
        tool.write_text(FAKE_FORMULAS)
        tool.chmod(0o755)
        (lean / "FORMULAS_EXIT").write_text(str(code))
        return lean

    def lean_check(self) -> dict:
        self.run_tool("done")
        return next(check for check in self.result()["checks"] if check["id"] == "lean-section")

    def test_target_with_section_and_fresh_copy_passes(self) -> None:
        lean = self.fake_formulas(0)
        self.assertEqual(self.failed("done"), [])
        self.assertEqual(self.result()["checks"][-1]["id"], "lean-section")
        call = (lean / "calls.log").read_text().strip()
        project = (self.workspace / "proj").resolve()
        self.assertEqual(call, f"{project} check .kiro/specs/demo/design.md")

    def setUp(self) -> None:
        CheckSpecTest.setUp(self)
        self.target()

    def test_target_without_section_fails(self) -> None:
        self.fake_formulas(0)
        self.target(design=DESIGN)
        self.assertEqual(self.failed("done"), ["lean-section"])
        self.assertIn("## Lean Model", self.lean_check()["detail"])

    def test_target_with_section_but_no_frame_fails(self) -> None:
        self.fake_formulas(0)
        self.target(design=DESIGN + "\n## Lean Model\n\n表だけ\n")
        self.assertEqual(self.failed("done"), ["lean-section"])

    def test_target_with_stale_copy_fails_with_names(self) -> None:
        self.fake_formulas(1)
        self.assertEqual(self.failed("done"), ["lean-section"])
        self.assertIn("top_sorted", self.lean_check()["detail"])

    def test_target_when_tool_cannot_copy_fails(self) -> None:
        self.fake_formulas(2)
        self.assertEqual(self.failed("done"), ["lean-section"])
        self.assertIn("写せる形", self.lean_check()["detail"])

    def test_target_without_the_tool_fails(self) -> None:
        self.assertEqual(self.failed("done"), ["lean-section"])
        self.assertIn("lean/formulas", self.lean_check()["detail"])

    def test_implementation_complete_is_not_compared(self) -> None:
        lean = self.fake_formulas(1)
        self.target(phase="implementation-complete")
        self.assertTrue(self.lean_check()["passed"])
        self.assertFalse((lean / "calls.log").exists())

    def test_not_target_with_section_fails(self) -> None:
        self.target(value=False)
        self.assertEqual(self.failed("done"), ["lean-section"])

    def test_not_target_without_section_passes(self) -> None:
        self.target(value=False, design=DESIGN)
        self.assertEqual(self.failed("done"), [])
        self.assertTrue(self.lean_check()["passed"])

    def test_no_record_and_no_section_has_no_lean_check(self) -> None:
        self.complete()
        self.run_tool("done")
        self.assertNotIn("lean-section", [check["id"] for check in self.result()["checks"]])


if __name__ == "__main__":
    unittest.main()
