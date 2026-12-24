"""kiro の今の仕様(.kiro/baseline/)を、sdd-orchestrator に移す物と Web チャットに残す物に分ける。

このスペックを今の仕様に反映したあとに、1 回ずつだけ走らせる(design.md の「split_baseline.py」)。

  split_baseline.py finish --web <web のフォルダ> --sdd <sdd のフォルダ>
      sdd に写してある 5 つの機能の要件の文書を、最終の形に書き換える
  split_baseline.py remove --web <web のフォルダ>
      web に、残す要件だけを残す

要件の文書を読み書きする関数は、環境変数 PYTHONPATH で渡した kiro の backend/ の kiro_spec を使う。
書く物を全部組み立ててから書くので、断ったときは何も書かない。書いている途中で
失敗したら(容量や権限など)、git で元に戻してから走らせ直す。設計の文書(design.md)は書き換えない。
終了コード: 0 = 書いた。1 = 理由があって断った(何も書いていない)。2 = 使い方の誤り。
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from kiro_spec import files
from kiro_spec.baseline_doc import (
    ChangeRecord,
    DocError,
    Entry,
    FeatureBaseline,
    parse_baseline,
    render_baseline_json,
    render_requirements,
)

SPEC = "kiro-plugin-repo-split"
# 移す機能ごとの、web に残す要件の番号
KEPT = {
    "kiro-orchestration": (),
    "lean-model": (8,),
    "project-settings": (),
    "spec-viewer": (),
    "spec-workflow": (34, 53),
}
# このスペックの反映で web の文書から消えるので、取り込みのときの sdd の写しから取る要件
FROM_COPY = {"lean-model": (2, 3, 4, 5, 6, 7)}
# このスペックが今の仕様を変える、移す機能(反映が済んだことを、変更の記録で確かめる)
REFLECTED = ("kiro-orchestration", "lean-model", "spec-viewer", "spec-workflow")
# spec-workflow の残す要件を加える、web の機能
KEPT_IN = "project-tests"


class Refused(Exception):
    """書かずに終わる理由。"""


def folder(root: Path, feature: str) -> Path:
    return root / ".kiro" / "baseline" / feature


def load(root: Path, feature: str) -> FeatureBaseline:
    place = folder(root, feature)
    requirements, record = place / "requirements.md", place / "baseline.json"
    try:
        return parse_baseline(
            feature,
            files.read_text(requirements),
            files.read_text(record),
            requirements_file=str(requirements),
            record_file=str(record),
        )
    except (OSError, DocError) as error:
        raise Refused(f"{feature} の今の仕様を読めません: {error}") from error


def load_reflected(web: Path) -> dict[str, FeatureBaseline]:
    """移す機能の、このスペックを反映したあとの web の今の仕様。"""
    loaded = {feature: load(web, feature) for feature in KEPT}
    for feature in REFLECTED:
        if SPEC not in [change.spec for change in loaded[feature].changes]:
            raise Refused(f"{web} の {feature} に、{SPEC} がまだ反映されていません")
    return loaded


def pick(baseline: FeatureBaseline, ids: Iterable[int], place: Path) -> tuple[Entry, ...]:
    """番号で選んだ要件。1 つでも無ければ断る。"""
    found = {entry.id: entry for entry in baseline.entries}
    missing = [f"R-{i}" for i in ids if i not in found]
    if missing:
        raise Refused(f"{place} の {baseline.feature} に {'、'.join(missing)} がありません")
    return tuple(found[i] for i in ids)


def changed(before: FeatureBaseline, entries: Iterable[Entry]) -> FeatureBaseline:
    """要件を入れ替え、変更の記録を 1 件加えた今の仕様。"""
    after = tuple(sorted(entries, key=lambda entry: entry.id))
    old, new = ({entry.id for entry in group} for group in (before.entries, after))
    record = ChangeRecord(
        revision=before.revision + 1,
        spec=SPEC,
        seeded_from=(),
        added=tuple(sorted(new - old)),
        replaced=(),
        removed=tuple(sorted(old - new)),
    )
    return replace(
        before,
        revision=record.revision,
        next_id=max([before.next_id, *(i + 1 for i in new)]),
        entries=after,
        changes=(*before.changes, record),
    )


def write(root: Path, baseline: FeatureBaseline) -> None:
    place = folder(root, baseline.feature)
    # 記録を先に書く。この 2 つの間で止まっても、やり直しを remove が記録から断れる
    files.write_text_atomic(place / "baseline.json", render_baseline_json(baseline))
    files.write_text_atomic(place / "requirements.md", render_requirements(baseline))
    numbers = "、".join(f"R-{entry.id}" for entry in baseline.entries)
    print(f"書いた: {place}({len(baseline.entries)} 件: {numbers})")


def finish(web: Path, sdd: Path) -> None:
    results = []
    for feature, after in load_reflected(web).items():
        copied = pick(load(sdd, feature), FROM_COPY.get(feature, ()), sdd)
        kept = {entry.id for entry in pick(after, KEPT[feature], web)}
        moved = {entry.id: entry for entry in (*copied, *after.entries) if entry.id not in kept}
        results.append(changed(after, moved.values()))
    for result in results:
        write(sdd, result)


def remove(web: Path) -> None:
    reflected = load_reflected(web)
    lean = reflected["lean-model"]
    lean = changed(lean, pick(lean, KEPT["lean-model"], web))
    target = load(web, KEPT_IN)
    if SPEC in [change.spec for change in target.changes]:
        raise Refused(
            f"{web} の {KEPT_IN} には、残す要件をもう加えてあります(git で戻してください)"
        )
    kept = pick(reflected["spec-workflow"], KEPT["spec-workflow"], web)
    renumbered = [Entry(target.next_id + n, entry.body) for n, entry in enumerate(kept)]
    target = changed(target, (*target.entries, *renumbered))
    for result in (lean, target):
        write(web, result)
    for feature in KEPT:
        if feature != "lean-model":
            files.remove_tree(folder(web, feature))
            print(f"消した: {folder(web, feature)}")


def _arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="split_baseline.py")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, places in (("finish", ("--web", "--sdd")), ("remove", ("--web",))):
        command = commands.add_parser(name)
        for place in places:
            command.add_argument(place, type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    options = _arguments(argv)
    try:
        if options.command == "finish":
            finish(options.web, options.sdd)
        else:
            remove(options.web)
    except Refused as reason:
        print(f"split_baseline: {reason}。何も書いていません", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
