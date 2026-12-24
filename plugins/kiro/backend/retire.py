"""プロジェクトに入れてある、kiro の古いスキル・決まり・ひな形・フックの写しを片づける。

前の版は、これらを原本からプロジェクトに写し、写した物の中身の印を記録していた
(app.plugin_install_store)。印が今の中身と同じ写しだけを消す。利用者が変えた写しは残し、名前を
警告に出す。消した物と残した物の記録は外し、消せなかった物の記録は残して、次の起動でやり直す。
"""

from __future__ import annotations

import logging
from pathlib import Path

from app import files, plugin_host, plugin_install_items, plugin_install_store, projects, store
from app.plugin_install_manifest import file_digest, hook_digest

logger = logging.getLogger(__name__)

PLUGIN = "kiro"
# 前の版の plugin.json にあった、写しの場所
SKILLS = (
    "kiro-debug",
    "kiro-discovery",
    "kiro-impl",
    "kiro-review",
    "kiro-spec-batch",
    "kiro-spec-design",
    "kiro-spec-init",
    "kiro-spec-quick",
    "kiro-spec-requirements",
    "kiro-spec-status",
    "kiro-spec-tasks",
    "kiro-steering",
    "kiro-steering-custom",
    "kiro-validate-design",
    "kiro-validate-gap",
    "kiro-validate-impl",
    "kiro-verify-completion",
)
FILES = (
    *(f".claude/skills/{name}" for name in SKILLS),
    ".kiro/settings/rules",
    ".kiro/settings/templates",
)
HOOKS = tuple(
    f".claude/hooks/{name}" for name in ("qa-check", "requirements-check", "wording-check")
)
# 今ある物を記録し終えたかの、前の版の印
ADOPTED = "kiro-adopted.json"


def run() -> None:
    """片づける。例外を外に出さない(起動を止めない)。"""
    try:
        files.remove(store.STORE.with_name(ADOPTED), missing_ok=True)
        counts = [_retire_safely(project) for project in projects.names()]
    except Exception:  # noqa: BLE001 - 起動を止めない。次の起動でやり直す
        logger.warning("kiro の古い写しを片づけられませんでした", exc_info=True)
        return
    removed, kept = (sum(numbers) for numbers in zip((0, 0), *counts, strict=True))
    if removed or kept:
        logger.info("kiro の古い写しを片づけました: 消した物 %d 個、残した物 %d 個", removed, kept)


def _retire_safely(project: str) -> tuple[int, int]:
    """1 つのプロジェクトを片づけ、消した写しと残した写しの数を返す。"""
    try:
        return _retire(project)
    except Exception:  # noqa: BLE001 - ほかのプロジェクトを続け、次の起動でやり直す
        logger.warning("%s の kiro の古い写しを片づけられませんでした", project, exc_info=True)
        return 0, 0


def _retire(project: str) -> tuple[int, int]:
    records = {
        key: record["digest"]
        for key, record in plugin_install_store.read(project).items()
        if record["plugin"] == PLUGIN
    }
    # ロールとユニットは、記録だけが残っている(物は本体の移し替えが消した)
    done = [key for key in records if key.startswith(("role:", "unit:"))]
    removed: list[str] = []
    changed: list[str] = []
    if records and plugin_host.is_enabled(project, PLUGIN):
        root = files.resolve(projects.directory(project))
        for path in (*FILES, *HOOKS):
            key = f"{'hook' if path in HOOKS else 'file'}:{path}"
            if key not in records:
                continue
            try:
                same = _remove(root, path, records[key])
            except (OSError, plugin_install_items.WriteFailed):
                logger.warning("%s の %s を消せませんでした", project, path, exc_info=True)
                continue
            done.append(key)
            (removed if same else changed).append(path)
    if changed:
        logger.warning(
            "%s の次の物は、中身が変えられていたので残しました: %s", project, "、".join(changed)
        )
    plugin_install_store.remove(project, done)
    return len(removed), len(changed)


def _remove(root: Path, path: str, digest: str) -> bool:
    """入れたときの中身のままの写しを消す。変えられていて残したら偽。

    消せなければ OSError。検査の設定を読めなければ WriteFailed。
    """
    try:
        target = plugin_install_items.target_of(root, path)
    except plugin_install_items.WriteFailed:  # 途中にシンボリックリンクがある。写しではない
        return False
    if path in HOOKS:
        registration = plugin_install_items.hook_registration(root, path)
        if files.exists(target):
            if (
                not files.is_file(target)
                or hook_digest(files.read_bytes(target), registration) != digest
            ):
                return False
            files.remove(target)
        # 設定だけが残ると、無いスクリプトを呼び続ける。スクリプトのあとに外し、失敗したら次に外す
        plugin_install_items.unregister_hook(root, path)
        return True
    if files.exists(target):
        linked = files.is_dir(target) and any(files.is_symlink(p) for p in files.walk(target))
        if linked or file_digest(target) != digest:
            return False
    _delete(target)
    return True


def _delete(target: Path) -> None:
    """名前を変えてから消す。途中で止まっても、残りを変えられた写しと取り違えずに、次で消せる。"""
    leaving = target.with_name(f".{target.name}.retired")
    if files.is_dir(leaving):
        files.remove_tree(leaving)
    if files.is_dir(target):
        files.rename(target, leaving)
        files.remove_tree(leaving)
    else:
        files.remove(target, missing_ok=True)
