"""QA の記録を読み書きする窓口(QaStore)と、そのファイルによる実装(FileQaStore)。

窓口の操作は、データベースと同じ 3 つ(1 件を読む get、面談の件を一覧で取る list、版の番号を
確かめて 1 件を書く put)だけにする(10.4)。将来のデータベースの実装は、この 3 つだけを持てばよい。
ファイルの置き場所、ロック、一覧のファイル(index.yaml)の作り直しは、FileQaStore の中に閉じる
(一覧のファイルはデータベースへ移さない。10.7)。

- 置き場所: `<project>/.kiro/specs/<面談の名前>/qa/`。面談の名前はスペックの名前の規則、質問の
  ファイルは `Q-NN.yaml`。シンボリックリンクで外や別の面談を指す置き場所は断る(8.12)。
- 状態はファイルだけに持つ(エージェントがいつでも直接ファイルを書くため)。例外は、一覧のための
  質問の状況(FileQaStore.summary)で、ファイルの更新時刻と大きさが同じ間は、前に読んだ結果を使う。
- 質問のファイルと面談のファイルを書くのは put だけ。読むだけの操作はファイルを変えない(5.15)。

依存は qa_model と qa_yaml だけ(検査のコマンドがサーバーなしで軽く起動するため)。
"""

import builtins
import errno
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from kiro_spec import files, qa_model, qa_yaml
from kiro_spec.qa_model import InterviewRecord, Problem, QuestionRecord

# 面談の名前 = スペックの名前。specs.SPEC_NAME と同じ規則でなければならない。specs を import
# しないのは、依存の向き(qa_model → qa_yaml → qa_store)を保ち、specs が後で QA の記録の
# フォルダを扱うようになっても循環しないため。同じ値であることは test_qa_store.py が確かめる。
SPEC_NAME = r"[a-z0-9][a-z0-9-]*"
SPECS_DIR = ".kiro/specs"
QA_DIR = "qa"
INTERVIEW_FILE = "interview.yaml"
INDEX_FILE = "index.yaml"

# 質問のファイルの名前。\d は全角などの数字にも当たるので、ASCII の数字に限る。
QUESTION_ID = re.compile(qa_model.QUESTION_ID, re.ASCII)
QUESTION_FILE = re.compile(rf"{qa_model.QUESTION_ID}\.yaml", re.ASCII)
# 決まりに合わないが、質問のファイルのつもりで書かれたらしい名前(`Q-3.yaml`、`q-03.yaml`、
# `Q-03.yml`)。黙って無視すると質問が消えたように見えるので、誤りとして並べる(5.6)。
# 先頭が `.` の一時ファイルやエディタの写しは当たらない。
QUESTION_LIKE = re.compile(r"q-?(\d+)\.ya?ml", re.IGNORECASE)

# 一覧のファイルの先頭のコメント(3.5)。design.md の Data Models の例のとおり。
# 一覧のファイルに書くコメント(画面には出ない)
INDEX_HEADER = (  # ui-wording: ignore
    "この一覧は、質問のファイル(Q-NN.yaml)から機械が作ります。手で書き換えないでください。\n"
    "作り直すときは qa-check <面談の名前> を走らせます。"
)

# 一覧の作り直しの結果。skipped = 誤りのあるファイルがあって書かなかった(3.8)。
IndexResult = Literal["written", "unchanged", "skipped"]


class NotFound(Exception):
    """面談・質問が無い、または決まった置き場所の外(8.12)。呼び出し側はどれも 404 にする。"""


class Invalid(Exception):
    """その質問のファイル(または書こうとした記録)が検査に通らない。"""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("; ".join(f"{p.file}: {p.field}: {p.message}" for p in problems))
        self.problems = problems


class VersionConflict(Exception):
    """put の版の番号が、保存されている版と違う(10.5)。current は今の内容。"""

    def __init__(self, current: QuestionRecord) -> None:
        super().__init__(f"{current.id} is at version {current.version}")
        self.current = current


@dataclass(frozen=True)
class Broken:
    """検査に通らない質問のファイル。画面はその番号の場所に、誤りと中身をそのまま出す(8.6)。"""

    # ファイル名から求めた番号(`Q-3.yaml` なら `Q-3`)。
    id: str
    # プロジェクトからの相対パス。
    file: str
    problems: list[Problem]
    # ファイルの中身。読めなかった(置き場所の外を指すなど)ときは ""。
    text: str


@dataclass(frozen=True)
class Listing:
    # 面談のファイルが無い、または誤りがあれば None。
    interview: InterviewRecord | None
    interview_problems: list[Problem]
    # 番号の数の順。読めない質問も、その番号の場所に Broken として入る。
    questions: list[QuestionRecord | Broken]
    # 誤りではない知らせ(5.9)。
    notices: list[Problem]


@dataclass(frozen=True)
class Summary:
    """面談の記録のあらまし(スペックと QA の一覧のため)。"""

    # 質問・面談・一覧のファイルのうち、最も新しい更新時刻(unix 秒)。1 つも無ければ 0
    updated_at: float
    # 質問のファイルの数。読めない物を含む
    total: int
    # 未回答の質問の番号。数の順。読めない質問は入らない
    unanswered: tuple[str, ...]


# 記録のファイルが 1 つも無い面談のあらまし
NO_QUESTIONS = Summary(updated_at=0.0, total=0, unanswered=())


class QaStore(Protocol):
    """QA の記録の読み書きの契約。保存先(ファイル、データベース)によらない(10.4〜10.6)。"""

    def get(self, interview: str, question_id: str) -> QuestionRecord: ...

    def list(self, interview: str) -> Listing: ...

    def put(self, record: QuestionRecord, expected_version: int) -> QuestionRecord: ...


class FileQaStore(QaStore):
    """`.kiro/specs/<面談の名前>/qa/` の YAML のファイルを読み書きする QaStore。

    put と一覧の作り直しは、面談のフォルダの fd にかけた `flock(LOCK_EX)` の中で行う。サーバーの
    スレッドどうしも、フック・検査のコマンドのプロセスとも直列になる。get と list はロックを
    取らない(書き込みは一時ファイルからの置き換えなので、書きかけの状態は見えない)。
    """

    def __init__(self, project: Path) -> None:
        self.project = project

    def get(self, interview: str, question_id: str) -> QuestionRecord:
        """質問を 1 件読む。無ければ NotFound、検査に通らなければ Invalid(誤りをすべて持つ)。"""
        return _read_question(self.directory(interview), interview, question_id)

    def list(self, interview: str) -> Listing:
        """面談のファイルと、すべての質問を読む。誤りは送出せずに集めて返す(5.14)。

        一覧のファイル(index.yaml)は読まない。一覧は常に質問のファイルから求める(8.4、8.8)。
        """
        return _collect(self.directory(interview), interview)

    def put(self, record: QuestionRecord, expected_version: int) -> QuestionRecord:
        """保存されている版が expected_version のときだけ、record で置き換える。

        record.version は expected_version + 1 でなければならない(違えば ValueError)。版が
        違えば何も書かずに VersionConflict(今の内容つき)、record が検査に通らなければ何も書かずに
        Invalid。書いた後は、同じロックの中で一覧を作り直す(9.5)。戻り値は書いた記録。
        """
        if record.version != expected_version + 1:
            raise ValueError(
                f"record.version must be expected_version + 1 "
                f"(got {record.version} for {expected_version})"
            )
        directory = self.directory(record.interview)
        if not QUESTION_ID.fullmatch(record.id):
            raise NotFound
        name = f"{record.id}.yaml"
        with files.lock(directory):
            # 呼び出し側が先に版を比べていても、読んでから置き換えるまでにほかの書き手が書いた
            # かもしれないので、ロックの中でもう一度読んで比べる(楽観ロック。10.5)。
            current = _read_question(directory, record.interview, record.id)
            if current.version != expected_version:
                raise VersionConflict(current)
            text, stored = _checked(record, _relative(record.interview, name))
            replace_file(directory, name, text)
            _rebuild(directory, record.interview)
        return stored

    def stamps(self, interview: str) -> dict[str, files.FileStat]:
        """記録のファイル(質問・面談・一覧)の名前と、更新時刻・大きさ。中身は読まない。

        質問のファイルのつもりらしい名前の物も入る。リンクと、通常のファイルでない物は入らない。
        """
        directory = self.directory(interview)
        found = {
            name: _regular_stat(directory / name)
            for name in _names(directory)
            if name in (INTERVIEW_FILE, INDEX_FILE) or QUESTION_LIKE.fullmatch(name)
        }
        return {name: info for name, info in found.items() if info is not None}

    def summary(self, interview: str) -> Summary:
        """質問の数と、未回答の番号。更新時刻と大きさが前と同じファイルは読み直さない。"""
        directory = self.directory(interview)
        stamps = self.stamps(interview)
        if not stamps:
            return NO_QUESTIONS
        before = _statuses.get(directory, {})
        now: dict[str, _Status] = {}
        for name, info in stamps.items():
            if QUESTION_LIKE.fullmatch(name):
                stamp = (info.mtime_ns, info.size)
                known = before.get(name)
                if known is None or known.stamp != stamp:
                    known = _Status(stamp, _is_unanswered(directory, interview, name))
                now[name] = known
        _statuses[directory] = now
        # 番号の数が重なる質問は、どちらも読めない物として扱う(list と同じ)
        numbers = Counter(_number(name) for name in now if QUESTION_FILE.fullmatch(name))
        waiting = [name for name in now if now[name].unanswered and numbers[_number(name)] == 1]
        return Summary(
            updated_at=max(info.mtime for info in stamps.values()),
            total=len(now),
            unanswered=tuple(name.removesuffix(".yaml") for name in sorted(waiting, key=_number)),
        )

    def rebuild_index(self, interview: str) -> IndexResult:
        """一覧のファイルを質問のファイルから作り直す(QaStore の契約の外。ファイルに固有)。

        誤りのあるファイルが 1 つでもあれば書かない("skipped"。3.8)。どのファイルかは list の
        誤りで分かる。内容が今の一覧と同じなら書かない("unchanged"。更新の時刻を動かさない)。
        """
        directory = self.directory(interview)
        with files.lock(directory):
            return _rebuild(directory, interview)

    def index_is_current(self, interview: str) -> bool:
        """一覧のファイルが、いま作り直した場合と同じ内容か(書かずに確かめる。7.5)。

        誤りのあるファイルがあるときは、作り直せない(一覧が質問と一致すると言えない)ので False。
        一覧のファイルが無いときも False。
        """
        directory = self.directory(interview)
        listing = _collect(directory, interview)
        if _has_errors(listing):
            return False
        expected = _index_text(interview, listing).encode()
        return _read_regular(directory / INDEX_FILE, len(expected)) == expected

    def interviews(self) -> builtins.list[str]:
        """QA の記録のフォルダを持つスペックの名前を、名前の順に返す(7.2)。"""
        try:
            names = [entry.name for entry in files.list_dir(self.project / SPECS_DIR)]
        except OSError:
            return []
        found: builtins.list[str] = []
        for name in names:
            try:
                self.directory(name)
            except NotFound:
                continue
            found.append(name)
        return found

    def directory(self, interview: str) -> Path:
        """面談のフォルダの、シンボリックリンクを解いた絶対パス。外れたら NotFound。

        名前の形を確かめてからファイルシステムに触れる。解いた先は、プロジェクトの中の
        `.kiro/specs/<同じ名前>/qa` そのものでなければならない。外を指すリンクに加えて、中の
        別の面談を指すリンクも断る(面談の名前はフォルダの名前で決まり、質問の `interview` と
        照らし合わせる鍵なので、別名で読むと、どの面談の記録かが食い違うため)。
        """
        if not re.fullmatch(SPEC_NAME, interview):
            raise NotFound(interview)
        expected = files.resolve(self.project) / SPECS_DIR / interview / QA_DIR
        try:
            target = files.resolve(expected, strict=True)
        except (OSError, RuntimeError):  # 無い、またはリンクの輪(3.12 は RuntimeError)
            raise NotFound(interview) from None
        if target != expected or not files.is_dir(target):
            raise NotFound(interview)
        return target


# --- 読み込み ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Loaded:
    # YAML として読めた値。読めなければ None で、problems に理由がある。
    data: dict[str, object] | None
    text: str
    problems: list[Problem]
    # 置き場所の決まり(シンボリックリンクでない通常のファイル)に合わず、中身を読まなかった。
    refused: bool = False


def _relative(interview: str, name: str) -> str:
    return f"{SPECS_DIR}/{interview}/{QA_DIR}/{name}"


def _error(file: str, message: str) -> Problem:
    return Problem(file=file, field="", message=message)


def _too_large(size: int) -> str:
    return (
        f"ファイルが大きすぎます({size} バイト)。上限は {qa_model.MAX_RECORD_BYTES} バイトです。"
        "文章を短くするか、経緯を要約してください。"
    )


def _names(directory: Path) -> list[str]:
    """フォルダにある物の名前。読めなければ空。"""
    try:
        return [entry.name for entry in files.list_dir(directory)]
    except OSError:
        return []


def _regular_stat(path: Path) -> files.FileStat | None:
    """リンクでない通常のファイルの状態。それ以外と、並べたあとに消えた物は None。"""
    try:
        info = files.stat(
            path,
            follow=False,  # pragma: no mutate: None は False と同じに働き、見分けられない
        )
    except OSError:
        return None
    return info if info.kind == "file" else None


def _load(path: Path, file: str) -> _Loaded | None:
    """1 つのファイルを読んで YAML として解釈する。無ければ None。誤りは送出せず problems に。

    シンボリックリンクでない通常のファイルだけを読む(リンクは開く時点で断り、確かめてから開くまでの
    間に差し替えられても外を読まない。同じフォルダの中を指すリンクも断る: 質問の番号はファイル名で
    決まるので、別のファイルの中身をその番号として読むと食い違う)。FIFO で止まらない。
    """
    try:
        raw = files.read_regular(path, limit=qa_model.MAX_RECORD_BYTES)
    except FileNotFoundError:
        return None
    except OSError as error:
        if error.errno == errno.ELOOP:
            reason = (
                "シンボリックリンクは使えません。QA の記録のフォルダに、ファイルそのものを"
                "配置してください。"
            )
        elif error.errno in (errno.EISDIR, errno.EINVAL):
            reason = "通常のファイルではありません。YAML のファイルとして置いてください。"
        else:
            reason = f"ファイルを開けません({error.strerror})。"
        return _Loaded(None, "", [_error(file, reason)], refused=True)
    # 大きすぎるファイルは、上限を超えた所までしか読まず、画面にも返さない(10.8)。
    if len(raw) > qa_model.MAX_RECORD_BYTES:
        try:
            size = files.stat(
                path,
                follow=False,  # pragma: no mutate: None は False と同じに働き、見分けられない
            ).size
        except OSError:
            size = len(raw)
        return _Loaded(None, "", [_error(file, _too_large(max(size, len(raw))))])
    try:
        text = raw.decode()
    except UnicodeDecodeError as error:
        line = raw[: error.start].count(b"\n") + 1
        message = f"{line} 行: UTF-8 として読めない文字があります。UTF-8 で再保存してください。"
        # 中身は、読めない所を置き換えて見せる(どこが壊れているかを利用者が探せるように)。
        return _Loaded(None, raw.decode(errors="replace"), [_error(file, message)])
    try:
        data = qa_yaml.load(text)
    except qa_yaml.YamlProblem as problem:
        # YAML の誤りはファイル全体の誤り(field "")。文面は行と列を含む(qa_yaml が付ける)。
        return _Loaded(None, text, [_error(file, problem.message)])
    return _Loaded(data, text, [])


def read_yaml(path: Path) -> dict[str, object] | None:
    """QA の記録と同じ決まり(リンクでない、大きすぎない、UTF-8 の YAML)で読んだ値。読めなければ
    None。"""
    # 理由: 2 つ目の値は誤りに添える道筋で、誤りはここで捨てるので、呼び出し側からは見えない
    loaded = _load(path, "")  # pragma: no mutate
    return loaded and loaded.data


@dataclass(frozen=True)
class _Status:
    # 読んだときの更新時刻(ナノ秒)と大きさ
    stamp: tuple[int, int]
    unanswered: bool


# 一覧のために読んだ質問の状況。面談のフォルダ → ファイルの名前 → 状況。フォルダごとに置き換える
_statuses: dict[Path, dict[str, _Status]] = {}


def _number(name: str) -> int:
    """質問のファイルの名前の、番号の数。"""
    match = QUESTION_LIKE.fullmatch(name)
    assert match is not None
    return int(match.group(1))


def _is_unanswered(directory: Path, interview: str, name: str) -> bool:
    try:
        record = _read_question(directory, interview, name.removesuffix(".yaml"))
    except (NotFound, Invalid):
        return False
    return record.status == "未回答"


def _read_question(directory: Path, interview: str, question_id: str) -> QuestionRecord:
    if not QUESTION_ID.fullmatch(question_id):
        raise NotFound(question_id)
    name = f"{question_id}.yaml"
    file = _relative(interview, name)
    loaded = _load(directory / name, file)
    if loaded is None or loaded.refused:
        raise NotFound(question_id)
    if loaded.data is None:
        raise Invalid(loaded.problems)
    result = qa_model.validate_question(
        loaded.data, file=file, expected_id=question_id, interview=interview
    )
    if isinstance(result, list):
        raise Invalid(result)
    return result


def _read_interview(
    directory: Path, interview: str
) -> tuple[InterviewRecord | None, list[Problem]]:
    file = _relative(interview, INTERVIEW_FILE)
    loaded = _load(directory / INTERVIEW_FILE, file)
    if loaded is None:
        return None, [
            _error(
                file,
                f"インタビューのファイル {INTERVIEW_FILE} がありません。"
                f"インタビューの目的と回答方法を書いた {INTERVIEW_FILE} を、"
                "質問のファイルより先に配置してください。",
            )
        ]
    if loaded.data is None:
        return None, loaded.problems
    result = qa_model.validate_interview(loaded.data, file=file, interview=interview)
    if isinstance(result, list):
        return None, result
    return result, []


@dataclass
class _Entry:
    number: int
    name: str
    file: str
    text: str
    # 検査に通った記録、または誤りの一覧。
    result: QuestionRecord | list[Problem]
    well_named: bool


def _collect(directory: Path, interview: str) -> Listing:
    """面談のファイルと、質問のファイルらしい名前のファイルをすべて読む。ほかのファイルは無視する。"""
    record, interview_problems = _read_interview(directory, interview)
    entries: list[_Entry] = []
    for name in [entry.name for entry in files.list_dir(directory)]:
        like = QUESTION_LIKE.fullmatch(name)
        if like is None:
            continue
        file = _relative(interview, name)
        loaded = _load(directory / name, file)
        if loaded is None:  # 一覧を取った後に消えた
            continue
        number = int(like.group(1))
        stem = Path(name).stem
        result: QuestionRecord | list[Problem]
        well_named = QUESTION_FILE.fullmatch(name) is not None
        if not well_named:
            result = [_misnamed(file, name, number), *loaded.problems]
        elif loaded.data is None:
            result = loaded.problems
        else:
            result = qa_model.validate_question(
                loaded.data, file=file, expected_id=stem, interview=interview
            )
        entries.append(_Entry(number, name, file, loaded.text, result, well_named))
    _mark_overlaps(entries)
    entries.sort(key=lambda entry: (entry.number, entry.name))

    questions: list[QuestionRecord | Broken] = []
    notices: list[Problem] = []
    for entry in entries:
        if isinstance(entry.result, QuestionRecord):
            questions.append(entry.result)
            notices.extend(qa_model.notices(entry.result, file=entry.file))
        else:
            stem = Path(entry.name).stem
            questions.append(
                Broken(id=stem, file=entry.file, problems=entry.result, text=entry.text)
            )
    return Listing(
        interview=record,
        interview_problems=interview_problems,
        questions=questions,
        notices=notices,
    )


def _misnamed(file: str, name: str, number: int) -> Problem:
    return _error(
        file,
        f"ファイル名 `{name}` は質問のファイルの名前の決まりに合いません。"
        f"`Q-{number:02d}.yaml` のように、`Q-` と 2 桁以上の半角の数字に `.yaml` を付けた"
        "名前にしてください(中の id も同じ番号にします)。",
    )


def _mark_overlaps(entries: list[_Entry]) -> None:
    """数が同じ番号(`Q-02.yaml` と `Q-002.yaml`)の質問を、どちらも誤りにする。

    番号の文字は違っても、数の順に並べると同じ場所になり、利用者にはどちらの質問か区別できない。
    どちらが正しいかは決められないので、両方に同じ誤りを付ける。
    """
    by_number: dict[int, list[_Entry]] = {}
    for entry in entries:
        if entry.well_named:
            by_number.setdefault(entry.number, []).append(entry)
    for number, group in by_number.items():
        if len(group) < 2:
            continue
        names = "、".join(f"`{entry.name}`" for entry in group)
        for entry in group:
            overlap = _error(
                entry.file,
                f"番号の数 {number} が {names} で重なっています。1 つの番号は 1 つの質問だけに"
                "使い、どちらかのファイルの名前と id を、まだ使っていない番号にしてください。",
            )
            earlier = entry.result if isinstance(entry.result, list) else []
            entry.result = [overlap, *earlier]


def _has_errors(listing: Listing) -> bool:
    # 面談のファイルに誤りがあれば、interview は None になる。
    return listing.interview is None or any(
        isinstance(entry, Broken) for entry in listing.questions
    )


def _read_regular(path: Path, limit: int) -> bytes | None:
    """通常のファイルなら先頭の limit + 1 バイトまでを返す。無い・リンク・読めないなら None。

    一覧のファイルを、作り直した内容と比べるためだけに読む(外を指すリンクの先は読まない)。
    比べる相手より長ければ違うと分かるので、それ以上は読まない。
    """
    try:
        return files.read_regular(path, limit=limit)
    except OSError:
        return None


# --- 書き込み ---------------------------------------------------------------------------------


def _checked(record: QuestionRecord, file: str) -> tuple[str, QuestionRecord]:
    """書く前の検査(9.9)。書き出す文字列と、それを読み戻した記録を返す。通らなければ Invalid。

    記録の型(pydantic)には通っていても、整合の決まり(確定なら結論が要る、など)には通らない
    ことがある。書き出した文字列を読み戻して検査するので、ファイルに残る物そのものを確かめられる。
    """
    try:
        text = qa_yaml.dump(qa_model.to_data(record))
    except ValueError as error:  # 書き戻せない文字(5.12)
        raise Invalid([_error(file, str(error))]) from None
    size = len(text.encode())
    if size > qa_model.MAX_RECORD_BYTES:
        raise Invalid([_error(file, _too_large(size))])
    try:
        data = qa_yaml.load(text)
    except qa_yaml.YamlProblem as problem:
        raise Invalid([_error(file, problem.message)]) from None
    result = qa_model.validate_question(
        data, file=file, expected_id=record.id, interview=record.interview
    )
    if isinstance(result, list):
        raise Invalid(result)
    return text, result


def replace_file(directory: Path, name: str, text: str, *, new: bool = False) -> None:
    """同じフォルダの一時ファイルに書いて確定し、置き換える(9.10)。

    途中で失敗しても、元のファイルは元のまま残る(置き換えは原子的)。置き換えの後にフォルダも
    確定し、置き換えたこと自体が電源断で消えないようにする(ファイル I/O の口の durable)。元の
    ファイルの権限は引き継ぐ(一時ファイルの既定の権限で、利用者のファイルの権限が変わらないように)。
    置き換え先がシンボリックリンクなら、リンクの先でなくリンクそのものが置き換わる。

    new を付けると、新しいファイルとしてだけ書く。同じ名前がすでにあれば FileExistsError で、今ある
    ファイルは変えない。
    """
    target = directory / name
    info = _regular_stat(target)
    mode = None if info is None else info.mode
    files.write_text_atomic(target, text, mode=mode, durable=True, new=new)


def _index_text(interview: str, listing: Listing) -> str:
    records = [entry for entry in listing.questions if isinstance(entry, QuestionRecord)]
    index = qa_model.index_of(interview, records)
    return qa_yaml.dump(qa_model.to_data(index), header=INDEX_HEADER)


def _rebuild(directory: Path, interview: str) -> IndexResult:
    """ロックを持った状態で一覧を作り直す。"""
    listing = _collect(directory, interview)
    if _has_errors(listing):
        return "skipped"
    text = _index_text(interview, listing)
    expected = text.encode()
    if _read_regular(directory / INDEX_FILE, len(expected)) == expected:
        return "unchanged"
    replace_file(directory, INDEX_FILE, text)
    return "written"
