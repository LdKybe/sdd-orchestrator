"""kiro のプラグインの枠: plugin-host が取り込み、API の頭が /api/plugins/kiro になる。

プロジェクトに出す物は、プラグインの受け口が呼ぶ plugin_host.project_view と
plugin_settings.choose を直に呼んで確かめる。
"""

import sys
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from kiro_places import PLUGINS
from kiro_spec import files

from app import main, plugin_host, plugin_install, plugin_manifest, plugin_settings, sessions

KIRO = Path(__file__).resolve().parents[2]


def _kiro(reg):
    return [p for p in reg["plugins"] if p["manifest"].name == "kiro"]


def test_kiro_is_loaded_with_router(monkeypatch):
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    reg = plugin_host.load()
    assert "kiro" not in reg["rejected"]
    kiro = _kiro(reg)
    assert len(kiro) == 1
    assert kiro[0]["manifest"].api is True
    assert isinstance(kiro[0]["router"], APIRouter)


def test_router_is_included_under_plugin_prefix(monkeypatch):
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    reg = plugin_host.load()
    app = FastAPI()
    plugin_host.install_routes(app, reg)
    paths = set(app.openapi()["paths"])
    assert "/api/plugins/kiro/projects/{project}/specs" in paths
    assert "/api/plugins/kiro/sessions/{session_id}/summary" in paths


def test_giving_counts_changes_nothing_else_the_app_takes_in(monkeypatch):
    """件数を渡す関数を公開しても、本体が取り込む項目・画面・API は、公開する前と同じ数のまま。"""
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    reg = plugin_host.load(PLUGINS)
    assert "kiro" not in reg["rejected"]
    [kiro] = _kiro(reg)
    api = FastAPI()
    api.include_router(kiro["router"])
    calls = [(path, method) for path, on in api.openapi()["paths"].items() for method in on]
    assert [entry.id for entry in kiro["manifest"].sidebar] == ["documents", "specs", "qa"]
    assert (len(kiro["manifest"].pages), len(calls)) == (9, 22)


def test_backend_folder_is_put_on_import_path(monkeypatch):
    """サーバーのコードは自分のフォルダを読み込みの道に足す(純粋なパッケージを同じ名前で読むため)。"""
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    # 読み込みの道(インタープリターの状態。アプリの値ではない)から外して読み込み、試験の後に戻す
    saved = list(sys.path)
    sys.path[:] = [p for p in sys.path if p != str(KIRO / "backend")]
    try:
        plugin_host.load()
        assert str(KIRO / "backend") in sys.path
    finally:
        sys.path[:] = saved


# --- 実物のプラグインの置き場で: 画面とサイドバー、ほかのプラグインとの並び ---
# (3.2、imozuru-plugin からの確かめ直し)

SPEC_PAGES = {
    ("sidebar", "specs"),
    ("page", "specs"),
    ("page", "spec"),
    ("page", "spec-doc"),
    ("page", "steering"),
}


@pytest.fixture
def workspace(isolated_workspace, monkeypatch):
    """実物の置き場のプラグインを読み込む(isolated_workspace が試験の後に登録を戻す)。"""
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    files.make_dir(isolated_workspace / "alpha")
    plugin_host.set_current(plugin_host.load(PLUGINS))
    return isolated_workspace


def _items(view: dict, plugin: str) -> set[tuple[str, str]]:
    return {(i["kind"], i["id"]) for i in view["visible"] if i["plugin"] == plugin}


def test_specs_and_steering_are_not_reserved_by_the_app():
    assert "specs" not in plugin_manifest.RESERVED_SEGMENTS
    assert "steering" not in plugin_manifest.RESERVED_SEGMENTS
    assert "baseline" not in plugin_manifest.RESERVED_SEGMENTS


def test_kiro_shows_the_specs_sidebar_item_and_nine_pages(workspace):
    view = plugin_host.project_view("alpha")
    assert SPEC_PAGES <= _items(view, "kiro")
    pages = [i for i in view["visible"] if i["plugin"] == "kiro" and i["kind"] == "page"]
    paths = {i["id"]: i.get("path") for i in pages}
    assert paths == {
        "specs": "specs",
        "spec": "specs/:spec",
        "spec-doc": "specs/:spec/:doc",
        "qa": "qa",
        "qa-spec": "qa/:spec",
        "steering": "steering/:name",
        "baseline": "baseline",
        "baseline-feature": "baseline/:feature",
        "baseline-doc": "baseline/:feature/:doc",
    }
    # 並びは宣言の順
    assert [i["id"] for i in pages] == [
        "specs",
        "spec",
        "spec-doc",
        "qa",
        "qa-spec",
        "steering",
        "baseline",
        "baseline-feature",
        "baseline-doc",
    ]


def test_kiro_shows_one_section_on_each_screen_slot(workspace):
    view = plugin_host.project_view("alpha")
    kiro = [i for i in view["visible"] if i["plugin"] == "kiro" and i["kind"] == "slot"]
    slots = [(i["id"], i["slot"]) for i in kiro]
    assert slots == [
        ("summary", "project.sections"),
        ("impl-flow", "project-settings.sections"),
        ("lean", "project-settings.sections"),
        ("qa", "chat.panel"),
        ("orchestration", "chat.start"),
    ]


def test_disabling_imozuru_keeps_kiro_items(workspace):
    before = plugin_host.project_view("alpha")
    assert SPEC_PAGES <= _items(before, "kiro")

    registered = plugin_host.registered(plugin_host.current())
    plugin_settings.choose(registered, "alpha", "imozuru", False)
    after = plugin_host.project_view("alpha")

    assert _items(after, "imozuru") == set()
    assert _items(after, "kiro") == _items(before, "kiro")


def test_sidebar_is_ordered_by_plugin_name_reports_before_specs(workspace):
    view = plugin_host.project_view("alpha")
    sidebar = [(i["plugin"], i["label"]) for i in view["visible"] if i["kind"] == "sidebar"]
    assert sidebar.index(("imozuru", "レポート")) < sidebar.index(("kiro", "スペック"))


def test_the_skills_are_input_candidates_while_the_plugin_is_enabled(isolated_workspace):
    files.make_dir(isolated_workspace / "alpha")
    sessions.remember("s1", "alpha")
    names = {c["name"] for c in main.session_commands("s1")}
    assert {"kiro:orchestration", "kiro:spec-init", "kiro:impl"} <= names
    registered = plugin_host.registered(plugin_host.current())
    plugin_settings.choose(registered, "alpha", "kiro", False)
    assert not any(c["name"].startswith("kiro:") for c in main.session_commands("s1"))


def test_starting_puts_nothing_of_kiro_in_the_project(workspace):
    plugin_install.sync_safely("alpha")
    items = {item["key"] for item in plugin_install.view("alpha")["items"]}
    assert items == {"file:.claude/skills/imozuru"}  # ほかのプラグインは、今のとおり入れる
    placed = {path.name for path in files.list_dir(workspace / "alpha/.claude/skills")}
    assert placed == {"imozuru"}
    assert not files.exists(workspace / "alpha/.kiro")
    assert not files.exists(workspace / "alpha/.claude/hooks")
