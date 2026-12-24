"""kiro-check と quality-check-speed が使う共有の部品(`checks.parts.open_parts`)。

入力の中身のハッシュが、設定の範囲のとおりに変わること・変わらないことと、記録の置き場。
git は偽物(checks_project.FakeGit)で、ファイルはメモリの中にある。
"""

import pytest
from checks_project import SETTINGS, Project
from kiro_spec import files
from kiro_spec.checks.parts import Parts, Unknown, open_parts
from yaml_environment import without_ruamel

RANGES = {
    "inputs": {
        "server": {"include": ["backend/**", "uv.lock"], "exclude": ["**/*.md"]},
        "docs": {"include": ["docs/*"]},
    }
}


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    project = Project(mem_dir, monkeypatch)
    project.settings(RANGES)
    project.write("backend/a.py", "a")
    project.write("backend/sub/b.py", "b")
    project.write("backend/README.md", "読み物")
    project.write("uv.lock", "lock")
    project.write("docs/guide.txt", "guide")
    return project


def opened(project: Project) -> Parts:
    parts = open_parts(project.root, project.git)
    assert isinstance(parts, Parts)
    return parts


def fingerprint(project: Project, names=("server",), commits=()) -> str:
    found = opened(project).fingerprint(names, commits)
    assert isinstance(found, str)
    return found


def unknown(project: Project, names=("server",), commits=()) -> str:
    """ハッシュを作れない理由。"""
    found = opened(project).fingerprint(names, commits)
    assert isinstance(found, Unknown)
    return found.detail


# --- 開く ----------


def test_opens_only_the_top_of_a_git_repository(project):
    inside = open_parts(project.root / "backend", project.git)
    assert inside == Unknown(
        f"{project.root / 'backend'} は、git の作業フォルダの最上位ではありません"
    )

    project.git.repository = False
    assert open_parts(project.root, project.git) == Unknown("git のリポジトリではありません")


def test_unreadable_shared_folder_of_git_is_unknown(project):
    git = project.git

    def broken(root, args):
        return (1, b"") if "--git-common-dir" in args else git(root, args)

    assert open_parts(project.root, broken) == Unknown("git rev-parse が失敗しました")


# --- 範囲の中身 ----------


def change(project: Project) -> None:
    project.write("backend/a.py", "変えた")


def add(project: Project) -> None:
    project.write("backend/new.py", "new")


def remove(project: Project) -> None:
    project.remove("backend/sub/b.py")


def rename(project: Project) -> None:
    project.remove("backend/a.py")
    project.write("backend/a2.py", "a")


def make_executable(project: Project) -> None:
    project.write("backend/a.py", "a", mode=0o755)


def make_link(project: Project) -> None:
    project.remove("backend/a.py")
    files.make_symlink(project.root / "backend/a.py", "a")


@pytest.mark.parametrize("edit", [change, add, remove, rename, make_executable, make_link])
def test_a_change_inside_the_range_changes_the_hash(project, edit):
    before = fingerprint(project)
    edit(project)
    assert fingerprint(project) != before
    assert fingerprint(project) == fingerprint(project)


def test_a_change_outside_the_range_keeps_the_hash(project):
    before = fingerprint(project)
    project.write("docs/guide.txt", "変えた")
    project.write("docs/more.txt", "足した")
    project.write("backend/README.md", "除いた物")
    project.write("backend/sub/deep/note.md", "除いた物")
    assert fingerprint(project) == before


def test_the_target_of_a_link_is_its_content(project):
    link = project.root / "backend/link"
    files.make_symlink(link, "a.py")
    before = fingerprint(project)
    project.remove("backend/link")
    files.make_symlink(link, "sub")
    assert fingerprint(project) != before


def test_without_names_every_file_counts(project):
    before = fingerprint(project, None)
    project.write("docs/guide.txt", "変えた")
    assert fingerprint(project, None) != before


def test_names_add_up(project):
    both = fingerprint(project, ("server", "docs"))
    assert both != fingerprint(project)
    project.write("docs/guide.txt", "変えた")
    assert fingerprint(project, ("server", "docs")) != both


def test_ignored_files_do_not_count(project):
    before = fingerprint(project)
    project.git.ignored = ("backend/.venv",)
    project.write("backend/.venv/lib.py", "依存")
    assert fingerprint(project) == before


def test_a_removed_file_counts_the_same_before_and_after_the_commit(project):
    project.git.commit("c1")
    before = fingerprint(project)
    project.remove("backend/a.py")
    removed = fingerprint(project)
    project.git.commit("c2")
    assert removed != before
    assert fingerprint(project) == removed


def test_patterns_stop_at_folders_unless_doubled(project):
    project.settings(
        {
            "inputs": {
                "one": {"include": ["backend/*"]},
                "letter": {"include": ["backend/?.py"]},
                "middle": {"include": ["**/b.py"]},
                "dot": {"include": ["uv.lock"]},
            }
        }
    )
    names = ("one", "letter", "middle", "dot")
    before = {name: fingerprint(project, (name,)) for name in names}

    def moved() -> list[str]:
        return [name for name in names if fingerprint(project, (name,)) != before[name]]

    project.write("backend/sub/c.py", "深い")
    project.write("uvxlock", "点は文字のまま")
    assert moved() == []
    project.write("backend/ab.py", "2 文字")
    assert moved() == ["one"]
    project.write("b.py", "最上位")
    assert moved() == ["one", "middle"]
    project.write("backend/z.py", "1 文字")
    assert moved() == ["one", "letter", "middle"]


# --- コミットの中身 ----------


def test_commits_count_only_their_files_inside_the_range(project):
    project.git.commit("c1")
    project.write("docs/guide.txt", "書類だけ")
    project.git.commit("c2")
    project.write("backend/a.py", "コード")
    project.git.commit("c3")
    of = {name: fingerprint(project, commits=[name]) for name in ("c1", "c2", "c3")}
    assert of["c1"] == of["c2"] != of["c3"]
    assert fingerprint(project) not in of.values()
    assert fingerprint(project, None, ["c1"]) != fingerprint(project, None, ["c2"])


def test_the_order_and_the_mode_of_commits_count(project):
    project.git.commit("c1")
    project.write("backend/a.py", "a", mode=0o755)
    project.git.commit("c2")
    first = fingerprint(project, commits=["c1", "c2"])
    assert first != fingerprint(project, commits=["c2", "c1"])
    assert fingerprint(project, commits=["c1"]) != fingerprint(project, commits=["c2"])


def test_a_commit_without_the_files_of_the_range_still_counts(project):
    project.remove("uv.lock")
    project.git.commit("before")
    project.write("uv.lock", "lock")
    assert fingerprint(project, commits=["before"])


# --- 分からないとき ----------


def test_unknown_reasons(project):
    assert unknown(project, ()) == "入力の範囲の名前がありません"
    assert unknown(project, ("ない",)) == f"{SETTINGS}: 入力の範囲「ない」がありません"
    assert unknown(project, commits=["ない"]) == "コミット「ない」がありません"
    project.git.broken = "ls-files"
    assert unknown(project) == "git ls-files が失敗しました"
    project.git.broken = "ls-tree"
    project.git.commit("c1")
    assert unknown(project, commits=["c1"]) == "git ls-tree が失敗しました"


def test_a_pattern_without_files_is_unknown(project):
    project.settings({"inputs": {"server": {"include": ["backend/**", "typo/**"]}}})
    assert unknown(project) == "入力の範囲「server」の typo/** に合うファイルがありません"


def test_a_pattern_that_only_matches_removed_files_is_unknown(project):
    project.git.commit("c1")
    project.remove("uv.lock")
    assert unknown(project) == "入力の範囲「server」の uv.lock に合うファイルがありません"


def test_a_range_that_excludes_everything_is_unknown(project):
    project.settings({"inputs": {"server": {"include": ["docs/**"], "exclude": ["**/*.txt"]}}})
    assert unknown(project) == "入力の範囲「server」は、exclude で除くとファイルが残りません"


@pytest.mark.parametrize("kind", ["nested", "submodules"])
def test_another_repository_inside_the_range_is_unknown(project, kind):
    project.write("backend/other/file.py")
    setattr(project.git, kind, ("backend/other",))
    reason = "入力の範囲の中に、別の git のリポジトリがあります: backend/other"
    assert unknown(project) == reason
    assert unknown(project, None) == reason
    # 範囲の外にあれば、関わらない
    assert fingerprint(project, ("docs",))


@pytest.mark.parametrize(
    ("range_", "reached"),
    [
        ({"include": ["**/*.py"]}, True),
        ({"include": ["lib/other/x.py", "uv.lock"]}, True),
        ({"include": ["l*/x.py"]}, True),
        ({"include": ["library/**", "uv.lock"]}, False),
        ({"include": ["**/*.py"], "exclude": ["lib/**"]}, False),
        ({"include": ["**/*.py"], "exclude": ["lib/*"]}, True),
    ],
)
def test_a_pattern_may_reach_into_another_repository(project, range_, reached):
    project.write("library/lib/other/x.py")
    project.write("lib/other/x.py")
    project.write("lib/x.py")
    project.git.nested = ("lib/other",)
    project.write("lx/x.py")
    project.settings({"inputs": {"r": {**range_, "include": [*range_["include"]]}}})
    found = opened(project).fingerprint(["r"])
    text = "入力の範囲の中に、別の git のリポジトリがあります: lib/other"
    assert (found == Unknown(text)) is reached


def test_a_submodule_of_a_commit_inside_the_range_is_unknown(project):
    project.git.submodules = ("backend/other", "elsewhere")
    project.git.commit("c1")
    project.git.submodules = ()
    assert fingerprint(project, ("docs",), ["c1"])
    assert unknown(project, commits=["c1"]) == (
        "入力の範囲の中に、別の git のリポジトリがあります: backend/other"
    )


def test_an_unreadable_file_is_unknown(project):
    files.chmod(project.root / "backend/a.py", 0o000)
    assert unknown(project) == "backend/a.py を読めません(PermissionError)"


# --- 設定の誤り ----------

CHECK = {"command": ["tool"]}


def in_check(**keys):
    return {"checks": {"c": {**CHECK, **keys}}}


LIST = "文字の並び(`[a, b]`)で、1 つ以上書いてください"
MAP = "「キー: 値」の並びで書いてください"


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ({"version": 2}, "version は、1 を書いてください"),
        ({"version": True}, "version は、1 を書いてください"),
        ("inputs: {}", "version がありません"),
        ({"input": {}}, "知らないキーがあります: input"),
        ({"inputs": None}, f"inputs は、{MAP}"),
        ({"inputs": ["a"]}, f"inputs は、{MAP}"),
        ({"inputs": {"a": None}}, f"inputs.a は、{MAP}"),
        ({"inputs": {"a": {}}}, "inputs.a.include がありません"),
        ({"inputs": {"a": {"include": []}}}, f"inputs.a.include は、{LIST}"),
        ({"inputs": {"a": {"include": None}}}, f"inputs.a.include は、{LIST}"),
        ({"inputs": {"a": {"include": "x"}}}, f"inputs.a.include は、{LIST}"),
        ({"inputs": {"a": {"include": ["x", ""]}}}, f"inputs.a.include は、{LIST}"),
        ({"inputs": {"a": {"include": ["x", 1]}}}, f"inputs.a.include は、{LIST}"),
        ({"inputs": {"a": {"include": ["x"], "exclude": []}}}, f"inputs.a.exclude は、{LIST}"),
        (
            {"inputs": {"a": {"include": ["x"], "only": 1}}},
            "inputs.a に、知らないキーがあります: only",
        ),
        ({"inputs": {"": {"include": ["x"]}}}, "inputs に、空の名前があります"),
        ({"checks": None}, f"checks は、{MAP}"),
        ({"checks": {"c": {}}}, "checks.c.command がありません"),
        (in_check(command=[]), f"checks.c.command は、{LIST}"),
        (in_check(inputs=[]), f"checks.c.inputs は、{LIST}"),
        (in_check(inputs=["ない"]), "checks.c.inputs の範囲「ない」が、inputs にありません"),
        (in_check(inputs=["a", "a"]), "checks.c.inputs に、同じ名前があります: a"),
        (in_check(alway=True), "checks.c に、知らないキーがあります: alway"),
        (in_check(always="yes"), "checks.c.always は、true か false で書いてください"),
        (in_check(always=None), "checks.c.always は、true か false で書いてください"),
        (in_check(cwd=""), "checks.c.cwd は、文字で書いてください"),
        (in_check(cwd=1), "checks.c.cwd は、文字で書いてください"),
        (in_check(env=["A"]), "checks.c.env は、「名前: 文字」の並びで書いてください"),
        (in_check(env={"A": 1}), "checks.c.env は、「名前: 文字」の並びで書いてください"),
        (in_check(versions=[]), "checks.c.versions は、コマンドの並び(`[[a, b]]`)で書いてください"),
        (
            in_check(versions="a"),
            "checks.c.versions は、コマンドの並び(`[[a, b]]`)で書いてください",
        ),
        (in_check(versions=["a"]), f"checks.c.versions は、{LIST}"),
        (
            in_check(commits=["base"]),
            "checks.c.commits は、`--名前` か `--名前=既定` で書いてください: base",
        ),
        (
            in_check(commits=["--a="]),
            "checks.c.commits は、`--名前` か `--名前=既定` で書いてください: --a=",
        ),
        (in_check(makes=[]), f"checks.c.makes は、{LIST}"),
        (in_check(verdicts=[]), "checks.c.verdicts は、0 から 255 の整数の並びで書いてください"),
        (in_check(verdicts=0), "checks.c.verdicts は、0 から 255 の整数の並びで書いてください"),
        (in_check(verdicts=[256]), "checks.c.verdicts は、0 から 255 の整数の並びで書いてください"),
        (in_check(verdicts=[-1]), "checks.c.verdicts は、0 から 255 の整数の並びで書いてください"),
        (
            in_check(verdicts=[True]),
            "checks.c.verdicts は、0 から 255 の整数の並びで書いてください",
        ),
        (in_check(no_verdict=["("]), "checks.c.no_verdict の正規表現が誤っています: ("),
        (in_check(no_verdict=[]), f"checks.c.no_verdict は、{LIST}"),
    ],
)
def test_a_mistake_in_the_settings_is_unknown(project, data, reason):
    project.settings(data)
    assert unknown(project) == f"{SETTINGS}: {reason}"


def test_every_key_of_the_settings_is_accepted(project):
    keys = {
        "cwd": "backend",
        "env": {"MODE": "test"},
        "inputs": ["server", "docs"],
        "versions": [["uv", "--version"]],
        "commits": ["--base", "--head=HEAD", "-b"],
        "makes": ["dist"],
        "verdicts": [0, 255],
        "no_verdict": ["^ERROR"],
        "always": False,
    }
    project.settings({**RANGES, **in_check(**keys)})
    assert fingerprint(project)


def test_unreadable_settings_are_unknown(project):
    project.settings("version: [")
    assert unknown(project).startswith(f"{SETTINGS}: YAML として読めません: ")
    project.settings("version: 1\nversion: 1\n")
    assert unknown(project).startswith(f"{SETTINGS}: YAML として読めません: ")
    files.write_atomic(project.root / SETTINGS, b"\xff")
    assert unknown(project) == f"{SETTINGS}: 読めません(UnicodeDecodeError)"
    project.remove(SETTINGS)
    files.make_dir(project.root / SETTINGS)
    assert unknown(project) == f"{SETTINGS}: 読めません(IsADirectoryError)"


def test_without_the_settings_every_file_can_be_counted(project):
    project.remove(SETTINGS)
    assert fingerprint(project, None)
    assert unknown(project) == f"{SETTINGS}: 入力の範囲「server」がありません"


def test_without_the_yaml_package_the_reason_is_unknown(project, monkeypatch):
    from kiro_spec import yaml_packages

    def refuse(*args, **options):
        raise yaml_packages.PackagesUnavailable("だめ")

    monkeypatch.setattr(yaml_packages, "ensure", refuse)
    with without_ruamel():
        assert "YAML のパッケージ" in unknown(project)
