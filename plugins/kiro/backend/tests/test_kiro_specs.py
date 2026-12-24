"""specs.py の単体テスト。

パスの検証、書類・steering の読み出し、スペックの一覧と進み具合、書いたパス → スペック名。
"""

import json
from pathlib import Path

import pytest
from kiro_spec import files, specs


def put(base: Path, relative: str, text: str = "本文\n") -> Path:
    target = base / relative
    files.make_dir(target.parent)
    files.write_text_atomic(target, text)
    return target


# --- resolve(読んでよいパスの検証) ---


@pytest.mark.parametrize(
    "relative",
    [
        ".kiro/specs/sample-feature/design.md",
        ".kiro/specs/sample-feature/spec.json",
        ".kiro/steering/tech.md",
    ],
)
def test_resolve_accepts_the_three_shapes(mem_dir, relative):
    target = put(mem_dir, relative)
    assert specs.resolve(mem_dir, relative) == files.resolve(target)


@pytest.mark.parametrize(
    "relative",
    [
        "README.md",
        ".env",
        ".kiro/specs/a/sub/x.md",
        ".kiro/specs/a/notes.txt",
        ".kiro/specs/A/design.md",
        ".kiro/specs/-a/design.md",
        ".kiro/specs/a/.hidden.md",
        ".kiro/specs/a/other.json",
        ".kiro/steering/sub/x.md",
        ".kiro/steering/spec.json",
        ".kiro/specs/../steering/tech.md",
        ".kiro/specs/a/../b/design.md",
        "../work/.kiro/steering/tech.md",
        "",
    ],
)
def test_resolve_rejects_wrong_shape(mem_dir, relative):
    workspace = mem_dir / "work"
    for path in (
        "README.md",
        ".env",
        ".kiro/specs/a/sub/x.md",
        ".kiro/specs/a/notes.txt",
        ".kiro/specs/A/design.md",
        ".kiro/specs/-a/design.md",
        ".kiro/specs/a/.hidden.md",
        ".kiro/specs/a/other.json",
        ".kiro/specs/b/design.md",
        ".kiro/steering/sub/x.md",
        ".kiro/steering/spec.json",
        ".kiro/steering/tech.md",
    ):
        put(workspace, path)
    with pytest.raises(ValueError):
        specs.resolve(workspace, relative)


def test_resolve_rejects_absolute_path(mem_dir):
    target = put(mem_dir, ".kiro/steering/tech.md")
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, str(target))


def test_resolve_rejects_symlink_pointing_outside(mem_dir):
    workspace = mem_dir / "work"
    outside = put(mem_dir, "outside/.kiro/steering/tech.md", "外\n")
    link = workspace / ".kiro/steering/tech.md"
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    with pytest.raises(ValueError):
        specs.resolve(workspace, ".kiro/steering/tech.md")


def test_resolve_rejects_symlinked_directory_pointing_outside(mem_dir):
    workspace = mem_dir / "work"
    put(mem_dir, "outside/a/design.md", "外\n")
    files.make_dir(workspace / ".kiro/specs")
    files.make_symlink(workspace / ".kiro/specs/a", mem_dir / "outside/a")
    with pytest.raises(ValueError):
        specs.resolve(workspace, ".kiro/specs/a/design.md")


@pytest.mark.parametrize("inner", [".env", "README.md", ".kiro/specs/a/sub/x.md"])
def test_resolve_rejects_symlink_to_other_file_inside(mem_dir, inner):
    put(mem_dir, inner, "秘密\n")
    link = mem_dir / ".kiro/steering/tech.md"
    files.make_dir(link.parent)
    files.make_symlink(link, mem_dir / inner)
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, ".kiro/steering/tech.md")


def test_resolve_rejects_symlink_to_other_kind_of_shape(mem_dir):
    # spec.json の形の名前で、steering の Markdown を指すリンク。種類が違うので断る。
    put(mem_dir, ".kiro/steering/tech.md")
    link = mem_dir / ".kiro/specs/a/spec.json"
    files.make_dir(link.parent)
    files.make_symlink(link, mem_dir / ".kiro/steering/tech.md")
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, ".kiro/specs/a/spec.json")


def test_resolve_rejects_directory(mem_dir):
    files.make_dir(mem_dir / ".kiro/specs/a/design.md")
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, ".kiro/specs/a/design.md")


def test_resolve_rejects_missing_file(mem_dir):
    with pytest.raises(FileNotFoundError):
        specs.resolve(mem_dir, ".kiro/specs/a/design.md")


# --- read_document ---


def test_read_document_returns_name_and_text(mem_dir):
    put(mem_dir, ".kiro/specs/sample-feature/design.md", "# 設計\n\n本文\n")
    assert specs.read_document(mem_dir, "sample-feature", "design.md") == {
        "name": "design.md",
        "text": "# 設計\n\n本文\n",
    }


@pytest.mark.parametrize(
    ("spec", "name"),
    [
        ("..", "design.md"),
        ("a/..", "design.md"),
        ("a", "../../README.md"),
        ("a", "sub/x.md"),
        ("a", "/etc/passwd"),
        ("a", "notes.txt"),
        ("a", "spec.json"),
        ("A", "design.md"),
        ("", "design.md"),
        ("a", ""),
        # QA の記録を表す名前は本文を持たない。一覧のファイルのほかの QA のファイルも書類ではない
        ("a", "qa"),
        ("a", "qa/"),
        ("a", "qa/interview.yaml"),
        ("a", "qa/Q-01.yaml"),
        ("a", "qa/../qa/index.yaml"),
        ("a", "./qa/index.yaml"),
        ("a", "sub/index.yaml"),
        ("a", "index.yaml"),
    ],
)
def test_read_document_rejects_names_out_of_shape(mem_dir, spec, name):
    put(mem_dir, "README.md")
    put(mem_dir, ".kiro/specs/a/notes.txt")
    put(mem_dir, ".kiro/specs/a/spec.json", "{}")
    put(mem_dir, ".kiro/specs/a/sub/x.md")
    put(mem_dir, ".kiro/specs/a/sub/index.yaml")
    put(mem_dir, ".kiro/specs/a/index.yaml")
    put(mem_dir, ".kiro/specs/a/qa/interview.yaml")
    put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml")
    put(mem_dir, ".kiro/specs/a/qa/index.yaml")
    with pytest.raises(ValueError):
        specs.read_document(mem_dir, spec, name)


def test_read_document_returns_qa_index_text(mem_dir):
    put(mem_dir, ".kiro/specs/a/qa/index.yaml", "questions: []\n")
    assert specs.read_document(mem_dir, "a", "qa/index.yaml") == {
        "name": "qa/index.yaml",
        "text": "questions: []\n",
    }


def test_read_document_qa_index_missing_raises_os_error(mem_dir):
    put(mem_dir, ".kiro/specs/a/qa/interview.yaml")
    with pytest.raises(OSError):
        specs.read_document(mem_dir, "a", "qa/index.yaml")


def test_read_document_rejects_qa_folder_symlinked_outside(mem_dir):
    workspace = mem_dir / "work"
    put(mem_dir, "outside/index.yaml", "外\n")
    files.make_dir(workspace / ".kiro/specs/a")
    files.make_symlink(workspace / ".kiro/specs/a/qa", mem_dir / "outside")
    with pytest.raises((ValueError, OSError)):
        specs.read_document(workspace, "a", "qa/index.yaml")


def test_read_document_rejects_qa_folder_symlinked_to_other_spec(mem_dir):
    put(mem_dir, ".kiro/specs/b/qa/index.yaml", "b の一覧\n")
    files.make_dir(mem_dir / ".kiro/specs/a")
    files.make_symlink(mem_dir / ".kiro/specs/a/qa", mem_dir / ".kiro/specs/b/qa")
    with pytest.raises((ValueError, OSError)):
        specs.read_document(mem_dir, "a", "qa/index.yaml")


def test_read_document_rejects_qa_index_symlink(mem_dir):
    put(mem_dir, ".kiro/specs/b/qa/index.yaml", "b の一覧\n")
    put(mem_dir, ".kiro/specs/a/qa/interview.yaml")
    files.make_symlink(
        mem_dir / ".kiro/specs/a/qa/index.yaml", mem_dir / ".kiro/specs/b/qa/index.yaml"
    )
    with pytest.raises((ValueError, OSError)):
        specs.read_document(mem_dir, "a", "qa/index.yaml")


def test_read_document_missing_raises_os_error(mem_dir):
    with pytest.raises(OSError):
        specs.read_document(mem_dir, "a", "design.md")


def test_read_document_rejects_non_utf8(mem_dir):
    target = mem_dir / ".kiro/specs/a/design.md"
    files.make_dir(target.parent)
    files.write_atomic(target, b"\xff\xfe\x00broken")
    with pytest.raises(ValueError):
        specs.read_document(mem_dir, "a", "design.md")


def test_read_document_reads_latest_content_each_time(mem_dir):
    target = put(mem_dir, ".kiro/specs/a/design.md", "古い\n")
    assert specs.read_document(mem_dir, "a", "design.md")["text"] == "古い\n"
    files.write_text_atomic(target, "新しい\n")
    assert specs.read_document(mem_dir, "a", "design.md")["text"] == "新しい\n"


def test_read_document_does_not_modify_file(mem_dir):
    target = put(mem_dir, ".kiro/specs/a/design.md", "本文\n")
    before = files.stat(target)
    specs.read_document(mem_dir, "a", "design.md")
    after = files.stat(target)
    assert (after.mtime_ns, after.size) == (before.mtime_ns, before.size)
    assert sorted(p.name for p in files.list_dir(target.parent)) == ["design.md"]


# --- read_steering ---


def test_read_steering_returns_name_and_text(mem_dir):
    put(mem_dir, ".kiro/steering/tech.md", "# 技術\n")
    assert specs.read_steering(mem_dir, "tech.md") == {"name": "tech.md", "text": "# 技術\n"}


@pytest.mark.parametrize("name", ["../../README.md", "sub/x.md", "/etc/passwd", "x.txt", ""])
def test_read_steering_rejects_names_out_of_shape(mem_dir, name):
    put(mem_dir, "README.md")
    put(mem_dir, ".kiro/steering/x.txt")
    put(mem_dir, ".kiro/steering/sub/x.md")
    with pytest.raises(ValueError):
        specs.read_steering(mem_dir, name)


def test_read_steering_rejects_symlink_pointing_outside(mem_dir):
    workspace = mem_dir / "work"
    outside = put(mem_dir, "secret.md", "外\n")
    link = workspace / ".kiro/steering/tech.md"
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    with pytest.raises(ValueError):
        specs.read_steering(workspace, "tech.md")


def test_read_steering_rejects_non_utf8(mem_dir):
    target = mem_dir / ".kiro/steering/tech.md"
    files.make_dir(target.parent)
    files.write_atomic(target, b"\x80\x81")
    with pytest.raises(ValueError):
        specs.read_steering(mem_dir, "tech.md")


def test_read_steering_reads_latest_content_each_time(mem_dir):
    target = put(mem_dir, ".kiro/steering/tech.md", "古い\n")
    assert specs.read_steering(mem_dir, "tech.md")["text"] == "古い\n"
    files.write_text_atomic(target, "新しい\n")
    assert specs.read_steering(mem_dir, "tech.md")["text"] == "新しい\n"


# --- list_steering ---


def test_list_steering_without_directory_is_empty(mem_dir):
    assert specs.list_steering(mem_dir) == []


def test_list_steering_sorted_by_name_with_mtime(mem_dir):
    for name, mtime in (("tech.md", 2_000_000_000), ("product.md", 1_000_000_000)):
        target = put(mem_dir, f".kiro/steering/{name}")
        files.set_mtime(target, mtime * 1_000_000_000)
    assert specs.list_steering(mem_dir) == [
        {"name": "product.md", "updated_at": 1_000_000_000.0},
        {"name": "tech.md", "updated_at": 2_000_000_000.0},
    ]


def test_list_steering_skips_entries_that_fail_validation(mem_dir):
    workspace = mem_dir / "work"
    put(workspace, ".kiro/steering/tech.md")
    put(workspace, ".kiro/steering/notes.txt")
    put(workspace, ".kiro/steering/.hidden.md")
    put(workspace, ".kiro/steering/sub/x.md")
    files.make_dir(workspace / ".kiro/steering/dir.md")
    files.write_atomic(workspace / ".kiro/steering/broken.md", b"\xff\xfe")
    put(workspace, ".env", "秘密\n")
    files.make_symlink(workspace / ".kiro/steering/env.md", workspace / ".env")
    outside = put(mem_dir, "outside.md", "外\n")
    files.make_symlink(workspace / ".kiro/steering/outside.md", outside)
    files.make_symlink(workspace / ".kiro/steering/dangling.md", workspace / "missing.md")
    assert [entry["name"] for entry in specs.list_steering(workspace)] == ["tech.md"]


def test_list_steering_when_location_is_a_file_is_empty(mem_dir):
    put(mem_dir, ".kiro/steering", "ディレクトリではない\n")
    assert specs.list_steering(mem_dir) == []


def test_list_steering_reflects_new_files_each_time(mem_dir):
    put(mem_dir, ".kiro/steering/tech.md")
    assert [entry["name"] for entry in specs.list_steering(mem_dir)] == ["tech.md"]
    put(mem_dir, ".kiro/steering/product.md")
    assert [entry["name"] for entry in specs.list_steering(mem_dir)] == [
        "product.md",
        "tech.md",
    ]


# --- list_specs / get_spec(スペックの一覧と進み具合) ---

APPROVED_SPEC_JSON = """{
  "phase": "tasks-generated",
  "approvals": {
    "requirements": {"generated": true, "approved": true},
    "design": {"generated": true, "approved": true},
    "tasks": {"generated": true, "approved": false}
  }
}"""


def touch(target: Path, mtime: int) -> None:
    files.set_mtime(target, mtime * 1_000_000_000)


def test_list_specs_without_directory_is_empty(mem_dir):
    assert specs.list_specs(mem_dir) == []


def test_list_specs_when_location_is_a_file_is_empty(mem_dir):
    put(mem_dir, ".kiro/specs", "ディレクトリではない\n")
    assert specs.list_specs(mem_dir) == []


def test_list_specs_returns_progress_of_each_spec(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/spec.json", APPROVED_SPEC_JSON), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/tasks.md", "- [x] 1. 一\n- [ ] 2. 二\n"), 1_500_000_000)
    assert specs.list_specs(mem_dir) == [
        {
            "name": "a",
            "phase": "tasks-generated",
            "approvals": {"requirements": True, "design": True, "tasks": False},
            "tasks": {"state": "counted", "done": 1, "total": 2},
            "updated_at": 1_500_000_000.0,
            "change_size": None,
            "split": False,
            "work": None,
        }
    ]


def test_list_specs_sorted_by_latest_update_first(mem_dir):
    touch(put(mem_dir, ".kiro/specs/old/brief.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/new/brief.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/new/design.md"), 3_000_000_000)
    touch(put(mem_dir, ".kiro/specs/middle/spec.json", "{}"), 2_000_000_000)
    result = specs.list_specs(mem_dir)
    assert [(spec["name"], spec["updated_at"]) for spec in result] == [
        ("new", 3_000_000_000.0),
        ("middle", 2_000_000_000.0),
        ("old", 1_000_000_000.0),
    ]


def test_list_specs_updated_at_ignores_files_that_fail_validation(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/design.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/notes.txt"), 3_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/sub/x.md"), 3_000_000_000)
    broken = mem_dir / ".kiro/specs/a/broken.md"
    files.write_atomic(broken, b"\xff\xfe")
    touch(broken, 3_000_000_000)
    assert specs.list_specs(mem_dir)[0]["updated_at"] == 1_000_000_000.0


def test_list_specs_skips_entries_that_fail_validation(mem_dir):
    workspace = mem_dir / "work"
    put(workspace, ".kiro/specs/good/brief.md")
    put(workspace, ".kiro/specs/Bad/brief.md")
    put(workspace, ".kiro/specs/-bad/brief.md")
    put(workspace, ".kiro/specs/notes.md")
    files.make_dir(workspace / ".kiro/specs/empty")
    put(workspace, ".kiro/specs/only-other/notes.txt")
    put(mem_dir, "outside/brief.md", "外\n")
    files.make_symlink(workspace / ".kiro/specs/linked", mem_dir / "outside")
    assert [spec["name"] for spec in specs.list_specs(workspace)] == ["good"]


@pytest.mark.parametrize(
    "spec_json",
    [
        None,
        "{ 壊れている",
        "[]",
        '{"phase": 1, "approvals": {}}',
        '{"phase": "design-generated"}',
        '{"phase": "design-generated", "approvals": {"requirements": {"approved": true}}}',
        """{"phase": "design-generated", "approvals": {
            "requirements": {"approved": "yes"},
            "design": {"approved": false},
            "tasks": {"approved": false}}}""",
    ],
    ids=[
        "missing",
        "unclosed",
        "list",
        "phase-number",
        "no-approvals",
        "no-design-and-tasks",
        "approved-not-boolean",
    ],
)
def test_list_specs_keeps_spec_without_readable_spec_json(mem_dir, spec_json):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    if spec_json is not None:
        put(mem_dir, ".kiro/specs/a/spec.json", spec_json)
    [spec] = specs.list_specs(mem_dir)
    assert (spec["name"], spec["phase"], spec["approvals"]) == ("a", None, None)


def test_list_specs_treats_non_utf8_spec_json_as_absent(mem_dir):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    files.write_atomic(mem_dir / ".kiro/specs/a/spec.json", b"\xff\xfe")
    [spec] = specs.list_specs(mem_dir)
    assert (spec["phase"], spec["approvals"]) == (None, None)


def test_list_specs_ignores_spec_json_symlink_to_other_file(mem_dir):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    put(mem_dir, "secret.json", APPROVED_SPEC_JSON)
    files.make_symlink(mem_dir / ".kiro/specs/a/spec.json", mem_dir / "secret.json")
    [spec] = specs.list_specs(mem_dir)
    assert (spec["phase"], spec["approvals"]) == (None, None)


def with_size(size: object) -> str:
    """APPROVED_SPEC_JSON に change_size の欄を足した spec.json の本文。"""
    data = json.loads(APPROVED_SPEC_JSON)
    data["change_size"] = size
    return json.dumps(data)


def sizes_of(mem_dir: Path) -> tuple[object, object]:
    """一覧と詳細の change_size。"""
    listed = specs.list_specs(mem_dir)[0]["change_size"]
    return listed, specs.get_spec(mem_dir, "a")["change_size"]


@pytest.mark.parametrize("size", ["small", "standard", "large"])
def test_change_size_known_value_is_returned_in_list_and_detail(mem_dir, size):
    put(mem_dir, ".kiro/specs/a/spec.json", with_size(size))
    assert sizes_of(mem_dir) == (size, size)


@pytest.mark.parametrize(
    "spec_json",
    [
        None,
        APPROVED_SPEC_JSON,
        with_size("medium"),
        with_size("Small"),
        with_size(" small"),
        with_size(1),
        with_size(None),
        with_size(["small"]),
        "{ 壊れている",
        '["small"]',
    ],
    ids=[
        "missing",
        "no-size",
        "size-medium",
        "size-upper-case",
        "size-leading-space",
        "size-number",
        "size-null",
        "size-list",
        "unclosed",
        "list",
    ],
)
def test_change_size_missing_unknown_or_unreadable_is_none(mem_dir, spec_json):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    if spec_json is not None:
        put(mem_dir, ".kiro/specs/a/spec.json", spec_json)
    assert sizes_of(mem_dir) == (None, None)


def test_change_size_of_non_utf8_spec_json_is_none(mem_dir):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    files.write_atomic(mem_dir / ".kiro/specs/a/spec.json", b"\xff\xfe")
    assert sizes_of(mem_dir) == (None, None)


def test_change_size_leaves_phase_and_approvals_as_they_are(mem_dir):
    # small のスペックの spec.json: 要件だけが承認済み。段階と承認は今の読み方のまま
    small = {
        "phase": "requirements-generated",
        "approvals": {
            "requirements": {"generated": True, "approved": True},
            "design": {"generated": False, "approved": False},
            "tasks": {"generated": False, "approved": False},
        },
        "ready_for_implementation": True,
        "change_size": "small",
    }
    put(mem_dir, ".kiro/specs/a/spec.json", json.dumps(small))
    [spec] = specs.list_specs(mem_dir)
    assert (spec["phase"], spec["approvals"], spec["tasks"], spec["change_size"]) == (
        "requirements-generated",
        {"requirements": True, "design": False, "tasks": False},
        {"state": "none", "done": 0, "total": 0},
        "small",
    )


def test_change_size_is_read_apart_from_phase_and_approvals(mem_dir):
    # 段階と承認が読めない spec.json でも、規模の欄が 3 つの値のどれかなら、その値を返す
    put(mem_dir, ".kiro/specs/a/spec.json", '{"change_size": "small"}')
    [spec] = specs.list_specs(mem_dir)
    assert (spec["phase"], spec["approvals"], spec["change_size"]) == (None, None, "small")


def tasks_of(mem_dir: Path, text: str | None) -> dict:
    put(mem_dir, ".kiro/specs/a/brief.md")
    if text is not None:
        put(mem_dir, ".kiro/specs/a/tasks.md", text)
    return specs.list_specs(mem_dir)[0]["tasks"]


def test_tasks_without_tasks_md_is_none(mem_dir):
    assert tasks_of(mem_dir, None) == {"state": "none", "done": 0, "total": 0}


def test_tasks_without_checkboxes_is_unknown(mem_dir):
    text = "# タスク\n\n- 箇条書きだけ\n1. 番号付き\n"
    assert tasks_of(mem_dir, text) == {"state": "unknown", "done": 0, "total": 0}


def test_tasks_non_utf8_is_none(mem_dir):
    put(mem_dir, ".kiro/specs/a/brief.md")
    files.write_atomic(mem_dir / ".kiro/specs/a/tasks.md", b"\xff\xfe")
    assert specs.list_specs(mem_dir)[0]["tasks"] == {"state": "none", "done": 0, "total": 0}


def test_tasks_counts_nested_uppercase_and_star_bullets(mem_dir):
    text = (
        "# タスク\n"
        "- [x] 1. 親\n"
        "  - [ ] 1.1 字下げされた下位\n"
        "    - [X] 1.1.1 大文字の X\n"
        "* [x] 2. 星の箇条書き\n"
        "  * [ ] 2.1 字下げされた星\n"
        "- [ ]* 3. 任意のタスク\n"
        "- 説明だけの行\n"
        "  - 詳細の行 [x] 文中のもの\n"
    )
    assert tasks_of(mem_dir, text) == {"state": "counted", "done": 3, "total": 6}


def test_tasks_ignores_lines_inside_code_fences(mem_dir):
    text = (
        "- [ ] 1. 数える\n"
        "```markdown\n"
        "- [x] 数えない\n"
        "~~~\n"
        "- [ ] まだフェンスの中\n"
        "```python\n"
        "- [ ] 情報つきの行は閉じではない\n"
        "```\n"
        "- [x] 2. 数える\n"
        "  ~~~\n"
        "  - [ ] 字下げしたフェンスの中\n"
        "  ~~~\n"
    )
    assert tasks_of(mem_dir, text) == {"state": "counted", "done": 1, "total": 2}


def test_tasks_only_inside_fence_is_unknown(mem_dir):
    text = "```\n- [x] 例\n```\n"
    assert tasks_of(mem_dir, text) == {"state": "unknown", "done": 0, "total": 0}


def test_get_spec_returns_progress_and_documents_in_order(mem_dir):
    for name in (
        "zeta.md",
        "qa.md",
        "research.md",
        "alpha.md",
        "tasks.md",
        "design.md",
        "requirements.md",
        "brief.md",
    ):
        touch(put(mem_dir, f".kiro/specs/a/{name}"), 1_000_000_000)
    for name in ("interview.yaml", "index.yaml", "Q-01.yaml"):
        touch(put(mem_dir, f".kiro/specs/a/qa/{name}"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/spec.json", APPROVED_SPEC_JSON), 2_000_000_000)
    assert specs.get_spec(mem_dir, "a") == {
        "name": "a",
        "phase": "tasks-generated",
        "approvals": {"requirements": True, "design": True, "tasks": False},
        "tasks": {"state": "unknown", "done": 0, "total": 0},
        "updated_at": 2_000_000_000.0,
        "change_size": None,
        "split": False,
        "work": None,
        "documents": [
            "brief.md",
            "requirements.md",
            "design.md",
            "tasks.md",
            "research.md",
            # QA の記録は、旧い qa.md があった位置に入る(8.9、8.10)
            "qa",
            "qa/index.yaml",
            "alpha.md",
            # 旧い形式の QA ファイルは、ほかの書類と同じ普通の書類(8.11)
            "qa.md",
            "zeta.md",
        ],
        "baseline_reflected": [],
    }


def test_get_spec_lists_qa_without_index(mem_dir):
    put(mem_dir, ".kiro/specs/a/design.md")
    put(mem_dir, ".kiro/specs/a/qa/interview.yaml")
    put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml")
    assert specs.get_spec(mem_dir, "a")["documents"] == ["design.md", "qa"]


def test_get_spec_without_qa_folder_has_no_qa(mem_dir):
    put(mem_dir, ".kiro/specs/a/design.md")
    put(mem_dir, ".kiro/specs/a/qa.md")
    put(mem_dir, ".kiro/specs/a/qa", "フォルダではない\n")
    assert specs.get_spec(mem_dir, "a")["documents"] == ["design.md", "qa.md"]


def test_get_spec_with_only_qa_record_is_a_spec(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/qa/interview.yaml"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml"), 1_500_000_000)
    detail = specs.get_spec(mem_dir, "a")
    assert detail["documents"] == ["qa"]
    assert detail["updated_at"] == 1_500_000_000.0
    assert [spec["name"] for spec in specs.list_specs(mem_dir)] == ["a"]


def test_get_spec_with_empty_qa_folder_only_is_not_a_spec(mem_dir):
    files.make_dir(mem_dir / ".kiro/specs/a/qa")
    with pytest.raises(OSError):
        specs.get_spec(mem_dir, "a")
    assert specs.list_specs(mem_dir) == []


def test_get_spec_ignores_qa_folder_symlinked_outside(mem_dir):
    workspace = mem_dir / "work"
    touch(put(workspace, ".kiro/specs/a/design.md"), 1_000_000_000)
    touch(put(mem_dir, "outside/index.yaml", "外\n"), 3_000_000_000)
    touch(put(mem_dir, "outside/Q-01.yaml", "外\n"), 3_000_000_000)
    files.make_symlink(workspace / ".kiro/specs/a/qa", mem_dir / "outside")
    detail = specs.get_spec(workspace, "a")
    assert detail["documents"] == ["design.md"]
    assert detail["updated_at"] == 1_000_000_000.0


def test_get_spec_ignores_qa_folder_symlinked_to_other_spec(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/design.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/b/qa/index.yaml"), 3_000_000_000)
    files.make_symlink(mem_dir / ".kiro/specs/a/qa", mem_dir / ".kiro/specs/b/qa")
    detail = specs.get_spec(mem_dir, "a")
    assert detail["documents"] == ["design.md"]
    assert detail["updated_at"] == 1_000_000_000.0


def test_get_spec_does_not_list_symlinked_or_unreadable_qa_index(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/qa/interview.yaml"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/b/qa/index.yaml"), 3_000_000_000)
    link = mem_dir / ".kiro/specs/a/qa/index.yaml"
    files.make_symlink(link, mem_dir / ".kiro/specs/b/qa/index.yaml")
    detail = specs.get_spec(mem_dir, "a")
    assert detail["documents"] == ["qa"]
    assert detail["updated_at"] == 1_000_000_000.0
    files.remove(link)
    files.write_atomic(link, b"\xff\xfe")
    assert specs.get_spec(mem_dir, "a")["documents"] == ["qa"]


def test_get_spec_updated_at_follows_qa_files(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/design.md"), 1_000_000_000)
    question = put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml")
    touch(question, 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/interview.yaml"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/index.yaml"), 1_000_000_000)
    assert specs.get_spec(mem_dir, "a")["updated_at"] == 1_000_000_000.0
    # 質問のファイルを書き換えると、スペックの更新の時刻が進む(12.6)
    touch(question, 2_000_000_000)
    assert specs.get_spec(mem_dir, "a")["updated_at"] == 2_000_000_000.0
    assert specs.list_specs(mem_dir)[0]["updated_at"] == 2_000_000_000.0
    # 面談のファイルと一覧のファイルも含める
    touch(mem_dir / ".kiro/specs/a/qa/interview.yaml", 3_000_000_000)
    assert specs.get_spec(mem_dir, "a")["updated_at"] == 3_000_000_000.0
    touch(mem_dir / ".kiro/specs/a/qa/index.yaml", 4_000_000_000)
    assert specs.get_spec(mem_dir, "a")["updated_at"] == 4_000_000_000.0


def test_get_spec_updated_at_ignores_other_files_under_qa(mem_dir):
    touch(put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/notes.txt"), 3_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/.Q-01.yaml.0123.tmp"), 3_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/sub/Q-02.yaml"), 3_000_000_000)
    put(mem_dir, ".kiro/specs/b/qa/Q-02.yaml")
    touch(mem_dir / ".kiro/specs/b/qa/Q-02.yaml", 3_000_000_000)
    files.make_symlink(
        mem_dir / ".kiro/specs/a/qa/Q-02.yaml", mem_dir / ".kiro/specs/b/qa/Q-02.yaml"
    )
    assert specs.get_spec(mem_dir, "a")["updated_at"] == 1_000_000_000.0


def test_get_spec_lists_only_existing_readable_documents(mem_dir):
    put(mem_dir, ".kiro/specs/a/design.md")
    put(mem_dir, ".kiro/specs/a/spec.json", "{}")
    put(mem_dir, ".kiro/specs/a/notes.txt")
    put(mem_dir, ".kiro/specs/a/sub/x.md")
    put(mem_dir, ".kiro/specs/a/.hidden.md")
    files.write_atomic(mem_dir / ".kiro/specs/a/broken.md", b"\xff\xfe")
    put(mem_dir, ".env", "秘密\n")
    files.make_symlink(mem_dir / ".kiro/specs/a/env.md", mem_dir / ".env")
    assert specs.get_spec(mem_dir, "a")["documents"] == ["design.md"]


def test_get_spec_matches_list_specs(mem_dir):
    put(mem_dir, ".kiro/specs/a/tasks.md", "- [x] 1. 一\n")
    put(mem_dir, ".kiro/specs/a/spec.json", APPROVED_SPEC_JSON)
    detail = specs.get_spec(mem_dir, "a")
    documents = detail.pop("documents")
    assert documents == ["tasks.md"]
    assert detail.pop("baseline_reflected") == []
    assert specs.list_specs(mem_dir) == [detail]


@pytest.mark.parametrize("spec", ["missing", "..", "A", "", "a/b", "/etc", "empty"])
def test_get_spec_rejects_missing_or_out_of_shape(mem_dir, spec):
    files.make_dir(mem_dir / ".kiro/specs/empty")
    put(mem_dir, ".kiro/specs/a/b/design.md")
    with pytest.raises((ValueError, OSError)):
        specs.get_spec(mem_dir, spec)


def test_list_specs_does_not_modify_files(mem_dir):
    put(mem_dir, ".kiro/specs/a/tasks.md", "- [x] 1. 一\n")
    put(mem_dir, ".kiro/specs/a/spec.json", APPROVED_SPEC_JSON)
    # 一覧のファイルが無くても、古くても、読むだけでは作り直さない
    put(mem_dir, ".kiro/specs/a/qa/interview.yaml")
    put(mem_dir, ".kiro/specs/a/qa/Q-01.yaml")
    before = {p: (files.stat(p).mtime_ns, files.stat(p).size) for p in files.walk(mem_dir)}
    specs.list_specs(mem_dir)
    specs.get_spec(mem_dir, "a")
    after = {p: (files.stat(p).mtime_ns, files.stat(p).size) for p in files.walk(mem_dir)}
    assert after == before


# --- spec_of(書いたパス → スペック名) ---


@pytest.mark.parametrize(
    ("relative", "spec"),
    [
        (".kiro/specs/sample-feature/design.md", "sample-feature"),
        (".kiro/specs/sample-feature/spec.json", "sample-feature"),
        (".kiro/specs/a/qa.md", "a"),
        (".kiro/specs/web-spec-viewer/Notes_1.md", "web-spec-viewer"),
        (".kiro/specs/a/qa/Q-01.yaml", "a"),
        (".kiro/specs/a/qa/interview.yaml", "a"),
    ],
)
def test_spec_of_returns_spec_from_relative_and_absolute_paths(mem_dir, relative, spec):
    assert specs.spec_of(mem_dir, relative) == spec
    assert specs.spec_of(mem_dir, str(mem_dir / relative)) == spec


def test_spec_of_accepts_paths_under_resolved_directory(mem_dir):
    real = mem_dir / "real"
    files.make_dir(real)
    link = mem_dir / "link"
    files.make_symlink(link, real)
    # 作業ディレクトリがリンク経由でも、書いたパスがどちらの形でも名前が返る。
    assert specs.spec_of(link, str(real / ".kiro/specs/a/design.md")) == "a"
    assert specs.spec_of(link, str(link / ".kiro/specs/a/design.md")) == "a"


@pytest.mark.parametrize(
    "relative",
    [
        "",
        "README.md",
        ".kiro/steering/tech.md",
        ".kiro/specs/a",
        ".kiro/specs/a/",
        ".kiro/specs/a/sub/x.md",
        ".kiro/specs/a/notes.txt",
        ".kiro/specs/a/spec.json.bak",
        ".kiro/specs/Upper/design.md",
        ".kiro/specs/-a/design.md",
        ".kiro/specs/a/../b/design.md",
        ".kiro/specs/../specs/a/design.md",
        ".claude/worktrees/w1/.kiro/specs/a/design.md",
        "app/.kiro/specs/a/design.md",
    ],
)
def test_spec_of_returns_none_for_other_paths(mem_dir, relative):
    assert specs.spec_of(mem_dir, relative) is None
    if relative:
        assert specs.spec_of(mem_dir, str(mem_dir / relative)) is None


def test_spec_of_returns_none_for_worktree_and_outside_absolute_paths(mem_dir):
    project = mem_dir / "project"
    worktree = project / ".claude/worktrees/feature-x"
    assert specs.spec_of(project, str(worktree / ".kiro/specs/a/design.md")) is None
    other = mem_dir / "other"
    assert specs.spec_of(project, str(other / ".kiro/specs/a/design.md")) is None
    assert specs.spec_of(project, "/.kiro/specs/a/design.md") is None


def test_spec_of_does_not_touch_files(mem_dir):
    # 書いたパスのファイルも、作業ディレクトリも、無くてよい(記録にあるパスを形だけで判定する)。
    missing = mem_dir / "missing-project"
    assert specs.spec_of(missing, str(missing / ".kiro/specs/a/design.md")) == "a"
    assert specs.spec_of(missing, ".kiro/specs/a/spec.json") == "a"
    assert not files.exists(missing)


# --- written_file(書いたパス → スペックの名前とファイルの名前) ---


@pytest.mark.parametrize(
    ("relative", "pair"),
    [
        (".kiro/specs/a/qa.md", ("a", "qa.md")),
        (".kiro/specs/sample-feature/design.md", ("sample-feature", "design.md")),
        (".kiro/specs/sample-feature/spec.json", ("sample-feature", "spec.json")),
        ("./.kiro/specs/a//Notes_1.md", ("a", "Notes_1.md")),
        # QA の記録のフォルダの下のファイルは、どれも「そのスペックの QA の記録」(12.4)
        (".kiro/specs/a/qa/Q-01.yaml", ("a", "qa")),
        (".kiro/specs/a/qa/interview.yaml", ("a", "qa")),
        (".kiro/specs/a/qa/index.yaml", ("a", "qa")),
        (".kiro/specs/sample-feature/qa/Q-12.yaml", ("sample-feature", "qa")),
        ("./.kiro/specs/a//qa/Q-01.yaml", ("a", "qa")),
    ],
)
def test_written_file_returns_spec_and_file(mem_dir, relative, pair):
    assert specs.written_file(mem_dir, relative) == pair
    assert specs.written_file(mem_dir, str(mem_dir / relative)) == pair


@pytest.mark.parametrize(
    "path",
    [
        "",
        "README.md",
        ".kiro/steering/tech.md",
        ".kiro/specs/a/sub/qa.md",
        ".kiro/specs/a/notes.txt",
        ".kiro/specs/a/../b/qa.md",
        ".claude/worktrees/w1/.kiro/specs/a/qa.md",
        ".kiro/specs/a/qa",
        ".kiro/specs/a/qa/",
        ".kiro/specs/a/qa/notes.txt",
        ".kiro/specs/a/qa/sub/Q-01.yaml",
        ".kiro/specs/a/qa/.Q-01.yaml.0123.tmp",
        ".kiro/specs/a/qa/../../b/qa/Q-01.yaml",
        ".kiro/specs/a/index.yaml",
        ".kiro/specs/A/qa/Q-01.yaml",
        ".claude/worktrees/w1/.kiro/specs/a/qa/Q-01.yaml",
    ],
)
def test_written_file_returns_none_for_other_relative_paths(mem_dir, path):
    assert specs.written_file(mem_dir, path) is None
    if path:
        assert specs.written_file(mem_dir, str(mem_dir / path)) is None


def test_written_file_returns_none_for_worktree_and_outside_absolute_paths(mem_dir):
    project = mem_dir / "project"
    worktree = project / ".claude/worktrees/feature-x"
    assert specs.written_file(project, str(worktree / ".kiro/specs/a/qa.md")) is None
    assert specs.written_file(project, str(mem_dir / "other/.kiro/specs/a/qa.md")) is None
    assert specs.written_file(project, "/.kiro/specs/a/qa.md") is None
    assert specs.written_file(project, str(worktree / ".kiro/specs/a/qa/Q-01.yaml")) is None


def test_written_file_does_not_touch_files(mem_dir):
    missing = mem_dir / "missing-project"
    assert specs.written_file(missing, str(missing / ".kiro/specs/a/qa.md")) == ("a", "qa.md")
    assert specs.written_file(missing, str(missing / ".kiro/specs/a/qa/Q-01.yaml")) == ("a", "qa")
    assert not files.exists(missing)


# --- 要件が承認されているか (work-records 4.1) ----------


def spec_json(requirements, design=False, tasks=False, phase="requirements-generated") -> str:
    return json.dumps(
        {
            "phase": phase,
            "approvals": {
                "requirements": {"generated": True, "approved": requirements},
                "design": {"generated": False, "approved": design},
                "tasks": {"generated": False, "approved": tasks},
            },
        }
    )


def test_requirements_approved_true_and_false(mem_dir):
    put(mem_dir, ".kiro/specs/a/spec.json", spec_json(True))
    put(mem_dir, ".kiro/specs/b/spec.json", spec_json(False))
    assert specs.requirements_approved(mem_dir, "a") is True
    assert specs.requirements_approved(mem_dir, "b") is False


@pytest.mark.parametrize(
    "text",
    [
        "{",  # JSON でない
        "[]",
        json.dumps({"phase": "x", "approvals": {"requirements": {"approved": "yes"}}}),
        json.dumps({"approvals": {"requirements": {"approved": True}}}),  # 段階が無い
    ],
    ids=["unclosed", "list", "approved-not-boolean", "no-phase"],
)
def test_requirements_approved_false_for_broken_records(mem_dir, text):
    put(mem_dir, ".kiro/specs/a/spec.json", text)
    assert specs.requirements_approved(mem_dir, "a") is False


def test_requirements_approved_false_without_record_or_folder(mem_dir):
    put(mem_dir, ".kiro/specs/a/requirements.md")
    assert specs.requirements_approved(mem_dir, "a") is False
    assert specs.requirements_approved(mem_dir, "none") is False
    assert specs.requirements_approved(mem_dir / "missing", "a") is False
    assert specs.requirements_approved(mem_dir, "../a") is False


def test_requirements_approved_ignores_symlink_outside(mem_dir):
    outside = mem_dir / "outside.json"
    files.write_text_atomic(outside, spec_json(True))
    project = mem_dir / "p"
    files.make_dir(project / ".kiro/specs/a")
    files.make_symlink(project / ".kiro/specs/a/spec.json", outside)
    assert specs.requirements_approved(project, "a") is False


def test_requirements_approval_tells_broken_from_missing(mem_dir):
    put(mem_dir, ".kiro/specs/a/spec.json", spec_json(True))
    put(mem_dir, ".kiro/specs/b/spec.json", spec_json(False))
    put(mem_dir, ".kiro/specs/c/spec.json", "{")
    assert specs.requirements_approval(mem_dir, "a") is True
    assert specs.requirements_approval(mem_dir, "b") is False
    assert specs.requirements_approval(mem_dir, "c") is None
    assert specs.requirements_approval(mem_dir, "none") is False


def test_requirements_approval_of_a_record_that_cannot_be_read_is_unknown(mem_dir):
    # あるのに読めない物は、承認されていない(False)と言い切らない
    project = mem_dir / "p"
    outside = mem_dir / "outside.json"
    files.write_text_atomic(outside, spec_json(True))
    for spec, target in (("linked", outside), ("dangling", mem_dir / "nowhere")):
        files.make_dir(project / ".kiro/specs" / spec)
        files.make_symlink(project / ".kiro/specs" / spec / "spec.json", target)
    files.write_atomic(project / ".kiro/specs/bytes/spec.json", b"\xff")
    for spec in ("linked", "dangling", "bytes"):
        assert specs.requirements_approval(project, spec) is None


# --- 作業中の欄 ---


def test_list_and_detail_have_no_work(mem_dir):
    # 本体の行とスペック 1 つの詳細には、作業中の欄が空で入る
    put(mem_dir, ".kiro/specs/a/brief.md")
    [listed] = specs.list_specs(mem_dir)
    assert ("work" in listed, listed["work"]) == (True, None)
    detail = specs.get_spec(mem_dir, "a")
    assert ("work" in detail, detail["work"]) == (True, None)


# --- 正の書類の形(spec-baseline-screen 1.1。要件 4.3、4.4) ---


@pytest.mark.parametrize(
    "relative",
    [
        ".kiro/baseline/agent-roles/requirements.md",
        ".kiro/baseline/agent-roles/design.md",
        ".kiro/baseline/agent-roles/baseline.json",
    ],
)
def test_resolve_accepts_baseline_shapes(mem_dir, relative):
    target = put(mem_dir, relative)
    assert specs.resolve(mem_dir, relative) == files.resolve(target)


@pytest.mark.parametrize(
    "relative",
    [
        ".kiro/baseline/agent-roles/notes.md",
        ".kiro/baseline/agent-roles/tasks.md",
        ".kiro/baseline/agent-roles/other.json",
        ".kiro/baseline/agent-roles/sub/design.md",
        ".kiro/baseline/Agent/design.md",
        ".kiro/baseline/-a/design.md",
        ".kiro/baseline/design.md",
        ".kiro/baseline/../steering/tech.md",
        ".kiro/baseline/a/../b/design.md",
        ".kiro/baseline/../../.env",
    ],
)
def test_resolve_rejects_other_files_in_baseline(mem_dir, relative):
    for path in (
        ".kiro/baseline/agent-roles/notes.md",
        ".kiro/baseline/agent-roles/tasks.md",
        ".kiro/baseline/agent-roles/other.json",
        ".kiro/baseline/agent-roles/sub/design.md",
        ".kiro/baseline/Agent/design.md",
        ".kiro/baseline/-a/design.md",
        ".kiro/baseline/design.md",
        ".kiro/baseline/b/design.md",
        ".kiro/steering/tech.md",
        ".env",
    ):
        put(mem_dir / "work", path)
    with pytest.raises(ValueError):
        specs.resolve(mem_dir / "work", relative)


def test_resolve_rejects_baseline_symlink_pointing_outside(mem_dir):
    workspace = mem_dir / "work"
    outside = put(mem_dir, "outside/.kiro/baseline/a/design.md", "外\n")
    link = workspace / ".kiro/baseline/a/design.md"
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    with pytest.raises(ValueError):
        specs.resolve(workspace, ".kiro/baseline/a/design.md")


@pytest.mark.parametrize("inner", [".env", ".kiro/steering/tech.md", ".kiro/baseline/a/notes.md"])
def test_resolve_rejects_baseline_symlink_to_other_file_inside(mem_dir, inner):
    put(mem_dir, inner, "秘密\n")
    link = mem_dir / ".kiro/baseline/a/requirements.md"
    files.make_dir(link.parent)
    files.make_symlink(link, mem_dir / inner)
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, ".kiro/baseline/a/requirements.md")


def test_resolve_rejects_baseline_document_symlink_to_baseline_json(mem_dir):
    # 正の書類の名前で baseline.json を指すリンク。内容を返さない種類なので断る(4.3)。
    put(mem_dir, ".kiro/baseline/a/baseline.json", "{}")
    link = mem_dir / ".kiro/baseline/a/design.md"
    files.make_symlink(link, mem_dir / ".kiro/baseline/a/baseline.json")
    with pytest.raises(ValueError):
        specs.resolve(mem_dir, ".kiro/baseline/a/design.md")


def _spec_json_with(reflected: object) -> str:
    data = json.loads(APPROVED_SPEC_JSON)
    data["baseline_reflected"] = reflected
    return json.dumps(data)


def test_get_spec_returns_baseline_reflected_in_name_order(mem_dir):
    put(mem_dir, ".kiro/specs/a/spec.json", _spec_json_with({"web-chat": 2, "agent-roles": 1}))
    assert specs.get_spec(mem_dir, "a")["baseline_reflected"] == ["agent-roles", "web-chat"]


def test_get_spec_drops_baseline_reflected_keys_of_wrong_shape(mem_dir):
    reflected = {"agent-roles": 1, "Bad": 1, "../x": 1, "-a": 1, "a/b": 1, "": 1}
    put(mem_dir, ".kiro/specs/a/spec.json", _spec_json_with(reflected))
    assert specs.get_spec(mem_dir, "a")["baseline_reflected"] == ["agent-roles"]


@pytest.mark.parametrize("reflected", [None, ["agent-roles"], "agent-roles", 3, {}])
def test_get_spec_baseline_reflected_empty_when_not_a_mapping(mem_dir, reflected):
    put(mem_dir, ".kiro/specs/a/spec.json", _spec_json_with(reflected))
    assert specs.get_spec(mem_dir, "a")["baseline_reflected"] == []


@pytest.mark.parametrize("spec_json", [None, "{壊れた", "[]"], ids=["missing", "unclosed", "list"])
def test_get_spec_baseline_reflected_empty_without_readable_spec_json(mem_dir, spec_json):
    put(mem_dir, ".kiro/specs/a/design.md")
    if spec_json is not None:
        put(mem_dir, ".kiro/specs/a/spec.json", spec_json)
    assert specs.get_spec(mem_dir, "a")["baseline_reflected"] == []


def test_list_specs_has_no_baseline_reflected(mem_dir):
    put(mem_dir, ".kiro/specs/a/spec.json", _spec_json_with({"agent-roles": 1}))
    [summary] = specs.list_specs(mem_dir)
    assert "baseline_reflected" not in summary


# --- 分割の印(split.json、spec-ownership の 6.1) ---


def test_split_marker_sets_split_in_list_and_detail(mem_dir):
    put(mem_dir, ".kiro/specs/whole/brief.md")
    put(mem_dir, ".kiro/specs/whole/split.json", '{"split_into": ["a", "b"], "date": "2026-12-17"}')
    put(mem_dir, ".kiro/specs/kept/brief.md")
    listed = {row["name"]: row["split"] for row in specs.list_specs(mem_dir)}
    assert listed == {"whole": True, "kept": False}
    assert specs.get_spec(mem_dir, "whole")["split"] is True
    assert specs.get_spec(mem_dir, "kept")["split"] is False


@pytest.mark.parametrize(
    "content",
    [b"", b"{broken", b"\xff\xfe", b"[1, 2]"],
    ids=["empty", "unclosed", "not-utf8", "list"],
)
def test_broken_split_marker_still_sets_split(mem_dir, content):
    put(mem_dir, ".kiro/specs/whole/brief.md")
    files.write_atomic(mem_dir / ".kiro/specs/whole/split.json", content)
    assert specs.get_spec(mem_dir, "whole")["split"] is True


def test_split_marker_is_not_a_document(mem_dir):
    put(mem_dir, ".kiro/specs/whole/brief.md")
    put(mem_dir, ".kiro/specs/whole/split.json", "{}")
    assert specs.get_spec(mem_dir, "whole")["documents"] == ["brief.md"]


# --- 断る理由(例外の種類と文の全体) ---


def refusal(call, *args) -> tuple[type[Exception], str]:
    with pytest.raises((ValueError, OSError)) as refused:
        call(*args)
    return type(refused.value), str(refused.value)


def test_resolve_tells_why_it_refuses(mem_dir):
    workspace = mem_dir / "work"
    put(mem_dir, "outside/.kiro/steering/tech.md")
    put(workspace, ".env")
    files.make_dir(workspace / ".kiro/steering/folder.md")
    links = {"out.md": mem_dir / "outside/.kiro/steering/tech.md", "env.md": workspace / ".env"}
    for name, target in links.items():
        files.make_symlink(workspace / ".kiro/steering" / name, target)
    found = {
        name: refusal(specs.resolve, workspace, f".kiro/steering/{name}")
        for name in ("notes.txt", "out.md", "env.md", "none.md", "folder.md")
    }
    assert found == {
        "notes.txt": (ValueError, "not a readable path"),
        "out.md": (ValueError, "outside of the working directory"),
        "env.md": (ValueError, "not a readable path"),
        "none.md": (FileNotFoundError, ".kiro/steering/none.md"),
        "folder.md": (ValueError, "not a regular file"),
    }


def test_read_document_tells_why_it_refuses(mem_dir):
    put(mem_dir, ".kiro/specs/a/design.md")
    put(mem_dir, ".kiro/specs/b/qa/index.yaml")
    files.make_dir(mem_dir / ".kiro/specs/c/qa")
    files.make_symlink(
        mem_dir / ".kiro/specs/c/qa/index.yaml", mem_dir / ".kiro/specs/b/qa/index.yaml"
    )
    index = "qa/index.yaml"
    assert refusal(specs.read_document, mem_dir, "a", "spec.json") == (
        ValueError,
        "not a readable path",
    )
    assert refusal(specs.read_document, mem_dir, "A", index) == (ValueError, "not a readable path")
    assert refusal(specs.read_document, mem_dir, "a", index) == (
        FileNotFoundError,
        ".kiro/specs/a/qa/index.yaml",
    )
    assert refusal(specs.read_document, mem_dir, "c", index) == (ValueError, "not a regular file")


def test_get_spec_tells_a_bad_name_from_a_missing_spec(mem_dir):
    assert refusal(specs.get_spec, mem_dir, "A") == (ValueError, "")
    assert refusal(specs.get_spec, mem_dir, "none") == (FileNotFoundError, "")


# --- 一覧の行・タスクの数・開けない QA の記録 ---


def test_tasks_done_and_not_done_are_not_mixed_up(mem_dir):
    text = "- [x] 1. 一\n- [ ] 2. 二\n- [ ] 3. 三\n- [ ] 4. 四\n"
    assert tasks_of(mem_dir, text) == {"state": "counted", "done": 1, "total": 4}


@pytest.mark.parametrize(
    ("opening", "inside", "closing"),
    [("````", "```", "`````"), ("~~~~", "~~~", "~~~~"), ("```", "~~~~", "```")],
    ids=["shorter-does-not-close", "tilde", "other-mark-does-not-close"],
)
def test_tasks_fence_closes_with_the_same_mark_of_the_same_length_or_more(
    mem_dir, opening, inside, closing
):
    text = f"{opening}\n- [x] 例\n{inside}\n- [x] 例\n{closing}\n- [ ] 1. 一\n"
    assert tasks_of(mem_dir, text) == {"state": "counted", "done": 0, "total": 1}


def test_get_spec_with_a_qa_folder_that_cannot_be_listed(mem_dir):
    # 名前を並べられないフォルダ(r が無い)でも、QA の記録があることと、開ける一覧のファイルは出す
    touch(put(mem_dir, ".kiro/specs/a/design.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/index.yaml"), 3_000_000_000)
    files.chmod(mem_dir / ".kiro/specs/a/qa", 0o300)
    detail = specs.get_spec(mem_dir, "a")
    assert detail["documents"] == ["design.md", "qa", "qa/index.yaml"]
    assert detail["updated_at"] == 1_000_000_000.0


def test_get_spec_with_a_qa_folder_whose_files_cannot_be_reached(mem_dir):
    # 名前は並べられるが、中のファイルを調べられないフォルダ(x が無い)
    touch(put(mem_dir, ".kiro/specs/a/design.md"), 1_000_000_000)
    touch(put(mem_dir, ".kiro/specs/a/qa/index.yaml"), 3_000_000_000)
    files.chmod(mem_dir / ".kiro/specs/a/qa", 0o600)
    detail = specs.get_spec(mem_dir, "a")
    assert detail["documents"] == ["design.md", "qa"]
    assert detail["updated_at"] == 1_000_000_000.0


# --- アーカイブ済みか ---


@pytest.mark.parametrize(
    ("text", "archived"),
    [
        ('{"archived_at": "2026-12-22T09:00:00+00:00"}', True),
        ('{"archived_at": null}', False),
        ('{"phase": "initialized"}', False),
        ("{", False),
        (None, False),
    ],
)
def test_a_spec_is_archived_when_the_time_is_recorded(mem_dir, text, archived):
    put(mem_dir, ".kiro/specs/cart/requirements.md")
    if text is not None:
        put(mem_dir, ".kiro/specs/cart/spec.json", text)
    assert specs.is_archived(mem_dir, "cart") is archived
