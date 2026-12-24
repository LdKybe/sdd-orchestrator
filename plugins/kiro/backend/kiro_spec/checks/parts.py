"""「入力が同じ」の決め方と、記録の置き場。kiro-check と、ほかのコマンドが使う。

使う側は、走らせる前とあとで `fingerprint` を取り、違えば保存しない。`Unknown` のときは、保存した
結果を使わず、保存もしない。
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

from kiro_spec import files
from kiro_spec.checks import inputs, settings
from kiro_spec.checks.inputs import Git, system_git
from kiro_spec.checks.rules import Unknown, digest

# JSON にできる値
JsonValue = object


class Parts:
    """1 つの作業フォルダの、入力の中身と記録。"""

    def __init__(self, root: Path, git: Git) -> None:
        self._root = root
        self._git = git

    def fingerprint(
        self, names: Sequence[str] | None, commits: Sequence[str] = ()
    ) -> str | Unknown:
        """範囲の中身のハッシュ。names は checks.yaml の範囲の名前で、None なら全部のファイル。"""
        try:
            ranges = [inputs.EVERYTHING] if names is None else self._ranges(names)
            return digest(inputs.fingerprint(self._git, self._root, ranges, commits))
        except (inputs.Unreadable, settings.BadSettings) as error:
            return Unknown(str(error))

    def _ranges(self, names: Sequence[str]) -> list[settings.Range]:
        if not names:
            raise inputs.Unreadable("入力の範囲の名前がありません")
        written = settings.read(self._root).ranges
        for name in names:
            if name not in written:
                raise settings.BadSettings(f"入力の範囲「{name}」がありません")
        return [written[name] for name in names]

    def key(self, values: Mapping[str, JsonValue]) -> str:
        return "SKELETON"

    def load(self, area: str, key: str) -> list[Mapping[str, JsonValue]]:
        return [{"SKELETON": True}]

    def save(self, area: str, key: str, data: Mapping[str, JsonValue]) -> Unknown | None:
        return Unknown("SKELETON")


def open_parts(root: Path, git: Git = system_git) -> Parts | Unknown:
    """作業フォルダ(git の最上位)の部品。最上位でないか、git のリポジトリでなければ Unknown。"""
    try:
        if inputs.top(git, root) != files.resolve(root):
            return Unknown(f"{root} は、git の作業フォルダの最上位ではありません")
        inputs.shared_folder(git, root)
    except inputs.Unreadable as error:
        return Unknown(str(error))
    return Parts(root, git)
