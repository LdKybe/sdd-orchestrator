"""正の書類(.kiro/baseline/<機能>/)と変更の要件の文書の、切り出しと書き戻し(spec-baseline)。

- 正の要件(`requirements.md`): `## R-<番号>: <題>` の塊の並び。塊は次の `## ` の見出しの前まで。
  `## 変えたスペック` の表は記録(`baseline.json`)から作る物で、切り出しには入れない。
- 変更の要件(スペックの `requirements.md`): `## Requirements` の中の
  `### Requirement N: <題>` ごとに、
  見出しの次の行の `_Baseline: <機能> new_`(足す)か `_Baseline: <機能> R-<番号>_`(書き換える)の印。
  消す正の要件は `## Baseline Removals` の節に `- <機能> R-<番号>: <理由>`。
- まとめの書類(`.kiro/specs/<スペック>/baseline-seed/<機能>.md`):
  `### Requirement N: <題>` の塊の並びで、塊ごとに `_From: <前のスペック> 要件 <番号>_` を持つ。

Lean の `lean/formulas` と同じく、文を読み解かず行の形だけで切り出す。形に合わない文書は、ファイルの
中の行を示して断る(DocError)。標準ライブラリだけを使う。決まりの説明は
プラグインの `rules/baseline.md`、形の取り決めは spec-baseline の design.md の
「Physical Data Model」。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

FEATURE_NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
CHANGES_HEADING = "## 変えたスペック"
REMOVALS_HEADING = "## Baseline Removals"
GENERATED_NOTE = (
    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
    "<!-- kiro-baseline: この文書は kiro-baseline が書きます。"
    "手で直さず、スペックの要件で変えてください。 -->"
)

_ENTRY_HEADING = re.compile(r"^## R-([0-9]+):(?: (.*))?$")
_LEVEL2 = re.compile(r"^## ")
_LEVEL2_OR_3 = re.compile(r"^###? ")
_REQUIREMENT = re.compile(r"^###\s+Requirement\s+([0-9]+)\s*:\s?(.*)$")
_MARK_START = re.compile(r"^_Baseline:")
_MARK = re.compile(rf"^_Baseline: ({FEATURE_NAME}) (new|R-([0-9]+))_\s*$")
_REMOVAL = re.compile(rf"^- ({FEATURE_NAME}) R-([0-9]+):\s*(\S.*)$")
_FROM = re.compile(r"^_From: (\S+) 要件 ")


class DocError(ValueError):
    """文書の形が崩れている。文面にファイルの中の行を含む。"""


@dataclass(frozen=True)
class Entry:
    """正の要件の 1 つ(モデルの Entry)。

    body は題の行から塊の終わりまで(見出しの `## R-<id>: ` を除く)。
    """

    id: int
    body: str


@dataclass(frozen=True)
class ChangeRecord:
    """正の要件を変えた 1 回の反映の記録(`baseline.json` の `changes` の 1 つ)。"""

    revision: int
    spec: str
    seeded_from: tuple[str, ...]
    added: tuple[int, ...]
    replaced: tuple[int, ...]
    removed: tuple[int, ...]


@dataclass(frozen=True)
class FeatureBaseline:
    """1 つの機能の正の要件と記録(モデルの Baseline に記録を足した物)。"""

    feature: str
    revision: int
    next_id: int
    entries: tuple[Entry, ...]
    changes: tuple[ChangeRecord, ...]


@dataclass(frozen=True)
class SpecChange:
    """1 つのスペックの、1 つの機能への差分(始まったときの回数を除く)。

    touches は、触る正の要件の番号 → 触っている場所(「要件 N」か「Baseline Removals」)。
    2 度触りの理由を示すために使う。
    """

    feature: str
    added: tuple[str, ...]
    replaced: tuple[Entry, ...]
    removed: tuple[int, ...]
    touches: dict[int, tuple[str, ...]] = field(default_factory=dict)


def empty_baseline(feature: str) -> FeatureBaseline:
    """まだ正の書類が無い機能(モデルの empty)。"""
    return FeatureBaseline(feature=feature, revision=0, next_id=1, entries=(), changes=())


# --- 正の要件 ---------------------------------------------------------------------------------


def _strip_trailing_blank(lines: list[str]) -> list[str]:
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def parse_entries(requirements_md: str, file: str) -> tuple[Entry, ...]:
    """正の要件の文書から、`## R-<番号>:` の塊を文書の順に切り出す。"""
    entries: list[Entry] = []
    seen: dict[int, int] = {}
    current: tuple[int, list[str]] | None = None

    def close() -> None:
        if current is not None:
            entries.append(Entry(current[0], "\n".join(_strip_trailing_blank(current[1]))))

    for number, line in enumerate(requirements_md.splitlines(), start=1):
        if _LEVEL2.match(line):
            close()
            current = None
            if line.rstrip() == CHANGES_HEADING:
                break
            heading = _ENTRY_HEADING.match(line)
            if heading is None:
                raise DocError(
                    # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
                    f"{file}: {number} 行: 正の要件の見出しは `## R-<番号>: <題>` の形に"
                    f"してください: {line}"
                )
            entry_id = int(heading.group(1))
            if entry_id in seen:
                raise DocError(
                    f"{file}: {number} 行: R-{entry_id} が 2 つあります"
                    f"({seen[entry_id]} 行と {number} 行)"
                )
            seen[entry_id] = number
            current = (entry_id, [heading.group(2) or ""])
        elif current is not None:
            current[1].append(line)
    close()
    return tuple(entries)


def _int(value: object, what: str, file: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DocError(f"{file}: {what} は 0 以上の整数にしてください")
    return value


def _ints(value: object, what: str, file: str) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise DocError(f"{file}: {what} は整数の並びにしてください")
    return tuple(_int(v, what, file) for v in value)


def _strs(value: object, what: str, file: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise DocError(f"{file}: {what} は文字列の並びにしてください")
    return tuple(value)


def parse_record(baseline_json: str, file: str) -> tuple[int, int, tuple[ChangeRecord, ...]]:
    """`baseline.json` から (revision, next_id, changes)。"""
    try:
        data = json.loads(baseline_json)
    except ValueError as e:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise DocError(f"{file}: JSON として読めません: {e}") from e
    if not isinstance(data, dict):
        raise DocError(f"{file}: オブジェクトにしてください")
    for key in ("revision", "next_id", "changes"):
        if key not in data:
            raise DocError(f"{file}: {key} がありません")
    revision = _int(data["revision"], "revision", file)
    next_id = _int(data["next_id"], "next_id", file)
    if not isinstance(data["changes"], list):
        raise DocError(f"{file}: changes は並びにしてください")
    changes: list[ChangeRecord] = []
    for index, item in enumerate(data["changes"], start=1):
        what = f"changes の {index} 番目"
        if not isinstance(item, dict):
            raise DocError(f"{file}: {what} はオブジェクトにしてください")
        missing = [
            k
            for k in ("revision", "spec", "seeded_from", "added", "replaced", "removed")
            if k not in item
        ]
        if missing:
            raise DocError(f"{file}: {what} に {', '.join(missing)} がありません")
        if not isinstance(item["spec"], str):
            raise DocError(f"{file}: {what} の spec は文字列にしてください")
        changes.append(
            ChangeRecord(
                revision=_int(item["revision"], f"{what} の revision", file),
                spec=item["spec"],
                seeded_from=_strs(item["seeded_from"], f"{what} の seeded_from", file),
                added=_ints(item["added"], f"{what} の added", file),
                replaced=_ints(item["replaced"], f"{what} の replaced", file),
                removed=_ints(item["removed"], f"{what} の removed", file),
            )
        )
    return revision, next_id, tuple(changes)


def parse_baseline(
    feature: str,
    requirements_md: str,
    baseline_json: str,
    *,
    requirements_file: str = "requirements.md",
    record_file: str = "baseline.json",
) -> FeatureBaseline:
    """正の要件の文書と記録から、1 つの機能の正の要件を読む。"""
    entries = parse_entries(requirements_md, requirements_file)
    revision, next_id, changes = parse_record(baseline_json, record_file)
    return FeatureBaseline(feature, revision, next_id, entries, changes)


def consistency_errors(b: FeatureBaseline) -> list[str]:
    """正の要件と記録の食い違い(番号が next_id 以上、revision と changes の数の違い)。"""
    errors = [
        f"R-{e.id} が next_id ({b.next_id}) より小さくありません"
        for e in b.entries
        if e.id >= b.next_id
    ]
    if b.revision != len(b.changes):
        errors.append(f"revision ({b.revision}) が changes の数 ({len(b.changes)}) と違います")
    return errors


def _ids(ids: tuple[int, ...]) -> str:
    return ", ".join(f"R-{i}" for i in ids) if ids else "—"


def render_requirements(b: FeatureBaseline) -> str:
    """正の要件の文書を書き戻す(切り出すと同じ並びに戻る)。"""
    parts = [f"# {b.feature} の要件", "", GENERATED_NOTE, ""]
    for e in b.entries:
        parts.append(f"## R-{e.id}: {e.body}")
        parts.append("")
    parts += [
        CHANGES_HEADING,
        "",
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        "| 回数 | スペック | 足した | 書き換えた | 消した |",
        "|---|---|---|---|---|",
    ]
    for c in b.changes:
        parts.append(
            f"| {c.revision} | {c.spec} | {_ids(c.added)} | {_ids(c.replaced)} "
            f"| {_ids(c.removed)} |"
        )
    return "\n".join(parts) + "\n"


def render_baseline_json(b: FeatureBaseline) -> str:
    data = {
        "feature": b.feature,
        "revision": b.revision,
        "next_id": b.next_id,
        "changes": [
            {
                "revision": c.revision,
                "spec": c.spec,
                "seeded_from": list(c.seeded_from),
                "added": list(c.added),
                "replaced": list(c.replaced),
                "removed": list(c.removed),
            }
            for c in b.changes
        ],
    }
    text = json.dumps(
        data,
        ensure_ascii=False,  # pragma: no mutate: None は False と同じに働き、見分けられない
        indent=2,
    )
    return text + "\n"


# --- 変更の要件 -------------------------------------------------------------------------------


@dataclass(frozen=True)
class MarkedRequirement:
    """変更の要件の 1 つ。mark は (機能, None=足す / 番号=書き換える)、印が読めなければ None。"""

    number: int
    line: int
    body: str  # 題の行から塊の終わりまで(印の行を除く)
    mark: tuple[str, int | None] | None


@dataclass(frozen=True)
class Removal:
    feature: str
    id: int
    line: int


@dataclass(frozen=True)
class MarkScan:
    requirements: tuple[MarkedRequirement, ...]
    removals: tuple[Removal, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True)
class _Block:
    """`### Requirement N: <題>` の塊。lines は見出しの次の行からの (行の番号, 文)。"""

    number: int
    line: int
    title: str
    lines: list[tuple[int, str]]


def _level2_sections(text: str) -> list[tuple[str, list[tuple[int, str]]]]:
    """`## ` の見出しごとに、見出しの行と、その下の (行の番号, 文)。最初の見出しの前は捨てる。"""
    sections: list[tuple[str, list[tuple[int, str]]]] = []
    for index, line in enumerate(text.splitlines(), start=1):
        if _LEVEL2.match(line):
            sections.append((line, []))
        elif sections:
            sections[-1][1].append((index, line))
    return sections


def _requirement_blocks(lines: list[tuple[int, str]]) -> list[_Block]:
    """`## Requirements` の下の要件の塊。ほかの `### ` の見出しは塊を閉じ、その下は捨てる。"""
    blocks: list[_Block] = []
    block: _Block | None = None
    for index, line in lines:
        if _LEVEL2_OR_3.match(line):
            block = None
            heading = _REQUIREMENT.match(line)
            if heading:
                block = _Block(int(heading.group(1)), index, heading.group(2), [])
                blocks.append(block)
        elif block is not None:
            block.lines.append((index, line))
    return blocks


def _read_mark(block: _Block) -> tuple[str, int | None] | str:
    """要件の印を (機能, None=足す / 番号=書き換える) に読む。読めなければ誤りの文。"""
    marks = [(n, text) for n, text in block.lines if _MARK_START.match(text)]
    if not marks:
        return f"{block.line} 行: 要件 {block.number} に `_Baseline:` の印がありません"
    if len(marks) > 1:
        where = "、".join(f"{n} 行" for n, _ in marks)
        return f"{block.line} 行: 要件 {block.number} に印が {len(marks)} つあります({where})"
    at, mark = marks[0]
    found = _MARK.match(mark)
    if found is None:
        return (
            f"{at} 行: 印は `_Baseline: <機能> new_` か "
            "`_Baseline: <機能> R-<番号>_` "
            f"の形にしてください: {mark}"
        )
    if any(text.strip() for n, text in block.lines if n < at):
        return f"{at} 行: 要件 {block.number} の印は見出しの次の行に書いてください"
    number = found.group(3)
    return found.group(1), int(number) if number else None


def _marked_requirement(block: _Block, mark: tuple[str, int | None] | None) -> MarkedRequirement:
    body = [block.title, *(text for _, text in block.lines if not _MARK_START.match(text))]
    return MarkedRequirement(block.number, block.line, "\n".join(_strip_trailing_blank(body)), mark)


def _read_removal(index: int, line: str) -> Removal | str | None:
    """消す要件の 1 行。空行と 1 行のコメントは None、形が違えば誤りの文。"""
    stripped = line.strip()
    if not stripped or (stripped.startswith("<!--") and stripped.endswith("-->")):
        return None
    found = _REMOVAL.match(line)
    if found is None:
        return (
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{index} 行: 消す要件は `- <機能> R-<番号>: <理由>` の形にしてください: {line}"
        )
    return Removal(found.group(1), int(found.group(2)), index)


def scan_marks(requirements_md: str, file: str | None = "requirements.md") -> MarkScan:
    """変更の要件の印と消す要件の節を読む。誤りは止めずに全部集める(要件の検査が使う)。

    file が None なら、誤りの文面の頭にファイルの名前を付けない(行の番号から始める)。
    """
    place = f"{file}: " if file else ""
    errors: list[str] = []
    requirements: list[MarkedRequirement] = []
    removals: list[Removal] = []
    for heading, lines in _level2_sections(requirements_md):
        if heading[3:].strip().lower().startswith("requirements"):
            for block in _requirement_blocks(lines):
                mark = _read_mark(block)
                if isinstance(mark, str):
                    errors.append(place + mark)
                    requirements.append(_marked_requirement(block, None))
                else:
                    requirements.append(_marked_requirement(block, mark))
        elif heading.rstrip() == REMOVALS_HEADING:
            for index, line in lines:
                removal = _read_removal(index, line)
                if isinstance(removal, str):
                    errors.append(place + removal)
                elif removal is not None:
                    removals.append(removal)
    return MarkScan(tuple(requirements), tuple(removals), tuple(errors))


def _with_from(body: str, spec: str, number: int) -> str:
    title, _, rest = body.partition("\n")
    head = f"{title}\n_From: {spec} 要件 {number}_"
    return f"{head}\n{rest}" if rest else head


def parse_spec_changes(
    spec: str, requirements_md: str, file: str = "requirements.md"
) -> dict[str, SpecChange]:
    """変更の要件から、機能ごとの差分を読む。

    印の誤りは断る。同じ正の要件を 2 度触るのは断らない(反映の決まりが断る)。
    """
    scan = scan_marks(requirements_md, file)
    if scan.errors:
        raise DocError("\n".join(scan.errors))
    added: dict[str, list[str]] = {}
    replaced: dict[str, list[Entry]] = {}
    removed: dict[str, list[int]] = {}
    touches: dict[str, dict[int, list[str]]] = {}
    order: list[str] = []

    def feature_of(name: str) -> None:
        if name not in order:
            order.append(name)
            added[name], replaced[name], removed[name], touches[name] = [], [], [], {}

    for r in scan.requirements:
        assert r.mark is not None
        name, target = r.mark
        feature_of(name)
        body = _with_from(r.body, spec, r.number)
        if target is None:
            added[name].append(body)
        else:
            replaced[name].append(Entry(target, body))
            touches[name].setdefault(target, []).append(f"要件 {r.number}")
    for rm in scan.removals:
        feature_of(rm.feature)
        removed[rm.feature].append(rm.id)
        touches[rm.feature].setdefault(rm.id, []).append("Baseline Removals")
    return {
        name: SpecChange(
            feature=name,
            added=tuple(added[name]),
            replaced=tuple(replaced[name]),
            removed=tuple(removed[name]),
            touches={i: tuple(w) for i, w in touches[name].items()},
        )
        for name in order
    }


# --- まとめの書類 -----------------------------------------------------------------------------


def parse_seed(spec: str, feature: str, seed_md: str) -> tuple[str, ...]:
    """まとめの書類の塊の本文。`_From:` の行は書いてあるまま残す。"""
    file = f".kiro/specs/{spec}/baseline-seed/{feature}.md"
    bodies: list[str] = []
    current: tuple[int, int, list[str]] | None = None

    def close() -> None:
        if current is None:
            return
        number, at, body = current
        if not any(_FROM.match(x) for x in body):
            raise DocError(
                f"{file}: {at} 行: 要件 {number} に `_From: <前のスペック> 要件 <番号>_` の行が"
                "ありません"
            )
        bodies.append("\n".join(_strip_trailing_blank(body)))

    for index, line in enumerate(seed_md.splitlines(), start=1):
        if _LEVEL2_OR_3.match(line):
            close()
            current = None
            heading = _REQUIREMENT.match(line)
            if heading:
                current = (int(heading.group(1)), index, [heading.group(2)])
        elif current is not None:
            current[2].append(line)
    close()
    return tuple(bodies)


def seed_sources(bodies: tuple[str, ...]) -> tuple[str, ...]:
    """まとめの塊の `_From:` の行から拾った前のスペック(初めに出た順、重なりなし)。"""
    found: list[str] = []
    for body in bodies:
        for line in body.splitlines():
            m = _FROM.match(line)
            if m and m.group(1) not in found:
                found.append(m.group(1))
    return tuple(found)
