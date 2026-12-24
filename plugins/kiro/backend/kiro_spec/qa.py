"""QA の記録を API の形にする組み立てと、画面からの回答の保存(状況の決まり)。

読み書きは保存の窓口(qa_store.QaStore の get / list / put)だけを通す。ファイルのパスや YAML の
書き方はここでは知らない(10.6)。保存先がデータベースに変わっても、ここと画面に返す形は変わらない。
FastAPI には依存させない(経路と、`path` の形の確かめは main.py が持つ)。
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal, TypedDict

from kiro_spec import qa_model, qa_store, qa_yaml
from kiro_spec.qa_model import (
    Answer,
    HistoryEntry,
    InterviewRecord,
    Problem,
    QuestionRecord,
    Status,
)
from kiro_spec.qa_store import Broken, QaStore

# 窓口の NotFound をそのまま使う(面談・質問が無い、置き場所の外。呼び出し側はどれも 404)。
NotFound = qa_store.NotFound

Select = Literal["single", "multi"]
# 質問のファイルの選び方(面談の言語)と、画面に返す値の対応。
SELECT_VALUES: dict[str, Select] = {"1 つだけ": "single", "複数可": "multi"}


class QaChoiceOut(TypedDict):
    id: str
    text: str
    recommended: bool
    selected: bool


class QaHistoryOut(TypedDict):
    date: str
    note: str


class QaQuestionOut(TypedDict):
    kind: Literal["question"]
    id: str
    title: str
    status: Status
    # 選択肢の無い質問は None。
    select: Select | None
    background: str
    question: str
    why: str
    choices: list[QaChoiceOut]
    recommendation: str
    # 自由入力。項目名を画面の回答欄と保存の要求に合わせて `answer` にする。
    answer: str
    conclusion: str
    history: list[QaHistoryOut]
    # 版の番号の文字列。画面は不透明な値として、保存の要求の base_rev にそのまま返す。
    rev: str


class QaProblemOut(TypedDict):
    file: str
    field: str
    message: str
    severity: Literal["error", "notice"]


class QaBrokenOut(TypedDict):
    kind: Literal["broken"]
    id: str
    file: str
    problems: list[QaProblemOut]
    # ファイルの中身。画面は誤りの一覧と一緒にそのまま見せる(8.6)。
    text: str


class QaInterviewOut(TypedDict):
    purpose: str
    how_to_answer: str
    findings: list[str]
    assumptions: list[str]


class QaRecordOut(TypedDict):
    # 面談のファイルが無い、または誤りがあれば None。誤りは interview_problems にある(8.7)。
    interview: QaInterviewOut | None
    interview_problems: list[QaProblemOut]
    # 番号の順。読めない質問も、その番号の場所に入る(8.6)。
    questions: list[QaQuestionOut | QaBrokenOut]


class Withdrawn(Exception):
    """取り下げた質問には回答を保存しない(9.8)。"""


class Invalid(Exception):
    """保存を断る誤り。検査に通らない質問、選択の誤り、書けない文字(9.8、9.9)。"""


class Conflict(Exception):
    """画面が読んだ版と、保存されている版が違う(9.6)。画面は current を並べて見せる。"""

    def __init__(self, current: QaQuestionOut) -> None:
        super().__init__(f"{current['id']} was changed (rev {current['rev']})")
        self.current = current


# --- 読む -------------------------------------------------------------------------------------


def read_record(store: QaStore, interview: str) -> QaRecordOut:
    """面談の記録(面談の項目と、すべての質問)を API の形で返す。面談が無ければ NotFound。

    読めない質問があっても送出せず、その番号の場所に broken として入れる(8.6)。
    """
    listing = store.list(interview)
    return {
        "interview": _interview_out(listing.interview) if listing.interview else None,
        "interview_problems": [_problem_out(p) for p in listing.interview_problems],
        "questions": [
            _broken_out(entry) if isinstance(entry, Broken) else question_out(entry)
            for entry in listing.questions
        ],
    }


def question_out(record: QuestionRecord) -> QaQuestionOut:
    selected = set(record.answer.selected)
    return {
        "kind": "question",
        "id": record.id,
        "title": record.title,
        "status": record.status,
        "select": SELECT_VALUES[record.select] if record.select else None,
        "background": record.background,
        "question": record.question,
        "why": record.why,
        "choices": [
            {
                "id": choice.id,
                "text": choice.text,
                # `推奨どおり` は推奨を受け入れる選択肢なので、ファイルで recommended を省いて
                # いても(検査はそれを許す)、画面には常に推奨として返す(今の画面と同じ)。
                "recommended": choice.recommended or choice.id == qa_model.RECOMMENDED_AS_IS,
                "selected": choice.id in selected,
            }
            for choice in record.choices
        ],
        "recommendation": record.recommendation,
        "answer": record.answer.text,
        "conclusion": record.conclusion,
        "history": [{"date": entry.date, "note": entry.note} for entry in record.history],
        "rev": str(record.version),
    }


def _interview_out(record: InterviewRecord) -> QaInterviewOut:
    return {
        "purpose": record.purpose,
        "how_to_answer": record.how_to_answer,
        "findings": list(record.findings),
        "assumptions": list(record.assumptions),
    }


def _problem_out(problem: Problem) -> QaProblemOut:
    return {
        "file": problem.file,
        "field": problem.field,
        "message": problem.message,
        "severity": problem.severity,
    }


def _broken_out(entry: Broken) -> QaBrokenOut:
    return {
        "kind": "broken",
        "id": entry.id,
        "file": entry.file,
        "problems": [_problem_out(p) for p in entry.problems],
        "text": entry.text,
    }


# --- 保存 -------------------------------------------------------------------------------------


def save_answer(
    store: QaStore,
    interview: str,
    question_id: str,
    *,
    text: str,
    selected: Sequence[str] | None,
    base_rev: str,
    today: date | None = None,
) -> QaQuestionOut:
    """1 問の回答(自由入力と選択)を保存し、状況を移す。保存した質問を返す。

    selected が None なら今の選択を保つ(選択を送らない画面からの保存)。today は経緯の日付で、
    テストで固定するために受ける。断るときは NotFound(質問が無い)、Withdrawn、Invalid(壊れた
    質問、選択の誤り、書けない文字)、Conflict(版が違う。今の内容つき)を送出し、何も書かない。
    """
    try:
        record = store.get(interview, question_id)
    except qa_store.Invalid as error:
        # 壊れた質問のファイルへの保存は、エージェントが直すまで断る(回答欄も出していない)。
        raise Invalid(str(error)) from None
    if record.status == "取り下げ":
        raise Withdrawn(f"{question_id} は取り下げた質問なので、回答を保存できません。")
    # 窓口の put もロックの中で比べるが、ここで先に比べれば、書き込みを始めずに今の内容を返せる。
    if base_rev != str(record.version):
        raise Conflict(question_out(record))

    new_text = _clean(text)
    chosen = record.answer.selected if selected is None else _checked(record, selected)
    # 選択は集まりとして比べる(エージェントが選択肢と違う順に書いていても、同じ選択なら同じ)。
    # 文章は保存してある側もそろえて比べる。エージェントが `text: |` で書くと末尾に改行が付くが、
    # 画面は前後の空行を除いて送るので、そのままでは同じ内容でも変わったことになる。
    same_text = new_text == _clean(record.answer.text)
    if same_text and set(chosen) == set(record.answer.selected):
        # 中身が変わらない送信で、版を増やしたり、確定を回答済(変更)にしたり経緯を重ねたりしない。
        return question_out(record)

    history = list(record.history)
    if record.status == "確定":
        # 確定していた回答を画面から変えたときは、変える前の回答を経緯に残す(9.4)。
        day = (today or date.today()).isoformat()
        history.append(HistoryEntry(date=day, note=_previous_answer_note(record.answer)))
    new = record.model_copy(
        update={
            "status": _next_status(record.status, bool(new_text or chosen)),
            "answer": Answer(selected=chosen, text=new_text),
            "history": history,
            "version": record.version + 1,
        }
    )
    try:
        saved = store.put(new, record.version)
    except qa_store.VersionConflict as error:
        # 読んでから put のロックを取るまでの間に、ほかの書き手が書いた。
        raise Conflict(question_out(error.current)) from None
    except qa_store.Invalid as error:
        # 書けない文字(5.12)や、保存した結果が検査に通らない内容(9.9)。何も書かれていない。
        raise Invalid(str(error)) from None
    except OSError:
        # 窓口は質問のファイルを置き換えた後に一覧を作り直すので、一覧の書き込みだけが失敗しても
        # OSError になる。そのとき回答は保存済みなので、失敗と伝えると利用者が二重に送り直して
        # 衝突になる。質問のファイルが書こうとした内容そのものなら、保存できたとして返す
        # (一覧は次の保存か qa-check で作り直される)。
        if not _is_stored(store, new):
            raise
        saved = new
    return question_out(saved)


def _clean(text: str) -> str:
    """自由入力の改行をそろえ、前後の空行を除く。空白だけなら空にする。

    行の中の字下げは Markdown の意味を持ち得るので残す(今の保存と同じ)。
    """
    lines = qa_yaml.clean_text(text).split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def _checked(record: QuestionRecord, selected: Sequence[str]) -> list[str]:
    """画面から受けた選択を確かめ、選択肢の並びの順の記号にする。満たさなければ Invalid。"""
    ids = [choice.id for choice in record.choices]
    unknown = [symbol for symbol in selected if symbol not in ids]
    if unknown:
        raise Invalid(
            f"{record.id} に選択肢 {', '.join(unknown)} はありません。"
            f"{', '.join(ids)} から選んでください。"
        )
    if len(set(selected)) != len(selected):
        raise Invalid(f"{record.id} の選択に、同じ記号が 2 回以上あります。")
    if record.select != "複数可" and len(selected) > 1:
        raise Invalid(f"{record.id} は 1 つだけ選ぶ質問です。")
    # ファイルの選択は選択肢の並びの順に書く(画面が押した順にしない。差分を小さく保つため)。
    return [symbol for symbol in ids if symbol in selected]


def _next_status(previous: str, answered: bool) -> Status:
    """answered は、自由入力が空でない、または選択が 1 つ以上。"""
    if not answered:
        return "未回答"
    if previous in ("確定", "回答済(変更)"):
        # 確定していた回答の書き換えを、エージェントが見分けられるようにする。
        return "回答済(変更)"
    return "回答済"


def _previous_answer_note(answer: Answer) -> str:
    """経緯に残す、変える前の回答の 1 行。形は旧い QA ファイルの経緯と同じにする。

    `変更前の回答: 選択 A, C / 文章`。選択が無ければ `文章` だけ、文章が無ければ `選択 A` だけ、
    どちらも無ければ `(空)`。経緯の 1 件を 1 行に保つため、複数行の文章は空行を除いて空白でつなぐ。
    """
    flat = " ".join(line.strip() for line in answer.text.split("\n") if line.strip())
    parts = [f"選択 {', '.join(answer.selected)}"] if answer.selected else []
    if flat:
        parts.append(flat)
    return f"変更前の回答: {' / '.join(parts) or '(空)'}"


def _is_stored(store: QaStore, record: QuestionRecord) -> bool:
    try:
        return store.get(record.interview, record.id) == record
    except (qa_store.NotFound, qa_store.Invalid, OSError):
        return False
