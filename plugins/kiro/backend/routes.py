"""kiro の API。plugin-host が /api/plugins/kiro の頭を付けて取り込む(design.md の KiroRoutes)。

スペック・書類・現行仕様・steering・スペックの QA の口は、会話に頼らない kiro_spec.screen_routes を
そのまま取り込む。ここが持つのは、会話の QA、スペックを進めている会話、実装の進め方と Lean の
設定の口。規則は純粋なパッケージ kiro_spec に任せ、道筋の形の確かめ、作業フォルダの引き方
(app.project_dirs、app.sessions)、誤りから HTTP の状態への読み替えだけを持つ。
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from kiro_spec import (
    impl_flow,
    lean_setting,
    qa,
    qa_store,
    screen_routes,
    screens,
    specs,
    yaml_packages,
)
from kiro_spec.screen_routes import (
    NO_STORE,
    QA_NOT_FOUND,
    SPEC_NOT_FOUND,
    AgentQuery,
    ProjectQaAnswer,
    conflict_response,
)
from pydantic import BaseModel, ConfigDict, StrictBool

from app import clock, files, plugin_host, project_dirs, runs, sessions

from . import notices, spec_holders, web_host


def yaml_packages_or_503() -> Iterator[None]:
    """YAML のパッケージを用意できないときに、503 と理由を返す。YAML を読まない口は変わらない。"""
    try:
        yield
    except yaml_packages.PackagesUnavailable as exc:
        raise HTTPException(503, str(exc), headers=NO_STORE) from exc


router = APIRouter(dependencies=[Depends(yaml_packages_or_503)])

# --- QA の記録(`.kiro/specs/<name>/qa/`)の読み書き ---
# 読み書きは qa(サービス)と保存の窓口(qa_store.FileQaStore)に任せる。ここは `path` の形の
# 確かめ、誤りから HTTP の状態への読み替えだけを持つ。

# 会話の経路が受け取る `path` を作業ディレクトリからの相対にした形。QA の記録のフォルダだけを
# 受け、名前の部分を面談の名前にする。フォルダの実体(リンクの先など)は窓口が確かめる(8.12)。
QA_RECORD_PATH = re.compile(rf"\.kiro/specs/({specs.SPEC_NAME})/qa")


class QaAnswer(ProjectQaAnswer):
    path: str


def _project_directory(project: str, not_found: str, agent_id: str | None = None) -> Path:
    """プロジェクトの作業ディレクトリ(agent_id を付けたときはそのエージェントのワークツリー)。
    見つからなければ、本文が not_found の 404。"""
    try:
        return project_dirs.directory(project, agent_id)
    except LookupError as exc:
        raise HTTPException(404, not_found, headers=NO_STORE) from exc


def _qa_place(session_id: str) -> tuple[str, Path]:
    """会話のプロジェクトと、その会話自身の作業フォルダ。"""
    try:
        runs.validate_session_id(session_id)
    except ValueError as exc:
        raise HTTPException(404, QA_NOT_FOUND) from exc
    return sessions.locate(session_id)


def _qa_record(session_id: str, path: str) -> tuple[str, Path, str]:
    """会話のプロジェクトと、QA の記録を読み書きするフォルダと、面談の名前。

    面談の名前は、会話の作業フォルダからの道筋の形で確かめる。フォルダは、会話の画面に出す
    スペックなら、そのスペックを進めている会話の作業フォルダ(要約の候補と同じ
    spec_holders.qa_directory)。ほかの名前は、その会話自身の作業フォルダで扱う。
    """
    project, own = _qa_place(session_id)
    interview = _qa_interview(own, path)
    return project, spec_holders.qa_directory(session_id, interview) or own, interview


def _qa_interview(directory: Path, path: str) -> str:
    """会話の経路の `path` から面談の名前を取り出す。形が違えば 404(値は返さない)。

    `path` はツールが書いたパスそのもの(絶対でも相対でもよい)。絶対パスは、会話の作業
    ディレクトリ(書いたままの形か、リンクを辿った実体の形)からの相対にしてから形を確かめる。
    画面が `.kiro/...` の部分だけでなく絶対パスを送るのは、作業ツリーの中の worktree
    (`<作業ディレクトリ>/.claude/worktrees/x/.kiro/specs/y/qa` など)に書かれた QA を、本体の
    同じ名前の記録と取り違えないため。相対にした形がちょうど `.kiro/specs/<名前>/qa` で
    なければ 404 にするので、worktree の中や作業ディレクトリの外を指すパスは、本体の記録を
    読み書きせずに断る。比べるのは文字列のまま(`./`、`..`、末尾の `/` などは形に合わない)。
    """
    relative = path
    if Path(path).is_absolute():
        try:
            bases = (str(directory), str(files.resolve(directory)))
        except (OSError, RuntimeError) as exc:
            raise HTTPException(404, QA_NOT_FOUND) from exc
        for base in bases:
            prefix = base.rstrip("/") + "/"
            if path.startswith(prefix):
                relative = path.removeprefix(prefix)
                break
        else:
            raise HTTPException(404, QA_NOT_FOUND)
    matched = QA_RECORD_PATH.fullmatch(relative)
    if matched is None:
        raise HTTPException(404, QA_NOT_FOUND)
    return matched.group(1)


@router.get("/sessions/{session_id}/qa")
def get_qa(session_id: str, path: str) -> screens.QaRecord:
    _, directory, interview = _qa_record(session_id, path)
    try:
        return screens.read_qa(directory, interview)
    except (qa.NotFound, ValueError, OSError) as exc:
        # 面談のフォルダが無い・置き場所の外(NotFound)も、PermissionError なども、同じ 404 にする。
        raise HTTPException(404, QA_NOT_FOUND) from exc


@router.put("/sessions/{session_id}/qa/answers/{question_id}", response_model=None)
def put_qa_answer(
    session_id: str,
    question_id: Annotated[str, PathParam(pattern=r"^Q-\d+$")],
    body: QaAnswer,
) -> qa.QaQuestionOut | JSONResponse:
    project, directory, interview = _qa_record(session_id, body.path)
    # 作業中でも受ける(要件 9.1)。エージェントが同じファイルを書き換えていれば、版の食い違い
    # (409 conflict)で上書きを止める(要件 9.3)。
    saved = _write_qa_answer(directory, interview, question_id, body)
    if not isinstance(saved, JSONResponse):
        notices.NOTICES.settled(project, interview)
    return saved


def _write_qa_answer(
    directory: Path, interview: str, question_id: str, body: ProjectQaAnswer
) -> qa.QaQuestionOut | JSONResponse:
    """回答を保存する。記録が無い・置き場所の外は 404、版の食い違いは 409、保存の拒否は 422。"""
    try:
        return qa.save_answer(
            qa_store.FileQaStore(directory),
            interview,
            question_id,
            text=body.answer,
            selected=body.selected,
            base_rev=body.base_rev,
        )
    except qa.Conflict as exc:
        return conflict_response(exc)
    except qa.NotFound as exc:
        raise HTTPException(404, QA_NOT_FOUND) from exc
    except (qa.Withdrawn, qa.Invalid, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        # 書き込みの失敗は、読めないものとして 404 にする。質問のファイルは一時ファイル
        # からの置き換えなので、元のままか保存後のどちらかになっている(9.10)。
        raise HTTPException(404, QA_NOT_FOUND) from exc


# --- スペック・書類・現行仕様・steering・スペックの QA の口 ---
# 中身は、会話にも本体にも頼らない screen_routes が持つ。ここは Web チャットのつなぎを渡す。


def _now() -> datetime:
    return datetime.fromtimestamp(clock.now(), UTC)


# 件数を渡す関数(counts.py)も、同じ読み出しを使う
screen_service = screens.ScreenService(web_host.WebHost(), _now)
screen_api = screen_routes.ScreenRoutes(screen_service)
router.include_router(screen_routes.build_router(screen_api))

get_specs = screen_api.get_specs
get_spec = screen_api.get_spec
get_spec_document = screen_api.get_spec_document
get_project_qa = screen_api.get_project_qa
put_project_qa_answer = screen_api.put_project_qa_answer
get_baseline_features = screen_api.get_baseline_features
get_baseline_feature = screen_api.get_baseline_feature
get_baseline_document = screen_api.get_baseline_document
get_steering = screen_api.get_steering
get_steering_file = screen_api.get_steering_file


@router.get("/projects/{project}/specs/{spec}/owner")
def get_spec_owner(
    project: str, spec: str, response: Response, agent_id: AgentQuery = None
) -> dict[str, spec_holders.SpecOwner | None]:
    """スペックを進めている会話(無ければ null)。会話の記録は読まない。

    agent を付けたときは、スペックがあるかをその会話の作業用フォルダで確かめる。スペックが
    無ければ、ほかの口と同じ 404。
    """
    directory = _project_directory(project, SPEC_NOT_FOUND, agent_id)
    try:
        specs.get_spec(directory, spec)
    except (ValueError, OSError) as exc:
        raise HTTPException(404, SPEC_NOT_FOUND, headers=NO_STORE) from exc
    response.headers.update(NO_STORE)
    return {"owner": spec_holders.owner_of(project, spec)}


# --- 実装の進め方の設定(`.kiro/settings/impl-flow.yaml`) ---
# 画面はファイルを書くだけで、git の操作はしない。値の検査は Literal に任せ、余分なキーも断る。


def _settings_directory(project: str) -> Path:
    """設定を読み書きするプロジェクトのフォルダ。kiro が無効のプロジェクトは 404。"""
    directory = _project_directory(project, SPEC_NOT_FOUND)
    if not plugin_host.is_enabled(project, "kiro"):
        raise HTTPException(404, SPEC_NOT_FOUND, headers=NO_STORE)
    return directory


class ImplFlowBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review: impl_flow.Review
    # 省くと、いま効いている値のまま
    implementer: impl_flow.Implementer | None = None


@router.get("/projects/{project}/impl-flow")
def get_impl_flow(project: str, response: Response) -> impl_flow.ImplFlow:
    directory = _settings_directory(project)
    response.headers.update(NO_STORE)
    return impl_flow.read(directory)


@router.put("/projects/{project}/impl-flow")
def put_impl_flow(project: str, body: ImplFlowBody, response: Response) -> impl_flow.ImplFlow:
    directory = _settings_directory(project)
    try:
        flow = impl_flow.write(directory, body.review, body.implementer)
    except (ValueError, OSError) as exc:
        raise HTTPException(409, f"保存できませんでした: {exc}", headers=NO_STORE) from exc
    response.headers.update(NO_STORE)
    return flow


# --- Lean を使うかの設定(`.kiro/settings/lean.yaml`) ---
# 形は実装の進め方の設定と同じ。値は厳密な真偽で受け("false" の文字や 0 は 422)、余分なキーも断る。


class LeanSettingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


@router.get("/projects/{project}/lean-setting")
def get_lean_setting(project: str, response: Response) -> lean_setting.LeanSetting:
    directory = _settings_directory(project)
    response.headers.update(NO_STORE)
    return lean_setting.read(directory)


@router.put("/projects/{project}/lean-setting")
def put_lean_setting(
    project: str, body: LeanSettingBody, response: Response
) -> lean_setting.LeanSetting:
    directory = _settings_directory(project)
    try:
        setting = lean_setting.write(directory, body.enabled)
    except (ValueError, OSError) as exc:
        raise HTTPException(500, f"保存できませんでした: {exc}", headers=NO_STORE) from exc
    response.headers.update(NO_STORE)
    return setting
