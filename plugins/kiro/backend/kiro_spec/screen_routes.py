"""スペック・書類・steering・現行仕様・QA の画面の HTTP の口。ScreenService にそのままつなぐ薄い層。

Web チャットの本体(app)を読み込まない。Web チャットでは、プラグインの口(backend/routes.py)が
WebHost を渡して組み立て、/api/plugins/kiro の下に取り込む。Web チャットなしの画面は、自分の
ScreenHost を渡して自分のサーバーに取り込む。
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from kiro_spec import baseline_docs, qa, screens, specs
from kiro_spec.screens import QaRecord, QaRow, ScreenService, SpecDetail, SpecRow
from pydantic import BaseModel, ConfigDict, Field, StrictBool

# プロジェクトが無い、スペックや書類が無い、形が違う、外を指す、読めない、を区別しない。
# 経路が無いときの FastAPI の 404(「Not Found」)とは別の本文にする。
SPEC_NOT_FOUND = "Not found"
# QA の口の 404 の本文。パスが不正でも、記録が無くても、読めなくても同じ答えにする。
QA_NOT_FOUND = "QA file not found"
# 読み込み直せば、その時点のファイルを返す。
NO_STORE = {"Cache-Control": "no-store"}
# 省略できるエージェントの指定(`?agent=<id>`)。付けると、その作業用フォルダで読み書きする。
AgentQuery = Annotated[str | None, Query(alias="agent")]
# 要件の版は、サーバーが作った短い文字列。長い物は誤り
Rev = Annotated[str, Field(max_length=200)]


# 回答 1 つの上限。面談の答えとしては十分で、ファイルを際限なく膨らませない
MAX_QA_ANSWER_CHARS = 20_000
# 選択の上限。記号は A〜Z と「推奨どおり」の 27 種なので、これを超える要求は誤り
MAX_QA_SELECTED = 27
MAX_QA_CHOICE_ID_CHARS = 16


class ProjectQaAnswer(BaseModel):
    answer: str = Field(max_length=MAX_QA_ANSWER_CHARS)
    # 選んだ記号の並び。None(省略)なら今の選択を保つ(選択を送らない画面からの保存)。
    selected: (
        Annotated[
            list[Annotated[str, Field(max_length=MAX_QA_CHOICE_ID_CHARS)]],
            Field(max_length=MAX_QA_SELECTED),
        ]
        | None
    ) = None
    base_rev: str


class ApprovalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirements_rev: Rev


class RevisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirements_rev: Rev
    text: Annotated[str, Field(min_length=1, max_length=screens.MAX_REVISION_CHARS)]


class ArchiveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archived: StrictBool


def _http_error(exc: Exception, not_found: str) -> HTTPException:
    """ScreenService の誤りを HTTP の状態に読み替える。"""
    if isinstance(exc, screens.Refused):
        return HTTPException(409, exc.reason, headers=NO_STORE)
    if isinstance(exc, screens.Invalid):
        return HTTPException(422, str(exc), headers=NO_STORE)
    return HTTPException(404, not_found, headers=NO_STORE)


def _run[T](run: Callable[[], T], not_found: str) -> T:
    try:
        return run()
    except (screens.NotFound, screens.Refused, screens.Invalid) as exc:
        raise _http_error(exc, not_found) from exc


def _answer[T](response: Response, run: Callable[[], T], not_found: str = SPEC_NOT_FOUND) -> T:
    """run の結果を、覚えさせない応答にする。会話のターンが動いていても同じように読み書きする。"""
    result = _run(run, not_found)
    response.headers.update(NO_STORE)
    return result


class ScreenRoutes:
    """画面の口の関数。build_router が道筋につなぐ。"""

    def __init__(self, service: ScreenService) -> None:
        self._service = service

    # --- スペック ---

    def get_specs(
        self, project: str, response: Response, agent_id: AgentQuery = None
    ) -> dict[str, list[SpecRow]]:
        return {"specs": _answer(response, lambda: self._service.spec_rows(project, agent_id))}

    def get_spec(
        self, project: str, spec: str, response: Response, agent_id: AgentQuery = None
    ) -> SpecDetail:
        return _answer(response, lambda: self._service.spec_detail(project, spec, agent_id))

    def get_spec_document(
        self, project: str, spec: str, name: str, response: Response, agent_id: AgentQuery = None
    ) -> specs.Document:
        return _answer(response, lambda: self._service.document(project, spec, name, agent_id))

    def put_approval(
        self,
        project: str,
        spec: str,
        body: ApprovalBody,
        response: Response,
        agent_id: AgentQuery = None,
    ) -> SpecDetail:
        rev = body.requirements_rev
        return _answer(response, lambda: self._service.approve(project, spec, rev, agent_id))

    def post_revision(
        self,
        project: str,
        spec: str,
        body: RevisionBody,
        response: Response,
        agent_id: AgentQuery = None,
    ) -> SpecDetail:
        return _answer(
            response,
            lambda: self._service.request_revision(
                project, spec, body.requirements_rev, body.text, agent_id
            ),
        )

    def put_archive(
        self,
        project: str,
        spec: str,
        body: ArchiveBody,
        response: Response,
        agent_id: AgentQuery = None,
    ) -> SpecDetail:
        return _answer(
            response, lambda: self._service.set_archived(project, spec, body.archived, agent_id)
        )

    # --- QA。失敗の本文は、会話ごとの QA の口と同じにする ---

    def get_qa_rows(self, project: str, response: Response) -> dict[str, list[QaRow]]:
        return {"specs": _answer(response, lambda: self._service.qa_rows(project))}

    def get_project_qa(
        self, project: str, spec: str, response: Response, agent_id: AgentQuery = None
    ) -> QaRecord:
        return _answer(
            response, lambda: self._service.qa_record(project, spec, agent_id), QA_NOT_FOUND
        )

    def put_project_qa_answer(
        self,
        project: str,
        spec: str,
        question_id: Annotated[str, PathParam(pattern=r"^Q-\d+$")],
        body: ProjectQaAnswer,
        agent_id: AgentQuery = None,
    ) -> qa.QaQuestionOut | JSONResponse:
        answer: screens.AnswerInput = {
            "text": body.answer,
            "selected": body.selected,
            "base_rev": body.base_rev,
        }
        try:
            return _run(
                lambda: self._service.save_answer(project, spec, question_id, answer, agent_id),
                QA_NOT_FOUND,
            )
        except qa.Conflict as exc:
            return conflict_response(exc)

    # --- 現行仕様(`.kiro/baseline/<機能>/`)と steering(`.kiro/steering/`)の読み出し ---

    def get_baseline_features(
        self, project: str, response: Response, agent_id: AgentQuery = None
    ) -> dict[str, list[baseline_docs.BaselineFeature]]:
        return {
            "features": _answer(
                response, lambda: self._service.baseline_features(project, agent_id)
            )
        }

    def get_baseline_feature(
        self, project: str, feature: str, response: Response, agent_id: AgentQuery = None
    ) -> baseline_docs.BaselineDetail:
        return _answer(response, lambda: self._service.baseline_feature(project, feature, agent_id))

    def get_baseline_document(
        self, project: str, feature: str, name: str, response: Response, agent_id: AgentQuery = None
    ) -> specs.Document:
        return _answer(
            response, lambda: self._service.baseline_document(project, feature, name, agent_id)
        )

    def get_steering(self, project: str, response: Response) -> dict[str, list[specs.SteeringFile]]:
        return {"files": _answer(response, lambda: self._service.steering_files(project))}

    def get_steering_file(self, project: str, name: str, response: Response) -> specs.Document:
        return _answer(response, lambda: self._service.steering_file(project, name))


def conflict_response(exc: qa.Conflict) -> JSONResponse:
    """版の違う回答への 409。画面が並べて見せる、今の内容を付ける。"""
    return JSONResponse(status_code=409, content={"detail": "conflict", "current": exc.current})


def build_router(api: ScreenRoutes) -> APIRouter:
    """口の関数を道筋につなぐ。

    `{spec:path}` と `{name:path}` は、名前に `/` が入っても(`..%2F` など)経路の 404 にせず、名前の
    確かめを通して同じ 404 にするため。
    """
    router = APIRouter()
    one = "/projects/{project}/specs/{spec:path}"
    router.get("/projects/{project}/specs")(api.get_specs)
    router.get("/projects/{project}/specs/{spec}")(api.get_spec)
    router.get("/projects/{project}/specs/{spec}/documents/{name:path}")(api.get_spec_document)
    router.put(f"{one}/approval")(api.put_approval)
    router.post(f"{one}/revisions")(api.post_revision)
    router.put(f"{one}/archive")(api.put_archive)
    router.get("/projects/{project}/qa")(api.get_qa_rows)
    router.get(f"{one}/qa")(api.get_project_qa)
    router.put(f"{one}/qa/answers/{{question_id}}", response_model=None)(api.put_project_qa_answer)
    router.get("/projects/{project}/baseline")(api.get_baseline_features)
    # 書類の道筋を機能の道筋より先に置く(機能の道筋は `/` も受けるため)
    baseline = "/projects/{project}/baseline/{feature}"
    router.get(f"{baseline}/documents/{{name:path}}")(api.get_baseline_document)
    router.get("/projects/{project}/baseline/{feature:path}")(api.get_baseline_feature)
    router.get("/projects/{project}/steering")(api.get_steering)
    router.get("/projects/{project}/steering/{name:path}")(api.get_steering_file)
    return router
