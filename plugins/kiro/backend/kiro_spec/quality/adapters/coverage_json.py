"""coverage.py の JSON の報告を読むつなぎ(`tool: coverage-json`)。

`command` は、試験をカバレッジつきで走らせ、JSON の報告を書くコマンド
(例: `pytest --cov=app --cov-report=json:coverage.json`)。報告の `files` の
`executed_lines`・`missing_lines` を読む。報告のパスは、走らせたフォルダからの相対。
"""

import json
import re
from collections.abc import Sequence
from typing import ClassVar

from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import FileCoverage, Launch, Marker, Unreadable

DEFAULT_REPORT = "coverage.json"


class CoverageJson:
    markers: ClassVar[Sequence[Marker]] = (
        Marker("coverage", "pragma: no cover", re.compile(r"pragma[:\s]\s*no\s*cover", re.I)),
        Marker("coverage", "pragma: no branch", re.compile(r"pragma[:\s]\s*no\s*branch", re.I)),
    )

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(self, launch: Launch) -> dict[str, FileCoverage] | Unreadable:
        text = base.fresh_report(launch, DEFAULT_REPORT)
        if isinstance(text, Unreadable):
            return text
        try:
            files = json.loads(text)["files"]
            return {
                path: _file(entry)
                for name, entry in files.items()
                if (path := base.repo_path(launch, name)) is not None
            }
        except (ValueError, KeyError, TypeError, AttributeError):
            return Unreadable(
                f"カバレッジの報告 {launch.report(DEFAULT_REPORT)} を読み込めません。"
            )


def _file(entry: dict[str, object]) -> FileCoverage:
    return {
        "covered": set(entry["executed_lines"]),  # type: ignore[call-overload]
        "missed": set(entry["missing_lines"]),  # type: ignore[call-overload]
    }
