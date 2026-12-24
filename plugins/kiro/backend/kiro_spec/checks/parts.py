"""「入力が同じ」の決め方と、記録の置き場。kiro-check と、ほかのコマンドが使う。"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Union

from kiro_spec.checks.inputs import Git, system_git
from kiro_spec.checks.rules import Unknown

JsonValue = Union[None, bool, int, float, str, Sequence["JsonValue"], Mapping[str, "JsonValue"]]


class Parts:
    """1 つの作業フォルダの、入力の中身と記録。"""

    def fingerprint(
        self, names: Sequence[str] | None, commits: Sequence[str] = ()
    ) -> str | Unknown:
        return Unknown("SKELETON")

    def key(self, values: Mapping[str, JsonValue]) -> str:
        return "SKELETON"

    def load(self, area: str, key: str) -> list[Mapping[str, JsonValue]]:
        return [{"SKELETON": True}]

    def save(self, area: str, key: str, data: Mapping[str, JsonValue]) -> Unknown | None:
        return Unknown("SKELETON")


def open_parts(root: Path, git: Git = system_git) -> Parts | Unknown:
    """作業フォルダ(git の最上位)の部品。最上位でないか、git のリポジトリでなければ Unknown。"""
    return Unknown("SKELETON")
