"""`.kiro/trials/check-skills` のテスト。小さな git のリポジトリに道具を写して走らせる。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s .kiro/trials/tests
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "check-skills"
IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")

SKILL_A = "---\nname: spec-design\ndescription: d\n---\n\nWrite `design-generated`. Read rules/r.md.\n"
SKILL_B = "---\nname: debug\n---\n\nReturn `## Debug Report`.\nThis section is a local addition.\n"
CONTRACTS = """# 保つ決まり

## spec-design

- 変える手順: `ここは見ない言葉` を除く。

### 字面の言葉

- `design-generated` — 頼る側の説明に `これも見ない`
- `Boundary Commitments`

## debug

### 字面の言葉

- `## Debug Report`
"""


class CheckSkills_boundary_Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.git("init", "-q", "-b", "main")
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", SKILL_A)
        self.write("app/plugins/kiro/skills/spec-design/rules/r.md", "Fill `Boundary Commitments` first.\n")
        self.write("app/plugins/kiro/skills/debug/SKILL.md", SKILL_B)
        self.write("app/plugins/kiro/skills/impl/SKILL.md", "impl\n")
        self.write("app/plugins/kiro/templates/specs/design.md", "# Design\n\nguidance text\n\n## Overview\n")
        self.write("app/plugins/kiro/templates/specs/research.md", "# Research\n")
        self.write("app/plugins/kiro/templates/specs/qa/question.yaml", "id: Q\n")
        self.write("app/plugins/kiro/rules/qa-record.md", "# QA\n")
        self.write("contracts.md", CONTRACTS)
        tool = self.repo / ".kiro/trials/check-skills"
        tool.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TOOL, tool)
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "before")
        self.tool = tool

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, check=True).stdout

    def write(self, path: str, text: str) -> None:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def check(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(self.tool), "--base", "HEAD", "--contracts", str(self.repo / "contracts.md"), *args],
            capture_output=True, text=True, timeout=120,
        )

    def fails(self, *args: str) -> list[str]:
        result = self.check(*args)
        return [line for line in result.stdout.splitlines() if line.startswith("FAIL ")]

    def test_unchanged_tree_fails_only_on_local_addition(self) -> None:
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.fails(), ["FAIL debug local-addition: SKILL.md に「local addition」が残っています"])

    def test_passes_when_local_addition_is_gone(self) -> None:
        self.write("app/plugins/kiro/skills/debug/SKILL.md", SKILL_B.replace("This section is a local addition.\n", ""))
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("全部通りました", result.stdout)

    def test_frontmatter_change_fails_only_that_check(self) -> None:
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", SKILL_A.replace("description: d", "description: e"))
        self.assertEqual(self.fails("--only", "spec-design"), ["FAIL spec-design frontmatter: 冒頭の欄が直す前と違います"])

    def test_allowed_tools_line_change_passes_with_allow_tools(self) -> None:
        tooled = SKILL_A.replace("description: d\n", "description: d\nallowed-tools: Read, Bash\n")
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", tooled)
        self.assertEqual(self.fails("--only", "spec-design"), ["FAIL spec-design frontmatter: 冒頭の欄が直す前と違います"])
        result = self.check("--only", "spec-design", "--allow-tools", "spec-design")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("NOTE spec-design frontmatter: allowed-tools", result.stdout)

    def test_allow_tools_still_fails_other_frontmatter_lines(self) -> None:
        changed = SKILL_A.replace("description: d\n", "description: e\nallowed-tools: Read, Bash\n")
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", changed)
        self.assertEqual(
            self.fails("--only", "spec-design", "--allow-tools", "spec-design"),
            ["FAIL spec-design frontmatter: 冒頭の欄が直す前と違います"],
        )

    def test_allow_tools_applies_only_to_named_skills(self) -> None:
        self.write("app/plugins/kiro/skills/debug/SKILL.md", SKILL_B.replace("name: debug\n", "name: debug\nallowed-tools: Bash\n"))
        self.assertIn(
            "FAIL debug frontmatter: 冒頭の欄が直す前と違います",
            self.fails("--only", "debug", "--allow-tools", "spec-design"),
        )

    def test_allow_tools_unknown_skill_is_refused(self) -> None:
        result = self.check("--allow-tools", "nothing")
        self.assertEqual(result.returncode, 2)

    def test_description_line_change_passes_with_allow_description(self) -> None:
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", SKILL_A.replace("description: d", "description: e"))
        result = self.check("--only", "spec-design", "--allow-description", "spec-design")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("NOTE spec-design frontmatter: description", result.stdout)

    def test_allow_description_still_fails_other_frontmatter_lines(self) -> None:
        changed = SKILL_A.replace("description: d\n", "description: e\nallowed-tools: Read, Bash\n")
        self.write("app/plugins/kiro/skills/spec-design/SKILL.md", changed)
        self.assertEqual(
            self.fails("--only", "spec-design", "--allow-description", "spec-design"),
            ["FAIL spec-design frontmatter: 冒頭の欄が直す前と違います"],
        )
        result = self.check(
            "--only", "spec-design",
            "--allow-description", "spec-design", "--allow-tools", "spec-design",
        )
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_allow_description_applies_only_to_named_skills(self) -> None:
        self.write("app/plugins/kiro/skills/debug/SKILL.md", SKILL_B.replace("name: debug\n", "name: debug\ndescription: x\n", 1)
                   if "description:" not in SKILL_B else SKILL_B.replace("description:", "description: x", 1))
        self.assertIn(
            "FAIL debug frontmatter: 冒頭の欄が直す前と違います",
            self.fails("--only", "debug", "--allow-description", "spec-design"),
        )

    def test_allow_description_unknown_skill_is_refused(self) -> None:
        result = self.check("--allow-description", "nothing")
        self.assertEqual(result.returncode, 2)

    def test_missing_contract_word_fails_only_that_check(self) -> None:
        # 規則にある言葉は、規則から消すと落ちる。「変える手順」と説明の中の言葉は見ない
        self.write("app/plugins/kiro/skills/spec-design/rules/r.md", "Fill the boundary first.\n")
        self.assertEqual(
            self.fails("--only", "spec-design"),
            ["FAIL spec-design contract-words: 「Boundary Commitments」が本文にも規則にもありません"],
        )

    def test_template_heading_change_fails_but_guidance_change_passes(self) -> None:
        self.write("app/plugins/kiro/templates/specs/design.md", "# Design\n\nshorter\n\n## Overview\n")
        self.assertEqual(self.fails("--only", "spec-design"), [])
        self.write("app/plugins/kiro/templates/specs/design.md", "# Design\n\n## Summary\n")
        self.assertEqual(
            self.fails("--only", "spec-design"),
            ["FAIL spec-design template-headings: app/plugins/kiro/templates/specs/design.md の見出しか書式の行が直す前と違います"],
        )

    def test_declared_template_change_is_skipped_and_reported(self) -> None:
        # 変えると宣言したひな形だけが検査から外れ、ほかのひな形の変更は今までどおり落ちる
        self.write("app/plugins/kiro/templates/specs/design.md", "# Design\n\n## Summary\n")
        self.write("app/plugins/kiro/templates/specs/research.md", "# Research changed\n")
        result = self.check("--only", "spec-design", "--allow-template", "specs/design.md")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line.startswith("FAIL ")],
            ["FAIL spec-design template-headings: app/plugins/kiro/templates/specs/research.md の見出しか書式の行が直す前と違います"],
        )
        self.assertIn(
            "NOTE spec-design template-headings: app/plugins/kiro/templates/specs/design.md は、変えると宣言されたので確かめていません",
            result.stdout.splitlines(),
        )
        both = self.check("--only", "spec-design", "--allow-template", "specs/design.md", "specs/research.md")
        self.assertEqual(both.returncode, 0, both.stdout)
        self.assertIn("全部通りました", both.stdout)
        self.assertEqual(len([line for line in both.stdout.splitlines() if line.startswith("NOTE ")]), 2)

    def test_unknown_template_name_is_refused(self) -> None:
        result = self.check("--allow-template", "specs/nothing.md")
        self.assertEqual(result.returncode, 2)
        self.assertIn("道具が知らないひな形です: specs/nothing.md", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_untouched_paths_are_checked_even_with_only(self) -> None:
        self.write("app/plugins/kiro/rules/qa-record.md", "# QA changed\n")
        self.write("app/plugins/kiro/skills/impl/NEW.md", "new\n")
        self.assertEqual(
            self.fails("--only", "spec-design"),
            [
                "FAIL (全体) untouched: app/plugins/kiro/rules/qa-record.md が直す前と違います",
                "FAIL (全体) untouched: app/plugins/kiro/skills/impl/NEW.md が直す前と違います",
            ],
        )

    def test_declared_change_is_reported_as_note_and_others_still_fail(self) -> None:
        self.write("app/plugins/kiro/skills/impl/SKILL.md", "impl changed\n")
        self.write("app/plugins/kiro/skills/impl/templates/new.md", "new\n")
        # 宣言しなければ、今までどおり落ちる
        self.assertEqual(
            self.fails("--only", "spec-design"),
            [
                "FAIL (全体) untouched: app/plugins/kiro/skills/impl/SKILL.md が直す前と違います",
                "FAIL (全体) untouched: app/plugins/kiro/skills/impl/templates/new.md が直す前と違います",
            ],
        )
        result = self.check("--only", "spec-design", "--allow-change", "app/plugins/kiro/skills/impl")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line.startswith("NOTE ")],
            [
                "NOTE (全体) untouched: app/plugins/kiro/skills/impl/SKILL.md は直す前と違いますが、変えると宣言されたので通します",
                "NOTE (全体) untouched: app/plugins/kiro/skills/impl/templates/new.md は直す前と違いますが、変えると宣言されたので通します",
            ],
        )
        # 宣言した物のほかは、今までどおり落ちる
        self.write("app/plugins/kiro/rules/qa-record.md", "# QA changed\n")
        self.assertEqual(
            self.fails("--only", "spec-design", "--allow-change", "app/plugins/kiro/skills/impl"),
            ["FAIL (全体) untouched: app/plugins/kiro/rules/qa-record.md が直す前と違います"],
        )

    def test_declared_change_without_a_diff_is_noted(self) -> None:
        result = self.check("--only", "spec-design", "--allow-change", "app/plugins/kiro/skills/impl")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(
            "NOTE (全体) untouched: app/plugins/kiro/skills/impl は変えると宣言されましたが、直す前との差分はありません",
            result.stdout.splitlines(),
        )

    def test_unknown_allow_change_name_is_refused(self) -> None:
        for name in ("app/plugins/kiro/skills/debug", "app/plugins/kiro/skills/impl/SKILL.md"):
            result = self.check("--allow-change", name)
            self.assertEqual(result.returncode, 2, name)
            self.assertIn(f"変えると宣言できない物です: {name}", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_only_hides_other_skills_and_upstream_record_is_ignored(self) -> None:
        self.write("app/plugins/kiro/skills/spec-design/UPSTREAM.md", "以前は local addition の節があった\n")
        self.assertEqual(self.fails("--only", "spec-design"), [])

    def test_bad_input_is_refused(self) -> None:
        for args in (("--only", "nothing"),):
            result = self.check(*args)
            self.assertEqual(result.returncode, 2)
        bad = subprocess.run(
            [str(self.tool), "--base", "no-such-ref", "--contracts", str(self.repo / "contracts.md")],
            capture_output=True, text=True,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("git の版がありません", bad.stderr)
        missing = subprocess.run(
            [str(self.tool), "--base", "HEAD", "--contracts", str(self.repo / "none.md")], capture_output=True, text=True
        )
        self.assertEqual(missing.returncode, 2)


if __name__ == "__main__":
    unittest.main()
