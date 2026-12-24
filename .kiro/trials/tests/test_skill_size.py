"""`.kiro/trials/skill-size` のテスト。小さな git のリポジトリに道具を写して走らせる。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s .kiro/trials/tests
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "skill-size"
IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")


class SkillSize_boundary_Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.git("init", "-q", "-b", "main")
        self.write("app/plugins/kiro/skills/a/SKILL.md", "---\nname: a\n---\nabcd\n")  # 4 行、21 字
        self.write("app/plugins/kiro/skills/a/rules/r.md", "12345678\n")  # 1 行、9 字
        self.write("app/plugins/kiro/skills/a/UPSTREAM.md", "記録は数えない\n")
        self.write("app/plugins/kiro/skills/impl/SKILL.md", "x\n" * 50)
        self.write("app/plugins/kiro/skills/grilling/SKILL.md", "y\n" * 50)
        self.write("app/plugins/kiro/templates/specs/design.md", "# D\n")  # 1 行、4 字
        self.write("app/plugins/kiro/templates/specs/qa/question.yaml", "q: 1\n" * 9)
        self.write("app/plugins/kiro/rules/qa-record.md", "z\n" * 9)
        tool = self.repo / ".kiro/trials/skill-size"
        tool.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TOOL, tool)
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "first")
        self.tool = tool

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, check=True).stdout

    def write(self, path: str, text: str) -> None:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def size(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(self.tool), *args], capture_output=True, text=True, timeout=120)

    def test_counts_the_given_ref_only(self) -> None:
        # 未コミットの変更は数えない
        self.write("app/plugins/kiro/skills/a/SKILL.md", "long\n" * 100)
        result = self.size("--ref", "HEAD", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(list(data["skills"]), ["a"])  # 実装のスキルと、外の物の写し(grilling)は入らない
        self.assertEqual(data["skills"]["a"]["body"], {"lines": 4, "chars": 21, "tokens": 6})
        self.assertEqual(data["skills"]["a"]["rules"], {"lines": 1, "chars": 9, "tokens": 3})
        self.assertEqual(data["skills_total"]["body"]["lines"], 4)
        # QA のひな形と規則(qa-record.md)は入らない
        self.assertEqual(data["templates"], {"lines": 1, "chars": 4, "tokens": 1})

    def test_older_ref_is_counted_as_it_was(self) -> None:
        first = self.git("rev-parse", "HEAD").strip()
        self.write("app/plugins/kiro/skills/a/SKILL.md", "short\n")
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "second")
        old = json.loads(self.size("--ref", first, "--json").stdout)
        new = json.loads(self.size("--ref", "HEAD", "--json").stdout)
        self.assertEqual(old["skills"]["a"]["body"]["lines"], 4)
        self.assertEqual(new["skills"]["a"]["body"]["lines"], 1)

    def test_table_output_has_total_row(self) -> None:
        result = self.size("--ref", "HEAD")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("| `a` | 4 | 6 | 1 | 3 |", result.stdout)
        self.assertIn("| 合計(1 個) | 4 | 6 | 1 | 3 |", result.stdout)

    def test_unknown_ref_is_refused(self) -> None:
        for ref in ("no-such-ref", "--upload-pack=x"):
            result = self.size(f"--ref={ref}")
            self.assertEqual(result.returncode, 2, ref)
            self.assertIn("git の版がありません", result.stderr)


if __name__ == "__main__":
    unittest.main()
