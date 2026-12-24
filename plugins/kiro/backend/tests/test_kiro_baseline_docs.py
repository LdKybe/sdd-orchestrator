"""baseline_docs.py の単体テスト。

正の書類の実物はまだ無いので、spec-baseline の Data Models の形をまねた偽の置き場を一時の
プロジェクトに書いて試す(spec-baseline-screen の Testing Strategy)。
"""

import json
from pathlib import Path

import pytest
from kiro_spec import baseline_docs, files


def put(base: Path, relative: str, text: str = "本文\n") -> Path:
    target = base / relative
    files.make_dir(target.parent)
    files.write_text_atomic(target, text)
    return target


def touch(target: Path, mtime: int) -> None:
    files.set_mtime(target, mtime * 1_000_000_000)


def snapshot(base: Path) -> dict[str, tuple[float, bytes]]:
    return {
        path.relative_to(base).as_posix(): (
            files.stat(path, follow=False).mtime,
            files.read_bytes(path),
        )
        for path in sorted(files.walk(base))
        if files.is_file(path)
    }


def feature(
    base: Path,
    name: str,
    *,
    title: str | None = "題",
    requirements: bool = True,
    changes: list | None = None,
) -> None:
    folder = f".kiro/baseline/{name}"
    if requirements:
        put(base, f"{folder}/requirements.md", f"# {name} の要件\n\n## R-1: 一\n")
    if title is not None:
        put(base, f"{folder}/design.md", f"# {title}\n\n## 概要\n")
    if changes is not None:
        put(base, f"{folder}/baseline.json", json.dumps({"feature": name, "changes": changes}))


# --- 一覧の読み出し(1.1) ---


def test_list_features_returns_features_in_name_order_with_title(mem_dir):
    feature(mem_dir, "web-chat", title="Web チャット")
    feature(mem_dir, "agent-roles", title="エージェントの役割")
    features = baseline_docs.list_features(mem_dir)
    assert [(f["name"], f["title"]) for f in features] == [
        ("agent-roles", "エージェントの役割"),
        ("web-chat", "Web チャット"),
    ]


def test_list_features_updated_at_is_latest_of_the_three_files(mem_dir):
    feature(mem_dir, "a", changes=[])
    touch(mem_dir / ".kiro/baseline/a/requirements.md", 1_000_000_000)
    touch(mem_dir / ".kiro/baseline/a/design.md", 1_500_000_000)
    touch(mem_dir / ".kiro/baseline/a/baseline.json", 2_000_000_000)
    [only] = baseline_docs.list_features(mem_dir)
    assert only["updated_at"] == 2_000_000_000.0


def test_list_features_title_is_none_without_design(mem_dir):
    feature(mem_dir, "a", title=None)
    assert baseline_docs.list_features(mem_dir) == [
        {
            "name": "a",
            "title": None,
            "updated_at": files.stat(mem_dir / ".kiro/baseline/a/requirements.md").mtime,
        }
    ]


@pytest.mark.parametrize(
    "first_line",
    ["題だけ", "## 題", "#題", ""],
    ids=["no-hash", "level-2", "no-space", "empty"],
)
def test_list_features_title_is_none_when_first_line_is_not_a_title(mem_dir, first_line):
    put(mem_dir, ".kiro/baseline/a/design.md", f"{first_line}\n\n本文\n")
    [only] = baseline_docs.list_features(mem_dir)
    assert only["title"] is None


def test_list_features_skips_features_without_readable_documents(mem_dir):
    feature(mem_dir, "ok")
    # baseline.json だけ・別の名前のファイルだけ・読めない書類だけの機能は出さない
    put(mem_dir, ".kiro/baseline/json-only/baseline.json", "{}")
    put(mem_dir, ".kiro/baseline/notes-only/notes.md")
    put(mem_dir, ".kiro/baseline/broken/requirements.md")
    files.write_atomic(mem_dir / ".kiro/baseline/broken/requirements.md", b"\xff\xfe")
    files.make_dir(mem_dir / ".kiro/baseline/empty")
    assert [f["name"] for f in baseline_docs.list_features(mem_dir)] == ["ok"]


def test_list_features_skips_folders_with_wrong_names(mem_dir):
    feature(mem_dir, "ok")
    feature(mem_dir, "Upper")
    feature(mem_dir, "-dash")
    feature(mem_dir, "with.dot")
    put(mem_dir, ".kiro/baseline/file.md")
    assert [f["name"] for f in baseline_docs.list_features(mem_dir)] == ["ok"]


def test_list_features_without_location_is_empty(mem_dir):
    assert baseline_docs.list_features(mem_dir) == []


def test_list_features_when_location_is_a_file_is_empty(mem_dir):
    put(mem_dir, ".kiro/baseline", "ファイル\n")
    assert baseline_docs.list_features(mem_dir) == []


def test_list_features_skips_feature_linked_outside(mem_dir):
    workspace = mem_dir / "work"
    feature(mem_dir / "outside", "a")
    files.make_dir(workspace / ".kiro/baseline")
    files.make_symlink(workspace / ".kiro/baseline/a", mem_dir / "outside/.kiro/baseline/a")
    assert baseline_docs.list_features(workspace) == []


# --- 機能の詳細(2.1、2.2、3.1) ---


def test_get_feature_returns_documents_in_order_and_title(mem_dir):
    feature(mem_dir, "agent-roles", title="エージェントの役割", changes=[])
    detail = baseline_docs.get_feature(mem_dir, "agent-roles")
    assert detail["name"] == "agent-roles"
    assert detail["title"] == "エージェントの役割"
    assert detail["documents"] == ["requirements.md", "design.md"]
    assert detail["changes"] == []


def test_get_feature_lists_only_readable_documents(mem_dir):
    feature(mem_dir, "a", requirements=False)
    assert baseline_docs.get_feature(mem_dir, "a")["documents"] == ["design.md"]


@pytest.mark.parametrize("name", ["missing", "json-only", "..", "A", "", "a/b", "../x"])
def test_get_feature_fails_without_readable_documents_or_with_wrong_name(mem_dir, name):
    put(mem_dir, ".kiro/baseline/json-only/baseline.json", "{}")
    put(mem_dir, ".kiro/baseline/a/b/requirements.md")
    with pytest.raises((ValueError, OSError)):
        baseline_docs.get_feature(mem_dir, name)


def test_get_feature_says_why_it_failed(mem_dir):
    with pytest.raises(ValueError, match=r"\Anot a feature name\Z"):
        baseline_docs.get_feature(mem_dir, "../x")
    with pytest.raises(FileNotFoundError, match=r"\Amissing\Z"):
        baseline_docs.get_feature(mem_dir, "missing")


# --- 変えたスペック(3.1) ---


def test_get_feature_returns_changes_newest_first(mem_dir):
    feature(
        mem_dir,
        "a",
        changes=[
            {"revision": 1, "spec": "first", "seeded_from": ["old-one", "old-two"], "added": [1]},
            {"revision": 3, "spec": "third", "seeded_from": [], "added": []},
            {"revision": 2, "spec": "second", "seeded_from": [], "replaced": [1]},
        ],
    )
    assert baseline_docs.get_feature(mem_dir, "a")["changes"] == [
        {"revision": 3, "spec": "third", "seeded_from": []},
        {"revision": 2, "spec": "second", "seeded_from": []},
        {"revision": 1, "spec": "first", "seeded_from": ["old-one", "old-two"]},
    ]


def test_get_feature_drops_values_of_wrong_shape(mem_dir):
    feature(
        mem_dir,
        "a",
        changes=[
            {"revision": 1, "spec": "ok", "seeded_from": ["good", "Bad", "../x", 3, None]},
            {"revision": 2, "spec": "Bad"},
            {"revision": 3, "spec": "../etc"},
            {"revision": 4, "spec": 7},
            {"revision": "5", "spec": "string-revision"},
            {"revision": True, "spec": "bool-revision"},
            {"spec": "no-revision"},
            {"revision": 6},
            "not-a-dict",
            {"revision": 7, "spec": "no-seeds"},
            {"revision": 8, "spec": "seeds-not-list", "seeded_from": "old"},
        ],
    )
    assert baseline_docs.get_feature(mem_dir, "a")["changes"] == [
        {"revision": 8, "spec": "seeds-not-list", "seeded_from": []},
        {"revision": 7, "spec": "no-seeds", "seeded_from": []},
        {"revision": 1, "spec": "ok", "seeded_from": ["good"]},
    ]


@pytest.mark.parametrize(
    "text",
    ["{壊れた", "[]", '"文字"', '{"changes": "x"}', '{"changes": {}}', "{}"],
    ids=[
        "unclosed",
        "list",
        "string",
        "changes-string",
        "changes-mapping",
        "no-changes",
    ],
)
def test_get_feature_with_broken_baseline_json_has_no_changes_but_documents(mem_dir, text):
    feature(mem_dir, "a")
    put(mem_dir, ".kiro/baseline/a/baseline.json", text)
    detail = baseline_docs.get_feature(mem_dir, "a")
    assert detail["changes"] == []
    assert detail["documents"] == ["requirements.md", "design.md"]


def test_get_feature_ignores_non_utf8_baseline_json(mem_dir):
    feature(mem_dir, "a")
    files.write_atomic(mem_dir / ".kiro/baseline/a/baseline.json", b"\xff\xfe")
    assert baseline_docs.get_feature(mem_dir, "a")["changes"] == []


def test_get_feature_ignores_baseline_json_linked_to_other_file(mem_dir):
    feature(mem_dir, "a")
    put(mem_dir, "secret.json", json.dumps({"changes": [{"revision": 1, "spec": "leak"}]}))
    files.make_symlink(mem_dir / ".kiro/baseline/a/baseline.json", mem_dir / "secret.json")
    assert baseline_docs.get_feature(mem_dir, "a")["changes"] == []


# --- 書類の本文(2.1、2.2、4.3) ---


@pytest.mark.parametrize("name", ["requirements.md", "design.md"])
def test_read_document_returns_text(mem_dir, name):
    feature(mem_dir, "a", title="題")
    text = files.read_text(mem_dir / f".kiro/baseline/a/{name}")
    assert baseline_docs.read_document(mem_dir, "a", name) == {"name": name, "text": text}


@pytest.mark.parametrize(
    "name",
    ["baseline.json", "notes.md", "tasks.md", "../../steering/tech.md", "sub/design.md", ""],
)
def test_read_document_rejects_other_names(mem_dir, name):
    feature(mem_dir, "a", changes=[])
    put(mem_dir, ".kiro/baseline/a/notes.md")
    put(mem_dir, ".kiro/baseline/a/tasks.md")
    put(mem_dir, ".kiro/baseline/a/sub/design.md")
    put(mem_dir, ".kiro/steering/tech.md")
    with pytest.raises(ValueError, match=r"\Anot a readable path\Z"):
        baseline_docs.read_document(mem_dir, "a", name)


@pytest.mark.parametrize("feature_name", ["..", "A", "a/b", "../specs/x"])
def test_read_document_rejects_wrong_feature_names(mem_dir, feature_name):
    put(mem_dir, ".kiro/specs/x/design.md")
    with pytest.raises(ValueError, match=r"\Anot a readable path\Z"):
        baseline_docs.read_document(mem_dir, feature_name, "design.md")


def test_read_document_missing_is_not_found(mem_dir):
    feature(mem_dir, "a", title=None)
    with pytest.raises(FileNotFoundError):
        baseline_docs.read_document(mem_dir, "a", "design.md")


# --- 範囲と外(4.4) ---


@pytest.mark.parametrize("inner", [".env", ".kiro/steering/tech.md", ".kiro/baseline/a/notes.md"])
def test_read_document_rejects_symlink_to_other_file_inside(mem_dir, inner):
    put(mem_dir, inner, "秘密\n")
    link = mem_dir / ".kiro/baseline/a/design.md"
    files.make_dir(link.parent)
    files.make_symlink(link, mem_dir / inner)
    with pytest.raises(ValueError):
        baseline_docs.read_document(mem_dir, "a", "design.md")


def test_read_document_rejects_symlink_pointing_outside(mem_dir):
    workspace = mem_dir / "work"
    outside = put(mem_dir, "outside/.kiro/baseline/a/design.md", "外\n")
    link = workspace / ".kiro/baseline/a/design.md"
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    with pytest.raises(ValueError):
        baseline_docs.read_document(workspace, "a", "design.md")


def test_get_feature_does_not_list_symlink_to_other_file(mem_dir):
    put(mem_dir, ".env", "秘密\n")
    feature(mem_dir, "a", title=None)
    files.make_symlink(mem_dir / ".kiro/baseline/a/design.md", mem_dir / ".env")
    assert baseline_docs.get_feature(mem_dir, "a")["documents"] == ["requirements.md"]


# --- 読むだけ(4.2) ---


def test_reading_does_not_change_files(mem_dir):
    feature(mem_dir, "a", changes=[{"revision": 1, "spec": "s", "seeded_from": []}])
    before = snapshot(mem_dir)
    baseline_docs.list_features(mem_dir)
    baseline_docs.get_feature(mem_dir, "a")
    baseline_docs.read_document(mem_dir, "a", "requirements.md")
    assert snapshot(mem_dir) == before
