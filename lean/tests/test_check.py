"""`lean/check` のテスト。一時のプロジェクトに道具を写し、偽の `lake` と偽の elan の置き場で走らせる。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s lean/tests
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

# 試すのは道具の原本。lean/ にあるのは、kiro-lean init が置いた写しである
TOOL = Path(__file__).resolve().parents[2] / "plugins/kiro/lean-tools/check"
VERSION = "leanprover/lean4:v4.36.0"
VERSION_DIR = "leanprover--lean4---v4.36.0"

# 偽の lake。呼ばれた引数を 1 行ずつ記録する。`build` は FAKE_BUILD_EXIT で終わる。
# `comparator` は渡された設定を FAKE_CONFIG_DIR に写し、FAKE_COMPARATOR_EXIT で終わる。
FAKE_LAKE = textwrap.dedent(
    """\
    #!/bin/sh
    echo "$*" >> "$FAKE_LAKE_LOG"
    case "$1" in
      build)
        [ -n "$FAKE_BUILD_OUT" ] && echo "$FAKE_BUILD_OUT"
        exit "${FAKE_BUILD_EXIT:-0}" ;;
      comparator)
        shift
        while [ $# -gt 0 ]; do
          case "$1" in --config) cp "$2" "$FAKE_CONFIG_DIR/$(date +%s%N).json"; shift ;; esac
          shift
        done
        [ -n "$FAKE_COMPARATOR_OUT" ] && echo "$FAKE_COMPARATOR_OUT"
        exit "${FAKE_COMPARATOR_EXIT:-0}" ;;
    esac
    exit 0
    """
)

DEFS = textwrap.dedent(
    """\
    namespace M
    def double (n : Nat) : Nat := n + n
    abbrev Small := Fin 3
    inductive Color where
      | red | blue
    structure P where
      x : Nat
    end M
    """
)
STATEMENTS = textwrap.dedent(
    """\
    import Models.M.Defs
    namespace M
    theorem double_eq (n : Nat) : double n = 2 * n := sorry
    theorem double_pos (n : Nat) (h : 0 < n) :
        0 < double n := sorry
    end M
    """
)
PROOFS = textwrap.dedent(
    """\
    import Models.M.Defs
    namespace M
    theorem double_eq (n : Nat) : double n = 2 * n := by unfold double; omega
    theorem double_pos (n : Nat) (h : 0 < n) :
        0 < double n := by unfold double; omega
    end M
    """
)


class CheckTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        self.proj = tmp / "lean"
        self.proj.mkdir()
        shutil.copy(TOOL, self.proj / "check")
        self.write("lean-toolchain", VERSION + "\n")
        self.write("Models/M/Defs.lean", DEFS)
        self.write("Models/M/Statements.lean", STATEMENTS)
        self.write("Models/M/Proofs.lean", PROOFS)
        self.elan = tmp / "elan"
        (self.elan / "toolchains" / VERSION_DIR).mkdir(parents=True)
        self.bin = tmp / "bin"
        self.bin.mkdir()
        lake = self.bin / "lake"
        lake.write_text(FAKE_LAKE)
        lake.chmod(0o755)
        self.log = tmp / "lake.log"
        self.configs = tmp / "configs"
        self.configs.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "ELAN_HOME": str(self.elan),
            "FAKE_LAKE_LOG": str(self.log),
            "FAKE_CONFIG_DIR": str(self.configs),
            "KIRO_LEAN_RUN": "1",  # kiro-lean run の中。外からの呼び方は Rerun_boundary_Test が確かめる
        }

    def write(self, rel: str, text: str) -> None:
        p = self.proj / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def run_check(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.proj / "check"), *args],
            cwd=self.proj,
            env={**self.env, **env},
            capture_output=True,
            text=True,
            timeout=60,
        )

    def lake_calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def comparator_configs(self) -> list[dict]:
        return [json.loads(p.read_text()) for p in sorted(self.configs.iterdir())]


# 偽の kiro-lean。呼ばれた引数と場所を記録し、`run` のあとのコマンドを、印を付けて走らせる
FAKE_KIRO_LEAN = textwrap.dedent(
    """\
    #!/bin/sh
    { pwd -P; printf '%s\\n' "$@"; } > "$FAKE_KIRO_LEAN_LOG"
    [ -n "$FAKE_KIRO_LEAN_EXIT" ] && exit "$FAKE_KIRO_LEAN_EXIT"
    shift
    KIRO_LEAN_RUN=1 exec "$@"
    """
)


class Rerun_boundary_Test(CheckTestBase):
    """印の無い呼び方。`kiro-lean run` が Lean を用意した中で、自分を走らせ直す。"""

    def setUp(self) -> None:
        super().setUp()
        del self.env["KIRO_LEAN_RUN"]
        # 本物の kiro-lean を見せない。uv は、check を直に走らせるのに要る
        self.env["PATH"] = f"{self.bin}{os.pathsep}/usr/bin{os.pathsep}/bin"
        (self.bin / "uv").symlink_to(shutil.which("uv"))
        self.record = Path(self._tmp.name) / "kiro-lean.log"
        self.env["FAKE_KIRO_LEAN_LOG"] = str(self.record)

    def add_kiro_lean(self) -> None:
        command = self.bin / "kiro-lean"
        command.write_text(FAKE_KIRO_LEAN)
        command.chmod(0o755)

    def kiro_lean_call(self) -> list[str]:
        return self.record.read_text().splitlines() if self.record.exists() else []

    def test_runs_itself_inside_kiro_lean(self) -> None:
        self.add_kiro_lean()
        r = self.run_check("--no-sandbox", FAKE_COMPARATOR_EXIT="0")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        place = self.proj.resolve()
        self.assertEqual(
            self.kiro_lean_call(),
            [str(place), "run", str(place / "check"), "--no-sandbox"],
        )
        self.assertEqual(r.stdout.count("lean/check:"), 1)

    def test_a_failed_install_fails_the_check(self) -> None:
        self.add_kiro_lean()
        r = self.run_check(FAKE_KIRO_LEAN_EXIT="1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.lake_calls(), [])

    def test_without_kiro_lean_it_checks_as_before(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("結果: 全部通りました", r.stdout)


class Version_boundary_Test(CheckTestBase):
    def test_missing_version_fails_without_calling_lake(self) -> None:
        shutil.rmtree(self.elan / "toolchains" / VERSION_DIR)
        (self.elan / "toolchains" / "leanprover--lean4---v4.35.0").mkdir()
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("v4.36.0", r.stdout)  # 求める版
        self.assertIn("v4.35.0", r.stdout)  # 入っている版
        self.assertEqual(self.lake_calls(), [])

    def test_no_toolchain_at_all(self) -> None:
        shutil.rmtree(self.elan / "toolchains")
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("v4.36.0", r.stdout)
        self.assertIn("(なし)", r.stdout)
        self.assertEqual(self.lake_calls(), [])


class Build_boundary_Test(CheckTestBase):
    def test_build_runs_with_wfail(self) -> None:
        self.run_check()
        self.assertIn("build --wfail", self.lake_calls())

    def test_build_failure_shows_output(self) -> None:
        r = self.run_check(FAKE_BUILD_EXIT="1", FAKE_BUILD_OUT="error: Proofs.lean:3:0: declaration uses 'sorry'")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("declaration uses 'sorry'", r.stdout)
        self.assertRegex(r.stdout, r"\[失敗\] ビルド")


class Forbidden_boundary_Test(CheckTestBase):
    WORDS = ["axiom", "native_decide", "unsafe", "partial", "implemented_by", "extern", "#guard_msgs", "set_option"]

    def test_each_word_fails_with_file_and_line(self) -> None:
        for name in ["Defs", "Statements", "Proofs"]:
            for word in self.WORDS:
                with self.subTest(file=name, word=word):
                    base = {"Defs": DEFS, "Statements": STATEMENTS, "Proofs": PROOFS}[name]
                    self.write(f"Models/M/{name}.lean", base + f"\n{word} foo\n")
                    r = self.run_check()
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    line = base.count("\n") + 2
                    self.assertIn(f"Models/M/{name}.lean:{line}", r.stdout)
                    self.assertIn(word, r.stdout)
                    self.write(f"Models/M/{name}.lean", base)

    def test_sorry_outside_statements_fails(self) -> None:
        for name in ["Defs", "Proofs"]:
            with self.subTest(file=name):
                base = {"Defs": DEFS, "Proofs": PROOFS}[name]
                self.write(f"Models/M/{name}.lean", base + "theorem t : True := sorry\n")
                r = self.run_check()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(f"Models/M/{name}.lean:{base.count(chr(10)) + 1}", r.stdout)
                self.assertIn("sorry", r.stdout)
                self.write(f"Models/M/{name}.lean", base)

    def test_sorry_in_statements_passes(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_words_in_comments_and_strings_also_stop(self) -> None:
        # Lean の文を読み分けないので、コメントや文字列の中の語でも止まる(読み違えて見逃すよりよい。QA の Q-02)
        for src in ["-- axiom の説明\n", "/-- unsafe -/\n", 'def s : String := "native_decide"\n']:
            with self.subTest(src):
                self.write("Models/M/Defs.lean", DEFS + src)
                r = self.run_check()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.write("Models/M/Defs.lean", DEFS)

    def test_char_and_raw_string_literals_do_not_hide_code(self) -> None:
        # 文字のリテラルの '"' や、生の文字列の中の " を、文字列の始まりと読み違えない
        cases = {
            "char": "def q : Char := '\"'\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "escaped char": "def q : Char := '\\''\nunsafe def f : Nat := 0\n",
            "raw": "def s := r#\"a\"b\"#\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "raw plain": "def s := r\"a\\\"\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "interpolation": "def s (n : Nat) := s!\"{by native_decide}\"\n",
            "char in interpolation": "def x := s!\"{'\"'}\"\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "string in interpolation": "def x := s!\"{\"\\\"\"}\"\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "nested interpolation": "def x := s!\"{s!\"{1}\"}\"\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
            "quoted name": "def «\"» := 1\nunsafe def f : Nat := 0\ndef t := \"z\"\n",
        }
        for label, src in cases.items():
            with self.subTest(label):
                self.write("Models/M/Defs.lean", DEFS + src)
                r = self.run_check()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertRegex(r.stdout, r"Models/M/Defs.lean:\d+: (unsafe|native_decide)")

    def test_prime_in_names_is_not_a_char_literal(self) -> None:
        self.write("Models/M/Defs.lean", DEFS + "def x' := 1\ndef y' := x' + 1 -- 'a'\ndef c := 'a'\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_word_inside_identifier_is_not_matched(self) -> None:
        self.write("Models/M/Defs.lean", DEFS + "def partialSum (n : Nat) : Nat := n\ndef my_axiom_name : Nat := 0\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_other_files_are_not_searched(self) -> None:
        self.write("Models/M/Oracle.lean", "partial def loop : IO Unit := pure ()\n")
        self.write("OracleLib.lean", "partial def loop : IO Unit := pure ()\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Summary_boundary_Test(CheckTestBase):
    def test_all_pass_lists_checks_and_exits_zero(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for label in ["版", "ビルド", "危うい書き方", "文の比較"]:
            self.assertRegex(r.stdout, rf"\[通過\] {label}")

    def test_failed_version_marks_the_rest_not_run(self) -> None:
        shutil.rmtree(self.elan / "toolchains" / VERSION_DIR)
        r = self.run_check()
        self.assertRegex(r.stdout, r"\[失敗\] 版")
        self.assertRegex(r.stdout, r"\[未実行\] ビルド")



class Comparator_boundary_Test(CheckTestBase):
    def test_config_has_all_names(self) -> None:
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        [cfg] = self.comparator_configs()
        self.assertEqual(cfg["challenge_module"], "Models.M.Statements")
        self.assertEqual(cfg["solution_module"], "Models.M.Proofs")
        self.assertEqual(sorted(cfg["theorem_names"]), ["M.double_eq", "M.double_pos"])
        # definition_names は「証明の側が中身を決めてよい定義」の意味なので、空にする。
        # 空なら comparator は、文で使う定義を全部たどって中身まで比べる(証明の側で作り直すと落ちる)
        self.assertEqual(cfg.get("definition_names", []), [])
        self.assertEqual(sorted(cfg["permitted_axioms"]), ["Classical.choice", "Quot.sound", "propext"])
        self.assertNotIn("--inadvisably-no-sandbox", self.lake_calls()[-1])

    def test_one_run_per_model(self) -> None:
        for name in ["Defs", "Statements", "Proofs"]:
            src = {"Defs": DEFS, "Statements": STATEMENTS, "Proofs": PROOFS}[name]
            self.write(f"Models/N/{name}.lean", src.replace("Models.M", "Models.N").replace("namespace M", "namespace N").replace("end M", "end N"))
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(c["solution_module"] for c in self.comparator_configs()), ["Models.M.Proofs", "Models.N.Proofs"])

    def test_mismatch_fails_with_output(self) -> None:
        r = self.run_check(FAKE_COMPARATOR_EXIT="1", FAKE_COMPARATOR_OUT="Challenge and solution theorem statement do not match")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\[失敗\] 文の比較")
        self.assertIn("do not match", r.stdout)

    def test_no_sandbox_available_exits_two(self) -> None:
        r = self.run_check(FAKE_COMPARATOR_EXIT="2", FAKE_COMPARATOR_OUT="bwrap: No permissions")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\[実行できなかった\] 文の比較")
        self.assertIn("bwrap", r.stdout)

    def test_bwrap_error_is_unavailable_not_failure(self) -> None:
        # bwrap がサンドボックスを作れないと、lake comparator は 1 で終わる(実測)。証明の誤りと分けて示す
        r = self.run_check(FAKE_COMPARATOR_EXIT="1", FAKE_COMPARATOR_OUT="bwrap: Can't mkdir /run/user: Read-only file system")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\[実行できなかった\] 文の比較")

    def test_no_sandbox_flag_exits_two_even_if_all_pass(self) -> None:
        r = self.run_check("--no-sandbox")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("--inadvisably-no-sandbox", self.lake_calls()[-1])
        self.assertIn("サンドボックスなし", r.stdout)

    def test_other_failure_wins_over_two(self) -> None:
        self.write("Models/M/Proofs.lean", PROOFS + "axiom bad : False\n")
        r = self.run_check(FAKE_COMPARATOR_EXIT="2")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_not_run_when_build_fails(self) -> None:
        r = self.run_check(FAKE_BUILD_EXIT="1")
        self.assertEqual(self.comparator_configs(), [])
        self.assertRegex(r.stdout, r"\[未実行\] 文の比較")

    def test_unproved_are_excluded_from_comparison(self) -> None:
        self.write("Models/M/unproved.txt", "M.double_pos\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        [cfg] = self.comparator_configs()
        self.assertEqual(cfg["theorem_names"], ["M.double_eq"])
        self.assertIn("M.double_pos", r.stdout)  # 比較から外したことを示す

    def test_universe_and_noncomputable_section_names(self) -> None:
        self.write(
            "Models/M/Statements.lean",
            STATEMENTS.replace("namespace M\n", "namespace M\nnoncomputable section\ntheorem univ.{u} (α : Sort u) : True := sorry\nend\n"),
        )
        self.run_check()
        [cfg] = self.comparator_configs()
        self.assertIn("M.univ", cfg["theorem_names"])

    def test_theorem_not_at_line_start_fails(self) -> None:
        # 行頭で拾えない定理は、比較から黙って外れないよう失敗にする
        self.write("Models/M/Statements.lean", STATEMENTS.replace("end M", "/-- 二倍は偶数 -/ theorem double_even (n : Nat) : double n % 2 = 0 := sorry\nend M"))
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Statements.lean", r.stdout)
        self.assertIn("theorem", r.stdout)
        self.assertEqual(self.comparator_configs(), [])

    def test_bwrap_line_in_build_output_is_still_a_failure(self) -> None:
        # 証明のビルドの出力に bwrap: の行を混ぜても、比較の失敗は失敗のまま
        out = "Building Models.M.Proofs\nbwrap: pretend\nExporting #[M.double_eq] from Models.M.Proofs\nerror: Challenge and solution theorem statement do not match"
        r = self.run_check(FAKE_COMPARATOR_EXIT="1", FAKE_COMPARATOR_OUT=out)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\[失敗\] 文の比較")

    def test_model_with_only_one_of_statements_and_proofs_fails(self) -> None:
        for present in ["Statements", "Proofs"]:
            with self.subTest(present):
                src = {"Statements": STATEMENTS, "Proofs": PROOFS}[present].replace("Models.M", "Models.N")
                self.write("Models/N/Defs.lean", DEFS.replace("namespace M", "namespace N").replace("end M", "end N"))
                self.write(f"Models/N/{present}.lean", src)
                r = self.run_check()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                missing = "Proofs" if present == "Statements" else "Statements"
                self.assertIn(f"N: Models/N/{missing}.lean がありません", r.stdout)
                (self.proj / f"Models/N/{present}.lean").unlink()

    def test_all_unproved_does_not_call_comparator(self) -> None:
        self.write("Models/M/unproved.txt", "M.double_eq\nM.double_pos\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.comparator_configs(), [])
        self.assertIn("条件 0 個", r.stdout)

    def test_unknown_name_in_unproved_fails(self) -> None:
        self.write("Models/M/unproved.txt", "M.nope\n")
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("M.nope", r.stdout)


if __name__ == "__main__":
    unittest.main()
