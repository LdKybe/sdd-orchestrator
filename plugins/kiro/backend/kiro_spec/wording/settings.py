"""プロジェクトの設定 `.kiro/settings/wording.yaml` を読み、既定の値を埋める。

形はスペック spec-japanese-check の design.md の「設定と記録の形」。ファイルが無ければ既定の値
(言葉の一覧は空、読み直しの上限は 2 回、対象の書類は 5 つ)。形が違えば SettingsError。
"""

from dataclasses import dataclass
from pathlib import Path

from kiro_spec import files
from kiro_spec.qa_yaml import YamlProblem, load

SETTINGS_FILE = ".kiro/settings/wording.yaml"
DEFAULT_MAX_REVIEWS = 2
DEFAULT_DOCUMENTS = ("brief.md", "requirements.md", "design.md", "tasks.md", "research.md")

# 書き手に向けた説明の文。試験は、どの誤りかが分かる語(キーの名前など)が入ることを確かめる。
CANNOT_OPEN = SETTINGS_FILE + " を読めません({error})。"
NOT_YAML = SETTINGS_FILE + " を YAML として読めません({error})。"
BAD_REVIEW = SETTINGS_FILE + " の review は「名前: 値」の形で書いてください。"
BAD_WORDS = SETTINGS_FILE + " の words は箇条書き(- word: …)で書いてください。"
BAD_WORD = (
    SETTINGS_FILE + " の words の {index} 番目は word・instead・why を持つ項目にしてください。"
)
MISSING_KEY = (
    SETTINGS_FILE
    + " の words の {index} 番目に {key} がありません(空でない文字列で書いてください)。"
)
BAD_ALLOW = SETTINGS_FILE + " の words の {index} 番目の allow は、文字列の箇条書きにしてください。"
BAD_MAX_REVIEWS = SETTINGS_FILE + " の review.max_reviews は 1 以上の整数にしてください。"
BAD_DOCUMENTS = SETTINGS_FILE + " の review.documents は、ファイルの名前の箇条書きにしてください。"


class SettingsError(Exception):
    """設定のファイルが読めない、または形が違う。文面は書き手に向けた説明。"""


@dataclass(frozen=True)
class Word:
    word: str
    instead: str
    why: str
    allow: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settings:
    words: tuple[Word, ...] = ()
    max_reviews: int = DEFAULT_MAX_REVIEWS
    documents: tuple[str, ...] = DEFAULT_DOCUMENTS
    file: str = SETTINGS_FILE


def read_settings(project: Path) -> Settings:
    path = project / SETTINGS_FILE
    try:
        text = files.read_text(path)
    except FileNotFoundError:
        return Settings()
    except (OSError, UnicodeDecodeError) as error:
        raise SettingsError(CANNOT_OPEN.format(error=error)) from None
    try:
        data = load(text)
    except YamlProblem as error:
        raise SettingsError(NOT_YAML.format(error=error)) from None
    review = data.get("review")
    if review is None:
        review = {}
    if not isinstance(review, dict):
        raise SettingsError(BAD_REVIEW)
    return Settings(
        words=_words(data.get("words")),
        max_reviews=_max_reviews(review.get("max_reviews", DEFAULT_MAX_REVIEWS)),
        documents=_documents(review.get("documents", list(DEFAULT_DOCUMENTS))),
    )


def _words(value: object) -> tuple[Word, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise SettingsError(BAD_WORDS)
    return tuple(_word(index, item) for index, item in enumerate(value, start=1))


def _word(index: int, item: object) -> Word:
    if not isinstance(item, dict):
        raise SettingsError(BAD_WORD.format(index=index))
    texts = {}
    for key in ("word", "instead", "why"):
        text = item.get(key)
        if not isinstance(text, str) or not text.strip():
            raise SettingsError(MISSING_KEY.format(index=index, key=key))
        texts[key] = text.strip()
    allow = item.get("allow")
    if allow is None:
        allow = []
    if not isinstance(allow, list) or not all(isinstance(a, str) and a.strip() for a in allow):
        raise SettingsError(BAD_ALLOW.format(index=index))
    return Word(**texts, allow=tuple(a.strip() for a in allow))


def _max_reviews(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SettingsError(BAD_MAX_REVIEWS)
    return value


def _documents(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(d, str) and d.strip() for d in value):
        raise SettingsError(BAD_DOCUMENTS)
    return tuple(d.strip() for d in value)
