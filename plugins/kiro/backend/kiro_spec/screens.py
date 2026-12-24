"""スペックと QA の画面の口の中身(ScreenService)と、環境ごとの違いを受け持つ口(ScreenHost)。

会話の仕組みにも Web チャットの本体にも頼らない。Web チャットでの ScreenHost は web_host.py に、
フォルダ 1 つだけで動く実装(FolderHost)はここにある。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, TypedDict

from kiro_spec import attention, baseline_docs, qa, qa_store, qa_yaml, revisions, spec_writes, specs
from kiro_spec.attention import Waits
from kiro_spec.revisions import RevisionOut
from kiro_spec.specs import SpecSummary, WorkInfo

# 修正の依頼の文の上限。要件への指摘としては十分で、ファイルを際限なく膨らませない
MAX_REVISION_CHARS = 20_000


class NotFound(Exception):
    """プロジェクト・スペック・質問が無い、名前の形が違う、外を指す、書けない。区別しない(404)。"""


RefusedReason = Literal["changed", "not_waiting", "moved"]


class Refused(Exception):
    """今の状態では受けられない操作(409)。

    changed は読んだ要件の版が今と違う、not_waiting は承認待ちでない、moved は使うスペック
    (仕事が進んでいる方)ではない。
    """

    def __init__(self, reason: RefusedReason) -> None:
        self.reason: RefusedReason = reason


class Invalid(Exception):
    """中身が受けられない要求(422)。文は画面に出せる。"""


class SpecRow(SpecSummary):
    archived_at: str | None
    waits: Waits


class SpecDetail(specs.SpecDetail):
    archived_at: str | None
    waits: Waits
    # 要件の本文の版。承認と修正の依頼に添えて送る
    requirements_rev: str
    revision: RevisionOut | None


class Counts(TypedDict):
    # 承認待ちのスペックの数
    specs: int
    # 未回答の質問の数の合計
    qa: int


class QaRow(TypedDict):
    name: str
    unanswered: int
    total: int
    updated_at: float
    work: WorkInfo | None


class QaRecord(qa.QaRecordOut):
    # 画面が QA の記録を見分ける鍵。QA のフォルダの相対パス(`.kiro/specs/<名前>/qa`)
    path: str


def read_qa(directory: Path, spec: str) -> QaRecord:
    """スペックの QA の記録。無ければ qa.NotFound。"""
    record = qa.read_record(qa_store.FileQaStore(directory), spec)
    return {"path": f"{qa_store.SPECS_DIR}/{spec}/{qa_store.QA_DIR}", **record}


class AnswerInput(TypedDict):
    text: str
    # None なら今の選択を保つ
    selected: list[str] | None
    base_rev: str


class ScreenHost(Protocol):
    """環境ごとの違い: スペックをどのフォルダから読み、どこに書くか。"""

    def directory(self, project: str, agent: str | None) -> Path:
        """作業フォルダ。無ければ LookupError。"""
        ...

    def rows(self, project: str) -> list[SpecSummary]:
        """使うスペックの一覧の行。プロジェクトが無ければ LookupError。"""
        ...

    def place(self, project: str, spec: str) -> WorkInfo | None:
        """使うスペックの場所。None は本体のフォルダ。"""
        ...

    def copies(self, project: str, spec: str) -> list[Path]:
        """本体と、進めている会話の作業用フォルダ。"""
        ...

    def changed(self, project: str, spec: str) -> None:
        """利用者の操作でスペックが変わったことを受ける。"""
        ...


def _listed(directory: Path) -> list[SpecSummary]:
    """フォルダのスペックの一覧の行。複数のスペックに分けて、もう扱わない物は除く。"""
    return [row for row in specs.list_specs(directory) if not row["split"]]


class FolderHost(ScreenHost):
    """フォルダ 1 つだけで動く ScreenHost(会話の仕組みが無い環境)。"""

    def __init__(self, folder: Path, project: str | None = None) -> None:
        self._folder = folder
        self._project = folder.name if project is None else project

    def directory(self, project: str, agent: str | None) -> Path:
        if project != self._project or agent is not None:
            raise LookupError
        return self._folder

    def rows(self, project: str) -> list[SpecSummary]:
        return _listed(self.directory(project, None))

    def place(self, project: str, spec: str) -> WorkInfo | None:
        return None

    def copies(self, project: str, spec: str) -> list[Path]:
        return [self.directory(project, None)]

    def changed(self, project: str, spec: str) -> None:
        return None


def _check_accepts(directory: Path, spec: str, rev: str) -> None:
    """版 rev を読んだ利用者の承認か修正の依頼を、今受けられるか。受けられなければ Refused。"""
    state = specs.read_state(directory, spec).state
    if not attention.accepts(state, rev):
        raise Refused("changed" if attention.waits(state)["approval"] else "not_waiting")


class ScreenService:
    """画面の読み出しと書き込み。HTTP の口(screen_routes)はここにそのままつなぐ。"""

    def __init__(self, host: ScreenHost, now: Callable[[], datetime]) -> None:
        self._host = host
        self._now = now

    def spec_rows(self, project: str, agent: str | None = None) -> list[SpecRow]:
        """スペックの一覧。アーカイブ済みの物も含む(分けるのは画面)。

        承認待ちか回答待ちの物を先に、それぞれの中は更新の新しい順、同じ時刻なら名前の順。
        agent を付けると、その作業用フォルダのスペックだけを読む。
        """
        rows: list[SpecRow] = [
            {**row, "archived_at": reading.archived_at, "waits": attention.waits(reading.state)}
            for row, reading in self._readings(project, agent)
        ]
        return sorted(rows, key=lambda row: attention.list_order(row["waits"], row["updated_at"]))

    def counts(self, project: str) -> Counts:
        """承認待ちと回答待ちの件数。一覧に出す待ちの状態から、呼ばれるたびに数える。"""
        approvals, questions = attention.count([row["waits"] for row in self.spec_rows(project)])
        return {"specs": approvals, "qa": questions}

    def spec_detail(self, project: str, spec: str, agent: str | None = None) -> SpecDetail:
        detail = self._read(project, agent, lambda place: specs.get_spec(place, spec))
        reading = specs.read_state(self._directory(project, agent), spec)
        return {
            **detail,
            "work": self._host.place(project, spec),
            "archived_at": reading.archived_at,
            "waits": attention.waits(reading.state),
            "requirements_rev": reading.state["rev"],
            "revision": reading.revision,
        }

    def qa_rows(self, project: str) -> list[QaRow]:
        """QA のあるスペックの一覧。回答待ちを先に、更新の新しい順。アーカイブ済みは入らない。"""
        found = {row["name"]: (row, reading) for row, reading in self._readings(project, None)}
        rows: list[QaRow] = []
        for state in attention.qa_list([reading.state for _, reading in found.values()]):
            row, reading = found[state["name"]]
            rows.append(
                {
                    "name": state["name"],
                    "unanswered": len(state["unanswered"]),
                    "total": reading.questions,
                    "updated_at": state["qa_updated"],
                    "work": row["work"],
                }
            )
        return rows

    # 書類・steering・現行仕様・QA の読み出し。無い・読めない・外を指すは、どれも NotFound

    def document(
        self, project: str, spec: str, name: str, agent: str | None = None
    ) -> specs.Document:
        return self._read(project, agent, lambda place: specs.read_document(place, spec, name))

    def steering_files(self, project: str) -> list[specs.SteeringFile]:
        return self._read(project, None, specs.list_steering)

    def steering_file(self, project: str, name: str) -> specs.Document:
        return self._read(project, None, lambda place: specs.read_steering(place, name))

    def baseline_features(
        self, project: str, agent: str | None = None
    ) -> list[baseline_docs.BaselineFeature]:
        return self._read(project, agent, baseline_docs.list_features)

    def baseline_feature(
        self, project: str, feature: str, agent: str | None = None
    ) -> baseline_docs.BaselineDetail:
        return self._read(project, agent, lambda place: baseline_docs.get_feature(place, feature))

    def baseline_document(
        self, project: str, feature: str, name: str, agent: str | None = None
    ) -> specs.Document:
        return self._read(
            project, agent, lambda place: baseline_docs.read_document(place, feature, name)
        )

    def qa_record(self, project: str, spec: str, agent: str | None = None) -> QaRecord:
        return self._read(project, agent, lambda place: read_qa(place, spec))

    def _read[T](self, project: str, agent: str | None, read: Callable[[Path], T]) -> T:
        directory = self._directory(project, agent)
        try:
            return read(directory)
        except (ValueError, OSError, qa.NotFound) as exc:
            raise NotFound from exc

    def _directory(self, project: str, agent: str | None) -> Path:
        try:
            return self._host.directory(project, agent)
        except LookupError as exc:
            raise NotFound from exc

    def _used(self, project: str, spec: str, agent: str | None) -> Path:
        """書き込む先のフォルダ。画面で開いている方が、使うスペックのある方でなければ断る。

        使う方のフォルダにそのスペックが無ければ、開いている方しか無いので、そこに書く。
        """
        directory = self._directory(project, agent)
        if not specs.exists(directory, spec):
            raise NotFound
        used = self._directory(project, self._used_agent(project, spec))
        if used != directory and specs.exists(used, spec):
            raise Refused("moved")
        return directory

    def _used_agent(self, project: str, spec: str) -> str | None:
        """使うスペックを開くときのエージェントの id。本体なら None。"""
        place = self._host.place(project, spec)
        return place["session"] if place is not None and place["worktree"] else None

    def _edit(self, directory: Path, spec: str, decide: spec_writes.Decide) -> None:
        try:
            spec_writes.edit_spec_json(directory, spec, decide)
        except (spec_writes.Missing, OSError) as exc:
            raise NotFound from exc
        except spec_writes.KeepsChanging as exc:
            raise Refused("changed") from exc

    def _changed(self, project: str, spec: str, agent: str | None) -> SpecDetail:
        """書いたあとの始末。ほかへ知らせ、読み直した詳細を返す。"""
        self._host.changed(project, spec)
        if not specs.exists(self._directory(project, agent), spec):
            # 開いている方に無いスペックの、もう片方のアーカイブを取り消した
            agent = self._used_agent(project, spec)
        return self.spec_detail(project, spec, agent)

    def _readings(self, project: str, agent: str | None) -> list[tuple[SpecSummary, specs.Reading]]:
        """一覧の行と、そのスペックのあるフォルダから読んだ状態。"""
        directory = self._directory(project, agent)
        if agent is None:
            rows = self._host.rows(project)
        else:
            rows = _listed(directory)
        found: list[tuple[SpecSummary, specs.Reading]] = []
        for row in rows:
            work = row["work"]
            place = self._directory(project, work["session"]) if work and work["worktree"] else None
            found.append((row, specs.read_state(place or directory, row["name"])))
        return found

    def save_answer(
        self,
        project: str,
        spec: str,
        question: str,
        answer: AnswerInput,
        agent: str | None = None,
    ) -> qa.QaQuestionOut:
        """質問に回答する。

        版が違えば qa.Conflict(今の内容つき)、選択や文が受けられなければ Invalid。
        """
        directory = self._used(project, spec, agent)
        try:
            saved = qa.save_answer(
                qa_store.FileQaStore(directory),
                spec,
                question,
                text=answer["text"],
                selected=answer["selected"],
                base_rev=answer["base_rev"],
                today=self._now().astimezone().date(),
            )
        except (qa.NotFound, OSError) as exc:
            # 書き込みに失敗しても、質問のファイルは元のままか保存後のどちらかになっている
            raise NotFound from exc
        except (qa.Withdrawn, qa.Invalid) as exc:
            raise Invalid(str(exc)) from exc
        self._host.changed(project, spec)
        return saved

    def approve(self, project: str, spec: str, rev: str, agent: str | None = None) -> SpecDetail:
        """要件を承認する。rev は利用者が読んだ要件の版(requirements_rev)。"""
        directory = self._used(project, spec, agent)

        def decide(data: dict[str, object] | None) -> dict[str, object]:
            _check_accepts(directory, spec, rev)
            if "approvals" not in (data or {}):  # 状態を読むまでの間に、読める形に直った
                raise spec_writes.KeepsChanging
            return spec_writes.approved(data, self._now())

        self._edit(directory, spec, decide)
        return self._changed(project, spec, agent)

    def request_revision(
        self, project: str, spec: str, rev: str, text: str, agent: str | None = None
    ) -> SpecDetail:
        """要件の修正を依頼する。rev は利用者が読んだ要件の版。"""
        directory = self._used(project, spec, agent)
        body = qa_yaml.clean_text(text).strip("\n")
        if not body.strip():
            raise Invalid("修正してほしい点を書いてください。")
        if len(text) > MAX_REVISION_CHARS:
            raise Invalid(f"修正してほしい点は {MAX_REVISION_CHARS:,} 字までです。")

        def check() -> datetime:
            _check_accepts(directory, spec, rev)
            return self._now()

        try:
            revisions.request(directory, spec, f"{body}\n", check)
        except (spec_writes.Missing, OSError) as exc:
            raise NotFound from exc
        except ValueError as exc:
            raise Invalid(str(exc)) from exc
        return self._changed(project, spec, agent)

    def set_archived(
        self, project: str, spec: str, archived: bool, agent: str | None = None
    ) -> SpecDetail:
        """アーカイブするか、取り消す。今と同じ状態なら何も変えない。

        取り消しは、本体と作業用フォルダのどちらを開いていても、両方の記録を消す(片方に残ると、
        一覧に戻らないため)。
        """
        if not archived:
            self._unarchive(project, spec, agent)
            return self._changed(project, spec, agent)

        def decide(data: dict[str, object] | None) -> dict[str, object]:
            if data is None:
                raise Invalid("spec.json を読めないので、アーカイブできません。")
            return spec_writes.archived(data, self._now())

        self._edit(self._used(project, spec, agent), spec, decide)
        return self._changed(project, spec, agent)

    def _unarchive(self, project: str, spec: str, agent: str | None) -> None:
        self._directory(project, agent)
        copies = [
            directory
            for directory in self._host.copies(project, spec)
            if specs.exists(directory, spec)
        ]
        if not copies:
            raise NotFound
        for directory in copies:
            self._edit(directory, spec, spec_writes.unarchived)
