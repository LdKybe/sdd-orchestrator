"""ruff(Python のリンタ)で関数の大きさをはかるつなぎ(`tool: ruff`)。

プロジェクトの lint の設定を読まず(`--isolated`)、4 つの規則と設定の上限だけで走らせる。
違反の場所は関数の名前の 1 行や内側のブロックで、関数の範囲は出力に無いので、関数の範囲は
構文木(標準の ast)から取る。検査を止めるコメントは、道具がそのまま働かせる
(除外コメントとして数える)。
"""

import ast
import json
import re
from collections.abc import Iterator, Sequence
from typing import ClassVar

from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import (
    FunctionSpan,
    Launch,
    Marker,
    Metric,
    SizeReport,
    SizeViolation,
    Unreadable,
)
from kiro_spec.quality.model import Limits

RULES: dict[str, Metric] = {
    "C901": "complexity",
    "PLR0913": "arguments",
    "PLR0915": "statements",
    "PLR1702": "nesting",  # 試験中の規則で、--preview が要る
}
# 違反の文の終わりの「(値 > 上限)」
_NUMBERS = re.compile(r"\((\d+) > (\d+)\)")
# 検査を止めるコメントの形: 番号なし、番号つき(`: C901, PLR0913`)、ファイルの全体(頭に `ruff:`)
_NOQA = re.compile(
    r"(?:ruff:\s*)?noqa\b(?::\s*(?P<codes>[A-Z]+[0-9]+(?:[,\s]+[A-Z]+[0-9]+)*))?", re.I
)


class Ruff:
    markers: ClassVar[Sequence[Marker]] = (Marker("lint", "noqa", _NOQA, frozenset(RULES)),)

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(
        self, launch: Launch, files: Sequence[str], limits: Limits
    ) -> SizeReport | Unreadable:
        command = [
            "check",
            "--isolated",
            "--preview",
            "--no-cache",
            "--select",
            ",".join(RULES),
            *("--config", f"lint.mccabe.max-complexity={limits['complexity']}"),
            *("--config", f"lint.pylint.max-args={limits['arguments']}"),
            *("--config", f"lint.pylint.max-statements={limits['statements']}"),
            *("--config", f"lint.pylint.max-nested-blocks={limits['nesting']}"),
            *("--output-format", "json"),
            *(base.cwd_path(launch, path) for path in files),
        ]
        done = base.run(launch, command)
        if isinstance(done, Unreadable):
            return done
        shown = [*launch.tool["command"], *command]
        if done.returncode not in (0, 1):  # 1 は「違反がある」
            return base.failed(shown, done, "ruff が失敗で終わりました")
        try:
            violations = [v for item in json.loads(done.stdout) if (v := _violation(launch, item))]
            functions = [span for path in files for span in _functions(launch, path)]
        except (OSError, SyntaxError, ValueError, KeyError, TypeError, AttributeError):
            return base.failed(shown, done, "ruff の出力か、対象のファイルを読み込めません")
        return {"functions": functions, "violations": violations}


def _violation(launch: Launch, item: dict[str, object]) -> SizeViolation | None:
    """見ている規則の違反を、そろえた形にする。ほかの規則の物は None。

    見ている規則の違反なのに読めない物(数が無い、リポジトリの外のファイル)は、例外にする
    (違反なしとして合格にしない)。
    """
    metric = RULES.get(str(item["code"]))
    if metric is None:
        return None
    path = base.repo_path(launch, str(item["filename"]))
    if path is None:
        raise ValueError
    numbers: re.Match[str] = _NUMBERS.search(str(item["message"]))  # type: ignore[assignment]
    location: dict[str, int] = item["location"]  # type: ignore[assignment]
    return {
        "file": path,
        "line": location["row"],
        "metric": metric,
        "value": int(numbers[1]),
        "limit": int(numbers[2]),
    }


def _functions(launch: Launch, path: str) -> Iterator[FunctionSpan]:
    """ファイルの中の関数の範囲(入れ子の関数とメソッドを含む)。デコレータの行から数える。"""
    tree = ast.parse(base.read_text(launch.root / path))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            yield {"file": path, "name": node.name, "start": start, "end": node.end_lineno or start}
