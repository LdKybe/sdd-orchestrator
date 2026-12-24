"""会話の QA の記録・スペック・QA の未回答の数。

スペックは、その会話か、同じ仕事の会話か、下の会話が進めている物(spec_holders.shown_for)。
会話の記録は読まない。QA の記録は、スペックを進めている会話の作業フォルダにある物を候補として
並べて返し、会話の画面の QA のボタンは、先頭の QA に答える画面を開く。
会話の画面は、出来事の番号が変わるたびにこれを取り直す。
"""

from pathlib import Path
from typing import TypedDict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from kiro_spec import attention, qa_store, specs

from app import chats, files, project_dirs, runs, sessions

from . import spec_holders
from .routes import NO_STORE, yaml_packages_or_503
from .store_view import VIEW

router = APIRouter(dependencies=[Depends(yaml_packages_or_503)])


class ConversationQa(TypedDict):
    path: str  # `.kiro/specs/<name>/qa`(表示と送信メッセージに使う)
    folder: str  # 会話の QA の口に送るフォルダ(会話の作業フォルダからの相対)
    revision: int  # QA の記録のファイルの更新時刻の最大(ナノ秒)。読み直しの合図


class QaCandidate(ConversationQa):
    """会話の QA のボタンで開ける QA の記録 1 つ。"""

    # スペックの名前
    name: str
    # 未回答の質問の数
    unanswered: int
    # その会話がスペックを進めているか
    own: bool
    # QA に答える画面を開くときに `?agent=` に付ける会話の id。プロジェクトのフォルダの記録なら None
    agent: str | None


class ConversationKiro(TypedDict):
    # 候補の先頭。無ければ None
    qa: ConversationQa | None
    # QA のボタンで開く候補。先頭を開く
    qas: list[QaCandidate]
    specs: list[str]
    # 候補の先頭の未回答の質問の数。候補が無ければ None
    unanswered: int | None
    # 統括の印のある会話か
    orchestrating: bool
    # 会話の作業用フォルダのスペックを開くときに `?agent=` に付ける id。無いか会話が終了したら None
    worktree_agent: str | None


def _exists(session_id: str) -> bool:
    """会話があるか。画面から始めた会話か、本体の会話の口と同じく、ログか本体の記録があれば有る。"""
    if chats.get(session_id, VIEW) is not None:
        return True
    if runs.has_log(session_id):
        return True
    try:
        if files.is_file(sessions.record(session_id)):
            return True
    except ValueError:  # 会話のプロジェクトが消えた
        pass
    return sessions.session_exists(session_id)


def _opens_worktree(chat: chats.Chat) -> bool:
    """スペックを作業用フォルダの写しで開くか。終了した会話の作業用フォルダは、残っていても使わない。"""
    return not chat.ended and bool(chat.worktree) and files.is_dir(Path(chat.worktree))


def _qa_revision(directory: Path, spec: str) -> int | None:
    """QA の記録のファイルの更新時刻の最大(ナノ秒)。記録のフォルダが無ければ None。"""
    try:
        folder = qa_store.FileQaStore(directory).directory(spec)
        entries = files.list_dir(folder)
    except (qa_store.NotFound, OSError):
        return None
    latest = 0
    for entry in entries:
        if entry.name not in (qa_store.INTERVIEW_FILE, qa_store.INDEX_FILE) and not (
            qa_store.QUESTION_LIKE.fullmatch(entry.name)
        ):
            continue
        try:
            latest = max(latest, files.stat(entry, follow=False).mtime_ns)
        except OSError:
            continue
    return latest


def _folder(chat: chats.Chat, main: Path) -> Path:
    """会話の作業フォルダ。記録どおりの作業用フォルダ(片づいたあとも同じ道筋)、無ければ本体。
    会話の QA の口(sessions.locate)と同じフォルダにする。"""
    return Path(chat.worktree) if chat.worktree else main


def _candidates(chat: chats.Chat, names: list[str]) -> list[QaCandidate]:
    """QA の記録があるスペックを、QA のボタンで開く順に並べる。

    記録は、スペックを進めている会話の作業フォルダ(spec_holders.qa_place)の物。上の会話でも、
    進めている会話の記録を出す。agent も同じ会話から決める。進めている会話が分からなければ、
    この会話自身の作業フォルダの記録を、agent なしで出す。
    アーカイブ済みのスペックは入れない。作業用フォルダが片づいた会話では、記録が無いので出さない。
    """
    try:
        main = project_dirs.directory(chat.project)
    except LookupError:  # 会話のプロジェクトが消えた
        return []
    found: list[QaCandidate] = []
    for name in names:
        place = spec_holders.qa_place(chat.session_id, name)
        directory, agent = place if place is not None else (_folder(chat, main), None)
        if specs.is_archived(main, name) or specs.is_archived(directory, name):
            continue
        revision = _qa_revision(directory, name)
        if revision is None:
            continue
        path = f"{specs.SPECS_DIR}/{name}/{qa_store.QA_DIR}"
        found.append(
            {
                "name": name,
                "unanswered": len(qa_store.FileQaStore(directory).summary(name).unanswered),
                "own": True,
                "agent": agent,
                "path": path,
                "folder": path,
                "revision": revision,
            }
        )
    return attention.panel_order(found)


@router.get("/sessions/{session_id}/summary")
def get_summary(session_id: str, response: Response) -> ConversationKiro:
    try:
        runs.validate_session_id(session_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=NO_STORE) from exc
    if not _exists(session_id):
        raise HTTPException(404, "not found", headers=NO_STORE)
    names = [spec for _, spec in spec_holders.shown_for(session_id)]
    chat = chats.get(session_id, VIEW)
    candidates = _candidates(chat, names) if chat is not None else []
    first = candidates[0] if candidates else None
    response.headers.update(NO_STORE)
    return {
        "qa": None
        if first is None
        else {"path": first["path"], "folder": first["folder"], "revision": first["revision"]},
        "qas": candidates,
        "specs": names,
        "unanswered": None if first is None else first["unanswered"],
        "orchestrating": spec_holders.orchestrating(session_id),
        "worktree_agent": session_id if chat is not None and _opens_worktree(chat) else None,
    }
