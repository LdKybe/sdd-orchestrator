"""`lean/formulas` のテスト。一時のフォルダに道具とモデルを写して走らせる。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s lean/tests
"""

import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

LEAN = Path(__file__).resolve().parent.parent
# 試すのは道具の原本。lean/ にあるのは、kiro-lean init が置いた写しである
TOOL = LEAN.parent / "plugins/kiro/lean-tools/formulas"
QA_ANSWER = LEAN / "Models" / "QaAnswer"

SMALL_DEFS = textwrap.dedent(
    """\
    namespace Small

    /-- 数えた値。 -/
    structure Count where
      value : Nat
      deriving Repr

    /-- 1 足す。 -/
    def bump (c : Count) : Count := { c with value := c.value + 1 }

    end Small
    """
)

SMALL_STATEMENTS = textwrap.dedent(
    """\
    import Models.Small.Defs

    namespace Small

    /-- 足すと値はちょうど 1 増える。
        `bump c` の値は `c` の値 + 1。 -/
    theorem bump_plus_one (c : Count) :
        (bump c).value = c.value + 1 := by
      sorry

    /-- 足しても値は減らない。 -/
    theorem bump_monotone (c : Count) : (bump c).value ≥ c.value := by
      sorry

    end Small
    """
)

SMALL_README = textwrap.dedent(
    """\
    # 小さなモデル

    ## 仮定

    - 値は上限なしに増える。
    """
)

DESIGN = textwrap.dedent(
    """\
    # 設計書

    ## Lean Model

    | 条件 | 要件 |
    |---|---|
    | `bump_plus_one` | 1.1 |

    <!-- lean-formulas:begin model=Small -->
    <!-- lean-formulas:end -->

    ## Testing Strategy
    - 差分テスト
    """
)


class Formulas_boundary_Test(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lean = self.tmp / "lean"
        (self.lean / "Models").mkdir(parents=True)
        shutil.copy(TOOL, self.lean / "formulas")
        shutil.copytree(QA_ANSWER, self.lean / "Models" / "QaAnswer")
        self.small = self.lean / "Models" / "Small"
        self.small.mkdir()
        (self.small / "Defs.lean").write_text(SMALL_DEFS)
        (self.small / "Statements.lean").write_text(SMALL_STATEMENTS)
        (self.small / "README.md").write_text(SMALL_README)
        self.design = self.tmp / "design.md"
        self.design.write_text(DESIGN)

    def run_tool(self, *args):
        return subprocess.run(
            [str(self.lean / "formulas"), *args], cwd=self.tmp, capture_output=True, text=True
        )

    # ---- render ----

    def test_render_qa_answer(self):
        result = self.run_tool("render", "QaAnswer")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("lean/Models/QaAnswer/", out)
        self.assertIn("lean/formulas sync", out)
        for state in ("Status", "Question", "Submission", "Rejection"):
            self.assertIn(f"#### `{state}`", out)
        for op in ("save", "step", "run", "put"):
            self.assertIn(f"| `{op}` |", out)
        names = [
            "rejected_unchanged", "withdrawn_fixed", "same_content_noop", "version_plus_one",
            "status_after_save", "history_growth", "selection_wellformed", "version_monotone",
        ]
        for name in names:
            self.assertIn(f"#### `{name}`(証明済み)", out)
        self.assertIn("**中身の変わる保存が成功したら、版はちょうど 1 増える。**", out)
        self.assertIn("q'.version = q.version + 1", out)
        self.assertIn("### 仮定", out)
        self.assertIn("分けられない 1 手", out)
        self.assertNotIn("sorry", out)
        self.assertNotIn(":= by", out)

    def test_render_shows_reading_and_unproved(self):
        (self.small / "unproved.txt").write_text("bump_monotone\n")
        with open(self.small / "README.md", "a") as f:
            f.write("\n## 証明できなかった条件\n\n- `bump_monotone`: 代わりに `test_small.py` の性質のテストで確かめる。\n")
        result = self.run_tool("render", "Small")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("#### `bump_monotone`(証明できなかった)", result.stdout)
        self.assertIn("#### `bump_plus_one`(証明済み)", result.stdout)
        self.assertIn("`bump c` の値は `c` の値 + 1。", result.stdout)
        self.assertIn("代わりに `test_small.py`", result.stdout)

    # ---- 断り方 ----

    def assert_refused(self, result, word):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(word, result.stderr)
        self.assertIn("写せる形", result.stderr)

    def test_refuses_theorem_without_doc(self):
        (self.small / "Statements.lean").write_text(SMALL_STATEMENTS.replace("/-- 足しても値は減らない。 -/\n", ""))
        self.assert_refused(self.run_tool("render", "Small"), "bump_monotone")

    def test_refuses_theorem_not_ending_in_sorry(self):
        text = SMALL_STATEMENTS.replace("(bump c).value = c.value + 1 := by\n  sorry", "(bump c).value = c.value + 1 := by\n  simp")
        (self.small / "Statements.lean").write_text(text)
        self.assert_refused(self.run_tool("render", "Small"), "bump_plus_one")

    def test_refuses_def_without_doc(self):
        (self.small / "Defs.lean").write_text(SMALL_DEFS.replace("/-- 1 足す。 -/\n", ""))
        self.assert_refused(self.run_tool("render", "Small"), "bump")

    def test_refuses_readme_without_assumptions(self):
        (self.small / "README.md").write_text("# 小さなモデル\n\n## 前提\n\n- なし\n")
        self.assert_refused(self.run_tool("render", "Small"), "## 仮定")

    def test_refuses_unproved_without_alternative_test(self):
        (self.small / "unproved.txt").write_text("bump_monotone\n")
        self.assert_refused(self.run_tool("render", "Small"), "## 証明できなかった条件")

    def test_refuses_missing_model(self):
        self.assert_refused(self.run_tool("render", "Nothing"), "Nothing")

    def test_refuses_unclosed_frame_and_writes_nothing(self):
        text = DESIGN.replace("<!-- lean-formulas:end -->\n", "")
        self.design.write_text(text)
        self.assert_refused(self.run_tool("sync", str(self.design)), "閉じていません")
        self.assertEqual(self.design.read_text(), text)

    def test_sync_refused_model_writes_nothing(self):
        (self.small / "README.md").write_text("# 小さなモデル\n")
        self.assert_refused(self.run_tool("sync", str(self.design)), "## 仮定")
        self.assertEqual(self.design.read_text(), DESIGN)

    # ---- sync と check ----

    def test_sync_then_check_passes_and_keeps_outside(self):
        result = self.run_tool("sync", str(self.design))
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.design.read_text()
        self.assertIn("| `bump_plus_one` | 1.1 |", text)
        self.assertIn("## Testing Strategy\n- 差分テスト", text)
        self.assertIn("#### `bump_plus_one`(証明済み)", text)
        self.assertEqual(self.run_tool("check", str(self.design)).returncode, 0)

    def test_second_sync_changes_nothing(self):
        self.run_tool("sync", str(self.design))
        first = self.design.read_text()
        result = self.run_tool("sync", str(self.design))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("変わりなし", result.stdout)
        self.assertEqual(self.design.read_text(), first)

    def test_check_finds_changed_formula(self):
        self.run_tool("sync", str(self.design))
        (self.small / "Statements.lean").write_text(SMALL_STATEMENTS.replace("c.value + 1 := by", "c.value + 2 := by"))
        result = self.run_tool("check", str(self.design))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Small: bump_plus_one", result.stdout)
        self.assertNotIn("bump_monotone", result.stdout)

    def test_check_finds_changed_explanation(self):
        self.run_tool("sync", str(self.design))
        (self.small / "Statements.lean").write_text(SMALL_STATEMENTS.replace("足しても値は減らない。", "足しても値は小さくならない。"))
        result = self.run_tool("check", str(self.design))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Small: bump_monotone", result.stdout)

    def test_check_finds_hand_edit_inside_frame(self):
        self.run_tool("sync", str(self.design))
        self.design.write_text(self.design.read_text().replace("- 値は上限なしに増える。", "- 値は 10 まで。"))
        result = self.run_tool("check", str(self.design))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Small: 仮定", result.stdout)

    def test_check_without_frame_is_refused(self):
        self.design.write_text("# 設計書\n")
        self.assert_refused(self.run_tool("check", str(self.design)), "枠")

    # ---- count ----

    def test_count(self):
        result = self.run_tool("count", "QaAnswer")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "条件 8 個(証明済み 8、証明できなかった 0)")
        (self.small / "unproved.txt").write_text("bump_monotone\n")
        with open(self.small / "README.md", "a") as f:
            f.write("\n## 証明できなかった条件\n\n- `bump_monotone`: 性質のテスト。\n")
        self.assertEqual(self.run_tool("count", "Small").stdout.strip(), "条件 2 個(証明済み 1、証明できなかった 1)")


class Diff_boundary_Test(unittest.TestCase):
    """`diff` は、一時の git のリポジトリで、起点の版と今のモデルを比べる。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lean = self.tmp / "lean"
        (self.lean / "Models").mkdir(parents=True)
        shutil.copy(TOOL, self.lean / "formulas")
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.tmp / "README.md").write_text("x\n")
        self.commit("empty")
        self.empty = self.head()
        self.small = self.lean / "Models" / "Small"
        self.small.mkdir()
        (self.small / "Defs.lean").write_text(SMALL_DEFS)
        (self.small / "Statements.lean").write_text(SMALL_STATEMENTS)
        (self.small / "README.md").write_text(SMALL_README)
        (self.small / "Proofs.lean").write_text("theorem bump_plus_one := by simp\n")
        self.commit("model")
        self.base = self.head()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.tmp, capture_output=True, text=True, check=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def head(self):
        return self.git("rev-parse", "--short", "HEAD").stdout.strip()

    def run_diff(self, base):
        return subprocess.run(
            [str(self.lean / "formulas"), "diff", "Small", "--base", base], cwd=self.tmp, capture_output=True, text=True
        )

    def test_no_change(self):
        result = self.run_diff(self.base)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_operations_and_proofs_are_not_compared(self):
        (self.small / "Defs.lean").write_text(SMALL_DEFS.replace("c.value + 1 }", "1 + c.value }"))
        (self.small / "Proofs.lean").write_text("theorem bump_plus_one := by omega\n")
        self.assertEqual(self.run_diff(self.base).returncode, 0)

    def test_classifies_changes(self):
        text = SMALL_STATEMENTS.replace("c.value + 1 := by", "c.value + 2 := by")
        text = text.replace("/-- 足しても値は減らない。 -/\ntheorem bump_monotone (c : Count) : (bump c).value ≥ c.value := by\n  sorry\n", "")
        text = text.replace("end Small", "/-- 値は 0 以上。 -/\ntheorem nonneg (c : Count) : c.value ≥ 0 := by\n  sorry\n\nend Small")
        (self.small / "Statements.lean").write_text(text)
        (self.small / "Defs.lean").write_text(SMALL_DEFS.replace("/-- 数えた値。 -/", "/-- 数えた値(行の数)。 -/"))
        result = self.run_diff(self.base)
        self.assertEqual(result.returncode, 1, result.stderr)
        rows = set(result.stdout.strip().split("\n"))
        self.assertEqual(
            rows,
            {
                "文が変わった\t条件\tbump_plus_one",
                "消した\t条件\tbump_monotone",
                "足した\t条件\tnonneg",
                "説明だけ変わった\t状態の定義\tCount",
            },
        )

    def test_state_change_is_a_statement_change(self):
        (self.small / "Defs.lean").write_text(SMALL_DEFS.replace("  value : Nat\n", "  value : Nat\n  limit : Nat\n"))
        result = self.run_diff(self.base)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "文が変わった\t状態の定義\tCount")

    def test_base_without_model_means_all_added(self):
        result = self.run_diff(self.empty)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            set(result.stdout.strip().split("\n")),
            {"足した\t状態の定義\tCount", "足した\t条件\tbump_plus_one", "足した\t条件\tbump_monotone"},
        )

    def test_unreadable_base_is_refused(self):
        result = self.run_diff("no-such-version")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no-such-version", result.stderr)


if __name__ == "__main__":
    unittest.main()
