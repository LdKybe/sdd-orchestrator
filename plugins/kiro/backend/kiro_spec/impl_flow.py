"""実装の進め方の設定(`.kiro/settings/impl-flow.yaml`)を読み、検査し、書く。

設定は実装のスキル(/kiro:impl)が読むふつうのファイルで、git で管理する。ここはファイルを書くだけで、
git の操作はしない(コミットは、あとで作業するだれかが行う)。
"""

from pathlib import Path
from typing import Final, Literal, TypedDict, get_args

from kiro_spec import files, qa_yaml

Implementer = Literal["main", "subagent"]
Review = Literal["task", "major", "none"]
Key = Literal["implementer", "review"]


class Item(TypedDict):
    value: str  # いま効いている値(不正・欠けなら既定の値)
    source: Literal["file", "default"]


class Problem(TypedDict):
    key: Literal["implementer", "review", "file"]
    reason: str  # 利用者に見せる日本語の 1 文


class ImplFlow(TypedDict):
    implementer: Item  # だれが実装するか(本体か、実装役のサブエージェント)
    review: Item
    problems: list[Problem]


KEYS: Final[tuple[Key, ...]] = ("implementer", "review")
DEFAULTS: Final[dict[Key, str]] = {"implementer": "main", "review": "major"}
CHOICES: Final[dict[Key, tuple[str, ...]]] = {
    "implementer": get_args(Implementer),
    "review": get_args(Review),
}
RELATIVE: Final = ".kiro/settings/impl-flow.yaml"
# 読む上限。2 行のファイルなので、これを超えるのは別の物
MAX_BYTES: Final = 64 * 1024


def read(directory: Path) -> ImplFlow:
    """いま効いている値と出どころ、ファイルの問題を返す。例外は送出しない。"""
    data, problems = _load(directory / RELATIVE)
    flow: ImplFlow = {
        "implementer": {"value": DEFAULTS["implementer"], "source": "default"},
        "review": {"value": DEFAULTS["review"], "source": "default"},
        "problems": problems,
    }
    for key in KEYS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, str) and value in CHOICES[key]:
            flow[key] = {"value": value, "source": "file"}
        else:
            flow["problems"].append({"key": key, "reason": _value_problem(key, value)})
    return flow


def write(directory: Path, review: Review, implementer: Implementer | None = None) -> ImplFlow:
    """2 つのキーだけを決まった場所に書き、書いたあとの read の結果を返す。`implementer` を省くと、
    いま効いている値(ファイルの値か既定)を書く。"""
    if implementer is None:
        implementer = read(directory)["implementer"]["value"]  # type: ignore[assignment]
    target = _target(directory)
    files.make_dir(target.parent)
    _target(directory)  # 作ったフォルダも確かめ直す
    # git で管理するふつうのファイルなので、ほかの利用者からも読める権限にする(あれば今の権限)
    mode = files.stat(target).mode if files.exists(target) else 0o644
    files.write_text_atomic(target, f"implementer: {implementer}\nreview: {review}\n", mode=mode)
    return read(directory)


def _target(directory: Path) -> Path:
    """書く先。プロジェクトの内側で、途中にも先にもシンボリックリンクが無いことを確かめる。"""
    root = files.resolve(directory)
    target = root / RELATIVE
    current = root
    for part in Path(RELATIVE).parts:
        current = current / part
        if files.is_symlink(current):
            raise ValueError(f"{RELATIVE} の途中にシンボリックリンクがあるので書きません")
    if not files.resolve(target).is_relative_to(root):
        # リンクは上で断っているので、ここに来るのは、確かめる間に置き換えられたときだけ
        raise ValueError(f"{RELATIVE} がプロジェクトの外を指しているので書きません")
    if files.exists(target) and not files.is_file(target):
        raise ValueError(f"{RELATIVE} がファイルではないので書きません")
    return target


def _value_problem(key: Key, value: object) -> str:
    choices = "・".join(CHOICES[key])
    if value is None or value == "":
        what = f"{key} の値が空なので"
    elif isinstance(value, str):
        what = f"{key} の値「{value}」は使えないので"
    else:
        what = f"{key} の値が文字ではないので"
    return f"{what}、既定の {DEFAULTS[key]} で動きます(選べる値: {choices})。"


def _load(path: Path) -> tuple[dict[str, object], list[Problem]]:
    try:
        if not files.exists(path) and not files.is_symlink(path):
            return {}, []
        if not files.is_file(path):
            return {}, [_file_problem("ファイルではありません。")]
        if files.stat(path).size > MAX_BYTES:
            return {}, [_file_problem("ファイルが大きすぎます。")]
        text = files.read_text(path)
    except UnicodeDecodeError:
        return {}, [_file_problem("文字コードが UTF-8 ではありません。")]
    except OSError:
        return {}, [_file_problem("ファイルを開けません。")]
    if not text.strip():
        return {}, []
    try:
        return qa_yaml.load(text), []
    except qa_yaml.YamlProblem as problem:
        return {}, [_file_problem(problem.message)]


def _file_problem(detail: str) -> Problem:
    return {"key": "file", "reason": f"{RELATIVE} を読めないので、既定の進め方で動きます。{detail}"}
