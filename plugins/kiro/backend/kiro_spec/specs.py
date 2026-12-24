"""スペック(`.kiro/specs/<spec>/`)と steering(`.kiro/steering/`)を、Web から読むための読み出しと、
会話が書いたパスがどのスペックのものかの判定。

読んでよいファイルの形と、パスの検証はここだけにする。ファイルを作成・変更・削除する処理は持たない。
結果は保持せず、呼ばれるたびにファイルを読む(開いた時点の作業ディレクトリの内容を返すため)。
FastAPI に依存させない(経路は screen_routes.py が持つ)。QA の記録のフォルダ
(`.kiro/specs/<spec>/qa/`)の置き場所の検証は、QA の記録を読み書きする窓口(qa_store)と同じにする。
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Literal, NamedTuple, TypedDict

from kiro_spec import files, qa_store, revisions, spec_writes
from kiro_spec.attention import SpecState
from kiro_spec.revisions import RevisionOut

# 名前の形。スペック名は qa_store.SPEC_NAME と同じ規則(同じ値であることは test_qa_store.py が
# 確かめる)。
SPEC_NAME = r"[a-z0-9][a-z0-9-]*"
FILE_NAME = r"[A-Za-z0-9][A-Za-z0-9._-]*\.md"

SPECS_DIR = ".kiro/specs"
STEERING_DIR = ".kiro/steering"
# 正の書類(機能ごとの正の要件・正の設計書)の置き場。形は spec-baseline が決める。
BASELINE_DIR = ".kiro/baseline"

# 分割の印のファイル。あれば、そのスペックは複数のスペックに分けて扱わなくなった(一覧に出さない)。
# 中身({"split_into": [...], "date": ...})は人が読むための物で、あるかどうかだけを見る。
SPLIT_FILE = "split.json"

# QA の記録(`.kiro/specs/<spec>/qa/`)を、書類の一覧で表す名前。本文は持たない(画面は回答欄を開く)。
QA_DOCUMENT = qa_store.QA_DIR
# QA の記録の一覧のファイル。書類の一覧で、読むだけの書類として出す名前。
QA_INDEX_DOCUMENT = f"{qa_store.QA_DIR}/{qa_store.INDEX_FILE}"

# 読んでよい相対パスの 6 つの形。辿った先も、同じ種類の形であることを求める。
# 正の書類の置き場では、正の要件・正の設計書と baseline.json だけ。機能の名前の形はスペックの名前と
# 同じ。baseline.json は読み出しが内側で読むだけで、内容は返さない(spec-baseline-screen 4.3)。
SPEC_DOCUMENT = re.compile(rf"\.kiro/specs/{SPEC_NAME}/{FILE_NAME}")
SPEC_JSON = re.compile(rf"\.kiro/specs/{SPEC_NAME}/spec\.json")
SPEC_QA_INDEX = re.compile(rf"\.kiro/specs/{SPEC_NAME}/{re.escape(QA_INDEX_DOCUMENT)}")
STEERING_FILE = re.compile(rf"\.kiro/steering/{FILE_NAME}")
BASELINE_DOCUMENT = re.compile(rf"\.kiro/baseline/{SPEC_NAME}/(requirements|design)\.md")
BASELINE_JSON = re.compile(rf"\.kiro/baseline/{SPEC_NAME}/baseline\.json")
SHAPES = (
    SPEC_DOCUMENT,
    SPEC_JSON,
    SPEC_QA_INDEX,
    STEERING_FILE,
    BASELINE_DOCUMENT,
    BASELINE_JSON,
)
# スペック直下のファイル(書類か spec.json)。書いたパスからスペック名とファイル名を取るのに使う。
SPEC_FILE = re.compile(rf"\.kiro/specs/({SPEC_NAME})/({FILE_NAME}|spec\.json)")
# QA の記録のフォルダの直下の YAML のファイル(質問・面談・一覧)。書いたパスの判定に使う。
SPEC_QA_FILE = re.compile(
    rf"\.kiro/specs/({SPEC_NAME})/{re.escape(qa_store.QA_DIR)}/[A-Za-z0-9][A-Za-z0-9._-]*\.yaml"
)
# 要件の修正の依頼のファイル。書いたパスの判定に使う。
REVISIONS = "revisions"
SPEC_REVISION_FILE = re.compile(
    rf"\.kiro/specs/({SPEC_NAME})/{REVISIONS}/{revisions.REVISION_FILE.pattern}", re.ASCII
)

# 書類を並べる順。ここに無い書類(旧い形式の qa.md を含む)は、これらのあとに名前の順で並べる。
# QA の記録は、旧い qa.md があった位置に置く。
DOCUMENT_ORDER = (
    "brief.md",
    "requirements.md",
    "design.md",
    "tasks.md",
    "research.md",
    QA_DOCUMENT,
    QA_INDEX_DOCUMENT,
)

# タスクの行: 字下げの有無にかかわらず、`-` か `*` の箇条書きのチェックボックス。x / X が完了。
TASK_LINE = re.compile(r"\s*[-*]\s+\[([ xX])\]")
# コードフェンスの開き・閉じ。閉じは、開きと同じ記号で、開き以上の長さで、後ろに何も書かないもの。
FENCE_LINE = re.compile(r"\s*(`{3,}|~{3,})(.*)")


class Document(TypedDict):
    name: str
    text: str


class SteeringFile(TypedDict):
    name: str
    # 更新時刻。unix 秒。
    updated_at: float


# 変更の規模(プラグインの rules/change-size.md)。spec.json の change_size に書かれる値。
ChangeSize = Literal["small", "standard", "large"]
CHANGE_SIZES: tuple[ChangeSize, ...] = ("small", "standard", "large")


class Approvals(TypedDict):
    requirements: bool
    design: bool
    tasks: bool


class Tasks(TypedDict):
    # "none": tasks.md が無い。"unknown": あるが 1 つも数えられない。"counted": 数えられた。
    state: Literal["none", "unknown", "counted"]
    # state が "counted" 以外では 0。
    done: int
    total: int


class WorkInfo(TypedDict):
    # 進めている会話の id。作業用フォルダを開くときに `?agent=` に付ける。
    session: str
    # 進めている会話の題。
    title: str
    # 会話の作業用フォルダから読んだ行なら真。偽なら本体のフォルダから読んだ行で、画面は本体を開く
    # (作業用フォルダの無い会話で `?agent=` を付けると、書類の口が見つからないを返すため)。
    worktree: bool


class SpecSummary(TypedDict):
    name: str
    # spec.json が無い・読めない・型が違うとき None(phase も approvals も)。
    phase: str | None
    approvals: Approvals | None
    tasks: Tasks
    # スペックのディレクトリ直下の読んでよいファイルと、QA の記録のファイルの更新時刻の最大。
    # unix 秒。
    updated_at: float
    # spec.json の change_size。無い・知らない値・spec.json が読めないとき None。
    # 段階と承認とは別に読む。
    change_size: ChangeSize | None
    # 分割の印(split.json)があるか。中身が読めなくても、ファイルがあれば真。
    split: bool
    # 作業中の行(終了していない会話が進めているスペック)だけが持つ、進めている会話の情報。
    # 本体の行と、スペック 1 つの詳細では None。
    work: WorkInfo | None


class SpecDetail(SpecSummary):
    # 実在する書類の名前。表示の順。spec.json は入らない。QA の記録のフォルダがあれば、それを表す
    # `qa` と、一覧のファイルが読めれば `qa/index.yaml` が入る。
    documents: list[str]
    # spec.json の baseline_reflected(機能 → 回数)のキーのうち、機能の名前の形に合う物。名前の順。
    # 無い・形が違う・spec.json が読めないときは空。一覧(SpecSummary)には入れない。
    baseline_reflected: list[str]


def resolve(directory: Path, relative: str) -> Path:
    """作業ディレクトリの内側にある、読んでよい形をした実在の通常ファイルだけを返す。

    Web チャットには利用者認証が無いので、この口から任意のファイルを読ませない。形を先に確かめ、
    ファイルシステムに触れる前に断る。シンボリックリンクは辿った先でも内側にあり、
    同じ種類の形であることを求める。外れたときは ValueError(無いときは FileNotFoundError)を
    送出する。呼び出し側はどれも「見つからない」にする。
    """
    # 絶対パスと `..` は、どの形にも合わないのでここで断られる。
    shape = next((shape for shape in SHAPES if shape.fullmatch(relative)), None)
    if shape is None:
        raise ValueError("not a readable path")
    base = files.resolve(directory)
    target = files.resolve(base / relative)
    if not target.is_relative_to(base):
        raise ValueError("outside of the working directory")
    # 内側の別のファイル(秘密の設定など)を指すシンボリックリンクも断るため、辿った先の形も確かめる。
    if not shape.fullmatch(target.relative_to(base).as_posix()):
        raise ValueError("not a readable path")
    if not files.exists(target):
        raise FileNotFoundError(relative)
    if not files.is_file(target):
        raise ValueError("not a regular file")
    return target


def read_document(directory: Path, spec: str, name: str) -> Document:
    """スペックの書類(`.kiro/specs/<spec>/<name>.md` か、QA の記録の一覧のファイル)を 1 つ読む。

    `spec.json` は書類ではない(進み具合として返す)ので、ここでは読ませない。QA の記録を表す
    名前 `qa` は本文を持たないので、形の外として断る。
    """
    if name == QA_INDEX_DOCUMENT:
        target, text = _load_qa_index(directory, spec)
        return {"name": name, "text": text}
    return _read(directory, f"{SPECS_DIR}/{spec}/{name}", SPEC_DOCUMENT, name)


def read_steering(directory: Path, name: str) -> Document:
    """steering のファイル(`.kiro/steering/<name>.md`)を 1 つ読む。"""
    return _read(directory, f"{STEERING_DIR}/{name}", STEERING_FILE, name)


def list_steering(directory: Path) -> list[SteeringFile]:
    """steering のファイルを名前の順に返す。置き場所が無ければ空。

    1 つずつ読み出しと同じ検証に通し、通らないもの(読めないものを含む)は出さない。
    一覧にあるのに開くと「見つからない」になる、という食い違いを作らないため。
    """
    try:
        entries = files.list_dir(directory / STEERING_DIR)
    except OSError:
        return []
    found: list[SteeringFile] = []
    for entry in entries:
        try:
            target, _ = _load(directory, f"{STEERING_DIR}/{entry.name}", STEERING_FILE)
            found.append({"name": entry.name, "updated_at": files.stat(target).mtime})
        except (ValueError, OSError):
            continue
    return found


def list_specs(directory: Path) -> list[SpecSummary]:
    """スペックを、最後に更新された日時の新しい順に返す。置き場所が無ければ空。

    スペック直下のファイルを 1 つずつ読み出しと同じ検証に通し、読んでよいファイルが 1 つも無い
    ディレクトリはスペックとして出さない(開くと「見つからない」になる食い違いを作らないため)。
    """
    try:
        entries = files.list_dir(directory / SPECS_DIR)
    except OSError:
        return []
    summaries: list[SpecSummary] = []
    for entry in entries:
        try:
            summaries.append(get_summary(directory, entry.name))
        except (ValueError, OSError):
            continue
    # 安定ソートなので、同じ日時のものは名前の順のまま残る。
    summaries.sort(key=lambda summary: summary["updated_at"], reverse=True)
    return summaries


def get_summary(directory: Path, spec: str) -> SpecSummary:
    """スペック 1 つの、一覧の行。QA の記録は更新時刻だけを見て、中身は読まない。

    名前の形が違う、無い、読んでよいファイルも QA の記録のファイルも 1 つも無いときは、
    ValueError か OSError を送出する。
    """
    return _summary(directory, spec, _readable_files(directory, spec))


def get_spec(directory: Path, spec: str) -> SpecDetail:
    """スペック 1 つの進み具合と、実在する書類の名前(表示の順)を返す。誤りは get_summary と同じ。"""
    readable = _readable_files(directory, spec)
    summary = _summary(directory, spec, readable)
    names = [name for name in readable if name != "spec.json"]
    if _qa_directory(directory, spec) is not None:
        names.append(QA_DOCUMENT)
        if _has_qa_index(directory, spec):
            names.append(QA_INDEX_DOCUMENT)
    documents = sorted(
        names,
        key=lambda name: (
            DOCUMENT_ORDER.index(name) if name in DOCUMENT_ORDER else len(DOCUMENT_ORDER),
            name,
        ),
    )
    return {
        **summary,
        "documents": documents,
        "baseline_reflected": _baseline_reflected(readable.get("spec.json")),
    }


def _summary(directory: Path, spec: str, readable: dict[str, tuple[float, str]]) -> SpecSummary:
    """読んだファイルから、一覧の行を作る。"""
    if not re.fullmatch(SPEC_NAME, spec):
        raise ValueError
    mtimes = [mtime for mtime, _ in readable.values()] + _qa_mtimes(directory, spec)
    if not mtimes:
        raise FileNotFoundError
    phase, approvals = _progress(readable.get("spec.json"))
    return {
        "name": spec,
        "phase": phase,
        "approvals": approvals,
        "tasks": _count_tasks(readable.get("tasks.md")),
        "updated_at": max(mtimes),
        "change_size": _change_size(readable.get("spec.json")),
        "split": _has_split_marker(directory, spec),
        "work": None,
    }


class Reading(NamedTuple):
    """スペック 1 つの、待ちに関わる今の状態と、画面に出す値。"""

    state: SpecState
    # アーカイブした時刻。アーカイブ済みでなければ None
    archived_at: str | None
    # 対処の済んでいない修正の依頼
    revision: RevisionOut | None
    # QA の質問の数。アーカイブ済みのスペックでは数えず 0
    questions: int


def read_state(directory: Path, spec: str) -> Reading:
    """スペック 1 つの、待ちに関わる今の状態。無い物・読めない物は、待ちにならない値にする。

    アーカイブ済みのスペックは待ちにならないので、QA の記録を読まない。
    """
    spec_json = _readable_file(directory, spec, "spec.json")
    data = _json_object(spec_json)
    archived_at = data.get(spec_writes.ARCHIVED_KEY)
    archived = archived_at is not None
    revision = revisions.open_revision(directory, spec)
    summary = qa_store.NO_QUESTIONS
    if not archived and _qa_directory(directory, spec) is not None:
        summary = qa_store.FileQaStore(directory).summary(spec)
    _, approvals = _progress(spec_json)
    requirements = _readable_file(directory, spec, "requirements.md")
    state: SpecState = {
        "name": spec,
        "qa_updated": summary.updated_at,
        "has_qa": summary.total > 0,
        "written": requirements is not None and approvals is not None and _generated(data),
        "rev": "" if requirements is None else requirements_rev(requirements[1]),
        "approved": approvals is not None and approvals["requirements"],
        "open_revision": revision is not None,
        "unanswered": list(summary.unanswered),
        "archived": archived,
    }
    return Reading(state, str(archived_at) if archived else None, revision, summary.total)


def exists(directory: Path, spec: str) -> bool:
    """スペックがあるか(一覧に出るスペックと同じ決まり)。"""
    try:
        get_summary(directory, spec)
    except (ValueError, OSError):
        return False
    return True


def is_archived(directory: Path, spec: str) -> bool:
    """スペックがアーカイブ済みか。spec.json だけを読む。無い・読めないなら偽。"""
    spec_json = _readable_file(directory, spec, "spec.json")
    return _json_object(spec_json).get(spec_writes.ARCHIVED_KEY) is not None


def requirements_rev(text: str) -> str:
    """要件の本文の版。本文が同じなら同じで、違えば違う文字列。"""
    return hashlib.sha256(text.encode()).hexdigest()


def _json_object(file: tuple[float, str] | None) -> dict[str, object]:
    """JSON の対応表。無い・読めない・対応表でないときは空。"""
    try:
        data = json.loads(file[1]) if file is not None else None
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _generated(data: dict[str, object]) -> bool:
    """要件を書き終えた印が spec.json にあるか。data は、承認を読めた(_progress)物。"""
    approvals = data["approvals"]
    assert isinstance(approvals, dict)
    return approvals["requirements"].get("generated") is True


def spec_of(directory: Path, written_path: str) -> str | None:
    """書いたパスがスペックのファイル(written_file が認めるもの)なら、スペックの名前を返す。

    判定は written_file と同じ。
    """
    written = written_file(directory, written_path)
    return written[0] if written else None


def written_file(directory: Path, written_path: str) -> tuple[str, str] | None:
    """書いたパスがスペックのファイルなら、スペック名とファイル名を返す。

    スペック直下の `.md` と `spec.json` はそのファイル名、QA の記録のフォルダの直下の `.yaml`
    (質問・面談・一覧のファイル)は、どれも QA の記録を表す名前 `qa` にする(12.4)。要件の修正の
    依頼のファイルは `revisions` にする。
    絶対パスは作業ディレクトリ(解決の前後の両方)からの相対パスに直し、相対パスはそのまま使う。
    作業用の写し(worktree)の中、それ以外の深いところ、スペック以外のパスは None。
    書いたパスのファイルには触れない(記録に残ったパスを形だけで判定する)。
    """
    if not written_path:
        return None
    candidate = Path(written_path)
    if candidate.is_absolute():
        relative = _relative_to_any(candidate, (directory, files.resolve(directory)))
        if relative is None:
            return None
    else:
        relative = candidate
    # Path は `./` と重なった `/` を落とすが、`..` は残すので、ここで形に合わなくなる。
    posix = relative.as_posix()
    match = SPEC_FILE.fullmatch(posix)
    if match:
        return match.group(1), match.group(2)
    qa_match = SPEC_QA_FILE.fullmatch(posix)
    if qa_match:
        return qa_match.group(1), QA_DOCUMENT
    revision_match = SPEC_REVISION_FILE.fullmatch(posix)
    return (revision_match.group(1), REVISIONS) if revision_match else None


def _relative_to_any(path: Path, bases: tuple[Path, ...]) -> Path | None:
    for base in bases:
        if path.is_relative_to(base):
            return path.relative_to(base)
    return None


def _has_split_marker(directory: Path, spec: str) -> bool:
    """分割の印のファイルがあるか。中身は読まない(壊れた印でも外す方が安全なため)。"""
    marker = directory / SPECS_DIR / spec / SPLIT_FILE
    return files.exists(marker) or files.is_symlink(marker)


def _readable_files(directory: Path, spec: str) -> dict[str, tuple[float, str]]:
    """スペック直下の、読んでよいファイルの名前と、更新時刻・本文を返す。

    1 つずつ読み出しと同じ検証に通し、通らないもの(UTF-8 で読めないものを含む)は無いものとする。
    """
    if not re.fullmatch(SPEC_NAME, spec):
        return {}
    try:
        entries = files.list_dir(directory / SPECS_DIR / spec)
    except OSError:
        return {}
    found = {entry.name: _readable_file(directory, spec, entry.name) for entry in entries}
    return {name: file for name, file in found.items() if file is not None}


def _readable_file(directory: Path, spec: str, name: str) -> tuple[float, str] | None:
    """スペック直下のファイル 1 つの更新時刻と本文。読んでよい形でない・無い・読めないなら None。"""
    shape = SPEC_JSON if name == "spec.json" else SPEC_DOCUMENT
    try:
        target, text = _load(directory, f"{SPECS_DIR}/{spec}/{name}", shape)
        return files.stat(target).mtime, text
    except (ValueError, OSError):
        return None


def _qa_directory(directory: Path, spec: str) -> Path | None:
    """QA の記録のフォルダ。無い、または外や別のスペックを指すリンクなら None。

    置き場所の検証は、QA の記録を読み書きする窓口と同じにする(一覧にあるのに QA の経路では
    見つからない、という食い違いを作らないため)。
    """
    try:
        return qa_store.FileQaStore(directory).directory(spec)
    except qa_store.NotFound:
        return None


def _qa_mtimes(directory: Path, spec: str) -> list[float]:
    """QA の記録のファイル(質問・面談・一覧)の更新時刻。記録のフォルダが無ければ空。

    窓口(qa_store)と同じく、シンボリックリンクのファイルは無いものとする。
    """
    if _qa_directory(directory, spec) is None:
        return []
    stamps = qa_store.FileQaStore(directory).stamps(spec)
    return [info.mtime for info in stamps.values()]


def _has_qa_index(directory: Path, spec: str) -> bool:
    """QA の記録の一覧のファイルを、書類として読めるか。"""
    try:
        _load_qa_index(directory, spec)
    except (ValueError, OSError):
        return False
    return True


def _load_qa_index(directory: Path, spec: str) -> tuple[Path, str]:
    """QA の記録の一覧のファイルを、書類と同じ検証に通して読む。

    加えて、QA の記録のフォルダが窓口の検証に通ること、一覧のファイル自体がシンボリックリンクで
    ないことを求める(別のスペックの一覧を、このスペックの書類として読ませないため)。
    """
    relative = f"{SPECS_DIR}/{spec}/{QA_INDEX_DOCUMENT}"
    if not SPEC_QA_INDEX.fullmatch(relative):
        raise ValueError("not a readable path")
    qa_directory = _qa_directory(directory, spec)
    if qa_directory is None:
        raise FileNotFoundError(relative)
    if files.is_symlink(qa_directory / qa_store.INDEX_FILE):
        raise ValueError("not a regular file")
    return _load(directory, relative, SPEC_QA_INDEX)


def requirements_approval(directory: Path, spec: str) -> bool | None:
    """スペック `spec` の要件が承認されているか。spec.json が無い(名前の形が違うときも)なら False、
    あるのに読めない・形が違う(外を指すリンクを含む)なら None。

    読み出しの口と同じ検証(名前の形、外を指すリンクを断る)を通す。
    """
    if not re.fullmatch(SPEC_NAME, spec):
        return False
    path = directory / SPECS_DIR / spec / "spec.json"
    if not files.exists(path) and not files.is_symlink(path):
        return False
    _, approvals = _progress(_readable_file(directory, spec, "spec.json"))
    if approvals is None:
        return None
    return approvals["requirements"] is True


def requirements_approved(directory: Path, spec: str) -> bool:
    """スペック `spec` の要件が承認されているか。

    spec.json が無い・読めない・形が違うときは False。
    """
    return requirements_approval(directory, spec) is True


def _progress(spec_json: tuple[float, str] | None) -> tuple[str | None, Approvals | None]:
    """spec.json から段階と承認を取る。無い・JSON でない・型が違うときは、どちらも None。"""
    data = _json_object(spec_json)
    phase = data.get("phase")
    approvals = data.get("approvals")
    if not isinstance(phase, str) or not isinstance(approvals, dict):
        return None, None
    approved: dict[str, bool] = {}
    for key in ("requirements", "design", "tasks"):
        entry = approvals.get(key)
        value = entry.get("approved") if isinstance(entry, dict) else None
        if not isinstance(value, bool):
            return None, None
        approved[key] = value
    return phase, {
        "requirements": approved["requirements"],
        "design": approved["design"],
        "tasks": approved["tasks"],
    }


def _change_size(spec_json: tuple[float, str] | None) -> ChangeSize | None:
    """spec.json から変更の規模を取る。無い・JSON でない・知らない値のときは None。"""
    size = _json_object(spec_json).get("change_size")
    for known in CHANGE_SIZES:
        if size == known:
            return known
    return None


def _baseline_reflected(spec_json: tuple[float, str] | None) -> list[str]:
    """spec.json から、反映した先の機能の名前を取る。無い・JSON でない・形が違うときは空。"""
    reflected = _json_object(spec_json).get("baseline_reflected")
    if not isinstance(reflected, dict):
        return []
    return sorted(name for name in reflected if re.fullmatch(SPEC_NAME, name))


def _count_tasks(tasks_md: tuple[float, str] | None) -> Tasks:
    """tasks.md のチェックボックスの行を数える。コードフェンスの中は数えない。"""
    if tasks_md is None:
        return {"state": "none", "done": 0, "total": 0}
    done = total = 0
    fence: str | None = None
    for line in tasks_md[1].splitlines():
        fence_match = FENCE_LINE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif (
                marker[0] == fence[0]
                and len(marker) >= len(fence)
                and not fence_match.group(2).strip()
            ):
                fence = None
            continue
        if fence is not None:
            continue
        task_match = TASK_LINE.match(line)
        if task_match:
            total += 1
            if task_match.group(1) in "xX":
                done += 1
    if total == 0:
        return {"state": "unknown", "done": 0, "total": 0}
    return {"state": "counted", "done": done, "total": total}


def _read(directory: Path, relative: str, shape: re.Pattern[str], name: str) -> Document:
    _, text = _load(directory, relative, shape)
    return {"name": name, "text": text}


def _load(directory: Path, relative: str, shape: re.Pattern[str]) -> tuple[Path, str]:
    """呼び出し側が求める種類の形に限って resolve し、UTF-8 の本文として読む。

    読めない(UTF-8 でない)ファイルは、UnicodeDecodeError(ValueError の一種)で断る。
    """
    if not shape.fullmatch(relative):
        raise ValueError("not a readable path")
    target = resolve(directory, relative)
    return target, files.read_text(target)
