"""正の書類(`.kiro/baseline/<機能>/`)を、Web から読むための読み出し。

置き場と形は spec-baseline が決める。ここは読むだけで、ファイルを作成・変更・削除しない。
読んでよいパスの形と検証は specs.py(`resolve`)に任せ、スペックの書類と同じ検証を通す。
`baseline.json` は画面が要る 2 つの欄(`changes[].spec`・`seeded_from`)だけを自分で読み、
内容そのものは返さない。spec-baseline の道具の部品(baseline_doc.py・baseline.py)は import しない
(どちらのスペックが先に実装されても画面が壊れないようにするため)。
結果は保持せず、呼ばれるたびにファイルを読む。
"""

import json
import re
from pathlib import Path
from typing import TypedDict

from kiro_spec import files, specs

# 内容を返す書類。並びは表示の順(正の要件、正の設計書)。
DOCUMENTS = ("requirements.md", "design.md")
BASELINE_JSON = "baseline.json"
# design.md の 1 行目の題(`# <題>`)。
TITLE_LINE = re.compile(r"# (.+)")


class BaselineFeature(TypedDict):
    name: str
    # design.md の 1 行目の `# <題>` の題。無い・読めないとき None。
    title: str | None
    # requirements.md・design.md・baseline.json のうち読める物の更新時刻の最大。unix 秒。
    updated_at: float


class BaselineChange(TypedDict):
    revision: int
    # 反映したスペック。
    spec: str
    # その回のまとめの元にしたスペック。
    seeded_from: list[str]


class BaselineDetail(BaselineFeature):
    # 実在して読める書類。requirements.md、design.md の順。
    documents: list[str]
    # 新しい回から順。baseline.json が無い・読めないときは空。
    changes: list[BaselineChange]


def list_features(directory: Path) -> list[BaselineFeature]:
    """正の書類がある機能を名前の順に返す。置き場が無ければ空。

    名前の形が違うフォルダと、正の要件・正の設計書のどちらも読めない機能は出さない
    (一覧にあるのに開くと「見つからない」になる食い違いを作らないため)。
    """
    try:
        entries = files.list_dir(directory / specs.BASELINE_DIR)
    except OSError:
        return []
    features: list[BaselineFeature] = []
    for entry in entries:
        try:
            detail = get_feature(directory, entry.name)
        except (ValueError, OSError):
            continue
        features.append(
            {"name": detail["name"], "title": detail["title"], "updated_at": detail["updated_at"]}
        )
    return features


def get_feature(directory: Path, feature: str) -> BaselineDetail:
    """機能 1 つの題・読める書類・変えたスペックを返す。

    名前の形が違うときは ValueError、書類が 1 つも読めないときは FileNotFoundError。
    """
    if not re.fullmatch(specs.SPEC_NAME, feature):
        raise ValueError("not a feature name")
    texts: dict[str, str] = {}
    mtimes: list[float] = []
    for name in DOCUMENTS:
        try:
            target, text = _load(directory, _relative(feature, name))
        except (ValueError, OSError):
            continue
        texts[name] = text
        mtimes.append(files.stat(target).mtime)
    if not texts:
        raise FileNotFoundError(feature)
    changes: list[BaselineChange] = []
    try:
        target, text = _load(directory, _relative(feature, BASELINE_JSON))
    except (ValueError, OSError):
        pass
    else:
        mtimes.append(files.stat(target).mtime)
        changes = _changes(text)
    return {
        "name": feature,
        "title": _title(texts.get("design.md")),
        "updated_at": max(mtimes),
        "documents": list(texts),
        "changes": changes,
    }


def read_document(directory: Path, feature: str, name: str) -> specs.Document:
    """正の要件か正の設計書を 1 つ読む。`baseline.json` やほかの名前は断る(ValueError)。"""
    if name not in DOCUMENTS or not re.fullmatch(specs.SPEC_NAME, feature):
        raise ValueError("not a readable path")
    _, text = _load(directory, _relative(feature, name))
    return {"name": name, "text": text}


def _relative(feature: str, name: str) -> str:
    return f"{specs.BASELINE_DIR}/{feature}/{name}"


def _load(directory: Path, relative: str) -> tuple[Path, str]:
    """specs.resolve の検証(形 → 内側 → 辿った先 → 通常ファイル)を通し、UTF-8 の本文として読む。

    読めない(UTF-8 でない)ファイルは UnicodeDecodeError(ValueError の一種)で断る。
    """
    target = specs.resolve(directory, relative)
    return target, files.read_text(target)


def _title(design: str | None) -> str | None:
    if design is None:
        return None
    first = design.partition("\n")[0].strip()
    match = TITLE_LINE.fullmatch(first)
    return match.group(1).strip() if match else None


def _changes(text: str) -> list[BaselineChange]:
    """baseline.json の changes から、回・反映したスペック・まとめの元を取る。新しい回から順。

    JSON でない・形が違うときは空。形の合わない項目と値は捨てる(検証は kiro-baseline check の
    受け持ち)。
    """
    try:
        data = json.loads(text)
    except ValueError:
        return []
    items = data.get("changes") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    changes: list[BaselineChange] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        revision = item.get("revision")
        spec = item.get("spec")
        # bool は int の一種なので、明示して外す。
        if not isinstance(revision, int) or isinstance(revision, bool):
            continue
        if not isinstance(spec, str) or not re.fullmatch(specs.SPEC_NAME, spec):
            continue
        seeds = item.get("seeded_from")
        seeded_from = (
            [s for s in seeds if isinstance(s, str) and re.fullmatch(specs.SPEC_NAME, s)]
            if isinstance(seeds, list)
            else []
        )
        changes.append({"revision": revision, "spec": spec, "seeded_from": seeded_from})
    changes.sort(key=lambda change: change["revision"], reverse=True)
    return changes
