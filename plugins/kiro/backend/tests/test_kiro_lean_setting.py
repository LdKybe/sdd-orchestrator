"""Lean を使うかの設定(/api/plugins/kiro/projects/{project}/lean-setting)の読み書き。

設定は `.kiro/settings/lean.yaml` の `enabled: true | false`。ファイルや鍵が無いときは使う(既定)、
値が真偽でない・読めないときは使う扱いで問題の文を返す(skill-wording-fixes の要件 3.2・5.2・5.3)。
受け口の関数を直に呼ぶ(呼び方の助けは test_kiro_api)。
"""

from pathlib import Path

import pytest
from kiro_spec import files, lean_setting
from test_kiro_api import call, routes

from app import plugin_host, plugin_settings

SETTING = ".kiro/settings/lean.yaml"


@pytest.fixture
def workspace(isolated_workspace):
    files.make_dir(isolated_workspace / "alpha")
    return isolated_workspace


def write_setting(directory: Path, text: str) -> Path:
    path = directory / SETTING
    files.make_dir(path.parent)
    files.write_text_atomic(path, text)
    return path


def get(project: str = "alpha"):
    return call(routes.get_lean_setting, project)


def put(body: object, project: str = "alpha"):
    return call(routes.put_lean_setting, project, body=(routes.LeanSettingBody, body))


# --- 読み出し ---


def test_no_file_means_use_lean_without_problems(workspace):
    response = get()
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "enabled": {"value": True, "source": "default"},
        "problems": [],
    }


def test_unknown_project_is_404(workspace):
    assert get("nope").status_code == 404
    assert put({"enabled": False}, "nope").status_code == 404


@pytest.mark.parametrize(
    ("text", "value"),
    [("enabled: false\n", False), ("enabled: true\n", True)],
    ids=["false", "true"],
)
def test_value_written_by_hand_is_read_from_the_file(workspace, text, value):
    write_setting(workspace / "alpha", text)
    body = get().json()
    assert body["enabled"] == {"value": value, "source": "file"}
    assert body["problems"] == []


@pytest.mark.parametrize("text", ["", "other: 1\n"], ids=["empty", "other-key"])
def test_empty_file_or_missing_key_uses_the_default_without_problems(workspace, text):
    write_setting(workspace / "alpha", text)
    body = get().json()
    assert body["enabled"] == {"value": True, "source": "default"}
    assert body["problems"] == []


@pytest.mark.parametrize(
    "text",
    ["enabled: maybe\n", "enabled: 0\n", 'enabled: "false"\n', "enabled:\n"],
    ids=["word", "number", "quoted-false", "empty"],
)
def test_value_that_is_not_a_boolean_uses_lean_with_a_problem(workspace, text):
    write_setting(workspace / "alpha", text)
    body = get().json()
    assert body["enabled"] == {"value": True, "source": "default"}
    assert [p["key"] for p in body["problems"]] == ["enabled"]
    assert body["problems"][0]["reason"]


@pytest.mark.parametrize(
    "text", ["enabled: [false\n", "- false\n"], ids=["yaml-syntax-error", "list"]
)
def test_unreadable_file_uses_lean_with_one_file_problem(workspace, text):
    write_setting(workspace / "alpha", text)
    body = get().json()
    assert body["enabled"] == {"value": True, "source": "default"}
    assert [p["key"] for p in body["problems"]] == ["file"]
    assert SETTING in body["problems"][0]["reason"]


# --- 保存 ---


def test_put_writes_one_line_and_the_next_read_returns_it(workspace):
    path = write_setting(workspace / "alpha", "enabled: true\nextra: yes\n")
    saved = put({"enabled": False})
    assert saved.status_code == 200
    assert saved.headers["cache-control"] == "no-store"
    assert saved.json()["enabled"] == {"value": False, "source": "file"}
    assert files.read_text(path) == "enabled: false\n"
    assert get().json()["enabled"] == {"value": False, "source": "file"}

    assert put({"enabled": True}).status_code == 200
    assert files.read_text(path) == "enabled: true\n"
    assert get().json()["enabled"] == {"value": True, "source": "file"}


def test_put_creates_the_settings_folder(workspace):
    assert put({"enabled": False}).status_code == 200
    path = workspace / "alpha" / SETTING
    assert files.is_file(path)
    assert files.read_text(path) == "enabled: false\n"


@pytest.mark.parametrize(
    "body",
    [
        {"enabled": "false"},
        {"enabled": "true"},
        {"enabled": 0},
        {"enabled": 1},
        {"enabled": None},
        {"enabled": False, "extra": "x"},
        {},
    ],
)
def test_put_refuses_values_that_are_not_booleans_and_extra_keys(workspace, body):
    response = put(body)
    assert response.status_code == 422
    assert not files.exists(workspace / "alpha" / SETTING)


def test_put_does_not_write_through_a_symlink(workspace, mem_dir):
    outside = mem_dir / "outside.yaml"
    files.write_text_atomic(outside, "enabled: true\n")
    link = workspace / "alpha" / SETTING
    files.make_dir(link.parent)
    files.make_symlink(link, outside)
    response = put({"enabled": False})
    assert response.status_code == 500
    assert response.json()["detail"].startswith("保存できませんでした: ")
    assert files.read_text(outside) == "enabled: true\n"


def test_a_project_without_kiro_is_404(workspace):
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), "alpha", "kiro", False)
    assert (get().status_code, put({"enabled": False}).status_code) == (404, 404)
    assert not files.exists(workspace / "alpha" / SETTING)


# --- 断る理由・問題の文の全体と、書いたファイルの権限(受け口の内側の lean_setting の入口) ---


def test_write_refuses_a_symlink_or_a_folder_at_the_path(workspace):
    directory = workspace / "alpha"
    files.make_dir(directory / SETTING)
    with pytest.raises(ValueError) as refused:
        lean_setting.write(directory, False)
    assert str(refused.value) == f"{SETTING} がファイルではないので書きません"
    files.remove_tree(directory / SETTING)
    files.make_symlink(directory / SETTING, directory / "other.yaml")
    with pytest.raises(ValueError) as refused:
        lean_setting.write(directory, False)
    assert str(refused.value) == f"{SETTING} の途中にシンボリックリンクがあるので書きません"


def test_new_file_is_readable_by_others_and_an_existing_one_keeps_its_mode(workspace):
    directory = workspace / "alpha"
    lean_setting.write(directory, False)
    assert files.stat(directory / SETTING).mode == 0o644
    files.chmod(directory / SETTING, 0o600)
    lean_setting.write(directory, True)
    assert files.stat(directory / SETTING).mode == 0o600


@pytest.mark.parametrize(
    ("text", "what"),
    [
        ("enabled:\n", "enabled の値が空なので"),
        ('enabled: ""\n', "enabled の値が空なので"),
        ("enabled: maybe\n", "enabled の値「maybe」は真偽ではないので"),
        ("enabled: 0\n", "enabled の値が真偽ではないので"),
    ],
    ids=["none", "empty-text", "word", "number"],
)
def test_value_problem_tells_what_is_wrong_and_what_can_be_written(workspace, text, what):
    write_setting(workspace / "alpha", text)
    assert lean_setting.read(workspace / "alpha")["problems"] == [
        {
            "key": "enabled",
            "reason": f"{what}、Lean を使う設定で動きます(書ける値: true・false)。",
        }
    ]


LIST_PROBLEM = (
    "1 行 1 列: ファイルの一番外側は「名前: 値」の形の項目の並びにしてください"
    "(箇条書きや 1 つの値だけのファイルは読み込めません)。"
)


def file_problem(directory: Path) -> str:
    """ファイルの問題 1 つだけのときの、共通の頭を除いた文。"""
    setting = lean_setting.read(directory)
    assert setting["enabled"] == {"value": True, "source": "default"}
    (problem,) = setting["problems"]
    assert problem["key"] == "file"
    head = f"{SETTING} を読めないので、Lean を使う設定で動きます。"
    assert problem["reason"].startswith(head)
    return problem["reason"].removeprefix(head)


def test_file_problem_tells_why_it_cannot_be_read(workspace):
    directory = workspace / "alpha"
    files.make_dir(directory / SETTING)
    assert file_problem(directory) == "ファイルではありません。"
    files.remove_tree(directory / SETTING)
    path = write_setting(directory, "")
    files.write_atomic(path, b"enabled: \xff\n")
    assert file_problem(directory) == "文字コードが UTF-8 ではありません。"
    files.write_text_atomic(path, "- false\n")
    assert file_problem(directory) == LIST_PROBLEM
    files.chmod(path, 0o000)
    assert file_problem(directory) == "ファイルを開けません。"


def test_file_up_to_the_limit_is_read_and_a_larger_one_is_not(workspace):
    directory = workspace / "alpha"
    text = "enabled: false\n"
    path = write_setting(directory, text + "#" * (lean_setting.MAX_BYTES - len(text)))
    assert files.stat(path).size == lean_setting.MAX_BYTES
    assert lean_setting.read(directory)["enabled"] == {"value": False, "source": "file"}
    files.append(path, b"#")
    assert file_problem(directory) == "ファイルが大きすぎます。"


def test_write_refuses_a_folder_swapped_for_a_link_between_the_checks(workspace, mem_dir):
    # 途中にリンクが無いことを確かめてから、行き先を解くまでの間に、フォルダが外へのリンクになった
    directory = workspace / "alpha"
    settings = directory / ".kiro" / "settings"
    outside = mem_dir / "elsewhere"
    files.make_dir(outside)

    def swap(operation: str, path: Path) -> None:
        if operation == "resolve" and path.name == "lean.yaml":
            files.FILES.before = lambda operation, path: None
            files.remove_tree(settings)
            files.make_symlink(settings, outside)

    files.make_dir(settings)
    files.FILES.before = swap
    with pytest.raises(ValueError) as refused:
        lean_setting.write(directory, False)
    assert (
        str(refused.value)
        == ".kiro/settings/lean.yaml がプロジェクトの外を指しているので書きません"
    )
    assert files.list_dir(outside) == []
