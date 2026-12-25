"""`scripts/host` のテスト。外のコマンドは記録する偽物に替え、ファイルは一時フォルダに作る。

どのテストも、一時フォルダに本物のファイルを書くので、クラスの名前に `boundary` を付ける。
本物の git で取得するテストは、`test_boundary_real_git_fetches_and_links` の 1 件だけである。

走らせ方(リポジトリの最上位で): scripts/host test scripts
"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
_loader = importlib.machinery.SourceFileLoader("kiro_host", str(HOST))
_spec = importlib.util.spec_from_loader("kiro_host", _loader)
assert _spec is not None
host = importlib.util.module_from_spec(_spec)
_loader.exec_module(host)

SHA = "a" * 40
OTHER = "b" * 40
UNITTEST = f"{sys.executable} -m unittest discover -s"
YAML_INSTALL = (
    "uv pip install --python .venv/bin/python --no-deps --only-binary :all: --require-hashes"
    " --requirements {root}/plugins/kiro/backend/kiro_spec/yaml-requirements.txt"
)


class Fake:
    """外のコマンドの偽物。呼ばれた物を記録し、決めた終了コードと出力を返す。

    git の clone・checkout と、uv・npm の用意は、あとの処理が見るファイルだけを作る。
    """

    def __init__(self, root: Path) -> None:
        self.web = root / ".host"
        self.calls: list[tuple[list[str], str, dict[str, str] | None]] = []
        # コマンドに含まれる語 → (終了コード, 標準エラー)、標準出力
        self.fail: dict[str, tuple[int, str]] = {}
        self.out: dict[str, str] = {}
        self.has_commit = True
        self.head = SHA

    def __call__(self, command, *, cwd=None, env=None, **_):
        command = [str(part) for part in command]
        line = " ".join(command)
        self.calls.append((command, str(cwd), env))
        for word, (code, error) in self.fail.items():
            if word in line:
                return subprocess.CompletedProcess(command, code, "", error)
        code = self._git(command) if command[0] == "git" else 0
        if command[:2] == ["uv", "sync"]:
            (self.web / "app/backend/.venv").mkdir(exist_ok=True)
        if command[:2] == ["npm", "ci"]:
            (self.web / "app/frontend/node_modules").mkdir(exist_ok=True)
        out = next((text for word, text in self.out.items() if word in line), "")
        if command[:2] == ["git", "rev-parse"]:
            out = self.head + "\n"
        return subprocess.CompletedProcess(command, code, out, "")

    def _git(self, command: list[str]) -> int:
        if command[1] == "clone":
            (self.web / ".git").mkdir(parents=True)
        elif command[1] == "cat-file":
            return 0 if self.has_commit else 1
        elif command[1] == "checkout":
            self.head = command[-1]
            for folder in ("app/backend", "app/frontend", "app/plugins/kiro"):
                (self.web / folder).mkdir(parents=True, exist_ok=True)
            (self.web / "app/plugins/kiro/from-web").write_text("web の kiro")
        return 0

    def lines(self) -> list[str]:
        return [" ".join(command) for command, _, _ in self.calls]


class HostTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "sdd"
        (self.root / "plugins/kiro/bin").mkdir(parents=True)
        (self.root / "plugins/kiro/mine").write_text("sdd の kiro")
        self.pin(SHA)
        self.run = Fake(self.root)

    def pin(self, sha: str, repo: str = "owner/web") -> None:
        (self.root / "host.json").write_text(json.dumps({"repo": repo, "sha": sha}))

    def host(self, *argv: str, run=None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = host.main(list(argv), root=self.root, run=run or self.run)
        return code, out.getvalue(), err.getvalue()


class Setup_boundary_Test(HostTest):
    def assert_ready(self) -> None:
        kiro = self.root / ".host/app/plugins/kiro"
        self.assertTrue(kiro.is_symlink())
        self.assertEqual(kiro.resolve(), self.root / "plugins/kiro")
        self.assertEqual((self.root / "plugins/kiro/mine").read_text(), "sdd の kiro")
        self.assertEqual(
            (self.root / "node_modules").resolve(), self.root / ".host/app/frontend/node_modules"
        )

    def test_the_pinned_commit_is_fetched_linked_and_installed(self):
        code, _, err = self.host("setup")
        self.assertEqual((code, err), (0, ""))
        self.assert_ready()
        lines = self.run.lines()
        self.assertIn("https://github.com/owner/web", lines[0])
        self.assertIn(f"git checkout --quiet --force --detach {SHA}", lines)
        installs = [call for call in self.run.calls if call[0][0] in ("uv", "npm")]
        self.assertEqual(
            [(command, cwd) for command, cwd, _ in installs],
            [
                (["uv", "sync", "--frozen"], str(self.root / ".host/app/backend")),
                # uv sync はロックに無い物を消すので、そのあとに入れる
                (YAML_INSTALL.format(root=self.root).split(), str(self.root / ".host/app/backend")),
                (["npm", "ci"], str(self.root / ".host/app/frontend")),
            ],
        )

    def test_running_again_gives_the_same_result_without_cloning(self):
        self.host("setup")
        self.run.calls.clear()
        code, _, err = self.host("setup")
        self.assertEqual((code, err), (0, ""))
        self.assert_ready()
        self.assertFalse([line for line in self.run.lines() if "clone" in line or "fetch" in line])

    def test_a_new_commit_is_fetched_when_the_copy_does_not_have_it(self):
        self.host("setup")
        self.pin(OTHER)
        self.run.has_commit = False
        code, _, _ = self.host("setup")
        self.assertEqual(code, 0)
        self.assertIn(f"git fetch --quiet https://github.com/owner/web {OTHER}", self.run.lines())
        self.assertIn(f"git checkout --quiet --force --detach {OTHER}", self.run.lines())
        self.assert_ready()

    def test_a_failed_download_says_why_and_what_to_check(self):
        self.run.fail["clone"] = (128, "fatal: Authentication failed\n")
        code, _, err = self.host("setup")
        self.assertEqual(code, 2)
        self.assertIn("fatal: Authentication failed", err)
        self.assertIn("PAT", err)
        self.assertIn("owner/web", err)

    def test_a_failed_install_says_which_command_failed(self):
        for command in ("uv sync", "uv pip install", "npm ci"):
            with self.subTest(command):
                self.run.fail = {command: (1, "")}
                code, _, err = self.host("setup")
                self.assertEqual(code, 2)
                self.assertIn(command, err)

    def test_an_unreadable_host_json_is_reported(self):
        for text in ("{", "[]", '{"repo": "owner/web", "sha": "main"}', json.dumps({"sha": SHA})):
            with self.subTest(text):
                (self.root / "host.json").write_text(text)
                code, _, err = self.host("setup")
                self.assertEqual(code, 2)
                self.assertIn("host.json", err)

    def test_unknown_arguments_show_the_usage(self):
        for argv in ([], ["build"], ["setup", "x"], ["test", "nothing"]):
            with self.subTest(argv):
                code, _, err = self.host(*argv)
                self.assertEqual(code, 2)
                self.assertIn("使い方", err)
        self.assertEqual(self.run.calls, [])

    def test_boundary_real_git_fetches_and_links(self):
        origin = self.root.parent / "web"
        for name in ("app/backend/x", "app/frontend/x", "app/plugins/kiro/from-web"):
            (origin / name).parent.mkdir(parents=True, exist_ok=True)
            (origin / name).write_text("web")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

        def git(*args: str) -> str:
            identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
            command = ["git", *identity, "-c", "commit.gpgsign=false", *args]
            return subprocess.run(
                command, cwd=origin, env=env, check=True, capture_output=True, text=True
            ).stdout.strip()

        git("init", "--quiet")
        git("add", ".")
        git("commit", "--quiet", "-m", "first")
        first = git("rev-parse", "HEAD")

        def run(command, **keys):
            if command[0] == "git":
                return subprocess.run(command, **keys)
            return self.run(command, **keys)

        self.pin(first, repo=origin.as_uri())
        for _ in range(2):  # 2 回目は、リンクを張ったあとの写しに走らせる
            code, _, err = self.host("setup", run=run)
            self.assertEqual((code, err), (0, ""))
            self.assert_ready()
        self.assertFalse((self.root / "plugins/kiro/from-web").exists())

        (origin / "app/backend/x").write_text("web 2")
        git("commit", "--quiet", "-am", "second")
        self.pin(git("rev-parse", "HEAD"), repo=origin.as_uri())
        self.assertEqual(self.host("setup", run=run)[0], 0)
        self.assertEqual((self.root / ".host/app/backend/x").read_text(), "web 2")
        self.assert_ready()


class NotReady_boundary_Test(HostTest):
    def test_testing_before_setup_asks_for_setup(self):
        code, _, err = self.host("test")
        self.assertEqual(code, 2)
        self.assertIn("scripts/host setup", err)

    def test_a_setup_that_stopped_halfway_is_not_ready(self):
        self.run.fail["npm ci"] = (1, "")
        self.host("setup")
        self.run.fail.clear()
        code, _, err = self.host("test")
        self.assertEqual(code, 2)
        self.assertIn("scripts/host setup", err)

    def test_a_different_commit_asks_for_setup(self):
        self.host("setup")
        self.pin(OTHER)
        code, _, err = self.host("test")
        self.assertEqual(code, 2)
        self.assertIn(OTHER, err)
        self.assertIn("scripts/host setup", err)

    def test_a_copy_moved_to_another_commit_by_hand_asks_for_setup(self):
        self.host("setup")
        self.run.head = OTHER
        code, _, err = self.host("test")
        self.assertEqual(code, 2)
        self.assertIn(OTHER, err)


class RunTest(HostTest):
    """用意のできた web の上で、部分ごとのテストを走らせる。"""

    def setUp(self) -> None:
        super().setUp()
        self.host("setup")
        self.run.calls.clear()

    def ran(self) -> list[tuple[str, str]]:
        """走らせた物(git を除く)の、(コマンド, 走らせたフォルダ)。フォルダは最上位からの相対。"""
        return [
            (" ".join(command), os.path.relpath(cwd, self.root))
            for command, cwd, _ in self.run.calls
            if command[0] != "git"
        ]


class Backend_boundary_Test(RunTest):
    def test_the_server_tests_run_on_the_web_with_the_commands_of_this_kiro(self):
        code, _, _ = self.host("test", "backend")
        self.assertEqual(code, 0)
        self.assertEqual(
            self.ran(),
            [
                (f"{self.root}/plugins/kiro/bin/kiro-lean init", "."),
                (
                    "uv run --frozen pytest -q -c pyproject.toml ../plugins/kiro",
                    ".host/app/backend",
                ),
            ],
        )
        for _, _, env in self.run.calls[-2:]:
            self.assertTrue(env["PATH"].startswith(f"{self.root}/plugins/kiro/bin{os.pathsep}"))

    def test_old_copies_of_the_lean_tools_are_put_again(self):
        names = ("check", "formulas", "OracleLib.lean", ".gitignore")
        (self.root / "lean").mkdir()
        for name in (*names, "lakefile.toml"):
            (self.root / "lean" / name).write_text("古い")
        self.host("test", "backend")
        self.assertEqual([p.name for p in (self.root / "lean").iterdir()], ["lakefile.toml"])

    def test_failing_tests_give_1_and_name_the_part(self):
        for word in ("pytest", "kiro-lean init"):
            with self.subTest(word):
                self.run.fail = {word: (1, "")}
                code, out, _ = self.host("test", "backend")
                self.assertEqual(code, 1)
                self.assertIn("backend: 失敗", out)


class Frontend_boundary_Test(RunTest):
    def test_the_screen_tests_run_with_the_settings_of_this_repository(self):
        self.assertEqual(self.host("test", "frontend")[0], 0)
        config = f"--config {self.root}/scripts/vitest.config.ts --configLoader native"
        self.assertEqual(self.ran(), [(f"npx vitest run {config}", ".host/app/frontend")])


class Lean_boundary_Test(RunTest):
    def test_the_tools_are_put_again_before_the_check_and_their_tests(self):
        self.assertEqual(self.host("test", "lean")[0], 0)
        self.assertEqual(
            self.ran(),
            [
                (f"{self.root}/plugins/kiro/bin/kiro-lean init", "."),
                (f"{self.root}/lean/check", "."),
                (f"{UNITTEST} lean/tests", "."),
            ],
        )

    def test_the_tests_of_the_tools_run_even_when_the_check_fails(self):
        self.run.fail["lean/check"] = (2, "")
        self.assertEqual(self.host("test", "lean")[0], 1)
        self.assertEqual(self.ran()[-1], (f"{UNITTEST} lean/tests", "."))


class Trials_boundary_Test(RunTest):
    def test_the_tests_of_the_trial_tools_run(self):
        self.assertEqual(self.host("test", "trials")[0], 0)
        self.assertEqual(self.ran(), [(f"{UNITTEST} .kiro/trials/tests", ".")])


class Lint_boundary_Test(RunTest):
    def setUp(self) -> None:
        super().setUp()
        self.run.out = {
            "--show-files": f"{self.root}/plugins/kiro/backend/routes.py\n",
            "--listFilesOnly": f"{self.root}/plugins/kiro/frontend/index.tsx\n",
        }

    def test_the_four_checks_run_on_the_real_folder_of_kiro(self):
        self.assertEqual(self.host("test", "lint")[0], 0)
        lines = self.ran()
        ruff = "uv run --frozen ruff check --config pyproject.toml"
        self.assertIn(
            (f"{ruff} {self.root}/plugins {self.root}/scripts/host {self.root}/scripts/tests",
             ".host/app/backend"),
            lines,
        )
        self.assertIn(
            (f"npx oxlint -c {self.root}/scripts/oxlintrc.json {self.root}/plugins/kiro/frontend",
             ".host/app/frontend"),
            lines,
        )
        self.assertIn(("npx tsc -b", ".host/app/frontend"), lines)
        wording = [line for line, cwd in lines if "lint/ui-wording.ts" in line]
        self.assertEqual(len(wording), 1)
        self.assertIn("app/plugins/kiro/frontend/**/*.{ts,tsx}", wording[0])

    def test_a_check_that_sees_no_file_of_kiro_fails(self):
        for word, other in (("--show-files", "web.py\n"), ("--listFilesOnly", "")):
            with self.subTest(word):
                seen = self.run.out[word]
                self.run.out[word] = other
                code, out, _ = self.host("test", "lint")
                self.run.out[word] = seen
                self.assertEqual(code, 1)
                self.assertIn("kiro のファイルを 1 つも見ていません", out)

    def test_each_failing_check_fails_the_part_after_the_others_have_run(self):
        checks = ("pyproject.toml /", "oxlint", "ui-wording", "tsc -b")
        for word in checks:
            with self.subTest(word):
                self.run.calls.clear()
                self.run.fail = {word: (1, "")}
                self.assertEqual(self.host("test", "lint")[0], 1)
                lines = "\n".join(self.run.lines())
                self.assertEqual([check for check in checks if check not in lines], [])


class Parts_boundary_Test(RunTest):
    def test_only_the_chosen_parts_run_and_a_failure_does_not_stop_the_rest(self):
        self.run.fail["lean/check"] = (1, "")
        code, out, _ = self.host("test", "lean", "trials")
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines(), ["lean: 失敗", "trials: 成功"])


class Scripts_boundary_Test(RunTest):
    def test_the_tests_of_this_tool_run(self):
        self.assertEqual(self.host("test", "scripts")[0], 0)
        self.assertEqual(self.ran(), [(f"{UNITTEST} scripts/tests", ".")])


if __name__ == "__main__":
    unittest.main()
