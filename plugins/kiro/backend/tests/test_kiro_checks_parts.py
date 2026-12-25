"""kiro-check と quality-check-speed が使う共有の部品(`checks.parts.open_parts`)。

入力の中身のハッシュが、設定の範囲のとおりに変わること・変わらないことと、記録の置き場。
git は偽物(checks_project.FakeGit)で、ファイルはメモリの中にある。
"""

import json
import os
import subprocess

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


def test_only_the_owner_can_make_a_file_executable(project):
    before = fingerprint(project)
    project.write("backend/a.py", "a", mode=0o645)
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


def test_a_name_with_a_tab_counts_in_a_commit(project):
    project.write("backend/a\tb.py", "1")
    project.git.commit("c1")
    project.write("backend/a\tb.py", "2")
    project.git.commit("c2")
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
        ({"include": ["**/*.py"], "exclude": ["library/**"]}, True),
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


def test_an_unreadable_folder_is_unknown(project):
    project.git.commit("c1")
    files.chmod(project.root / "backend/sub", 0o000)
    assert unknown(project) == "backend/sub/b.py を読めません(PermissionError)"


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
        (in_check(commits=[]), f"checks.c.commits は、{LIST}"),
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
    assert unknown(project, None) == f"{SETTINGS}: {reason}"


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
    files.make_symlink(project.root / SETTINGS, "ない")
    assert unknown(project) == f"{SETTINGS}: 読めません(FileNotFoundError)"
    project.remove(SETTINGS)
    files.make_dir(project.root / SETTINGS)
    assert unknown(project) == f"{SETTINGS}: 読めません(IsADirectoryError)"


def test_without_the_settings_every_file_can_be_counted(project):
    project.remove(SETTINGS)
    assert fingerprint(project, None)
    assert unknown(project) == f"{SETTINGS}: 入力の範囲「server」がありません"


def test_without_the_yaml_package_the_reason_is_unknown(project, monkeypatch):
    # uv を起動できないので、インストールは失敗する
    asked = []

    def offline(command, **options):
        asked.append(command[0])
        raise FileNotFoundError(2, "No such file or directory", command[0])

    monkeypatch.setattr(subprocess, "Popen", offline)
    with without_ruamel():
        assert unknown(project).startswith(f"{SETTINGS}: YAML のパッケージ")
    assert asked == ["uv"]


# --- 記録の置き場 ----------


def stored(project: Project) -> list:
    """置き場にあるファイル。"""
    return [path for path in files.walk(project.common) if files.is_file(path)]


def record_file(project: Project):
    """1 つだけある記録のファイル。"""
    paths = stored(project)
    assert len(paths) == 1
    return paths[0]


def test_the_key_depends_on_every_value_but_not_on_their_order(project):
    parts = opened(project)
    key = parts.key({"command": ["a", "b"], "tools": None})
    assert key == parts.key({"tools": None, "command": ["a", "b"]})
    assert key != parts.key({"command": ["a b"], "tools": None})
    assert key != parts.key({"command": ["a", "b"]})


def test_saved_values_come_back_oldest_first(project):
    parts = opened(project)
    key, other = parts.key({"n": 1}), parts.key({"n": 2})
    assert parts.load("measures", key) == []
    for number in range(3):
        assert parts.save("measures", key, {"n": number, "文": ["あ"]}) is None
    assert parts.save("measures", other, {"n": 9}) is None
    assert parts.load("measures", key) == [{"n": n, "文": ["あ"]} for n in range(3)]
    assert opened(project).load("measures", other) == [{"n": 9}]


def test_the_order_holds_when_the_clock_goes_back(project):
    times = iter([500, 100, 100])
    parts = open_parts(project.root, project.git, lambda: next(times))
    assert isinstance(parts, Parts)
    key = parts.key({})
    for number in range(3):
        parts.save("measures", key, {"n": number})
    assert [data["n"] for data in parts.load("measures", key)] == [0, 1, 2]
    names = [path.name.partition("-")[0] for path in stored(project)]
    assert names == [f"{500 + n:020}" for n in range(3)]


def test_areas_do_not_mix(project):
    parts = opened(project)
    key = parts.key({})
    parts.save("measures", key, {"n": 1})
    assert parts.load("checks", key) == []
    parts.save("checks", key, {"n": 2})
    assert parts.load("measures", key) == [{"n": 1}]


@pytest.mark.parametrize("area", ["", "Checks", "a/b", "..", "a1"])
def test_a_bad_area_is_a_mistake_of_the_caller(project, area):
    parts = opened(project)
    with pytest.raises(ValueError, match="area"):
        parts.load(area, parts.key({}))
    with pytest.raises(ValueError, match="area"):
        parts.save(area, parts.key({}), {})


@pytest.mark.parametrize("key", ["", "..", "a" * 63, "g" * 64])
def test_a_bad_key_is_a_mistake_of_the_caller(project, key):
    with pytest.raises(ValueError, match="key"):
        opened(project).load("checks", key)


def test_records_are_only_for_the_owner(project):
    parts = opened(project)
    parts.save("checks", parts.key({}), {"n": 1})
    path = record_file(project)
    folder = project.common / "kiro/records/areas/checks" / parts.key({})
    assert path.parent == folder
    assert files.stat(path).mode == 0o600


def rewrite(project: Project, change) -> None:
    path = record_file(project)
    record = json.loads(files.read_text(path))
    files.write_text_atomic(path, change(record))


def edited(**keys):
    return lambda record: json.dumps({**record, **keys})


def without(name):
    return lambda record: json.dumps({k: v for k, v in record.items() if k != name})


@pytest.mark.parametrize(
    "change",
    [
        lambda record: json.dumps(record)[:-1],
        lambda record: "",
        lambda record: "[]",
        lambda record: "[" * 100_000,
        edited(version=2),
        edited(version=True),
        edited(area="measures"),
        edited(key="0" * 64),
        edited(digest="0"),
        edited(data={"n": 2}),
        without("version"),
        without("area"),
        without("key"),
        without("digest"),
        without("data"),
    ],
)
def test_broken_records_do_not_come_back(project, change):
    parts = opened(project)
    key = parts.key({})
    parts.save("checks", key, {"n": 1})
    rewrite(project, change)
    assert parts.load("checks", key) == []
    parts.save("checks", key, {"n": 3})
    assert parts.load("checks", key) == [{"n": 3}]


def test_data_that_is_not_a_mapping_does_not_come_back(project):
    parts = opened(project)
    key = parts.key({})
    parts.save("checks", key, [1])
    assert parts.load("checks", key) == []


def test_an_unchanged_copy_still_comes_back(project):
    parts = opened(project)
    key = parts.key({})
    parts.save("checks", key, {"n": 1})
    rewrite(project, edited())
    assert parts.load("checks", key) == [{"n": 1}]


def test_other_files_in_the_folder_are_not_records(project):
    parts = opened(project)
    key = parts.key({})
    parts.save("checks", key, {"n": 1})
    path = record_file(project)
    files.copy_file(path, path.with_name(f".{path.name}.0.tmp"))
    files.make_dir(path.with_name("0.json"))
    assert parts.load("checks", key) == [{"n": 1}]


def test_text_that_is_not_utf8_comes_back(project):
    parts = opened(project)
    data = {"command": [os.fsdecode(b"\xff")]}
    key = parts.key(data)
    assert parts.save("checks", key, data) is None
    assert parts.load("checks", key) == [data]


def test_a_place_that_cannot_be_written_gives_the_reason(project):
    files.chmod(project.common, 0o500)
    parts = opened(project)
    key = parts.key({})
    assert parts.save("checks", key, {}) == Unknown("記録を保存できません(PermissionError)")
    assert parts.load("checks", key) == []
