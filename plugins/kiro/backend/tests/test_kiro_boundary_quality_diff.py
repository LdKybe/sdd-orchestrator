"""品質の確かめの差分の読み取り(`quality.diff.Repo`)を、本物の git で動かす。

ふだんの試験は、入口が作る `diff.Repo` を、差分を持つ偽のクラス(quality_project.FakeRepo)に替える。
ここでは、同じ変更を本物の git のリポジトリと偽物に入れて、足した行・消した所・ファイルの一覧・
コミットの時点の中身・コミットの読み取りと誤りが同じになることを並べて確かめる。git の設定や属性、
名前の書き方、git を起動できないときの扱いは、本物の git と道具の台本で、入口から確かめる。
"""

from collections.abc import Callable

import pytest
from kiro_spec.quality import diff
from quality_boundary import GitProject
from quality_project import (
    Project,
    coverage_json,
    coverage_tool,
    lines,
    measuring,
    mutating,
    mutation_tool,
    target,
)

pytestmark = pytest.mark.boundary

# 偽物に替える前の、本物のクラス
REAL_REPO = diff.Repo


def edited(project: Project) -> str:
    project.write("svc/a.py", lines(10))
    base = project.commit()
    project.write("svc/a.py", lines(10).replace("v3 = 3\n", "v3 = 30\n") + lines(2, start=11))
    return base


def moved(project: Project) -> str:
    project.write("svc/gone.py", lines(4))
    project.write("svc/old_name.py", lines(3))
    project.write("svc/trimmed.py", lines(6))
    project.write("svc/kept.py", lines(5))
    base = project.commit()
    project.remove("svc/gone.py")
    project.move("svc/old_name.py", "svc/new_name.py")
    project.write("svc/trimmed.py", lines(4))
    project.write("svc/fresh.py", lines(2))
    project.write("svc/empty.py", "")
    return base


def unterminated(project: Project) -> str:
    project.write("svc/a.py", "v1 = 1\nv2 = 2")
    base = project.commit()
    project.write("svc/a.py", "v1 = 1\nv2 = 2\nv3 = 3")
    return base


def header_like(project: Project) -> str:
    project.write("svc/a.py", "v1 = 1\n")
    base = project.commit()
    project.write("svc/a.py", "v1 = 1\n++ b/svc/other.py\nv3 = 3\n")
    return base


def named(project: Project) -> str:
    base = project.commit()
    project.write("svc/日本 語.py", lines(3))
    project.write("svc/a:b.py", lines(2))
    return base


# 行を消す前のファイル。消したあとに残る行は CUT_FILES
UNCUT = """\
import os


def f(a):
    b = a + 1

    if b:
        b = 2
    return b


def g(a):
    return a


def h(a):
    return a
"""

UNCUT_TS = """\
function f() {
  return 1
}

function g() {
  return 2
}

const add = 3
"""


def deleted(project: Project) -> str:
    """関数の中・終わりの文・関数の丸ごと・ファイルの頭の行・ファイル自体を消し、行の入れ替えも置く。"""
    parts = {
        "inside": "    b = a + 1\n",
        "blank_first": "\n    if b:\n        b = 2\n",
        "last": "    return b\n",
        "function": "def g(a):\n    return a\n\n\n",
        "top": "import os\n",
    }
    for name in [*parts, "blank", "replaced", "whole"]:
        project.write(f"svc/{name}.py", UNCUT)
    project.write("svc/same_end.ts", UNCUT_TS)
    base = project.commit()
    # 前の関数と同じ `}` で終わる関数。消した所は、前の関数の `}` からでなく、g の始まりから
    project.write("svc/same_end.ts", UNCUT_TS.replace("function g() {\n  return 2\n}\n\n", ""))
    for name, part in parts.items():
        project.write(f"svc/{name}.py", UNCUT.replace(part, "", 1))
    project.write("svc/blank.py", UNCUT.replace("\n\ndef h", "\ndef h"))
    project.write("svc/replaced.py", UNCUT.replace("    return b\n", "NAME = 1\nSIZE = 2\n"))
    project.remove("svc/whole.py")
    return base


# deleted の、消した所(すぐ前の行と、消した行の字下げの深さ)。消えたファイルは無い
CUT_PLACES = {
    "svc/inside.py": [{"after": 4, "indent": 4}],
    "svc/blank_first.py": [{"after": 5, "indent": 4}],
    "svc/last.py": [{"after": 8, "indent": 4}],
    "svc/function.py": [{"after": 11, "indent": 0}],
    "svc/top.py": [{"after": 0, "indent": 0}],
    "svc/same_end.ts": [{"after": 4, "indent": 0}],
    "svc/blank.py": [{"after": 14, "indent": 0}],
    "svc/replaced.py": [{"after": 8, "indent": 4}],
}


# 変更の見本。基準のコミットを作って返し、作業ツリーを変える
SCENARIOS: dict[str, Callable[[Project], str]] = {
    "edited": edited,
    "moved": moved,
    "unterminated": unterminated,
    "header_like": header_like,
    "named": named,
    "deleted": deleted,
}


def read(repo: diff.Repo, base: str, head: str) -> dict[str, object]:
    """差分の読み取りの 5 つの関数で読んだ物(SHA は、どのコミットかに直す)。"""
    changed = repo.changed(base, head)
    return {
        "changed": changed,
        "cuts": repo.cuts(base, head),
        "files": repo.files(head),
        "shown": {path: repo.show(base, path) for path in [*changed, "svc/gone.py", "none"]},
        "previous": repo.resolve("HEAD~1") == base,
        "head": repo.resolve("HEAD") == head,
    }


@pytest.mark.parametrize("name", SCENARIOS)
def test_fake_reads_the_same_diff_as_git(tmp_path, monkeypatch, name):
    results = []
    for made in (GitProject(tmp_path / "git"), Project(tmp_path / "fake", monkeypatch)):
        base = SCENARIOS[name](made)
        head = made.commit("後")
        made.write("svc/a.py", lines(20))  # コミットしていない変更は、読まない
        repo = REAL_REPO(made.root) if isinstance(made, GitProject) else diff.Repo(made.root)
        results.append(read(repo, base, head))
    real, fake = results
    assert real == fake
    assert real["changed"]


def test_git_tells_where_lines_were_deleted(tmp_path):
    git = GitProject(tmp_path)
    base = deleted(git)
    assert REAL_REPO(git.root).cuts(base, git.commit("後")) == CUT_PLACES


def test_missing_commits_and_folders_outside_a_repository_raise_the_same_errors(
    tmp_path, monkeypatch
):
    git = GitProject(tmp_path / "git")
    fake = Project(tmp_path / "fake", monkeypatch)
    outside = tmp_path / "plain"
    outside.mkdir()
    for revision in ["0123456789abcdef0123456789abcdef01234567", "no-such-branch", "--output=x"]:
        errors = []
        for repo in (REAL_REPO(git.root), diff.Repo(fake.root)):
            with pytest.raises(diff.GitError) as raised:
                repo.resolve(revision)
            errors.append(str(raised.value))
        assert errors[0] == errors[1] == f"コミット「{revision}」がありません。"
    errors = []
    for repo in (REAL_REPO(outside), diff.Repo(outside)):
        with pytest.raises(diff.GitError) as raised:
            repo.resolve("HEAD")
        errors.append(str(raised.value))
    assert errors[0] == errors[1] == "git のリポジトリではありません。"


# --- 本物の git の細部(入口から) ----------


@pytest.fixture
def project(tmp_path) -> GitProject:
    return GitProject(tmp_path)


def test_git_that_cannot_start_is_named(project, monkeypatch):
    base = project.commit()
    monkeypatch.setenv("PATH", "")
    run = project.check(base)
    assert run.code == 2
    assert run.result["error"] == "git を起動できません(FileNotFoundError)。"


def test_base_that_is_a_git_option_cannot_run(project, tmp_path):
    # `--base=--output=<ファイル>` を git のオプションとして渡すと、差分がファイルに書かれて、
    # 標準出力が空になる(差分なしで合格してしまう)。コミットとして確かめて、走らせない
    project.commit()
    written = tmp_path / "written.txt"
    run = project.run(["check", "--phase", "task", f"--base=--output={written}"])
    assert run.code == 2
    assert run.result["error"] == f"コミット「--output={written}」がありません。"
    assert not written.exists()


def test_git_settings_of_the_repository_do_not_change_the_diff(project):
    # 色つきの差分や、外の差分の道具を使う設定があっても、同じように読む
    base = project.commit()
    project.write("svc/a.py", lines(3))
    fake = project.fake(write={"coverage.json": coverage_json({"a.py": ([1, 2, 3], [])})})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    project.git("config", "color.diff", "always")
    project.git("config", "color.ui", "always")
    project.git("config", "diff.external", "false")
    project.git("config", "diff.noprefix", "true")
    project.git("config", "diff.mnemonicPrefix", "true")
    run = project.check(base)
    assert run.code == 0
    assert run.target("svc")["coverage"]["total"] == 3


def test_file_name_that_git_quotes_cannot_run(project):
    # 引用符を含む名前は、git が見出しを別の書き方にする。読めないファイルを、黙って落とさない
    base = project.commit()
    project.write('svc/a"b.py', lines(2))
    project.settings({**measuring(), "targets": [target()]})
    project.commit()
    run = project.check(base)
    assert run.code == 2
    assert run.result["error"] == "差分の中に、名前を読み込めないファイルがあります。"


def test_quoted_file_name_that_only_lost_lines_cannot_run(project):
    # 行を消しただけのファイルも、名前を読めなければ、同じ誤りにする
    project.write('svc/a"b.py', lines(3))
    base = project.commit()
    project.write('svc/a"b.py', lines(2))
    fake = project.fake()
    project.settings({**mutating(), "targets": [target(mutation=mutation_tool(fake))]})
    project.commit()
    run = project.check(base)
    assert run.code == 2
    assert run.result["error"] == "差分の中に、名前を読み込めないファイルがあります。"


@pytest.mark.parametrize("attribute", ["-diff", "binary", "diff=conv"])
def test_git_attributes_do_not_hide_the_changed_lines(project, attribute):
    # 変更と同じコミットで、ファイルをバイナリ扱いにしたり、差分の前に変換をかけたりしても、
    # 足した行を見失わない(見失うと、「差分なし」で合格してしまう)
    base = project.commit()
    project.write("svc/a.py", lines(2))
    project.write(".gitattributes", f"*.py {attribute}\n")
    project.git("config", "diff.conv.textconv", "true")
    fake = project.fake(write={"coverage.json": coverage_json({"a.py": ([], [1, 2])})})
    project.settings({**measuring(), "targets": [target(coverage=coverage_tool(fake))]})
    project.commit()
    run = project.check(base)
    assert run.code == 1
    assert run.result["reasons"] == ["coverage_below"]
    assert run.target("svc")["coverage"]["total"] == 2
