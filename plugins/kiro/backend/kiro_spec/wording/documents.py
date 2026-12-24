"""検査するファイルから、言葉を探す文を取り出す。

書類(Markdown など)は全文を 1 つの文とする。質問のファイル(`.yaml`)は、質問文の欄
(件名・背景・問い・影響・選択肢・推奨)だけを取り出す。回答・状況・結論・履歴は調べない。
"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from kiro_spec import files
from kiro_spec.qa_yaml import YamlProblem, load

QUESTION_SUFFIXES = (".yaml", ".yml")
QUESTION_FIELDS = ("title", "background", "question", "why")

# 書き手に向けた説明の文。試験は、読めなかったファイルの名前が入ることを確かめる。
CANNOT_OPEN = "{path} を読めません({error})。"
NOT_YAML = "{path} を YAML として読めません({error})。"
NOT_OBJECT = "{path} の一番外側が {{ }} の形ではありません。"


class Unreadable(Exception):
    """ファイルが読めない。文面は書き手に向けた説明。"""


@dataclass(frozen=True)
class Passage:
    """言葉を探す 1 つの文。field は質問のファイルの欄の名前(書類では None)。"""

    text: str
    field: str | None = None


def is_question(path: Path) -> bool:
    return path.suffix in QUESTION_SUFFIXES


def passages(path: Path) -> list[Passage]:
    """ファイルの、言葉を探す文の並び。"""
    text = _read(path)
    if not is_question(path):
        return [Passage(text)]
    return question_passages(path, text)


def question_passages(path: Path, text: str) -> list[Passage]:
    try:
        data = load(text)
    except YamlProblem as error:
        raise Unreadable(NOT_YAML.format(path=path, error=error)) from None
    return _question_fields(data)


def _question_fields(data: dict) -> list[Passage]:
    found = [_passage(data.get(name), name) for name in QUESTION_FIELDS]
    choices = data.get("choices")
    for index, choice in enumerate(choices if isinstance(choices, list) else [], start=1):
        if isinstance(choice, dict):
            label = choice.get("id") if isinstance(choice.get("id"), str) else str(index)
            found.append(_passage(choice.get("text"), f"choices[{label}]"))
    found.append(_passage(data.get("recommendation"), "recommendation"))
    return [p for p in found if p is not None]


def _passage(value: object, name: str) -> Passage | None:
    return Passage(value, name) if isinstance(value, str) and value else None


def _read(path: Path) -> str:
    try:
        return files.read_text(path)
    except (OSError, UnicodeDecodeError) as error:
        raise Unreadable(CANNOT_OPEN.format(path=path, error=error)) from None


# --- スペックのフォルダの中の場所 ---------------------------------------------------------------

SPECS_DIR = ".kiro/specs"
SPEC_FILE = "spec.json"
REQUIREMENTS_FILE = "requirements.md"
TARGET_KEY = "wording_review"
SETTLED_STATUSES = frozenset({"確定", "取り下げ"})

_SPEC_NAME = re.compile(r"[a-z0-9][a-z0-9-]*", re.ASCII)
_QUESTION_NAME = re.compile(r"Q-[0-9]+\.yaml", re.ASCII)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


@dataclass(frozen=True)
class Located:
    """スペックのフォルダの中のファイル。key は記録の名前(`requirements.md`、`qa/Q-03.yaml`)。"""

    folder: Path
    key: str

    @property
    def path(self) -> Path:
        return self.folder / self.key

    @property
    def question(self) -> bool:
        return self.key.startswith("qa/")


def is_spec_name(name: str) -> bool:
    return _SPEC_NAME.fullmatch(name) is not None


def spec_folder(project: Path, name: str) -> Path | None:
    if not is_spec_name(name):
        return None
    return project / SPECS_DIR / name


def locate(relative: str) -> tuple[str, str] | None:
    """プロジェクトからの相対パス(`/` 区切り)を、スペックの名前と記録の名前に分ける。

    対象は、スペックのフォルダの直下の Markdown と、`qa/Q-<数>.yaml`。ほかは None。
    """
    prefix = SPECS_DIR + "/"
    if not relative.startswith(prefix):
        return None
    parts = relative[len(prefix) :].split("/")
    if not _SPEC_NAME.fullmatch(parts[0]):
        return None
    rest = parts[1:]
    if len(rest) == 1 and rest[0].endswith(".md"):
        return parts[0], rest[0]
    if len(rest) == 2 and rest[0] == "qa" and _QUESTION_NAME.fullmatch(rest[1]):
        return parts[0], "/".join(rest)
    return None


def read_spec_json(folder: Path) -> dict | None:
    """spec.json の中身。無ければ None。読めない・形が違えば Unreadable。"""
    path = folder / SPEC_FILE
    try:
        text = files.read_text(path)
        data = json.loads(text)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise Unreadable(CANNOT_OPEN.format(path=path, error=error)) from None
    if not isinstance(data, dict):
        raise Unreadable(NOT_OBJECT.format(path=path))
    return data


def is_target(spec: dict | None) -> bool:
    """読み直しの点検の対象のスペックか。spec.json の無いフォルダ(聞き取りの段階)はいつも対象。"""
    return spec is None or spec.get(TARGET_KEY) is True


def review_targets(folder: Path, documents: tuple[str, ...]) -> list[str]:
    """読み直しを受けているべきファイルの記録の名前。存在する対象の書類と、未決の質問。"""
    keys = [d for d in documents if files.is_file(folder / d) and _counts(folder / d)]
    qa = folder / "qa"
    try:
        listed = files.list_dir(qa)
    except OSError:  # 無い、または読めない
        listed = []
    for name in (p.name for p in listed if _QUESTION_NAME.fullmatch(p.name)):
        data = _question_data(qa / name)
        if data.get("status") not in SETTLED_STATUSES:
            keys.append(f"qa/{name}")
    return keys


def _counts(path: Path) -> bool:
    """初期化が書いた直後の要件(`## Requirements` の下に要件の見出しが無い)は数えない。"""
    if path.name != REQUIREMENTS_FILE:
        return True
    sections: list[bool] = []  # 見出し 1・2 ごとに、`## Requirements` の節か
    for line in _read(path).splitlines():
        heading = _HEADING.match(line)
        if not heading:
            continue
        level = len(heading.group(1))
        if level <= 2:
            sections.append(level == 2 and heading.group(2).lower().startswith("requirements"))
        elif level == 3 and sections and sections[-1]:
            return True
    return False


def content_hash(path: Path) -> str:
    """読み直した中身のハッシュ。書類は行末の空白を除いた全文、質問は質問文の欄だけから取る。"""
    if is_question(path):
        pieces = [[p.field, p.text] for p in question_passages(path, _read(path))]
        source = json.dumps(
            pieces,
            ensure_ascii=False,  # pragma: no mutate: None も偽で、False と同じ結果になる
        )
    else:
        joined = "\n".join(line.rstrip() for line in _read(path).splitlines())
        # 各行の末尾の空白は除いてあり、残る末尾の空白は改行だけなので、rstrip() と同じ結果になる
        source = joined.rstrip("\n")  # pragma: no mutate: 上の注記
    return "sha256:" + hashlib.sha256(source.encode()).hexdigest()


def _question_data(path: Path) -> dict:
    try:
        return load(_read(path))
    except YamlProblem as error:
        raise Unreadable(NOT_YAML.format(path=path, error=error)) from None
