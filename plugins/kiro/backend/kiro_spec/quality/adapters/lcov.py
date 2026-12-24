"""lcov の報告を読むつなぎ(`tool: lcov`)。

`command` は、試験をカバレッジつきで走らせ、`lcov.info` を書くコマンド
(例: `vitest run --coverage`)。報告の `SF`(ファイル)と `DA`(行と、通った回数)を読む。
除外の書き方は、vitest の v8 と istanbul の物。
"""

import re
from collections.abc import Sequence
from typing import ClassVar

from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import FileCoverage, Launch, Marker, Unreadable

DEFAULT_REPORT = "coverage/lcov.info"
# 範囲の終わりの印(`v8 ignore stop`)は、除外を足す物ではないので入れない
_ARGS = r"\s+(?:next|start|if|else|file)(?:\s+\d+)?"


class Lcov:
    markers: ClassVar[Sequence[Marker]] = (
        Marker("coverage", "v8 ignore", re.compile(r"v8\s+ignore" + _ARGS)),
        Marker("coverage", "c8 ignore", re.compile(r"c8\s+ignore" + _ARGS)),
        Marker("coverage", "istanbul ignore", re.compile(r"istanbul\s+ignore" + _ARGS)),
    )

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(self, launch: Launch) -> dict[str, FileCoverage] | Unreadable:
        text = base.fresh_report(launch, DEFAULT_REPORT)
        if isinstance(text, Unreadable):
            return text
        files: dict[str, FileCoverage] = {}
        current: FileCoverage | None = None
        try:
            for line in text.splitlines():
                key, _, value = line.partition(":")
                if key == "SF":
                    path = base.repo_path(launch, value.strip())
                    current = None
                    if path is not None:
                        current = files.setdefault(path, {"covered": set(), "missed": set()})
                elif key == "DA" and current is not None:
                    number, hits = value.split(",")[:2]
                    current["covered" if int(hits) > 0 else "missed"].add(int(number))
        except ValueError:
            return Unreadable(
                f"カバレッジの報告 {launch.report(DEFAULT_REPORT)} を読み込めません。"
            )
        if "end_of_record" not in text:
            return Unreadable(
                f"カバレッジの報告 {launch.report(DEFAULT_REPORT)} に記録がありません。"
            )
        return files
