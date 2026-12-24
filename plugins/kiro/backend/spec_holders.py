"""スペックを進めている会話の記録と、端末に通知した待ちの覚えの保存。

「どの会話がそのスペックを進めているか」は、この記録と本体の会話の項目だけから、規則
(kiro_spec.holders)で決める。

記録は、プロジェクトごとに 1 つのファイル(`<CLAUDE_CONFIG_DIR>/web-chat/spec-holders/` の下の
`<プロジェクト>.json`)に置く。壊れていたら空として扱う。
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, TypedDict

from kiro_spec import guard, holders, qa_store, specs
from kiro_spec.attention import Waits
from kiro_spec.holders import Holder
from kiro_spec.specs import WorkInfo

from app import (
    chats,
    clock,
    files,
    handoff_tools,
    notify_tool,
    plugin_host,
    project_dirs,
    projects,
    store,
    titles,
    write_watch,
)

from .store_view import VIEW

logger = logging.getLogger(__name__)

VERSION = 1
FOLDER = "spec-holders"
# 作業場の直下のプロジェクト(名前が空)の、記録のファイルの名前
ROOT_NAME = "_root"


class SpecOwner(TypedDict):
    """スペックを進めている会話の、画面に返す形。"""

    # 会話の id
    agent: str
    # 会話の題
    name: str
    # 終了したか(終了した会話は読めるが、送れない)
    ended: bool
    # 統括の印があるか
    orchestrating: bool


class Written(NamedTuple):
    """会話が書いたスペックのファイル。"""

    project: str
    spec: str
    name: str  # specs.written_file の返すファイルの名前


class Used(NamedTuple):
    """使うスペックの場所。"""

    directory: Path
    # 進めている会話。本体でアーカイブ済みか、進めている会話が無ければ None
    work: WorkInfo | None


class QaPlace(NamedTuple):
    """会話の画面に出すスペックの、QA の記録の場所。"""

    directory: Path
    # 画面でそのフォルダのスペックを開くときの、進めている会話の id。プロジェクトのフォルダなら None
    agent: str | None


class Record(TypedDict):
    version: int
    holders: dict[str, Holder]
    # 端末に通知した待ちの覚え
    seen: dict[str, Waits]


def on_write(session_id: str, path: str, tool: str) -> None:
    """会話の書き込みの知らせを受け、進めている会話を記録する(kiro_spec.holders.take)。

    記録に失敗しても、書き込みは成功のまま(警告に残し、次に書いたときにまた試す)。
    """
    try:
        found = written(session_id, path)
        if found is not None:
            _take(found.project, found.spec, session_id)
    except Exception:  # noqa: BLE001 - 記録の失敗で、会話の出来事の書き込みを止めない
        logger.warning(
            "書き込みから、進めている会話を記録できませんでした: %s", path, exc_info=True
        )


def written(session_id: str, path: str) -> Written | None:
    """会話が書いた道筋がスペックのファイルなら、そのスペック。

    kiro が無効のプロジェクトでは None。
    """
    if specs.SPECS_DIR not in path:  # 大きい保存データを、ほかの書き込みのたびに読まない
        return None
    chat = chats.get(session_id, VIEW)
    if chat is None or not _enabled(chat.project):
        return None
    try:
        found = specs.written_file(_worktree(chat) or projects.directory(chat.project), path)
    except (ValueError, OSError):
        return None
    return None if found is None else Written(chat.project, *found)


def on_spawn(child: str, parent: str, project: str, spec: str | None) -> None:
    """起動の道具の知らせを受け、スペックの名前が付いていれば、子の会話を、そのスペックを進めて
    いる会話として記録する(kiro_spec.holders.take)。

    起動した親の会話に統括の印があれば、印のある会話が書いたときと同じ扱いにする(統括者が名前を
    指定した起動は、統括者による引き継ぎと同じ)。kiro が無効のプロジェクトでは何もしない。
    """
    if spec is None or not _enabled(project):
        return
    _take(project, spec, child, marked=orchestrating(parent))


def _take(project: str, spec: str, session_id: str, *, marked: bool | None = None) -> None:
    """会話を、スペックを進めている会話として記録する。引き継がないときは何も書かない。
    `marked` を省くと、その会話に統括の印があるかで決める。"""
    moment = datetime.fromtimestamp(clock.now(), UTC).isoformat(timespec="milliseconds")
    holder: Holder = {"session": session_id, "at": moment.replace("+00:00", "Z")}

    def put(record: Record) -> bool:
        before = record["holders"]
        by_orchestrator = orchestrating(session_id) if marked is None else marked
        record["holders"] = holders.take(
            before, _ended(_chats(project)), by_orchestrator, spec, holder
        )
        return record["holders"] != before

    _edit(project, put)


def adopt(project: str, owners: holders.Holders) -> int:
    """前の版の仕事の記録の担当を、進めている会話の記録に合わせる(kiro_spec.holders.adopt)。
    移した担当の数を返す。

    記録を読めないか書けなければ OSError。
    """

    moved: list[str] = []

    def put(record: Record) -> bool:
        before = record["holders"]
        record["holders"] = after = holders.adopt(owners, before, _ended(_chats(project)))
        moved.extend(spec for spec, holder in after.items() if holder != before.get(spec))
        return bool(moved)

    _edit(project, put)
    return len(moved)


def _enabled(project: str) -> bool:
    return bool(project) and plugin_host.is_enabled(project, "kiro")


def _chats(project: str) -> dict[str, chats.Chat]:
    """プロジェクトの会話(id ごと)。"""
    return {chat.session_id: chat for chat in chats.listed(VIEW) if chat.project == project}


def _ended(found: Mapping[str, chats.Chat]) -> dict[str, bool]:
    return {session: chat.ended for session, chat in found.items()}


def _leader(project: str, spec: str) -> chats.Chat | None:
    """スペックを進めている会話。消えた会話は数えない。"""
    found = _chats(project)
    now = holders.leader(_load(project)["holders"], _ended(found), spec)
    return found[now["session"]] if now is not None else None


def _title(session_id: str) -> str:
    return titles.get(session_id) or holders.UNTITLED


def owner_of(project: str, spec: str) -> SpecOwner | None:
    """スペックを進めている会話を、画面に返す形で。"""
    chat = _leader(project, spec)
    if chat is None:
        return None
    return {
        "agent": chat.session_id,
        "name": _title(chat.session_id),
        "ended": chat.ended,
        "orchestrating": orchestrating(chat.session_id),
    }


def working_tree(project: str, spec: str) -> Path | None:
    """スペックを進めている会話(終了していない物)の作業用フォルダ。

    フォルダが無い・片づいた・そのスペックがまだ無いなら None。
    """
    chat = _leader(project, spec)
    return _copy_of(chat, spec) if chat is not None and not chat.ended else None


def used(project: str, spec: str) -> Used:
    """使うスペックの場所。

    本体でアーカイブ済みなら本体、次に、進めている会話の作業用フォルダ、どちらでもなければ本体。
    """
    main = project_dirs.directory(project)
    chat = None if specs.is_archived(main, spec) else _leader(project, spec)
    if chat is None or chat.ended:
        return Used(main, None)
    tree = _copy_of(chat, spec)
    title = _title(chat.session_id)
    work: WorkInfo = {"session": chat.session_id, "title": title, "worktree": tree is not None}
    return Used(tree or main, work)


def _copy_of(chat: chats.Chat, spec: str) -> Path | None:
    """スペックのある、会話の作業用フォルダ。"""
    tree = _worktree(chat)
    return tree if tree is not None and specs.exists(tree, spec) else None


def led_by(session_id: str) -> list[tuple[str, str]]:
    """会話が進めているスペックの、(プロジェクト, スペック) の並び。"""
    chat = chats.get(session_id, VIEW)
    if chat is None or not _enabled(chat.project):
        return []
    project = chat.project
    names = holders.led_by(_load(project)["holders"], _ended(_chats(project)), session_id)
    return [(project, name) for name in names]


def shown_for(session_id: str) -> list[tuple[str, str]]:
    """会話の画面に出すスペックの、(プロジェクト, スペック) の並び(記録した順)。

    その会話、同じ仕事の会話、下の会話(chats.related_in)のどれかが進めているスペック。
    """
    chat = chats.get(session_id, VIEW)
    if chat is None or not _enabled(chat.project):
        return []
    project = chat.project
    # 保存データは、変わっていなければ読み直さない写し(VIEW)から読む
    related = set(chats.related_in(VIEW.load(), session_id))
    record, ended = _load(project)["holders"], _ended(_chats(project))
    return [
        (project, spec)
        for spec in record
        if (now := holders.leader(record, ended, spec)) is not None and now["session"] in related
    ]


def qa_place(session_id: str, spec: str) -> QaPlace | None:
    """会話の画面で、スペックの QA の記録を読み書きするフォルダと、そこで動く会話。

    スペックを進めている会話の作業フォルダ(記録どおりの作業用フォルダ、無ければ本体)。会話が
    終了していても同じ。会話の画面に出すスペック(shown_for)でなければ None で、呼ぶ側はその会話
    自身の作業フォルダで扱う。
    進めている会話は同じプロジェクトの会話に限るので、ほかのプロジェクトのフォルダには届かない。
    """
    project = next((project for project, name in shown_for(session_id) if name == spec), None)
    leader = _leader(project, spec) if project is not None else None
    if leader is None:
        return None
    if leader.worktree:
        return QaPlace(Path(leader.worktree), leader.session_id)
    try:
        return QaPlace(project_dirs.directory(project), None)
    except LookupError:  # プロジェクトが消えた
        return None


def qa_directory(session_id: str, spec: str) -> Path | None:
    """会話の画面で、スペックの QA の記録を読み書きするフォルダ(qa_place)。"""
    place = qa_place(session_id, spec)
    return place.directory if place is not None else None


def project_rows(project: str) -> list[specs.SpecSummary]:
    """プロジェクトのスペック一覧の行。プロジェクトが無ければ LookupError。

    本体でアーカイブ済みのスペックは、終わらせていない会話の作業用フォルダに残っていても、本体の
    行にする。
    """
    directory = project_dirs.directory(project)
    record, found = _load(project)["holders"], _chats(project)
    ended = _ended(found)
    tree = []
    for name in record:
        now = holders.leader(record, ended, name)
        if now is None or ended[now["session"]] or specs.is_archived(directory, name):
            continue
        located = _located(directory, found[now["session"]], name)
        if located is not None:
            tree.append(located)
    return holders.list_rows(specs.list_specs(directory), tree, record, ended, titles.all_titles())


def _located(directory: Path, chat: chats.Chat, name: str) -> holders.Located | None:
    """会話の作業用フォルダから、読めなければ本体から読んだスペック。どちらにも無ければ None。"""
    tree = _worktree(chat)
    for folder in (tree, directory):
        if folder is None:
            continue
        try:
            spec = specs.get_summary(folder, name)
        except (ValueError, OSError):
            if folder is tree:
                logger.warning("作業用フォルダのスペックを読めません: %s (%s)", tree, name)
            continue
        return {"session": chat.session_id, "spec": spec, "worktree": folder is tree}
    return None


def _worktree(chat: chats.Chat) -> Path | None:
    """会話の作業用フォルダ。無い・片づいたなら None。"""
    return Path(chat.worktree) if chat.worktree and files.is_dir(Path(chat.worktree)) else None


def orchestrating(session_id: str) -> bool:
    """統括の印のある会話か。"""
    return files.exists(guard.marks_dir(os.environ) / session_id)


# --- 記録のファイル ---


def _path(project: str) -> Path:
    """記録のファイル。会話の一覧と同じ volume に置く(アプリの更新後も残る)。"""
    if project and not projects.NAME.fullmatch(project):
        raise ValueError(f"not a project name: {project!r}")
    return store.STORE.with_name(FOLDER) / f"{project or ROOT_NAME}.json"


def _empty() -> Record:
    return {"version": VERSION, "holders": {}, "seen": {}}


def _load(project: str) -> Record:
    """記録を読む。無ければ空、読めないか壊れていれば警告を残して空。"""
    path = _path(project)
    try:
        return _read(path)
    except OSError:
        logger.warning("進めている会話の記録を読めません。空として扱います: %s", path)
        return _empty()


def _read(path: Path) -> Record:
    """記録を読む。無ければ空、壊れていれば警告を残して空。読めなければ OSError。"""
    try:
        return _checked(json.loads(files.read_text(path)))
    except (FileNotFoundError, NotADirectoryError):
        return _empty()
    except (ValueError, TypeError, KeyError):
        logger.warning("進めている会話の記録が壊れています。空として扱います: %s", path)
        return _empty()


def _checked(data: Any) -> Record:
    """読んだ中身の形を確かめる。違えば ValueError・TypeError・KeyError。"""
    if data["version"] != VERSION:
        raise ValueError(data["version"])
    found: dict[str, Holder] = {}
    for spec, entry in _table(data["holders"]).items():
        if not isinstance(entry["session"], str):
            raise ValueError(entry)
        datetime.fromisoformat(entry["at"])
        found[spec] = {"session": entry["session"], "at": entry["at"]}
    seen: dict[str, Waits] = {}
    for spec, entry in _table(data["seen"]).items():
        if not isinstance(entry["questions"], list):
            raise ValueError(entry)
        seen[spec] = {
            "approval": entry["approval"] is True,
            "questions": [str(question) for question in entry["questions"]],
        }
    return {"version": VERSION, "holders": found, "seen": seen}


def _table(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(value)
    return value


def watch(project: str, spec: str) -> None:
    """スペックの待ちの覚えが無ければ、「待ちなし」で作る。"""
    if spec in _load(project)["seen"]:
        return

    def put(record: Record) -> bool:
        record["seen"].setdefault(spec, {"approval": False, "questions": []})
        return True

    _edit(project, put)


def update_seen(project: str, spec: str, change: Callable[[Waits], Waits]) -> None:
    """通知した待ちの覚えを、錠の中で change の返した物に替える。覚えの無いスペックは変えない。"""
    if spec not in _load(project)["seen"]:
        return

    def put(record: Record) -> bool:
        if spec not in record["seen"]:
            return False
        record["seen"][spec] = change(record["seen"][spec])
        return True

    _edit(project, put)


def watched() -> list[tuple[str, str]]:
    """待ちの覚えのある (プロジェクト, スペック) の全部。消えたプロジェクトは入れない。"""
    return [
        (project, spec)
        for project in projects.names()
        if plugin_host.is_enabled(project, "kiro")
        for spec in _load(project)["seen"]
    ]


def _edit(project: str, change: Callable[[Record], bool]) -> None:
    """錠の中で記録を読み直し、change が変えたら(真を返したら)置き換える。

    読めない・書けないときは OSError(読めなかった記録を、空で上書きしない)。
    """
    path = _path(project)
    files.make_dir(path.parent)
    with files.lock(path.parent):
        record = _read(path)
        if not change(record):
            return
        text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        qa_store.replace_file(path.parent, path.name, text)


write_watch.register(on_write)
handoff_tools.on_spawn(on_spawn)
notify_tool.register(orchestrating)  # 端末へ通知を出せるのは、統括の印のある会話だけ
