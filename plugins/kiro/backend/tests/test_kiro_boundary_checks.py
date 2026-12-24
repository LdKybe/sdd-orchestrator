"""kiro-check の本物の試験: git、子プロセス、ロック、ファイル。

ふだんのテスト(test_kiro_checks_*.py)が使う偽物の、本物の形を確かめる。
"""

import os
import subprocess
from pathlib import Path

import pytest
from kiro_spec import files
from kiro_spec.checks.parts import Parts, Unknown, open_parts

pytestmark = pytest.mark.boundary

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}
SETTINGS = """\
version: 1
inputs:
  code: {include: ['src/**']}
"""


class Repo:
    """本物の git のリポジトリ。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write(".kiro/settings/checks.yaml", SETTINGS)
        self.write(".gitignore", "ignored\n")
        self.write("src/a.py", "a")
        self.commit()

    def git(self, *args: str) -> str:
        env = {**os.environ, **_GIT_ENV}
        done = subprocess.run(
            ["git", *args], cwd=self.root, env=env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, path: str, text: str) -> None:
        place = self.root / path
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(text, encoding="utf-8")

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "変更")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(files.resolve(tmp_path) / "repo")


def opened(root: Path) -> Parts:
    parts = open_parts(root)
    assert isinstance(parts, Parts)
    return parts


# --- 本物の git ----------


def test_uncommitted_content_counts_and_committing_it_changes_nothing(repo):
    parts = opened(repo.root)
    first = parts.fingerprint(["code"])
    assert isinstance(first, str)

    repo.write("src/日本語 の名前.py", "まだ管理に無い")
    repo.write("src/ignored", "無視している")
    added = parts.fingerprint(["code"])
    repo.git("add", "src")
    assert parts.fingerprint(["code"]) == added != first
    repo.commit()
    assert parts.fingerprint(["code"]) == added

    (repo.root / "src/a.py").chmod(0o755)
    executable = parts.fingerprint(["code"])
    assert executable != added
    (repo.root / "src/a.py").unlink()
    (repo.root / "src/a.py").symlink_to("行き先")
    assert parts.fingerprint(["code"]) not in (added, executable)
    (repo.root / "src/a.py").unlink()
    removed = parts.fingerprint(["code"])
    repo.commit()
    assert parts.fingerprint(["code"]) == removed


def test_commits_count_by_their_content(repo):
    parts = opened(repo.root)
    first = repo.git("rev-parse", "HEAD")
    repo.write("docs/guide.md", "書類だけ")
    docs = repo.commit()
    repo.write("src/a.py", "変えた")
    code = repo.commit()
    of = [parts.fingerprint(["code"], [name]) for name in (first, docs, code, "main")]
    assert of[0] == of[1] != of[2] == of[3]
    assert parts.fingerprint(["code"], ["ない"]) == Unknown("コミット「ない」がありません")


def test_another_repository_in_the_range_is_unknown(repo):
    Repo(repo.root / "src" / "other")
    reason = Unknown("入力の範囲の中に、別の git のリポジトリがあります: src/other")
    parts = opened(repo.root)
    assert parts.fingerprint(["code"]) == reason
    repo.git("add", "src/other")  # サブモジュールと同じ形で管理に入る
    assert parts.fingerprint(["code"]) == reason
    repo.commit()
    assert parts.fingerprint(["code"], ["HEAD"]) == reason


def test_a_folder_without_git_is_unknown(tmp_path, monkeypatch):
    (tmp_path / "plain").mkdir()
    reason = Unknown("git のリポジトリではありません")
    assert open_parts(tmp_path / "plain") == reason
    monkeypatch.setenv("PATH", str(tmp_path))  # git が無い
    assert open_parts(tmp_path / "plain") == reason


# --- 本物の置き場 ----------


def test_records_are_shared_by_work_trees_and_outlive_them(repo, tmp_path):
    other = tmp_path / "other"
    repo.git("worktree", "add", "-q", str(other))
    parts = opened(files.resolve(other))
    key = parts.key({"n": 1})
    assert parts.save("checks", key, {"n": 1}) is None
    assert opened(repo.root).load("checks", key) == [{"n": 1}]
    [record] = (repo.root / ".git/kiro/records/areas/checks" / key).iterdir()
    assert record.stat().st_mode & 0o777 == 0o600

    repo.git("worktree", "remove", "--force", str(other))
    repo.git("gc", "-q")
    assert opened(repo.root).load("checks", key) == [{"n": 1}]
    assert repo.git("status", "--porcelain") == ""


def test_every_spelling_of_a_link_counts(repo):
    parts = opened(repo.root)
    link = repo.root / "src/link"
    found = []
    for target in ("a.py", "./a.py", "a.py/", "x//y", "x/y"):
        link.unlink(missing_ok=True)
        os.symlink(target, link)
        found.append(parts.fingerprint(["code"]))
    assert len(set(found)) == 5


@pytest.mark.parametrize("mode", [0o000, 0o444])
@pytest.mark.parametrize("tracked", [True, False])
def test_an_unreadable_folder_is_unknown(repo, tracked, mode):
    parts = opened(repo.root)
    repo.write("src/shut/b.py", "b")
    if tracked:
        repo.commit()
    folder = repo.root / "src/shut"
    folder.chmod(mode)
    try:
        assert isinstance(parts.fingerprint(["code"]), Unknown)
    finally:
        folder.chmod(0o755)


def test_a_pipe_in_the_place_of_a_file_is_unknown(repo):
    (repo.root / "src/a.py").unlink()
    os.mkfifo(repo.root / "src/a.py")
    assert opened(repo.root).fingerprint(["code"]) == Unknown(
        "src/a.py は、ファイルでもリンクでもありません"
    )
