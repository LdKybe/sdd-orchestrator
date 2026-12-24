"""正の書類への反映(spec-baseline)。

- `reflect`: 正の要件に 1 つのスペックの差分を当てる純粋な決まり。Lean のモデル
  `lean/Models/BaselineReflect` の `reflect` と同じ決まりで、差分テスト
  (tests/test_kiro_baseline_lean.py)がモデルと比べる。

標準ライブラリだけを使う。決まりの説明は プラグインの `rules/baseline.md`。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from kiro_spec import files
from kiro_spec.baseline_doc import (
    FEATURE_NAME,
    ChangeRecord,
    DocError,
    Entry,
    FeatureBaseline,
    SpecChange,
    consistency_errors,
    empty_baseline,
    parse_baseline,
    parse_record,
    parse_seed,
    parse_spec_changes,
    render_baseline_json,
    render_requirements,
    seed_sources,
)
from kiro_spec.qa_store import SPEC_NAME, SPECS_DIR


@dataclass(frozen=True)
class Change:
    """1 つのスペックが 1 つの機能に加える差分(モデルの Change)。"""

    base: int
    added: tuple[str, ...]
    replaced: tuple[Entry, ...]
    removed: tuple[int, ...]


@dataclass(frozen=True)
class Reflected:
    """反映したあとの正の要件(モデルの Outcome.ok)。"""

    revision: int
    next_id: int
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class Stale:
    """スペックが始まったあとに別の変更がその機能を反映していた。current は今の回数。"""

    current: int


@dataclass(frozen=True)
class Duplicate:
    """同じ正の要件を 2 度触る。"""

    id: int


@dataclass(frozen=True)
class Unknown:
    """正の要件に無い番号を触る。"""

    id: int


Refusal = Stale | Duplicate | Unknown


def _lookup(entries: tuple[Entry, ...], i: int) -> str | None:
    """番号 i の中身。同じ番号が 2 つあれば前の物(モデルの lookupEntry)。"""
    for e in entries:
        if e.id == i:
            return e.body
    return None


def _first_dup(ids: list[int]) -> int | None:
    for k, i in enumerate(ids):
        if i in ids[k + 1 :]:
            return i
    return None


def reflect(
    revision: int, next_id: int, entries: tuple[Entry, ...], change: Change
) -> Reflected | Refusal:
    """反映。始まったときの回数の違い、2 度触り、無い番号を、この順に確かめて断る。"""
    if change.base != revision:
        return Stale(current=revision)
    touched = [e.id for e in change.replaced] + list(change.removed)
    dup = _first_dup(touched)
    if dup is not None:
        return Duplicate(id=dup)
    for i in touched:
        if _lookup(entries, i) is None:
            return Unknown(id=i)
    kept: list[Entry] = []
    for e in entries:
        if e.id in change.removed:
            continue
        body = _lookup(change.replaced, e.id)
        kept.append(e if body is None else Entry(e.id, body))
    kept += [Entry(next_id + k, s) for k, s in enumerate(change.added)]
    return Reflected(
        revision=revision + 1, next_id=next_id + len(change.added), entries=tuple(kept)
    )


# --- ファイルと git を読む(plan・apply・check) --------------------------------------------------

BASELINE_DIR = ".kiro/baseline"
SPEC_FILE = "spec.json"
REQUIREMENTS_FILE = "requirements.md"
RECORD_FILE = "baseline.json"
DESIGN_FILE = "design.md"
SEED_DIR = "baseline-seed"
TARGET_KEY = "baseline"
START_KEY = "baseline_start"
ACK_KEY = "baseline_acknowledged"
REFLECTED_KEY = "baseline_reflected"
ARCHIVED_KEY = "archived_at"
PHASE_KEY = "phase"
COMPLETE_PHASE = "implementation-complete"


class Unreadable(Exception):
    """読めない(終了コード 2)。文面は理由。"""


@dataclass(frozen=True)
class FeaturePlan:
    """1 つの機能への反映の見込み。"""

    feature: str
    current: FeatureBaseline | None  # 正の書類が無ければ None
    start: FeatureBaseline  # 反映の決まりを当てた物(正の書類が無ければ空の正の要件)
    base: int
    change: Change
    spec_change: SpecChange
    seed: tuple[str, ...] | None  # まとめの塊。正の書類があれば None
    seed_path: str
    outcome: Reflected | Refusal

    @property
    def needs_seed(self) -> bool:
        return self.current is None and self.seed is None


def _spec_dir(project: Path, spec: str) -> Path:
    if not re.fullmatch(SPEC_NAME, spec):
        raise Unreadable(f"スペックの名前が正しくありません: {spec}")
    return project / SPECS_DIR / spec


def load_spec_json(project: Path, spec: str) -> dict:
    path = _spec_dir(project, spec) / SPEC_FILE
    try:
        data = json.loads(files.read_text(path))
    except OSError as e:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise Unreadable(f"{SPECS_DIR}/{spec}/{SPEC_FILE} が読めません: {e.strerror}") from e
    except ValueError as e:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise Unreadable(f"{SPECS_DIR}/{spec}/{SPEC_FILE} が JSON として読めません: {e}") from e
    if not isinstance(data, dict):
        raise Unreadable(f"{SPECS_DIR}/{spec}/{SPEC_FILE} はオブジェクトにしてください")
    return data


def is_target(data: dict) -> bool:
    return data.get(TARGET_KEY) is True


def _read(path: Path) -> str | None:
    try:
        return files.read_text(path)
    except FileNotFoundError:
        return None
    except OSError as e:
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        raise Unreadable(f"{path} が読めません: {e.strerror}") from e


def feature_dir(feature: str) -> str:
    return f"{BASELINE_DIR}/{feature}"


def load_feature(project: Path, feature: str) -> FeatureBaseline | None:
    """今の正の要件。正の要件と記録がどちらも無ければ None。"""
    folder = feature_dir(feature)
    req = _read(project / folder / REQUIREMENTS_FILE)
    rec = _read(project / folder / RECORD_FILE)
    if req is None and rec is None:
        return None
    if req is None or rec is None:
        missing = REQUIREMENTS_FILE if req is None else RECORD_FILE
        raise Unreadable(f"{folder}/{missing} がありません")
    try:
        return parse_baseline(
            feature,
            req,
            rec,
            requirements_file=f"{folder}/{REQUIREMENTS_FILE}",
            record_file=f"{folder}/{RECORD_FILE}",
        )
    except DocError as e:
        raise Unreadable(str(e)) from e


def initial_baseline(current: FeatureBaseline | None, feature: str) -> FeatureBaseline:
    """反映の前の正の要件。正の書類が無い機能は空の正の要件(モデルの empty)から始める。"""
    return current or empty_baseline(feature)


def git(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """git のつなぎ目(試験は偽物に替える)。終了コードは確かめない。起動できなければ Unreadable。"""
    try:
        return subprocess.run(["git", *args], cwd=project, capture_output=True, text=True)
    except OSError as e:
        raise Unreadable(f"git を動かせません: {e}") from e


def start_revision(project: Path, data: dict, spec: str, feature: str) -> int:
    """始まったときの回数: 読んで進めると記録した回数、無ければ始まりのコミットの記録の回数、
    それも無ければ 0。"""
    ack = data.get(ACK_KEY)
    if isinstance(ack, dict) and feature in ack:
        value = ack[feature]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise Unreadable(
                f"{SPECS_DIR}/{spec}/{SPEC_FILE} の {ACK_KEY}.{feature} が整数でありません"
            )
        return value
    start = data.get(START_KEY)
    if start is None:
        return 0
    if not isinstance(start, str) or not start:
        raise Unreadable(f"{SPECS_DIR}/{spec}/{SPEC_FILE} の {START_KEY} が文字列でありません")
    if git(project, "cat-file", "-e", f"{start}^{{commit}}").returncode != 0:
        raise Unreadable(
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{SPECS_DIR}/{spec}/{SPEC_FILE} の {START_KEY} のコミット {start} を git で読めません"
        )
    shown = git(project, "show", f"{start}:./{feature_dir(feature)}/{RECORD_FILE}")
    if shown.returncode != 0:
        return 0
    try:
        revision, _, _ = parse_record(shown.stdout, f"{start}:{feature_dir(feature)}/{RECORD_FILE}")
    except DocError as e:
        raise Unreadable(str(e)) from e
    return revision


def spec_changes(project: Path, spec: str) -> dict[str, SpecChange]:
    """スペックの要件の文書から、機能ごとの差分を読む。"""
    file = f"{SPECS_DIR}/{spec}/{REQUIREMENTS_FILE}"
    text = _read(_spec_dir(project, spec) / REQUIREMENTS_FILE)
    if text is None:
        raise Unreadable(f"{file} がありません")
    try:
        return parse_spec_changes(spec, text, file)
    except DocError as e:
        raise Unreadable(str(e)) from e


def plan_spec(project: Path, spec: str, data: dict) -> tuple[FeaturePlan, ...]:
    """スペックの差分を機能ごと(名前の順)に組み立て、反映の決まりに当てる(何も書かない)。"""
    changes = spec_changes(project, spec)
    plans: list[FeaturePlan] = []
    for feature in sorted(changes):
        sc = changes[feature]
        current = load_feature(project, feature)
        seed: tuple[str, ...] | None = None
        if current is None:
            seed_text = _read(project / seed_path(spec, feature))
            if seed_text is not None:
                try:
                    seed = parse_seed(spec, feature, seed_text)
                except DocError as e:
                    raise Unreadable(str(e)) from e
        base = start_revision(project, data, spec, feature)
        start = initial_baseline(current, feature)
        plans.append(plan_feature(spec, sc, Current(current, start), seed, base))
    return tuple(plans)


def seed_path(spec: str, feature: str) -> str:
    """機能のまとめの書類の場所(プロジェクトから見た道)。"""
    return f"{SPECS_DIR}/{spec}/{SEED_DIR}/{feature}.md"


class Current(NamedTuple):
    """反映の前の正の要件。`found` は書類から読んだ物(無ければ None)、`start` は反映の決まりを
    当てる物(書類が無ければ空の正の要件)。"""

    found: FeatureBaseline | None
    start: FeatureBaseline


def plan_feature(
    spec: str,
    sc: SpecChange,
    current: Current,
    seed: tuple[str, ...] | None,
    base: int,
) -> FeaturePlan:
    """1 つの機能への反映の見込み(読まず、書かない)。差分 `sc` に、まとめの塊 `seed` を
    足す要件の前に置き、始まったときの回数 `base` と合わせて、反映の前の正の要件
    `current.start` に反映の決まりを当てる。"""
    b = current.start
    change = Change(
        base=base, added=(seed or ()) + sc.added, replaced=sc.replaced, removed=sc.removed
    )
    outcome = reflect(b.revision, b.next_id, b.entries, change)
    return FeaturePlan(
        sc.feature,
        current.found,
        b,
        base,
        change,
        sc,
        seed,
        seed_path(spec, sc.feature),
        outcome,
    )


def _ids(ids: list[int] | tuple[int, ...]) -> str:
    return ", ".join(f"R-{i}" for i in ids) if ids else "なし"


def refusal_text(fp: FeaturePlan) -> str:
    o = fp.outcome
    if isinstance(o, Stale):
        between = [
            c.spec for c in (fp.current.changes if fp.current else ()) if c.revision > fp.base
        ]
        names = "、".join(between) if between else "不明"
        return (
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{fp.feature}: スペックが始まったあとに、別の変更がこの機能を反映しています"
            f"(始まったときの回数 {fp.base}、今の回数 {o.current}、間に反映したスペック: {names})。"
            f"間の変更を読み、このスペックの差分をそのまま当てられるなら spec.json の {ACK_KEY} に"
            f' "{fp.feature}": {o.current} を書いてやり直してください。'
        )
    if isinstance(o, Duplicate):
        where = "、".join(fp.spec_change.touches[o.id])
        return (
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{fp.feature}: R-{o.id} を 2 度触っています({where})。"
            "要件を直してください(承認のやり直しが要ります)。"
        )
    assert isinstance(o, Unknown)
    return f"{fp.feature}: R-{o.id} は正の要件にありません。"


def plan_line(fp: FeaturePlan) -> str:
    c = fp.change
    now = fp.current.revision if fp.current else 0
    return (
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        f"{fp.feature}: 足す {len(c.added)}、書き換える {_ids([e.id for e in c.replaced])}、"
        f"消す {_ids(c.removed)}(始まったときの回数 {fp.base}、今の回数 {now})"
    )


def cmd_plan(project: Path, spec: str) -> int:
    data = load_spec_json(project, spec)
    if not is_target(data):
        print(f'{spec}: 反映の対象外です({SPEC_FILE} に "{TARGET_KEY}": true がありません)。')
        return 0
    if REFLECTED_KEY in data:
        print(f"{spec}: 反映済みです({REFLECTED_KEY}: {json.dumps(data[REFLECTED_KEY])})。")
        return 0
    plan = plan_spec(project, spec, data)
    code = 0
    for fp in plan:
        print(plan_line(fp))
        if fp.needs_seed:
            print(
                f"{fp.feature}: 正の書類がありません。前のスペックからまとめの書類を書いてください:"
                f" {fp.seed_path}"
            )
        if not isinstance(fp.outcome, Reflected):
            code = 1
            print(refusal_text(fp), file=sys.stderr)
    if not plan:
        print(f"{spec}: 正の要件を変える要件がありません。")
    return code


def _write_atomic(path: Path, text: str) -> None:
    """一時ファイルに書いてから置き換える(途中で失敗しても半分だけ書いた物を残さない)。"""
    # 権限は、これまでの書き方(mkstemp の一時ファイルを置き換える)と同じ 0600
    files.write_text_atomic(path, text, mode=0o600)


# spec.json の形: 人が読めるよう、日本語のまま、2 字下げで書く
SPEC_JSON_STYLE = {"ensure_ascii": False, "indent": 2}


def write_spec_json(project: Path, spec: str, data: dict) -> None:
    text = json.dumps(data, **SPEC_JSON_STYLE) + "\n"
    _write_atomic(_spec_dir(project, spec) / SPEC_FILE, text)


def reflected_baseline(spec: str, fp: FeaturePlan) -> FeatureBaseline:
    """反映できた機能の、あとの正の要件と記録。"""
    o = fp.outcome
    assert isinstance(o, Reflected)
    record = ChangeRecord(
        revision=o.revision,
        spec=spec,
        seeded_from=seed_sources(fp.seed) if fp.seed else (),
        added=tuple(range(fp.start.next_id, o.next_id)),
        replaced=tuple(e.id for e in fp.change.replaced),
        removed=fp.change.removed,
    )
    return replace(
        fp.start,
        revision=o.revision,
        next_id=o.next_id,
        entries=o.entries,
        changes=(*fp.start.changes, record),
    )


def reflection(spec: str, fp: FeaturePlan) -> FeatureBaseline | str:
    """反映の見込みの結果。反映できたら、あとの正の要件と記録。断ったら、断る理由の文。"""
    if isinstance(fp.outcome, Reflected):
        return reflected_baseline(spec, fp)
    return refusal_text(fp)


def cmd_apply(project: Path, spec: str) -> int:
    data = load_spec_json(project, spec)
    if not is_target(data):
        print(f'{spec}: 反映の対象外です({SPEC_FILE} に "{TARGET_KEY}": true がありません)。')
        return 0
    if REFLECTED_KEY in data:
        print(f"{spec}: 反映済みです({REFLECTED_KEY}: {json.dumps(data[REFLECTED_KEY])})。")
        return 0
    plan = plan_spec(project, spec, data)
    seeds = [fp for fp in plan if fp.needs_seed]
    if seeds:
        for fp in seeds:
            print(
                f"{fp.feature}: 正の書類がありません。前のスペックからまとめの書類を書いてから"
                f"やり直してください: {fp.seed_path}",
                file=sys.stderr,
            )
        return 2
    outcomes = [(fp.feature, reflection(spec, fp)) for fp in plan]
    refused = [reason for _, reason in outcomes if isinstance(reason, str)]
    if refused:
        for reason in refused:
            print(reason, file=sys.stderr)
        print(f"{spec}: 反映を断りました。何も書いていません。", file=sys.stderr)
        return 1
    results: dict[str, int] = {}
    for feature, after in outcomes:
        assert isinstance(after, FeatureBaseline)
        folder = project / feature_dir(feature)
        _write_atomic(folder / REQUIREMENTS_FILE, render_requirements(after))
        _write_atomic(folder / RECORD_FILE, render_baseline_json(after))
        results[feature] = after.revision
    write_spec_json(project, spec, {**data, REFLECTED_KEY: results})
    done = ", ".join(f"{f}@{r}" for f, r in results.items()) or "なし"
    print(f"{spec}: 反映しました: {done}")
    return 0


FRAME_BEGIN = re.compile(r"^<!-- lean-formulas:begin model=", re.MULTILINE)
FORMULAS = "lean/formulas"


def check_feature(project: Path, feature: str) -> list[str]:
    """1 つの機能の正の書類の誤り(空なら通った)。切り出せなければ Unreadable。"""
    folder = feature_dir(feature)
    if not re.fullmatch(FEATURE_NAME, feature) or not files.is_dir(project / folder):
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        return [f"{folder}: 正の書類のフォルダがありません"]
    errors = [
        f"{folder}/{name} がありません"
        for name in (REQUIREMENTS_FILE, RECORD_FILE, DESIGN_FILE)
        if not files.is_file(project / folder / name)
    ]
    if files.is_file(project / folder / REQUIREMENTS_FILE) and files.is_file(
        project / folder / RECORD_FILE
    ):
        b = load_feature(project, feature)
        assert b is not None
        errors += [f"{folder}: {e}" for e in consistency_errors(b)]
    design = _read(project / folder / DESIGN_FILE)
    if design is not None:
        first = design.partition("\n")[0]
        if not first.startswith("# ") or not first[2:].strip():
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            errors.append(f"{folder}/{DESIGN_FILE}: 1 行目を `# <題>` にしてください")
        if FRAME_BEGIN.search(design):
            errors += _check_formulas(project, f"{folder}/{DESIGN_FILE}")
    return errors


def _check_formulas(project: Path, design: str) -> list[str]:
    tool = project / FORMULAS
    if not files.is_file(tool):
        return [
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            f"{design}: 式の写しの枠がありますが、比べる道具 {FORMULAS} がプロジェクトにありません"
        ]
    try:
        done = check_formulas(project, design)
    except OSError as e:
        return [f"{design}: {FORMULAS} を動かせません: {e}"]
    if done.returncode == 0:
        return []
    output = "\n".join(x for x in (done.stdout.strip(), done.stderr.strip()) if x)
    return [f"{design}: {FORMULAS} check が終了コード {done.returncode} で落ちました:\n{output}"]


def check_formulas(project: Path, design: str) -> subprocess.CompletedProcess[str]:
    """式の写しの道具(lean/formulas check)を起動するつなぎ目(試験は偽物に替える)。"""
    return subprocess.run(
        [str(project / FORMULAS), "check", design],
        # 理由: 入口(main)はいつも作業フォルダをプロジェクトにするので、外からは見分けられない
        cwd=project,  # pragma: no mutate
        capture_output=True,
        text=True,
    )


def all_features(project: Path) -> list[str]:
    try:
        return sorted(p.name for p in files.list_dir(project / BASELINE_DIR) if files.is_dir(p))
    except OSError:
        return []


def cmd_check(project: Path, features: Sequence[str]) -> int:
    names = list(dict.fromkeys(features)) or all_features(project)
    if not names:
        print(f"正の書類がありません({BASELINE_DIR}/<機能>/)。")
        return 0
    code = 0
    for feature in names:
        errors = check_feature(project, feature)
        if errors:
            code = 1
            print(f"{feature}: 正の書類に誤りがあります。", file=sys.stderr)
            for e in errors:
                print(e, file=sys.stderr)
        else:
            print(f"{feature}: 誤りはありません。")
    return code


def archive_refusal(project: Path, spec: str, data: dict) -> str | None:
    """アーカイブ済みにできない理由。できるなら None。"""
    if data.get(PHASE_KEY) != COMPLETE_PHASE:
        return f"{PHASE_KEY} が {COMPLETE_PHASE} ではありません。最終の検証を先に済ませてください"
    if not is_target(data):
        return None
    reflected = data.get(REFLECTED_KEY)
    done = reflected if isinstance(reflected, dict) else {}
    left = [feature for feature in sorted(spec_changes(project, spec)) if feature not in done]
    if not left:
        return None
    return f"取り込みの済んでいない機能があります: {', '.join(left)}"


def cmd_archive(project: Path, spec: str) -> int:
    data = load_spec_json(project, spec)
    if ARCHIVED_KEY in data:
        print(f"{spec}: アーカイブ済みです({ARCHIVED_KEY}: {data[ARCHIVED_KEY]})。")
        return 0
    reason = archive_refusal(project, spec, data)
    if reason is not None:
        print(f"{spec}: アーカイブを断りました。何も書いていません。{reason}。", file=sys.stderr)
        return 1
    now = datetime.now(UTC).isoformat(timespec="seconds")
    write_spec_json(project, spec, {**data, ARCHIVED_KEY: now})
    print(f"{spec}: アーカイブ済みにしました({now})。")
    return 0


# --- コマンド ---------------------------------------------------------------------------------


PROGRAM = {
    "prog": "kiro-baseline",
    "description": (
        # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
        f"正の書類({BASELINE_DIR}/<機能>/)への反映の道具です。カレントディレクトリを"
        "プロジェクトの場所として扱います。"
    ),
}
SPEC_ARGUMENT = ("spec", {"metavar": "スペック"})
# コマンドの名前 → (説明の文、引数)
COMMANDS = {
    "plan": (
        {
            "help": "反映の見込みを示す(何も書かない)",
            "description": "終了コード: 0 = 反映できる見込み、1 = 断る理由がある、2 = 読めない。",
        },
        SPEC_ARGUMENT,
    ),
    "apply": (
        {
            "help": "正の要件と記録に反映する",
            "description": (
                # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
                "全部の機能を先に確かめ、1 つでも断れば何も書かない。"
                "終了コード: 0 = 反映した(対象外・反映済みを含む)、1 = 断った、2 = 読めない。"
            ),
        },
        SPEC_ARGUMENT,
    ),
    "check": (
        {
            # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
            "help": "正の書類を検査する",
            "description": "終了コード: 0 = 誤りなし、1 = 誤りがある、2 = 読めない。",
        },
        ("features", {"nargs": "*", "metavar": "機能", "help": "省くと全部の機能"}),
    ),
    "archive": (
        {
            "help": "取り込みの済んだスペックをアーカイブ済みにする",
            "description": (
                # ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
                "spec.json に archived_at を書く。すでにあれば書き換えない。"
                "終了コード: 0 = アーカイブ済み、1 = 断った、2 = 読めない。"
            ),
        },
        SPEC_ARGUMENT,
    ),
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(**PROGRAM)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, (texts, (argument, settings)) in COMMANDS.items():
        sub.add_parser(name, **texts).add_argument(argument, **settings)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    project = files.cwd()
    try:
        if options.command == "plan":
            return cmd_plan(project, options.spec)
        if options.command == "apply":
            return cmd_apply(project, options.spec)
        if options.command == "check":
            return cmd_check(project, options.features)
        return cmd_archive(project, options.spec)
    except Unreadable as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
