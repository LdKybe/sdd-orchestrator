"""結果の JSON(標準出力)と、人が読む要約(標準エラー)を組み立てる。数え直さない。"""

from typing import Any, TypedDict

from kiro_spec.quality.runner import Outcome

VERSION = 1
LABELS = {
    "coverage": "カバレッジ",
    "mutation": "ミューテーションテスト",
    "function_size": "関数の大きさ",
}
STATUS = {"tool_missing": "ツールが無い", "unreadable": "確認できなかった"}


class Request(TypedDict):
    """コマンドに渡された物(コミットは、分かっていれば SHA)。"""

    phase: str | None
    base: str | None
    head: str | None


def document(request: Request, outcome: Outcome) -> dict[str, object]:
    """確かめの結果の JSON。"""
    return {"version": VERSION, **request, **outcome, "error": None}


def stopped(request: Request, error: str) -> dict[str, object]:
    """走らせられなかったときの JSON(分かる範囲の値と、理由)。合格にしない。"""
    return {
        "version": VERSION,
        **request,
        "passed": False,
        "reasons": [],
        "settings": None,
        "settings_problems": [],
        "targets": [],
        "loosened": [],
        "error": error,
    }


def summary(shown: dict[str, object]) -> str:
    """人が読む要約(日本語)。"""
    if shown["error"] is not None:
        return f"品質の確認を実行できませんでした: {shown['error']}"
    loosened: list[dict[str, Any]] = shown["loosened"]  # type: ignore[assignment]
    changes = [f"- 基準を緩めた変更: {one['key']} {one['old']} → {one['new']}" for one in loosened]
    targets: list[dict[str, Any]] = shown["targets"]  # type: ignore[assignment]
    changes += _ranges(targets)
    if shown["passed"]:
        return "\n".join([f"品質の確認({shown['phase']}): 合格", *changes])
    reasons: list[str] = shown["reasons"]  # type: ignore[assignment]
    problems: list[str] = shown["settings_problems"]  # type: ignore[assignment]
    lines = [f"品質の確認({shown['phase']}): 不合格(理由: {', '.join(reasons)})"]
    lines += [f"- 設定の問題: {problem}" for problem in problems]
    for target in targets:
        lines += _target(target)
    return "\n".join([*lines, *changes])


def _ranges(targets: list[dict[str, Any]]) -> list[str]:
    """範囲が「差分」で測れたミューテーションテストの、範囲の単位の数。"""
    lines = []
    for target in targets:
        units = target["mutation"].get("range")
        if units is not None:
            lines.append(f"- {target['name']}: ミューテーションテストの範囲は {len(units)} 単位")
    return lines


def _target(target: dict[str, Any]) -> list[str]:
    """不合格の対象の、理由と明細。合格の対象は載せない。"""
    if not target["reasons"]:
        return []
    lines = [f"- {target['name']}: {', '.join(target['reasons'])}"]
    for measure, label in LABELS.items():
        section = target[measure]
        if "detail" in section:
            lines.append(f"  - {label}({STATUS[section['status']]}): {section['detail']}")
    coverage = target["coverage"]
    if "coverage_below" in target["reasons"]:
        numbers = f"{coverage['covered']}/{coverage['total']} 行(基準 {coverage['threshold']}%)"
        lines.append(f"  - カバレッジが基準を下回りました: {numbers}")
        lines += [f"    - {one['file']}: {_numbers(one['lines'])}" for one in coverage["missed"]]
    if "survivors" in target["reasons"]:
        lines.append(f"  - 見逃したミュータントが {target['mutation']['survived']} 個あります")
        lines += [
            f"    - {one['file']}:{one['line']} {one['status']}: {one['description']}"
            for one in target["mutation"]["survivors"]
        ]
    if "function_too_large" in target["reasons"]:
        lines.append("  - 変更した関数が、大きさの上限を超えています")
        lines += [
            f"    - {one['file']}:{one['line']} {one['function']}: "
            f"{one['metric']} {one['value']}(上限 {one['limit']})"
            for one in target["function_size"]["violations"]
        ]
    if "exclusion_without_reason" in target["reasons"]:
        lines.append("  - 理由の無い除外コメントが追加されています")
        lines += [
            f"    - {one['file']}:{one['line']} {one['marker']}({one['kind']})"
            for one in target["exclusions"]
            if one["reason"] is None
        ]
    return lines


def _numbers(lines: list[int]) -> str:
    return ", ".join(str(line) for line in lines)
