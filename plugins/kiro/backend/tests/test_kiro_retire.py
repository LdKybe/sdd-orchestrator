"""retire: プロジェクトに入れてある、kiro の古いスキル・決まり・ひな形・フックの写しを片づける。

前の版が入れたのと同じ形(写しのファイル、フックの設定、入れた物の記録)を置いてから走らせる。
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files

import app.main  # noqa: F401 - プラグインのサーバーを読み込む
from app import plugin_host, plugin_install_store, plugin_settings, store
from app.plugin_install_manifest import file_digest, hook_digest

retire = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.retire")

SKILL = ".claude/skills/kiro-impl"
REVIEW = ".claude/skills/kiro-review"
RULES = ".kiro/settings/rules"
HOOK = ".claude/hooks/qa-check"
OTHER_HOOK = ".claude/hooks/wording-check"
SETTINGS = ".claude/settings.json"
OWN_HOOK = {"type": "command", "command": "echo own"}


@pytest.fixture(autouse=True)
def alpha(isolated_workspace: Path) -> Path:
    folder = isolated_workspace / "alpha"
    files.make_dir(folder)
    return folder


def record(key: str, digest: str, project: str = "alpha", plugin: str = "kiro") -> None:
    entry = {"plugin": plugin, "version": "1.13.1", "digest": digest, "at": 1.0}
    plugin_install_store.write(project, {key: entry})  # type: ignore[dict-item]


def records(project: str = "alpha") -> set[str]:
    return set(plugin_install_store.read(project))


def copy(root: Path, path: str, project: str = "alpha") -> Path:
    """前の版が入れた、ファイルの入ったフォルダ。"""
    folder = root / path
    files.make_dir(folder / "rules")
    files.write_text_atomic(folder / "SKILL.md", f"# {path}\n")
    files.write_text_atomic(folder / "rules/a.md", "a\n")
    record(f"file:{path}", file_digest(folder), project)
    return folder


def command(path: str) -> str:
    return f'"$CLAUDE_PROJECT_DIR"/{path}'


def hook(root: Path, path: str = HOOK) -> Path:
    """前の版が入れたフックと、その設定。"""
    script = root / path
    files.make_dir(script.parent)
    files.write_text_atomic(script, "#!/bin/sh\n")
    settings = read_settings(root)
    groups = settings.setdefault("hooks", {}).setdefault("PostToolUse", [])
    entry = {"type": "command", "command": command(path), "timeout": 30}
    groups.append({"matcher": "Write|Edit|MultiEdit", "hooks": [entry]})
    write_settings(root, settings)
    place = {"event": "PostToolUse", "matcher": "Write|Edit|MultiEdit"}
    registration = {**place, "command": command(path), "timeout": 30}
    record(f"hook:{path}", hook_digest(files.read_bytes(script), registration))
    return script


def read_settings(root: Path) -> dict[str, Any]:
    path = root / SETTINGS
    return json.loads(files.read_text(path)) if files.exists(path) else {}


def write_settings(root: Path, settings: dict[str, Any]) -> None:
    files.write_text_atomic(root / SETTINGS, json.dumps(settings))


def placed(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in files.walk(root) if files.is_file(p)}


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_untouched_copies_are_removed(alpha) -> None:
    for path in (SKILL, RULES):
        copy(alpha, path)
    hook(alpha)
    files.make_dir(alpha / ".claude/skills/mine")
    files.write_text_atomic(alpha / ".claude/skills/mine/SKILL.md", "自分の物\n")
    files.write_text_atomic(alpha / ".kiro/settings/lean.yaml", "enabled: true\n")
    retire.run()
    kept = {".claude/skills/mine/SKILL.md", ".kiro/settings/lean.yaml", SETTINGS}
    assert placed(alpha) == kept
    assert not files.exists(alpha / SKILL)
    assert not read_settings(alpha).get("hooks")
    assert records() == set()


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_a_copy_the_user_changed_is_kept_and_named(alpha, caplog) -> None:
    changed, untouched = copy(alpha, SKILL), copy(alpha, REVIEW)
    files.write_text_atomic(changed / "SKILL.md", "直した\n")
    script, plain = hook(alpha), hook(alpha, OTHER_HOOK)
    files.write_text_atomic(script, "#!/bin/sh\n# 直した\n")
    retire.run()
    assert files.read_text(changed / "SKILL.md") == "直した\n"
    assert files.exists(script)
    assert (files.exists(untouched), files.exists(plain)) == (False, False)
    [group] = read_settings(alpha)["hooks"]["PostToolUse"]
    assert [entry["command"] for entry in group["hooks"]] == [command(HOOK)]
    assert "alpha" in caplog.text and SKILL in caplog.text and HOOK in caplog.text
    assert REVIEW not in caplog.text
    assert records() == set()


def test_running_again_changes_nothing(alpha, caplog) -> None:
    copy(alpha, SKILL)
    files.write_text_atomic(copy(alpha, REVIEW) / "SKILL.md", "直した\n")
    hook(alpha)
    retire.run()
    before = {name: files.stat(alpha / name).mtime_ns for name in placed(alpha)}
    caplog.clear()
    retire.run()
    assert {name: files.stat(alpha / name).mtime_ns for name in placed(alpha)} == before
    assert caplog.text == ""


def test_other_settings_stay(alpha) -> None:
    hook(alpha)
    settings = read_settings(alpha)
    settings["model"] = "opus"
    settings["hooks"]["PostToolUse"][0]["hooks"].append(OWN_HOOK)
    settings["hooks"]["Stop"] = [{"hooks": [OWN_HOOK]}]
    write_settings(alpha, settings)
    retire.run()
    settings["hooks"]["PostToolUse"][0]["hooks"] = [OWN_HOOK]
    assert read_settings(alpha) == settings


def test_copies_without_a_record_of_kiro_are_not_touched(alpha) -> None:
    copy(alpha, SKILL)
    plugin_install_store.forget("alpha")
    folder = copy(alpha, REVIEW)
    record(f"file:{REVIEW}", file_digest(folder), plugin="research")
    copy(alpha, ".claude/skills/other")  # 前の版の一覧に無い物
    before = placed(alpha)
    retire.run()
    assert placed(alpha) == before
    assert records() == {f"file:{REVIEW}", "file:.claude/skills/other"}


def test_a_project_without_kiro_keeps_its_copies(alpha) -> None:
    copy(alpha, SKILL)
    record("role:統括者", "sha256:x")
    record("unit:標準のユニット", "sha256:x")
    record("role:調べる人", "sha256:x", plugin="research")
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), "alpha", "kiro", False)
    retire.run()
    assert files.exists(alpha / SKILL)
    assert records() == {f"file:{SKILL}", "role:調べる人"}
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), "alpha", "kiro", True)
    retire.run()
    assert not files.exists(alpha / SKILL)
    assert records() == {"role:調べる人"}


def test_a_copy_that_is_already_gone_is_forgotten(alpha) -> None:
    record(f"file:{SKILL}", "sha256:x")
    script = hook(alpha)
    files.remove(script)  # スクリプトだけを消した。残った設定は、無いファイルを指す
    retire.run()
    assert not read_settings(alpha).get("hooks")
    assert records() == set()


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_a_failed_removal_is_tried_again(alpha, isolated_workspace, caplog) -> None:
    beta = isolated_workspace / "beta"
    files.make_dir(beta)
    folder = copy(alpha, SKILL)
    copy(beta, SKILL, "beta")
    files.chmod(folder.parent, 0o500)
    retire.run()
    assert "alpha" in caplog.text
    assert files.exists(folder)
    assert not files.exists(beta / SKILL)
    assert (records("alpha"), records("beta")) == ({f"file:{SKILL}"}, set())
    files.chmod(folder.parent, 0o700)
    retire.run()
    assert not files.exists(folder)
    assert records("alpha") == set()


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_a_removal_that_stopped_halfway_is_finished(alpha) -> None:
    folder = copy(alpha, SKILL)
    files.chmod(folder / "rules", 0o500)  # 中のファイルを消せない
    retire.run()
    left = [path for path in files.walk(folder.parent) if path.name == "rules"]
    assert records() == {f"file:{SKILL}"}
    for path in left:
        files.chmod(path, 0o700)
    retire.run()
    assert files.list_dir(folder.parent) == []
    assert records() == set()


def test_settings_that_cannot_be_read_keep_the_hook_for_the_next_start(alpha) -> None:
    script = hook(alpha)
    text = files.read_text(alpha / SETTINGS)
    files.write_text_atomic(alpha / SETTINGS, "{")
    retire.run()
    assert files.exists(script)
    assert records() == {f"hook:{HOOK}"}
    files.write_text_atomic(alpha / SETTINGS, text)
    retire.run()
    assert not files.exists(script)
    assert records() == set()


@pytest.mark.boundary
@pytest.mark.usefixtures("real_files")
def test_a_link_in_the_way_is_not_followed(alpha, isolated_workspace) -> None:
    outside = isolated_workspace.parent / "outside"
    folder = copy(outside, "skills/kiro-impl")
    files.make_dir(alpha / ".claude")
    files.make_symlink(alpha / ".claude/skills", outside / "skills")
    record(f"file:{SKILL}", file_digest(folder))
    retire.run()
    assert files.exists(folder / "SKILL.md")


def test_the_mark_of_the_adopted_projects_is_removed(alpha) -> None:
    mark = store.STORE.with_name("kiro-adopted.json")
    files.make_dir(mark.parent)
    files.write_text_atomic(mark, '{"version": 1, "pending": []}')
    retire.run()
    assert not files.exists(mark)


def test_a_broken_record_file_does_not_stop_the_start(alpha, caplog) -> None:
    folder = copy(alpha, SKILL)
    files.write_text_atomic(plugin_install_store.PATH, "{")
    retire.run()
    assert files.exists(folder)
    assert "plugin-installs.json" in caplog.text
