"""実装の進め方の設定(/api/plugins/kiro/projects/{project}/impl-flow)の読み・検査・書き。

設定は `.kiro/settings/impl-flow.yaml` の `implementer: main | subagent` と
`review: task | major | none`。受け口の関数を直に呼ぶ
(呼び方の助けは test_kiro_api)。
"""

from pathlib import Path

import pytest
from kiro_spec import files
from test_kiro_api import call, routes

from app import plugin_host, plugin_settings

SETTING = ".kiro/settings/impl-flow.yaml"
MAX_BYTES = 64 * 1024  # 読む上限
MAIN = {"value": "main", "source": "default"}  # だれが実装するかの既定


@pytest.fixture
def workspace(isolated_workspace):
    files.make_dir(isolated_workspace / "alpha")
    return isolated_workspace


def settings(directory: Path, text: str) -> Path:
    path = directory / SETTING
    files.make_dir(path.parent)
    files.write_text_atomic(path, text)
    return path


def get(project: str = "alpha"):
    return call(routes.get_impl_flow, project)


def put(body: object, project: str = "alpha"):
    return call(routes.put_impl_flow, project, body=(routes.ImplFlowBody, body))


# --- 読み出し ---


def test_no_file_reads_the_default_without_problems(workspace) -> None:
    response = get()
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "implementer": MAIN,
        "review": {"value": "major", "source": "default"},
        "problems": [],
    }
    assert get("nope").status_code == 404


@pytest.mark.parametrize("value", ["task", "major", "none"])
def test_value_in_the_file_is_read(workspace, value) -> None:
    settings(workspace / "alpha", f"review: {value}\n")
    assert get().json() == {
        "implementer": MAIN,
        "review": {"value": value, "source": "file"},
        "problems": [],
    }


@pytest.mark.parametrize("value", ["main", "subagent"])
def test_the_implementer_in_the_file_is_read(workspace, value) -> None:
    settings(workspace / "alpha", f"implementer: {value}\n")
    flow = get().json()
    assert flow["implementer"] == {"value": value, "source": "file"}
    assert (flow["review"], flow["problems"]) == ({"value": "major", "source": "default"}, [])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("review:\n", "review の値が空なので"),
        ("review: {a: [1, 2]}\n", "review の値が文字ではないので"),
        ("review: sometimes\n", "review の値「sometimes」は使えないので"),
    ],
    ids=["empty", "not-text", "unknown-value"],
)
def test_unknown_value_falls_back_with_a_problem(workspace, text, expected) -> None:
    settings(workspace / "alpha", text)
    flow = get().json()
    assert flow["review"] == {"value": "major", "source": "default"}
    (problem,) = flow["problems"]
    assert problem["key"] == "review"
    assert problem["reason"].startswith(expected)
    assert problem["reason"].endswith("。")
    assert "None" not in problem["reason"]


def test_an_unknown_implementer_falls_back_with_a_problem(workspace) -> None:
    settings(workspace / "alpha", "implementer: だれか\nreview: task\n")
    flow = get().json()
    assert (flow["implementer"], flow["review"]) == (MAIN, {"value": "task", "source": "file"})
    (problem,) = flow["problems"]
    assert problem["key"] == "implementer"
    assert "だれか" in problem["reason"]


@pytest.mark.parametrize(
    "raw",
    [b"review: [task\n", b"- task\n", b"review: \xff\xfe\n"],
    ids=["yaml-syntax-error", "list", "not-utf8"],
)
def test_unreadable_file_reads_the_default_with_one_file_problem(workspace, raw) -> None:
    files.write_atomic(settings(workspace / "alpha", ""), raw)
    flow = get().json()
    assert flow["review"] == {"value": "major", "source": "default"}
    (problem,) = flow["problems"]
    assert problem["key"] == "file"
    assert SETTING in problem["reason"]
    assert "Error" not in problem["reason"]


def test_folder_at_settings_path_is_a_file_problem(workspace) -> None:
    files.make_dir(workspace / "alpha" / SETTING)
    flow = get().json()
    assert [p["key"] for p in flow["problems"]] == ["file"]
    assert flow["review"]["source"] == "default"


# --- 保存 ---


def test_put_keeps_two_lines_and_the_next_read_returns_them(workspace) -> None:
    path = settings(workspace / "alpha", "review: none\nextra: yes\n")
    saved = put({"review": "task", "implementer": "subagent"})
    assert saved.status_code == 200
    assert saved.headers["cache-control"] == "no-store"
    assert saved.json() == {
        "implementer": {"value": "subagent", "source": "file"},
        "review": {"value": "task", "source": "file"},
        "problems": [],
    }
    assert files.read_text(path) == "implementer: subagent\nreview: task\n"
    assert get().json() == saved.json()


def test_put_without_the_implementer_keeps_the_one_in_effect(workspace) -> None:
    path = settings(workspace / "alpha", "implementer: subagent\nreview: none\n")
    assert put({"review": "task"}).json()["implementer"] == {"value": "subagent", "source": "file"}
    assert files.read_text(path) == "implementer: subagent\nreview: task\n"


def test_put_only_adds_the_settings_file(workspace) -> None:
    # 書くのは設定のファイル 1 つだけ。git の操作もほかのファイルもしない
    directory = workspace / "alpha"
    before = {p.relative_to(directory) for p in files.walk(directory)}
    assert put({"review": "major"}).status_code == 200
    after = {p.relative_to(directory) for p in files.walk(directory)}
    assert after - before == {Path(".kiro"), Path(".kiro/settings"), Path(SETTING)}
    assert before <= after
    assert files.stat(directory / SETTING).mode == 0o644


@pytest.mark.parametrize(
    "body",
    [
        {"review": "inline"},
        {"review": "major", "implementer": "both"},
        {"review": "major", "extra": "x"},
        {},
    ],
)
def test_put_refuses_unknown_values_and_keys(workspace, body) -> None:
    assert put(body).status_code == 422
    assert not files.exists(workspace / "alpha" / SETTING)


def test_an_unknown_project_is_404(workspace) -> None:
    assert put({"review": "major"}, "nope").status_code == 404


def test_put_does_not_write_through_a_symlink(workspace, mem_dir) -> None:
    outside = mem_dir / "outside.yaml"
    files.write_text_atomic(outside, "keep\n")
    link = workspace / "alpha" / SETTING
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    refused = put({"review": "task"})
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("保存できませんでした: ")
    assert refused.headers["cache-control"] == "no-store"
    assert files.read_text(outside) == "keep\n"
    assert files.is_symlink(link)


def test_put_does_not_write_into_a_symlinked_settings_folder(workspace, mem_dir) -> None:
    elsewhere = mem_dir / "elsewhere"
    files.make_dir(elsewhere)
    files.make_dir(workspace / "alpha" / ".kiro")
    files.make_symlink(workspace / "alpha" / ".kiro" / "settings", elsewhere)
    assert put({"review": "task"}).status_code == 409
    assert list(files.list_dir(elsewhere)) == []


def test_a_project_without_kiro_is_404(workspace) -> None:
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), "alpha", "kiro", False)
    assert (get().status_code, put({"review": "task"}).status_code) == (404, 404)
    assert not files.exists(workspace / "alpha" / SETTING)


# --- 保存を断る理由・問題の文の全体と、書いたファイルの権限 ---


def refusal() -> str:
    refused = put({"review": "major"})
    assert refused.status_code == 409
    return refused.json()["detail"].removeprefix("保存できませんでした: ")


def test_put_keeps_the_mode_of_the_existing_file(workspace) -> None:
    path = settings(workspace / "alpha", "review: task\n")
    files.chmod(path, 0o600)
    assert put({"review": "major"}).status_code == 200
    assert files.stat(path).mode == 0o600


def test_put_tells_why_it_refuses_a_symlink_or_a_folder(workspace) -> None:
    path = workspace / "alpha" / SETTING
    files.make_dir(path)
    assert refusal() == f"{SETTING} がファイルではないので書きません"
    files.remove_tree(path)
    files.make_symlink(path, workspace / "alpha" / "other.yaml")
    assert refusal() == f"{SETTING} の途中にシンボリックリンクがあるので書きません"


FALLBACK = "、既定の major で動きます(選べる値: task・major・none)。"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("review:\n", "review の値が空なので" + FALLBACK),
        ('review: ""\n', "review の値が空なので" + FALLBACK),
        ("review: often\n", "review の値「often」は使えないので" + FALLBACK),
        ("review: 1\n", "review の値が文字ではないので" + FALLBACK),
    ],
    ids=["none", "empty-text", "unknown", "number"],
)
def test_value_problem_tells_the_default_and_the_choices(workspace, text, reason) -> None:
    settings(workspace / "alpha", text)
    assert [p["reason"] for p in get().json()["problems"]] == [reason]


LIST_PROBLEM = (
    "1 行 1 列: ファイルの一番外側は「名前: 値」の形の項目の並びにしてください"
    "(箇条書きや 1 つの値だけのファイルは読み込めません)。"
)


def file_problem() -> str:
    """ファイルの問題 1 つだけのときの、共通の頭を除いた文。"""
    flow = get().json()
    assert flow["review"] == {"value": "major", "source": "default"}
    (problem,) = flow["problems"]
    assert problem["key"] == "file"
    head = f"{SETTING} を読めないので、既定の進め方で動きます。"
    assert problem["reason"].startswith(head)
    return problem["reason"].removeprefix(head)


def test_file_problem_tells_why_it_cannot_be_read(workspace) -> None:
    path = workspace / "alpha" / SETTING
    files.make_dir(path)
    assert file_problem() == "ファイルではありません。"
    files.remove_tree(path)
    files.write_atomic(path, b"review: \xff\n")
    assert file_problem() == "文字コードが UTF-8 ではありません。"
    files.write_text_atomic(path, "- main\n")
    assert file_problem() == LIST_PROBLEM
    files.chmod(path, 0o000)
    assert file_problem() == "ファイルを開けません。"


def test_file_up_to_the_limit_is_read_and_a_larger_one_is_not(workspace) -> None:
    text = "review: task\n"
    path = settings(workspace / "alpha", text + "#" * (MAX_BYTES - len(text)))
    assert files.stat(path).size == MAX_BYTES
    assert get().json()["review"] == {"value": "task", "source": "file"}
    files.append(path, b"#")
    assert file_problem() == "ファイルが大きすぎます。"


def test_put_refuses_a_folder_swapped_for_a_link_between_the_checks(workspace, mem_dir) -> None:
    # 途中にリンクが無いことを確かめてから、行き先を解くまでの間に、フォルダが外へのリンクになった
    folder = (workspace / "alpha" / SETTING).parent
    outside = mem_dir / "elsewhere"
    files.make_dir(outside)

    def swap(operation: str, path: Path) -> None:
        if operation == "resolve" and path.name == "impl-flow.yaml":
            files.FILES.before = lambda operation, path: None
            files.remove_tree(folder)
            files.make_symlink(folder, outside)

    files.make_dir(folder)
    files.FILES.before = swap
    assert refusal() == f"{SETTING} がプロジェクトの外を指しているので書きません"
    assert files.list_dir(outside) == []
