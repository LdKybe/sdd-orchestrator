"""既存の動きの検査 kiro-behavior を、本物の git と、本物のプロセスで動かす。

ふだんの試験は、git の口(`behavior_check.git`)を behavior_project.FakeGit にする。ここでは、一時の
リポジトリで `final` を走らせ、検査が使う呼び出し方の 1 つずつに、本物と偽物が同じ中身を答えることを
確かめる。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from behavior_project import (
    SPEC,
    WORDS,
    FakeGit,
    Project,
    Tree,
    marked,
    requirements,
    run,
)
from expired_process import expired, has_input
from kiro_places import WEB
from kiro_spec import behavior_check, behavior_tests
from kiro_spec.baseline import Unreadable

pytestmark = pytest.mark.boundary

ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}
real = behavior_check.git
# 偽物が書かない、検査も読まない行(中身の番号)と、`@@` の後ろの文
IGNORED = re.compile(rb"^index [0-9a-f]+\.\.[0-9a-f]+.*\n", re.MULTILINE)
# 検査が読まない、コミットの作り手などの行と、続きの行の数
NOT_BLAMED = re.compile(rb"^(?:author|committer|summary|previous).*\n", re.MULTILINE)
BLAMED = re.compile(rb"^([0-9a-f]{40} \d+ \d+) \d+$", re.MULTILINE)
# 1 つの場所の履歴で、本物だけが出す、変更の無いマージ
UNCHANGED = re.compile(rb"\x01[^\x00\x01]*\x00\x00?(?=\x01|\Z)")
CONTEXT = re.compile(rb"^(@@ \S+ \S+ @@).*$", re.MULTILINE)


class RealGit(FakeGit):
    """本物の git。偽物にも同じことを尋ね、答えが同じことを確かめる。"""

    def __init__(self, top: Path) -> None:
        super().__init__(top)
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=self.top, check=True, capture_output=True, text=True, env=ENV
        )
        return done.stdout.strip()

    def _new_id(self, parents: Sequence[str], subject: str) -> str:
        self.git("add", "-A")
        above = [option for parent in parents for option in ("-p", parent)]
        made = self.git("commit-tree", self.git("write-tree"), "-m", subject, *above)
        self.git("update-ref", "HEAD", made)
        return made

    def point(self, ref: str, sha: str) -> None:
        super().point(ref, sha)
        self.git("update-ref", ref, sha)

    def checkout(self, sha: str) -> None:
        super().checkout(sha)
        self.git("update-ref", "HEAD", sha)
        self.git("add", "-A")

    def __call__(self, root: Path, args: Sequence[str], data: bytes, timeout: float):
        answer = real(root, args, data, timeout)
        fake = super().__call__(root, args, data, timeout)
        assert bool(answer.returncode) == bool(fake.returncode), args
        if not answer.returncode:
            both = [self._essence(answer.stdout), self._essence(fake.stdout)]
            if "blame" in args:
                both = [BLAMED.sub(rb"\1", NOT_BLAMED.sub(b"", one)) for one in both]
            if "log" in args and "--" in args:
                both = [UNCHANGED.sub(b"", one) for one in both]
            if "--branches" in args:  # 枝分かれしたコミットどうしの順は、決まっていない
                both = [b"\x01".join(sorted(one.split(b"\x01"))) for one in both]
            assert both[0] == both[1], args
        return answer

    def _place(self, root: Path, tree: Tree) -> None:
        """本物が置いたファイルが、偽物の置くはずの物と同じことを確かめる。"""
        for path in self.copies[root].keys() | tree.keys():
            place = root / path
            found = (
                ("100755" if place.stat().st_mode & 0o100 else "100644", place.read_bytes())
                if place.is_file()
                else None
            )
            assert found == tree.get(path), path
        self.copies[root] = dict(tree)

    @staticmethod
    def _essence(out: bytes) -> bytes:
        return CONTEXT.sub(rb"\1", IGNORED.sub(b"", out))


@pytest.fixture(params=["", "services/shop"])
def project(request, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    """本物のリポジトリのプロジェクト(一番上のフォルダと、下のフォルダ)。"""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    git = RealGit(tmp_path)
    monkeypatch.setattr(behavior_check, "git", git)
    made = Project(tmp_path, request.param, git)
    monkeypatch.chdir(made.root)
    made.brief()
    return made


def final(capsys: pytest.CaptureFixture[str]) -> tuple[int, list[str], str]:
    """終了コードと、無くなった物の名前と、標準エラー。"""
    code, out, err = run(capsys, "final", SPEC)
    return code, re.findall(r"^- (.+?): 行き先がありません。", out, re.MULTILINE), err


def test_final_finds_what_is_lost(project: Project, capsys) -> None:
    sources = {
        "app/空 1.py": "",
        "app/i.png": b"\0a",
        "bin/run": "#!/bin/sh\n",
        ".gitignore": "x\n",
        "app/行 1.py": "a = 1\n\nif a:\n    b = 1\nc = 1",
        "app/字下げ.py": "if a:\n  b = 1\n",
        "tests/test_a.py": "def test_x():\n    pass\n\n\ndef test_日本():\n    pass",
    }
    project.begin(sources, "bin/run")
    project.write("x", "無視する")
    assert final(capsys) == (0, [], "")
    project.remove("app/空 1.py")
    project.write("app/i.png", b"\0b")
    (project.root / "bin/run").chmod(0o644)
    project.write("app/new.py", "a = 1")
    project.write("app/行 1.py", "a = 1\nc = 1")
    project.write("app/字下げ.py", "if a:\n    b = 1\n")
    project.write("tests/test_a.py", "def test_x():\n    pass\n")
    assert final(capsys) == (
        2,
        [],
        "demo: 確かめられませんでした。コミットしていない変更があります。コミットしてから"
        "走らせてください: "
        "app/i.png、app/字下げ.py、app/空 1.py、app/行 1.py、bin/run、tests/test_a.py、"
        "app/new.py\n",
    )
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == (
        1,
        ["tests/test_a.py::test_日本", "app/空 1.py", "bin/run:mode", "app/行 1.py:3-4"],
        "",
    )


def test_what_only_another_spec_removed(project: Project, capsys) -> None:
    sources = {
        "app/a.py": "a = 1\nb = 1\nc = 1\n",
        "tests/test_a.py": "def test_x():\n    pass\n",
        "app/空.py": "",
        "bin/run": "x\n",
        ".kiro/specs/other/spec.json": "{}",
    }
    project.begin(sources, "bin/run")
    changes = {"app/a.py": "a = 1\nc = 1\n", "tests/test_a.py": "", "app/空.py": None}
    other = project.elsewhere("feat(other): 1 消す", changes, "bin/run")
    project.merge(other)
    assert final(capsys) == (0, [], "")
    # マージの中で消した物は数える
    other = project.elsewhere("feat(other): 2 直す", {"app/a.py": "a = 1\nd = 1\n"}, base=other)
    project.merge(other, {"app/a.py": "d = 1\n"})
    assert final(capsys) == (1, ["app/a.py:1-3"], "")
    # 数えるのは、このマージだけが消した行 a
    project.accounts(f"app/a.py:1-3 -> commit {project.git.head[:7]}")
    assert final(capsys) == (0, [], "")


def test_what_another_spec_added_later(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n", ".kiro/specs/other/spec.json": "{}"})
    other = project.elsewhere(
        "feat(other): 1 足す", {"app/移 1.py": "a = 1\nb = 1", "app/空.py": "", "app/a.py": None}
    )
    project.merge(other)
    project.change("feat(demo): 1 消す", {"app/移 1.py": "b = 1", "app/空.py": None})
    late = other[:7]
    assert final(capsys) == (1, [f"{late}:app/空.py", f"{late}:app/移 1.py:1"], "")


def test_history_of_the_spec(project: Project, capsys) -> None:
    start = project.begin({"app/a.py": "a = 1\n"})
    removal = f"D-1: 役を選べなくなる(利用者「{WORDS}」)"
    project.approve(requirements(removals=[removal]), baseline_start=start)
    code, out, _ = run(capsys, "final", SPEC)
    assert (code, "- D-1: 要件の承認のあとに加えた項目です。" in out) == (1, True)
    project.approve(requirements(), baseline_start=start)
    project.merge(project.elsewhere("feat(other): 1", {"app/b.py": "b = 1\n"}))
    assert final(capsys) == (0, [], "")
    project.approve(requirements(), baseline_start=project.git.head)
    code, out, _ = run(capsys, "requirements", SPEC)
    assert (code, "- spec.json の baseline_start が、" in out) == (1, True)


def test_commit_in_the_middle_of_a_merge(project: Project) -> None:
    def commit(command: str) -> int:
        data = {"tool_name": "Bash", "cwd": str(project.root), "tool_input": {"command": command}}
        return behavior_check.run_hook(json.dumps(data), {}).code

    record = {".kiro/specs/other/spec.json": '{"behavior_check": true, "phase": "%s"}'}
    done = {path: text % "implementation-complete" for path, text in record.items()}
    commands = ("git commit", "cd $WORK && git commit")
    project.begin({path: text % "tasks-generated" for path, text in record.items()})
    assert [commit(command) for command in commands] == [0, 0]
    other = project.elsewhere("docs(other): 済み", done)
    project.write(*next(iter(done.items())))
    assert [commit(command) for command in commands] == [2, 2]
    project.git.git("update-ref", "MERGE_HEAD", other)
    project.git.merge_head = other
    assert [commit(command) for command in commands] == [0, 0]


def test_commit_of_changes_taken_without_a_merge(project: Project) -> None:
    def commit() -> int:
        data = {
            "tool_name": "Bash",
            "cwd": str(project.root),
            "tool_input": {"command": "git commit"},
        }
        return behavior_check.run_hook(json.dumps(data), {}).code

    record = ".kiro/specs/other/spec.json"
    done = '{"behavior_check": true, "phase": "implementation-complete"}'
    project.begin({"app/a.py": "a = 1\n", record: '{"behavior_check": true}'})
    other = project.elsewhere("docs(other): 済み", {record: done, "app/a.py": "a = 2\n"})
    project.git.git("merge", "-q", "--squash", other)
    project.git.stage()
    assert commit() == 2
    project.git.point("refs/stash", other)
    assert commit() == 2
    project.git.point("refs/heads/other", other)
    assert commit() == 0
    # 衝突で止まった `git cherry-pick`
    project.change("feat(demo): 1", {record: '{"behavior_check": true}', "app/a.py": "a = 3\n"})
    with pytest.raises(subprocess.CalledProcessError):
        project.git.git("cherry-pick", other)
    project.write("app/a.py", "a = 3\n")
    project.git.git("add", "-A")
    project.git.stage()
    assert (project.root / record).read_text() == done
    assert commit() == 0
    project.git.git("update-ref", "-d", "refs/heads/other")
    project.git.refs.pop("refs/heads/other")
    assert commit() == 2


def test_record_in_a_commit_without_parents(project: Project) -> None:
    """利用者の設定が最初のコミットの変更を隠していても、そこにある記録を見つける。"""
    record = ".kiro/specs/other/spec.json"
    done = '{"behavior_check": true, "phase": "implementation-complete"}'
    project.git.git("config", "log.showRoot", "false")
    project.begin({record: done})
    project.change("docs(other): 戻す", {record: '{"behavior_check": true}'})
    project.write(record, done)
    data = {"tool_name": "Bash", "cwd": str(project.root), "tool_input": {"command": "git commit"}}
    assert behavior_check.run_hook(json.dumps(data), {}).code == 0


def test_source_places_that_no_file_can_have(project: Project, capsys) -> None:
    project.spec(requirements(body=marked(("side new", ["開く。(brief)"]))), baseline=True)
    for place in ("あ" * 100, "a\0b"):
        project.accounts(sources=[f"side: {place}"])
        code, out, _ = run(capsys, "requirements", SPEC)
        assert (code, f"side のソースの {place} がありません。" in out) == (1, True)


def test_git_that_cannot_answer(project: Project, capsys, monkeypatch) -> None:
    project.begin({})
    monkeypatch.setattr(behavior_check, "git", real)
    monkeypatch.setenv("PATH", str(project.root))
    code, out, err = run(capsys, "final", SPEC)
    assert (code, out) == (2, "")
    assert err.startswith("demo: 確かめられませんでした。git を動かせません: ")
    assert "No such file or directory" in err


def test_git_that_times_out_cannot_be_checked(tmp_path: Path) -> None:
    with (
        expired(["git", "version"]) as seen,
        pytest.raises(Unreadable, match=r"^時間の上限\(9 分\)を超えました。$"),
    ):
        behavior_check.git(tmp_path, ["version"], b"", 432.1)
    assert seen.limits == [432.1]


def test_names_that_git_quotes(project: Project, capsys) -> None:
    text = "".join(f"f{n}()\n" for n in range(8))
    names = ('a"b.py', "b\\c.py", "c\td.py", "e\x1b f.py", "g h.py")
    project.begin({"a.py": "a = 1\n", **dict.fromkeys(names, text)})
    changes = dict.fromkeys(names, text.replace("f7()\n", ""))
    project.change("feat(demo): 1", {"a.py": "a = 1\nb = 1\n", **changes})
    assert final(capsys)[:2] == (1, [f"{path}:8" for path in names])


def test_commits_that_the_user_ignores_in_blame(project: Project, capsys) -> None:
    project.begin({"a.py": "a = 1\n", "b.py": "b = 1\n"})
    project.change("feat(demo): 1", {"b.py": "b = 1\nc = 1\n"})
    other = project.elsewhere("feat(other): 1", {"a.py": "a = 2\n"})
    (project.git.top / ".git/ignored").write_text(f"{other}\n")
    project.git.git("config", "blame.ignoreRevsFile", ".git/ignored")
    project.merge(other)
    project.change("feat(demo): 2", {"a.py": "a = 1\n"})
    assert final(capsys)[:2] == (1, [f"{other[:7]}:a.py:1"])


# --- 本物のテストのコマンド -------------------------------------------------------------------

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = WEB / "app" / "frontend"
PYTEST = f"""
version: 1
tests:
- name: backend
  root: app
  include: ['app/tests/test_*.py', 'plugin/tests/test_*.py']
  helpers: ['app/tests/**']
  command: ['{sys.executable}', -m, pytest, -q, '--rootdir=..', -c, pyproject.toml, -p,
    no:cacheprovider, --continue-on-collection-errors, '--junitxml={{report}}', '{{files}}']
"""
VITEST = f"""
version: 1
tests:
- name: web
  root: web
  include: ['web/*.test.ts']
  setup: [[ln, -sfn, '{FRONTEND}/node_modules', node_modules]]
  command: [node_modules/.bin/vitest, run, --root, ., --reporter=junit,
    '--outputFile={{report}}', '{{files}}']
"""
LIMIT = """
import pytest
from src import limit


class TestLimit:
    @pytest.mark.parametrize("n", [1, 5])
    def test_limit(self, n):
        assert limit(n) == {0}


def test_helper(helper):
    assert helper == "{1}"
"""


def recorded(project: Project) -> dict[str, str]:
    data = json.loads((project.root / ".kiro/specs/demo/behavior-tests.json").read_text())
    return {
        one["test"]: " ".join(filter(None, [one["result"], one.get("reason")]))
        for one in data["results"]
    }


def with_python_tests(project: Project, extra: str = "") -> None:
    """pytest のテストを書き換えたスペック。読み込めないファイルと、root の外のファイルも混ぜる。"""
    helper = "import pytest\n\n\n@pytest.fixture\ndef helper():\n    return '{}'\n"
    broken = "from src import {0}\n\n\ndef test_{1}():\n    assert {0}\n"
    project.begin(
        {
            ".gitignore": "__pycache__\n",
            ".kiro/settings/behavior.yaml": PYTEST,
            "app/pyproject.toml": "[tool.pytest.ini_options]\npythonpath = ['.']\n",
            "app/src.py": "old = 1\n\n\ndef limit(n):\n    return min(n, 3)\n",
            "app/tests/conftest.py": helper.format("old"),
            "app/tests/test_a.py": LIMIT.format("min(n, 3)", "old") + extra,
            "app/tests/test_b.py": broken.format("old", "b"),
            "plugin/tests/test_c.py": "def test_limit():\n    assert True\n",
        }
    )
    project.change(
        "feat(demo): 1 変える",
        {
            "app/src.py": "new = 1\n\n\ndef limit(n):\n    return n\n",
            "app/tests/conftest.py": helper.format("newer"),
            "app/tests/test_a.py": LIMIT.format("n", "newer") + extra.replace("True", "not False"),
            "app/tests/test_b.py": broken.format("new", "b"),
            "plugin/tests/test_c.py": "def test_limit():\n    assert not False\n",
        },
    )


def test_old_tests_with_the_real_pytest(project: Project, capsys) -> None:
    with_python_tests(project)
    code, out, err = run(capsys, "tests", SPEC)
    assert (code, err) == (0, ""), out
    assert recorded(project) == {
        "app/tests/test_a.py::test_helper": "passed",
        "app/tests/test_a.py::test_limit": "failed assert 5 == 3",
        "app/tests/test_b.py::test_b": (
            "not_run ImportError: cannot import name 'old' from 'src' (app/src.py)"
        ),
        "plugin/tests/test_c.py::test_limit": "passed",
    }


def test_old_tests_with_the_real_vitest(project: Project, capsys) -> None:
    text = """import {{ describe, expect, it }} from 'vitest'
import {{ limit }} from './limit'
{1}
describe('limit', () => {{
  it.each([[1, 1], [5, 3]])('%i is cut to %i', (n) => {{
    expect(limit(n)).toBe({0})
  }})
  it('knows "zero"', () => {{
    expect(limit(0)).toBe({0} * 0)
  }})
}})
"""
    old = "Math.min(n, 3)"
    project.begin(
        {
            ".gitignore": "node_modules\n",
            ".kiro/settings/behavior.yaml": VITEST,
            "web/package.json": '{"type": "module"}',
            "web/limit.ts": f"export const old = 1\nexport const limit = (n: number) => {old}\n",
            "web/gone.ts": "",
            "web/a.test.ts": text.format(old, "").replace(f"{old} * 0", "0"),
            "web/b.test.ts": text.format(old, "import './gone'").replace(f"{old} * 0", "0"),
        }
    )
    project.change(
        "feat(demo): 1 変える",
        {
            "web/limit.ts": "export const limit = (n: number) => n\n",
            "web/gone.ts": None,
            "web/a.test.ts": text.format("n", "").replace("n * 0", "-0 + 0"),
            "web/b.test.ts": text.format("n + 0", ""),
        },
    )
    code, out, err = run(capsys, "tests", SPEC)
    assert (code, err) == (0, ""), out
    found = recorded(project)
    lost = [found.pop(f"web/b.test.ts::{name}") for name in ('knows "zero"', "%i is cut to %i")]
    assert found == {
        'web/a.test.ts::knows "zero"': "passed",
        "web/a.test.ts::%i is cut to %i": "failed expected 5 to be 3 // Object.is equality",
    }
    assert [one.partition("'./gone'")[0] for one in lost] == ["not_run Cannot find module "] * 2


def test_command_that_starts_the_tests(project: Project, monkeypatch) -> None:
    """`bin/kiro-behavior` の付けた環境は、テストに渡らない。"""
    extra = """

def test_environment():
    import importlib.util, os
    assert importlib.util.find_spec("kiro_spec") is None and "PYTHONPATH" not in os.environ
    assert True
"""
    with_python_tests(project, extra)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setenv("KIRO_BEHAVIOR_PYTHON", sys.executable)
    done = subprocess.run(
        [str(BACKEND.parent / "bin/kiro-behavior"), "tests", SPEC],
        cwd=project.root,
        capture_output=True,
        text=True,
    )
    assert (done.returncode, done.stderr) == (0, ""), done.stdout
    assert recorded(project)["app/tests/test_a.py::test_environment"] == "passed"


# シェルが名前付きパイプを開き、子にも渡す。両方が開いたあとに、合図の 1 行を出す。
# 子の出力は捨てる(tail は、出力を読む側が閉じると、止められなくても自分で終わる)
STUCK = """
version: 1
tests:
- name: stuck
  root: .
  include: ['test_*.py']
  command:
  - sh
  - -c
  - 'exec 9> "PIPE"; tail -f /dev/null > /dev/null & echo started; wait'
  - '{files}'
  - '{report}'
  timeout_seconds: 60
"""


def test_command_gets_only_what_it_is_given(mem_dir: Path) -> None:
    """渡した環境変数だけを見せ、標準入力は渡さず、出力とエラーを 1 つにして受け取る。"""
    text = (
        "import os, sys; print(sorted(os.environ)[0], os.readlink('/proc/self/fd/0'), flush=True)"
    )
    command = [sys.executable, "-I", "-c", f"{text}; print('b', file=sys.stderr); sys.exit(3)"]
    given, taken = os.pipe()
    back = os.dup(0)
    os.dup2(given, 0)
    try:
        done = behavior_tests.run(command, Path("/"), {"AAA": "1"}, 60)
    finally:
        os.dup2(back, 0)
        for one in (given, taken, back):
            os.close(one)
    assert (done.args, done.returncode, done.stdout) == (command, 3, b"AAA /dev/null\nb\n")


@pytest.fixture
def pipe(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, int]]:
    """名前付きパイプの場所と、読む側。"""
    path = tmp_path_factory.mktemp("pipe") / "held"
    os.mkfifo(path)
    reader = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    yield path, reader
    os.close(reader)


def test_command_that_times_out_is_stopped_with_its_children(
    project: Project, pipe: tuple[Path, int], capsys
) -> None:
    """上限を超えたら、子のプロセスも止めて戻る。"""
    path, reader = pipe
    project.write(".kiro/settings/behavior.yaml", STUCK.replace("PIPE", str(path)))
    project.begin({"test_a.py": "def test_x():\n    pass\n"})
    project.change("feat(demo): 1", {"test_a.py": "def test_x():\n    f()\n"})
    with expired(["sh"]) as seen:
        code, _, err = run(capsys, "tests", SPEC)
        # 書き込む側を持つ物が全部止まると、EOF が届く
        assert has_input(reader), "シェルか、その子のプロセスが止まっていません"
        assert os.read(reader, 1) == b""
    assert seen.limits == [60]
    assert (code, err) == (
        2,
        "demo: 確かめられませんでした。sh が、時間の上限(60 秒)を超えました。\n",
    )


# --- 本物のプロセスのフック -------------------------------------------------------------------


def start_hook(
    project: Project, tool: str, python: str = sys.executable, **tool_input: str
) -> tuple[int, str]:
    """フックのスクリプトを 1 回起動する。python に無い場所を渡すと、検査が動かない。"""
    data = {"tool_name": tool, "cwd": str(project.root), "tool_input": tool_input}
    done = subprocess.run(
        [str(BACKEND.parent / "hooks/behavior-check")],
        input=json.dumps(data, ensure_ascii=False),
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], "KIRO_BEHAVIOR_PYTHON": python},
    )
    assert done.stdout == ""
    return done.returncode, done.stderr


def record_text(project: Project) -> dict[str, str]:
    path = project.root / ".kiro/specs/demo/spec.json"
    data = json.loads(path.read_text()) | {"phase": "requirements-generated"}
    return {"file_path": str(path), "content": json.dumps(data)}


def test_hook_that_refuses_a_record(project: Project) -> None:
    project.spec(requirements(removals=None))
    code, said = start_hook(project, "Write", **record_text(project))
    assert (code, said.splitlines()[1]) == (2, "demo: 不合格(要件の段階)。")


def test_hook_that_refuses_a_commit(project: Project) -> None:
    project.spec(requirements(removals=None))
    project.write(".kiro/specs/demo/spec.json", record_text(project)["content"])
    code, said = start_hook(project, "Bash", command=f"git -C '{project.root}' commit -m x")
    assert (code, said.splitlines()[1]) == (2, "demo: 不合格(要件の段階)。")


def test_hook_that_refuses_a_staged_record(project: Project) -> None:
    project.spec(requirements(removals=None))
    before = (project.root / ".kiro/specs/demo/spec.json").read_text()
    project.write(".kiro/specs/demo/spec.json", record_text(project)["content"])
    project.git.git("add", "-A")
    project.write(".kiro/specs/demo/spec.json", before)
    code, said = start_hook(project, "Bash", command="git commit -m x")
    assert (code, said.splitlines()[1]) == (2, "demo: 不合格(要件の段階)。")
    project.git.git("add", "-A")
    assert start_hook(project, "Bash", command="git commit -m x") == (0, "")


def test_hook_that_cannot_run_the_check(project: Project) -> None:
    project.spec(requirements())
    code, said = start_hook(project, "Write", "/none", **record_text(project))
    assert code == 2
    assert "既存の動きの検査のコマンド(kiro-behavior)が終了コード 127 で終わったので" in said


def test_hook_does_not_start_python_for_other_calls(project: Project) -> None:
    path = str(project.root / "app/a.py")
    text = '"file_path": "/a/spec.json", "tool_name": "Bash" git commit'
    assert start_hook(project, "Write", "/none", file_path=path, content=text) == (0, "")
    for command in ("git status", "ls .kiro/specs/demo/spec.json"):
        assert start_hook(project, "Bash", "/none", command=command) == (0, "")


def test_hook_that_refuses_to_take_in(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\nb = 1\n"})
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    code, said = start_hook(project, "Bash", command="kiro-baseline apply demo")
    assert (code, said.splitlines()[1]) == (2, "demo: 不合格(最終の段階)。")
