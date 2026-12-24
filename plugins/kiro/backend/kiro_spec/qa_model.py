"""QA の記録(質問・面談・一覧の 3 種類のファイル)の型と、1 つのファイルで判定できる検査の決まり。

形式の唯一の正。ひな形・面談の規則・API の型は、ここの項目名と順序に合わせる。項目の順序は、
書き出しの順序と将来のデータベースの 1 件の形を決めるので、設計(design.md の qa_model)のとおりに
並べ、並べ替えない。

YAML の読み書きはここでは行わない(qa_yaml の役目)。ここは YAML を読んだ後の値を受け取り、
記録の型か、誤り(Problem)の一覧を返す。どんな値を渡されても例外を出さない。
ファイル名や面談のフォルダ名は、ファイルの置き場所を知る FileQaStore が引数で渡す。
"""

import datetime
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_core import ErrorDetails

Status = Literal["未回答", "回答済", "回答済(変更)", "確定", "取り下げ"]
SelectLabel = Literal["1 つだけ", "複数可"]
RECOMMENDED_AS_IS = "推奨どおり"
QUESTION_ID = r"Q-\d{2,}"
CHOICE_ID = r"[A-Z]|推奨どおり"
# 1 件の大きさの上限。移す先に想定する DynamoDB の 1 件の上限(400 KB)より十分小さくする(10.8)。
MAX_RECORD_BYTES = 256 * 1024

Severity = Literal["error", "notice"]

# 選択肢のある質問の記号は A から Z まで。27 個目には記号が無い。
LETTERS = [chr(code) for code in range(ord("A"), ord("Z") + 1)]
MIN_CHOICES = 2
# 経緯の日付の形。\d は全角の数字にも当たるので、半角の数字に限る。
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# 結論の一文を必ず持つ状況(4.4、4.6)。
SETTLED: frozenset[str] = frozenset({"確定", "取り下げ"})
# 状況の定義の順。一覧の状況ごとの数は、0 件の状況も含めてこの順に並べる(3.4)。
STATUSES: tuple[str, ...] = get_args(Status)
# 番号の数の部分。一覧は文字の順でなく数の順に並べる(Q-10 を Q-02 の後に。3.2)。
QUESTION_NUMBER = re.compile(r"Q-([0-9]+)")
# 誤りの文面で、読まれた値を見せるときの長さの上限。長い文章をそのまま繰り返さないため。
SHOWN_VALUE_LENGTH = 30

# pydantic の誤りのうち、loc の最後が(リストの位置でなく)項目名そのものである種類。
# extra_forbidden は余分な項目、invalid_key は文字列でない項目名(YAML の `1: x`)。
KEY_ERRORS: frozenset[str] = frozenset({"extra_forbidden", "invalid_key"})

# 整合の決まりが、見つけた誤りを足すための関数。
type AddProblem = Callable[[str, str], None]


class Record(BaseModel):
    # strict: YAML で引用符を付け忘れた数・日付・真偽値や、項目名だけ残した None を、文字列に
    # 読み替えずに誤りにする(5.4。research.md の実測)。extra="forbid": 字下げの誤りでできた
    # 余分な項目を誤りにする(5.3)。frozen: 読んだ記録をうっかり書き換えないため。
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Choice(Record):
    id: str
    recommended: bool = False
    text: str


class Answer(Record):
    # 選んだ記号。順序は選択肢の並び。
    selected: list[str] = []
    # 自由入力。
    text: str = ""


class HistoryEntry(Record):
    # YYYY-MM-DD。YAML では引用符を付けて書く(付けないと日付の型になり、誤りになる)。
    date: str
    note: str


class QuestionRecord(Record):
    id: str
    # 面談の名前 = スペックの名前。ファイルだけでどの面談の質問かが分かるようにする(1.8、10.3)。
    interview: str
    title: str
    status: Status
    # 選択肢の無い質問は None(`推奨どおり` の選択肢 1 つだけを持つ。1.7)。
    select: SelectLabel | None = None
    background: str
    question: str
    why: str
    choices: list[Choice]
    recommendation: str
    # 回答が無い場合。新しい質問は持たない(short-labels)。これまでの質問の文を、回答の保存で
    # 書き直したあとも残すために型に残す。API と画面には出さない。
    if_no_answer: str | None = None
    answer: Answer = Answer()
    conclusion: str = ""
    history: list[HistoryEntry] = []
    version: int


class InterviewRecord(Record):
    interview: str
    purpose: str
    how_to_answer: str
    # 出どころは各項目の文章に含める(2.2)。無い面談では空にできる(2.3)。
    findings: list[str] = []
    assumptions: list[str] = []
    version: int


class IndexEntry(Record):
    id: str
    title: str
    status: Status
    conclusion: str


class IndexRecord(Record):
    interview: str
    # 状況ごとの数。5 つの値すべてを持つ(3.4)。
    counts: dict[Status, int]
    # 番号の順(3.2)。
    questions: list[IndexEntry]


# 入れ子の記録の型の名前から型を引く。pydantic の誤りは型の名前だけを持つので、持つべき項目名を
# 誤りの文面で示すために使う。
NESTED_MODELS: dict[str, type[BaseModel]] = {
    model.__name__: model for model in (Choice, Answer, HistoryEntry, IndexEntry)
}
# 決められた値の一覧を持つ項目。検査を受ける記録(質問と面談)の Literal の項目を、すべて挙げる。
LITERAL_FIELDS: dict[object, tuple[str, ...]] = {
    "status": STATUSES,
    "select": get_args(SelectLabel),
}


@dataclass(frozen=True)
class Problem:
    # プロジェクトからの相対パス。
    file: str
    # 項目の場所("choices[1].text")。ファイル全体なら ""。
    field: str
    # 直し方が分かる日本語(5.13)。
    message: str
    severity: Severity = "error"


def validate_question(
    data: object, *, file: str, expected_id: str, interview: str
) -> QuestionRecord | list[Problem]:
    """質問のファイルを読んだ値を検査する。通れば記録、通らなければ見つかった誤りをすべて返す。

    expected_id はファイル名から求めた番号、interview は置き場所のフォルダの名前。
    """
    parsed = parse(QuestionRecord, data, file)
    if isinstance(parsed, list):
        return parsed
    problems = question_rules(parsed, file=file, expected_id=expected_id, interview=interview)
    return problems or parsed


def validate_interview(
    data: object, *, file: str, interview: str
) -> InterviewRecord | list[Problem]:
    """面談のファイルを読んだ値を検査する。通れば記録、通らなければ見つかった誤りをすべて返す。"""
    parsed = parse(InterviewRecord, data, file)
    if isinstance(parsed, list):
        return parsed
    problems: list[Problem] = []
    if parsed.interview != interview:
        problems.append(interview_mismatch(file, parsed.interview, interview))
    if parsed.version < 1:
        problems.append(version_too_small(file))
    return problems or parsed


def notices(record: QuestionRecord, *, file: str) -> list[Problem]:
    """誤りではないが、書いた人に伝えたいことを返す。

    「未回答」なのに選択か自由入力がある質問は、利用者が答えたのにエージェントがまだ受け取って
    いない状態なので、誤りにせず知らせる(5.9)。
    """
    if record.status == "未回答" and has_answer(record.answer):
        return [
            Problem(
                file=file,
                field="answer",
                message=(
                    "状況が「未回答」ですが、選択または自由入力があります。"
                    "回答として受け取り、状況を「回答済」にしてください。"
                ),
                severity="notice",
            )
        ]
    return []


def parse[M: BaseModel](model: type[M], data: object, file: str) -> M | list[Problem]:
    # 最上位が対応表でない値(リスト、文字列、None など)は、項目の場所を持たない誤りにする。
    if not isinstance(data, dict):
        return [
            Problem(
                file=file,
                field="",
                message="ファイルの最上位が「項目名: 値」の並びになっていません。",
            )
        ]
    try:
        return model.model_validate(data)
    except ValidationError as error:
        return [type_problem(file, detail) for detail in error.errors()]


def type_problem(file: str, detail: ErrorDetails) -> Problem:
    field = field_path(detail["loc"], last_is_key=detail["type"] in KEY_ERRORS)
    return Problem(file=file, field=field, message=type_message(field, detail))


def type_message(field: str, detail: ErrorDetails) -> str:
    """pydantic の型の誤りを、項目の場所と直し方の分かる日本語にする(5.13)。

    pydantic の文面(英語)は使わない。誤りの種類と、YAML が実際に読んだ値の型から、何が
    起きたか(引用符の付け忘れで数や日付になった、など)と、どう書けばよいかを組み立てる。
    """
    kind = detail["type"]
    value = detail.get("input")
    where = f"`{field}`"
    if kind == "missing":
        return (
            f"項目 {where} がありません。追加するか、字下げの誤りで前の項目の文章に"
            "入ってしまっていないか確認してください。"
        )
    if kind == "extra_forbidden":
        return (
            f"決められていない項目 {where} があります。字下げの誤りで文章の続きが項目に"
            "なっていないか、項目名の書き損じでないかを確認してください。"
            "不要な項目なら削除してください。"
        )
    if kind == "invalid_key":
        return f"項目名 {where} が文字列ではありません。決められた英語の項目名で書いてください。"
    if kind == "literal_error":
        return literal_message(where, detail["loc"], value)
    if kind == "int_type":
        return int_message(where, value)
    read_as = how_read(where, value)
    if kind == "string_type":
        return read_as + text_fix(value)
    if kind == "list_type":
        return read_as + list_fix(field, value)
    if kind == "model_type":
        return read_as + mapping_fix(detail)
    if kind == "bool_type":
        return read_as + "true か false を、引用符を付けずに書いてください。"
    # 今の型の定義では起きない種類の誤り。英語の文面は出さず、場所と読まれた値の型を伝える。
    return read_as + "決められた種類の値にしてください。"  # pragma: no mutate: 上の理由で届かない


def how_read(where: str, value: object) -> str:
    # YAML は引用符の無い数・日付・true/false を、文字列でなくその型として読む(research.md の
    # 実測)。何として読まれたかを伝えると、引用符の付け忘れだと気づける。bool は int の、
    # datetime は date の一種なので、先に確かめる。
    if value is None:
        return f"{where} に値がありません。"
    if isinstance(value, bool):
        return f"{where} が true/false(真偽値)として読まれました。"
    if isinstance(value, int | float):
        return f"{where} が数として読まれました。"
    if isinstance(value, datetime.date):
        return f"{where} が日付として読まれました。"
    if isinstance(value, str):
        return f"{where} が文字列 {shown(value)} として読まれました。"
    if isinstance(value, list):
        return f"{where} が並び(`- ` で始まる行)として読まれました。"
    if isinstance(value, dict):
        return f"{where} が「項目名: 値」の組として読まれました。"
    return f"{where} の値の種類が決まりと違います。"


def text_fix(value: object) -> str:
    if value is None:
        # 文章を消して項目名だけ残すと None になる(実測)。空のままにしたいときの書き方も示す。
        return "文章を書くか、空にするなら '' と書いてください。"
    if isinstance(value, bool):
        return f"文章なら '{str(value).lower()}' のように引用符で囲んでください。"
    if isinstance(value, int | float):
        return f"文章なら {shown(value)} のように引用符で囲んでください。"
    if isinstance(value, datetime.date):
        # str(date) は YYYY-MM-DD なので、書いた日付をそのまま引用符で囲む例になる。
        return f"{shown(value)} のように引用符で囲んでください。"
    if isinstance(value, list):
        return "文章は 1 つの値として書いてください。複数行なら `|` の書き方にしてください。"
    return "文章に `: ` を含むときは、引用符で囲むか `|` の書き方にしてください。"


def list_fix(field: str, value: object) -> str:
    if field.endswith("selected") and isinstance(value, str):
        # 実測: `selected: A, C` は文字列 'A, C' になる。書いた記号をそのまま並びの例にする。
        letters = [part for part in re.split(r"[,、\s]+", value) if part] or ["A", "C"]
        return f"並びとして書いてください。例: [{', '.join(letters)}]"
    if field == "choices":
        # 選択肢は空にできない(1.7)ので、空の並びの書き方は勧めない。
        return "選択肢を、1 行に 1 つずつ `- id: …` で始めて書いてください。"
    if value is None:
        return "並びとして書くか、空なら [] と書いてください。"
    return "並びとして、1 行に 1 つずつ `- ` で始めて書いてください。"


def mapping_fix(detail: ErrorDetails) -> str:
    # 入れ子の記録(選択肢、回答、経緯)が文字列などになったときは、持つべき項目名を示す。
    names = "、".join(NESTED_MODELS[detail["ctx"]["class_name"]].model_fields)
    return f"{names} の項目を持つ組(「項目名: 値」の行)として書いてください。"


def literal_message(where: str, loc: tuple[object, ...], value: object) -> str:
    names = "".join(f"「{item}」" for item in LITERAL_FIELDS[loc[-1]])
    fix = f"{names}のどれかにしてください。"
    if value is None:
        return f"{where} に値がありません。{fix}"
    message = f"{where} の値 {shown(value)} は決められた値ではありません。{fix}"
    if loc[-1] == "select":
        # 選び方は選択肢のある質問だけが持つ(1.4)。選択肢の無い質問なら、行ごと消すのが直し方。
        message += "選択肢の無い質問なら、select の行を削除してください。"
    return message


def int_message(where: str, value: object) -> str:
    # 版の番号は整数だけを受ける(strict)。'3' や 1.0 を黙って読み替えると、書いた人の意図と
    # 違う版で比べることになるため。直し方の例には、書かれた数をそのまま使う。
    example = 1
    if isinstance(value, str) and value.strip().isdigit():
        example = int(value.strip())
    elif isinstance(value, float) and value.is_integer():
        example = int(value)
    if isinstance(value, float):
        read_as = f"{where} が小数 {value} として読まれました。"
    else:
        read_as = how_read(where, value)
    return f"{read_as}{example} のように、引用符を付けずに整数で書いてください。"


def shown(value: object) -> str:
    # 読まれた値を引用符で囲んで見せる。改行は 1 行に収め、長い文章は途中で切る。
    text = str(value).replace("\n", " ")
    if len(text) > SHOWN_VALUE_LENGTH:
        text = text[:SHOWN_VALUE_LENGTH] + "…"
    return f"'{text}'"


def field_path(loc: tuple[object, ...], *, last_is_key: bool) -> str:
    """pydantic の loc を "choices[1].text" の形にする。

    数はリストの位置として [i] にする。ただし余分な項目・文字列でない項目名の誤りでは、最後の
    要素は項目名そのものなので、数の項目名(YAML の `1: x`)でも [1] にせず名前として書く。
    """
    path = ""
    for index, part in enumerate(loc):
        is_key = last_is_key and index == len(loc) - 1
        if isinstance(part, int) and not is_key:
            path += f"[{part}]"
        else:
            path += f".{part}" if path else str(part)
    return path


def question_rules(
    record: QuestionRecord, *, file: str, expected_id: str, interview: str
) -> list[Problem]:
    # 型の検査に通った後で、項目どうしの整合を確かめる。最初の 1 つで止めず、すべて集める(5.14)。
    problems: list[Problem] = []

    def add(field: str, message: str) -> None:
        problems.append(Problem(file=file, field=field, message=message))

    # 5.6: 番号はファイル名と一致し、Q-01 の形をしている。
    if record.id != expected_id:
        add(
            "id",
            f"番号 `{record.id}` がファイル名の番号 `{expected_id}` と合いません。"
            f"`{expected_id}` にしてください。",
        )
    elif not re.fullmatch(QUESTION_ID, record.id):
        add("id", f"番号 `{record.id}` は `Q-01` のように Q- と 2 桁以上の数字で書いてください。")
    # 1.8、10.3: 面談の名前は、置き場所のフォルダの名前と一致する。
    if record.interview != interview:
        problems.append(interview_mismatch(file, record.interview, interview))

    choice_rules(record, add)
    answer_rules(record, add)

    # 5.10: 確定は、利用者の回答に基づく。
    if record.status == "確定" and not has_answer(record.answer):
        add(
            "answer",
            "状況が「確定」ですが、選択も自由入力もありません。"
            "回答を書くか、状況を見直してください。",
        )
    # 4.6、4.4: 確定・取り下げは、何に決まったか(なぜ取り下げたか)を一文で持つ。
    if record.status in SETTLED and not record.conclusion.strip():
        add(
            "conclusion",
            f"状況が「{record.status}」のときは、結論の一文(conclusion)を書いてください。",
        )
    for index, entry in enumerate(record.history):
        if not is_date(entry.date):
            add(
                f"history[{index}].date",
                f"日付 `{entry.date}` は '2026-12-04' のように YYYY-MM-DD の形で書いてください。",
            )
    if record.version < 1:
        problems.append(version_too_small(file))
    return problems


def choice_rules(record: QuestionRecord, add: AddProblem) -> None:
    choices = record.choices
    if record.select is None:
        # 1.7: 選択肢の無い質問は、`推奨どおり` を受け入れる選択肢 1 つだけで表す。
        if len(choices) != 1:
            add(
                "choices",
                f"選び方(select)の無い質問は、選択肢を `{RECOMMENDED_AS_IS}` の 1 つだけに"
                f"してください(今は {len(choices)} 個)。",
            )
        elif choices[0].id != RECOMMENDED_AS_IS:
            add(
                "choices[0].id",
                f"選び方(select)の無い質問の選択肢の記号は `{RECOMMENDED_AS_IS}` にしてください。",
            )
        return

    if not MIN_CHOICES <= len(choices) <= len(LETTERS):
        add(
            "choices",
            f"選択肢は {MIN_CHOICES}〜{len(LETTERS)} 個にしてください(今は {len(choices)} 個)。"
            "選択肢が 1 つなら、選び方(select)を削除して選択肢の無い質問にしてください。",
        )
    # 記号は A から順に重複なく並べる。飛ばしや重複は、選択の記号の照合を曖昧にするため。
    for index, choice in enumerate(choices[: len(LETTERS)]):
        letter = LETTERS[index]
        if choice.id != letter:
            add(
                f"choices[{index}].id",
                f"{index + 1} 番目の選択肢の記号 `{choice.id}` は `{letter}` にしてください"
                "(A から順に重複なく並べます)。",
            )
    # 5.8: 推奨の数。
    recommended = sum(1 for choice in choices if choice.recommended)
    if record.select == "1 つだけ" and recommended != 1:
        add(
            "choices",
            f"選び方が「1 つだけ」の質問は、推奨(recommended: true)の選択肢を 1 つにしてください"
            f"(今は {recommended} 個)。",
        )
    if record.select == "複数可" and recommended == 0:
        add(
            "choices",
            "選び方が「複数可」の質問は、推奨(recommended: true)の選択肢を"
            " 1 つ以上にしてください。",
        )


def answer_rules(record: QuestionRecord, add: AddProblem) -> None:
    # 5.7: 選択の記号は、その質問の選択肢にある物だけ。
    ids = {choice.id for choice in record.choices}
    selected = record.answer.selected
    for index, value in enumerate(selected):
        if value not in ids:
            known = "、".join(choice.id for choice in record.choices)
            add(
                f"answer.selected[{index}]",
                f"選択の記号 `{value}` は選択肢にありません。{known} から選び、"
                "複数のときは 1 行に 1 つずつ `- A` の形で書いてください。",
            )
    if len(set(selected)) != len(selected):
        add("answer.selected", "選択に同じ記号が 2 回以上あります。1 回ずつにしてください。")
    if record.select == "1 つだけ" and len(selected) > 1:
        add(
            "answer.selected",
            f"選び方が「1 つだけ」の質問で、選択が {len(selected)} 個あります。"
            "1 つにしてください。",
        )


def has_answer(answer: Answer) -> bool:
    # 空白と改行だけの自由入力は、回答が無いものとして扱う。エージェントが項目名の後に空の `|`
    # ブロックを残すと、改行だけの文字列になるため。結論の一文も同じ考えで strip して確かめる。
    return bool(answer.selected) or bool(answer.text.strip())


def is_date(value: str) -> bool:
    # 形だけでなく、暦にある日付か(13 月や 32 日でないか)も確かめる。
    if not DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def interview_mismatch(file: str, found: str, expected: str) -> Problem:
    return Problem(
        file=file,
        field="interview",
        message=(
            f"インタビューの名前 `{found}` が、置き場所のフォルダの名前 `{expected}` と合いません。"
            f"`{expected}` にしてください。"
        ),
    )


def version_too_small(file: str) -> Problem:
    return Problem(
        file=file, field="version", message="バージョンの番号(version)は 1 以上にしてください。"
    )


def index_of(interview: str, records: Sequence[QuestionRecord]) -> IndexRecord:
    """質問の記録の集まりから、一覧の記録を作る。

    質問は番号の数の順(3.2)、状況ごとの数は 0 件も含めて状況の定義の順(3.4)。作るたびに
    変わる値(時刻など)は持たない(3.7)。
    """
    counts = dict.fromkeys(STATUSES, 0)
    for record in records:
        counts[record.status] += 1
    ordered = sorted(records, key=lambda record: number_order(record.id))
    return IndexRecord(
        interview=interview,
        counts=counts,
        questions=[
            IndexEntry(
                id=record.id,
                title=record.title,
                status=record.status,
                conclusion=index_conclusion(record.conclusion),
            )
            for record in ordered
        ],
    )


def index_conclusion(conclusion: str) -> str:
    """一覧に入れる結論の一文。

    末尾の改行を除いた結果に改行が無ければ、その結果を返す(1 行の文は 1 行で書かれる。12.1)。
    改行が残るなら、元の値をそのまま返す(複数行は、改行を残す書き方のまま。12.2)。
    どちらでも、末尾の改行の有無を除いて元の値と同じ(12.3)。書き出しの決まり(qa_yaml)は
    変えないので、質問のファイルの書き方は変わらない(12.4)。
    """
    stripped = conclusion.rstrip("\n")
    return conclusion if "\n" in stripped else stripped


def number_order(question_id: str) -> tuple[float, str]:
    # 検査に通った番号は必ず Q-数字 の形だが、形の違う番号が来ても例外を出さず、末尾に回す。
    match = QUESTION_NUMBER.fullmatch(question_id)
    return (int(match.group(1)) if match else math.inf, question_id)


def to_data(record: QuestionRecord | InterviewRecord | IndexRecord) -> dict[str, object]:
    """記録を、型の定義の項目の順に並んだ素の dict(dict・list・str・int・bool だけ)にする。

    この順が書き出しの順と、将来のデータベースの 1 件の形になる。validate_question などに
    戻すと、元の記録と等しくなる。
    """
    data: dict[str, object] = record.model_dump()
    if isinstance(record, QuestionRecord) and record.select is None:
        # 選択肢の無い質問では select を書かない。選び方は選択肢のある質問だけが持つ項目で
        # (1.4)、`select: null` の行が残ると、開いた人やエージェントに「書き忘れ」に見え、
        # 値を消して項目名だけ残した書き損じ(None)とも見分けにくい。select は省くと None に
        # なるので、読み戻しても同じ記録になり、検査にも通る。
        del data["select"]
    if isinstance(record, QuestionRecord) and record.if_no_answer is None:
        # 「回答が無い場合」を持たない質問には書き足さない。項目名だけの書き損じ(None)も、
        # 無い物として読み、ここで行が消える。
        del data["if_no_answer"]
    if isinstance(record, IndexRecord):
        # 組み立て方によらず状況の定義の順に並べる(同じ内容なら同じ書き出しにする。3.7)。
        data["counts"] = {
            status: record.counts[status] for status in STATUSES if status in record.counts
        }
    return data
