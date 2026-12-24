"""Lean を使うかの設定(`.kiro/settings/lean.yaml`)を読み、検査し、書く。

設定は kiro のスキル(discovery・設計・small の実装)が読むふつうのファイルで、git で管理する。
鍵は `enabled`(真偽)だけ。ファイルや鍵が無い・値が真偽でない・読めないときは使う(True)で動き、
読めなかった理由を問題として返す。ここはファイルを書くだけで、git の操作はしない。
形は実装の進め方の設定(impl_flow)にそろえる。
"""

from pathlib import Path
from typing import Final, Literal, TypedDict

from kiro_spec import files, qa_yaml


class Item(TypedDict):
    value: bool  # いま効いている値(欠け・誤りなら True)
    source: Literal["file", "default"]


class Problem(TypedDict):
    key: Literal["enabled", "file"]
    reason: str  # 利用者に見せる日本語の 1 文


class LeanSetting(TypedDict):
    enabled: Item
    problems: list[Problem]


DEFAULT: Final = True
RELATIVE: Final = ".kiro/settings/lean.yaml"
# 読む上限。1 行のファイルなので、これを超えるのは別の物
MAX_BYTES: Final = 64 * 1024


def read(directory: Path) -> LeanSetting:
    """いま効いている値と出どころ、ファイルの問題を返す。例外は送出しない。"""
    data, problems = _load(directory / RELATIVE)
    setting: LeanSetting = {
        "enabled": {"value": DEFAULT, "source": "default"},
        "problems": problems,
    }
    if "enabled" in data:
        value = data["enabled"]
        if isinstance(value, bool):
            setting["enabled"] = {"value": value, "source": "file"}
        else:
            setting["problems"].append({"key": "enabled", "reason": _value_problem(value)})
    return setting


def write(directory: Path, enabled: bool) -> LeanSetting:
    """`enabled` の 1 行だけを決まった場所に書き、書いたあとの read の結果を返す。"""
    target = _target(directory)
    files.make_dir(target.parent)
    _target(directory)  # 作ったフォルダも確かめ直す
    # git で管理するふつうのファイルなので、ほかの利用者からも読める権限にする(あれば今の権限)
    mode = files.stat(target).mode if files.exists(target) else 0o644
    files.write_text_atomic(target, f"enabled: {'true' if enabled else 'false'}\n", mode=mode)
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


def _value_problem(value: object) -> str:
    if value is None or value == "":
        what = "enabled の値が空なので"
    elif isinstance(value, str):
        what = f"enabled の値「{value}」は真偽ではないので"
    else:
        what = "enabled の値が真偽ではないので"
    return f"{what}、Lean を使う設定で動きます(書ける値: true・false)。"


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
    return {
        "key": "file",
        "reason": f"{RELATIVE} を読めないので、Lean を使う設定で動きます。{detail}",
    }
