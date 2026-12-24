"""「入力が同じ」の決め方と、記録の置き場。kiro-check と、ほかのコマンドが使う。

使う側は、走らせる前とあとで `fingerprint` を取り、違えば保存しない。`Unknown` のときは、保存した
結果を使わず、保存もしない。
"""

import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from kiro_spec import files
from kiro_spec.checks import inputs, settings
from kiro_spec.checks.inputs import Git, system_git
from kiro_spec.checks.rules import Unknown, digest
from kiro_spec.checks.store import Store

# JSON にできる値
JsonValue = object


class Parts:
    """1 つの作業フォルダの、入力の中身と記録。"""

    def __init__(self, root: Path, git: Git, store: Store, now: Callable[[], int]) -> None:
        self._root = root
        self._git = git
        self._now = now
        self.store = store

    def fingerprint(
        self, names: Sequence[str] | None, commits: Sequence[str] = ()
    ) -> str | Unknown:
        """範囲の中身のハッシュ。names は checks.yaml の範囲の名前で、None なら全部のファイル。"""
        try:
            ranges = self._ranges(names)
            return digest(inputs.fingerprint(self._git, self._root, ranges, commits))
        except (inputs.Unreadable, settings.BadSettings) as error:
            return Unknown(str(error))

    def _ranges(self, names: Sequence[str] | None) -> list[settings.Range]:
        written = settings.read(self._root).ranges  # 範囲を使わなくても、設定の誤りは見過ごさない
        if names is None:
            return [inputs.EVERYTHING]
        if not names:
            raise inputs.Unreadable("入力の範囲の名前がありません")
        for name in names:
            if name not in written:
                raise settings.BadSettings(f"入力の範囲「{name}」がありません")
        return [written[name] for name in names]

    def key(self, values: Mapping[str, JsonValue]) -> str:
        """記録を探し出す鍵。`fingerprint` の結果、コマンド、道具の版などから作る。"""
        return digest(values)

    def load(self, area: str, key: str) -> list[Mapping[str, JsonValue]]:
        """その鍵の記録の中身。古い順。無いときと、置き場を読めないときは空。"""
        return [stored.data for stored in self.store.find(area, key)]

    def save(self, area: str, key: str, data: Mapping[str, JsonValue]) -> Unknown | None:
        """1 件を保存する。書けなければ、理由を返す。area は、使う側の名前(英小文字とハイフン)。"""
        number = self.add(area, key, data)
        return number if isinstance(number, Unknown) else None

    def add(self, area: str, key: str, data: Mapping[str, JsonValue]) -> str | Unknown:
        """`save` と同じ。保存できたら、記録の番号を返す。"""
        try:
            return self.store.add(area, key, data, self._now())
        except OSError as error:
            return Unknown(f"記録を保存できません({type(error).__name__})")


def open_parts(
    root: Path, git: Git = system_git, now: Callable[[], int] = time.time_ns
) -> Parts | Unknown:
    """作業フォルダ(git の最上位)の部品。最上位でないか、git のリポジトリでなければ Unknown。"""
    try:
        if inputs.top(git, root) != files.resolve(root):
            return Unknown(f"{root} は、git の作業フォルダの最上位ではありません")
        store = Store(inputs.shared_folder(git, root))
    except inputs.Unreadable as error:
        return Unknown(str(error))
    return Parts(root, git, store, now)
