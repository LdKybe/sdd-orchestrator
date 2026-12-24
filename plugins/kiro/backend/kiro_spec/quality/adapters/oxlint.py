"""oxlint(JavaScript・TypeScript のリンタ)で関数の大きさをはかるつなぎ(`tool: oxlint`)。

プロジェクトの lint の設定を読まず、一時の設定のファイル(`-c`)で、4 つの規則と設定の上限だけで
走らせる。2 回走らせる: 1 回目は上限つき(違反)、2 回目は複雑度の上限を 0 にして(全部の関数が、
関数の全体の範囲つきで報告されるので、関数の範囲の一覧になる)。
出力の `labels[].span` の `offset`・`length` は UTF-8 のバイト数。
"""

import json
import re
from collections.abc import Sequence
from typing import ClassVar

from kiro_spec import files as file_io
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

# リンタの規則の名前と、設定の上限のキー(そろえた形の指標の名前でもある)
RULES: dict[str, Metric] = {
    "complexity": "complexity",
    "max-statements": "statements",
    "max-params": "arguments",
    "max-depth": "nesting",
}
_CODE = re.compile(r"^eslint\(([\w-]+)\)$")
_VALUE = re.compile(r"\((\d+)\)|complexity of (\d+)")
_LIMIT = re.compile(r"Maximum allowed is (\d+)")
_NAME = re.compile(r"(?:function|method) `([^`]+)`")
ANONYMOUS = "(anonymous)"
# `eslint-disable`・`oxlint-disable`(`-line`・`-next-line` を含む)と、止める規則の並び。
# `eslint-enable` は入れない。理由は `--` のあとに書くので、`--` を規則の名前に読まない
_RULE = r"(?!--)[\w@][\w@/-]*"
_DISABLE = re.compile(
    rf"(?:eslint|oxlint)-disable(?:-next-line|-line)?(?:\s+(?P<codes>{_RULE}(?:\s*,\s*{_RULE})*))?"
)


class Oxlint:
    markers: ClassVar[Sequence[Marker]] = (
        Marker("lint", "eslint-disable", _DISABLE, frozenset(RULES)),
    )

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(
        self, launch: Launch, files: Sequence[str], limits: Limits
    ) -> SizeReport | Unreadable:
        local = [base.cwd_path(launch, path) for path in files]
        limited = {f"eslint/{rule}": ["error", {"max": limits[key]}] for rule, key in RULES.items()}
        found = _lint(launch, limited, local)
        every = _lint(launch, {"eslint/complexity": ["error", {"max": 0}]}, local)
        if isinstance(found, Unreadable):
            return found
        if isinstance(every, Unreadable):
            return every
        try:
            violations = [v for item in found if (v := _violation(launch, item))]
            functions = [f for item in every if (f := _function(launch, item))]
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            return Unreadable("oxlint の出力か、対象のファイルを読み込めません。")
        return {"functions": functions, "violations": violations}

    def functions(self, launch: Launch, files: Sequence[str]) -> list[FunctionSpan] | Unreadable:
        """ファイルの関数の範囲(複雑度の上限を 0 にした 1 回の走らせ)。範囲が「差分」の
        ミューテーションテストの単位の表に使う。"""
        local = [base.cwd_path(launch, path) for path in files]
        every = _lint(launch, {"eslint/complexity": ["error", {"max": 0}]}, local)
        if isinstance(every, Unreadable):
            return every
        try:
            return [f for item in every if (f := _function(launch, item))]
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            return Unreadable("oxlint の出力か、対象のファイルを読み込めません。")


def _lint(
    launch: Launch, rules: dict[str, object], files: Sequence[str]
) -> list[dict[str, object]] | Unreadable:
    """一時の設定のファイルで oxlint を走らせ、違反の並びを返す。"""
    config = {"plugins": [], "categories": {"correctness": "off"}, "rules": rules}
    folder = file_io.make_temp_dir("kiro-quality-")
    try:
        path = folder / "oxlint.json"
        file_io.write_atomic(path, json.dumps(config).encode())
        # --no-ignore: プロジェクトの無視の設定(.eslintignore など)で、渡したファイルを飛ばさせない
        command = ["-c", str(path), "--format", "json", "--no-ignore", *files]
        done = base.run(launch, command)
    finally:
        file_io.remove_tree(folder)
    if isinstance(done, Unreadable):
        return done
    shown = [*launch.tool["command"], *command]
    if done.returncode not in (0, 1):  # 1 は「違反がある」
        return base.failed(shown, done, "oxlint が失敗で終わりました")
    try:
        data = json.loads(done.stdout)
        diagnostics, checked = list(data["diagnostics"]), int(data["number_of_files"])
    except (ValueError, KeyError, TypeError):
        return base.failed(shown, done, "oxlint の出力を読み込めません")
    if checked != len(files):
        what = (
            f"oxlint が、渡した {len(files)} 個のファイルのうち {checked} 個しか検査しませんでした"
        )
        return base.failed(shown, done, what)
    return diagnostics


def _violation(launch: Launch, item: dict[str, object]) -> SizeViolation | None:
    """見ている規則の違反を、そろえた形にする。ほかの規則の物は None。

    見ている規則の違反なのに読めない物(値や上限が無い、リポジトリの外のファイル)は、例外にする
    (違反なしとして合格にしない)。
    """
    code = _CODE.match(str(item["code"]))
    metric = RULES.get(code[1]) if code else None
    if metric is None:
        return None
    path = base.repo_path(launch, str(item["filename"]))
    if path is None:
        raise ValueError
    value: re.Match[str] = _VALUE.search(str(item["message"]))  # type: ignore[assignment]
    limit: re.Match[str] = _LIMIT.search(str(item["message"]))  # type: ignore[assignment]
    return {
        "file": path,
        "line": _span(item)["line"],
        "metric": metric,
        "value": int(value[1] or value[2]),
        "limit": int(limit[1]),
    }


def _function(launch: Launch, item: dict[str, object]) -> FunctionSpan | None:
    """複雑度 0 で走らせたときの 1 件を、関数の範囲にする(終わりの行は、バイトで数える)。"""
    path = base.repo_path(launch, str(item["filename"]))
    if path is None:
        return None
    span = _span(item)
    source = file_io.read_bytes(launch.root / path)
    end = source[: span["offset"] + span["length"]].count(b"\n") + 1
    name = _NAME.search(str(item["message"]))
    return {"file": path, "name": name[1] if name else ANONYMOUS, "start": span["line"], "end": end}


def _span(item: dict[str, object]) -> dict[str, int]:
    labels: list[dict[str, dict[str, int]]] = item["labels"]  # type: ignore[assignment]
    return labels[0]["span"]
