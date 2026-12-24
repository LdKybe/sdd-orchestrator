"""仕事の記録にあるスペックの担当を、進めている会話の記録(spec-holders)に合わせる。

仕事の記録は `<CLAUDE_CONFIG_DIR>/web-chat/work/<プロジェクト>/<仕事>.jsonl`。本体が読み書きを続ける
物なので、読むだけで、消さない(受け渡しの道具が、届け先と経緯をここから引く)。起動のたびに
走るが、合わせた結果は同じになる: 進めている会話の記録の方が新しければ、そちらが残る
(kiro_spec.holders.adopt)。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from kiro_spec.holders import Holder

from app import files, projects, store

from . import spec_holders

logger = logging.getLogger(__name__)

FOLDER = "work"
SUFFIX = ".jsonl"


class _Claim(NamedTuple):
    """スペックの担当が決まったことの記録。書いた順(時刻、仕事の名前、番号)に並ぶ。"""

    moment: datetime
    job: str
    number: int
    spec: str
    holder: Holder


def run() -> None:
    """担当を合わせる。仕事の記録は消さない。例外を外に出さない(起動を止めない)。"""
    root = store.STORE.with_name(FOLDER)
    if not files.exists(root):
        return
    try:
        folders = [path for path in files.list_dir(root) if files.is_dir(path)]
        alive = set(projects.names())
    except OSError:
        logger.warning("仕事の記録を読めません: %s", root, exc_info=True)
        return
    if not alive:  # 作業場を読めないときも空になる。次の起動に回す
        logger.warning("プロジェクトが見つからないので、担当を合わせません: %s", root)
        return
    moved = [_move(folder, alive) for folder in folders]
    done = [count for count in moved if count is not None]
    logger.info(
        "スペックの担当を移しました: %d 件(仕事の記録を読めたプロジェクト %d / %d)",
        sum(done),
        len(done),
        len(moved),
    )


def _move(folder: Path, alive: set[str]) -> int | None:
    """1 つのプロジェクトの担当を移す。移した数を返し、失敗したら None。"""
    count = 0
    try:
        if folder.name in alive:  # もう無いプロジェクトと、作業場の直下の記録は、読まない
            count = spec_holders.adopt(folder.name, _owners(folder))
    except Exception:  # noqa: BLE001 - ほかのプロジェクトを続け、次の起動でやり直す
        logger.warning("仕事の記録の担当を移せませんでした: %s", folder, exc_info=True)
        return None
    return count


def _owners(folder: Path) -> dict[str, Holder]:
    """スペックごとの、最後の担当。"""
    logs = [path for path in files.list_dir(folder) if path.name.endswith(SUFFIX)]
    claims = [claim for path in logs for claim in _claims(path)]
    return {claim.spec: claim.holder for claim in sorted(claims, key=lambda claim: claim[:3])}


def _claims(path: Path) -> Iterator[_Claim]:
    """仕事 1 つの記録から、担当の行を読む。読めない行は飛ばす。"""
    for line in files.read_bytes(path).split(b"\n"):
        try:
            event = json.loads(line)
            if isinstance(event, dict) and event.get("kind") == "own":
                yield _claim(path.name.removesuffix(SUFFIX), event)
        except (ValueError, TypeError, KeyError):
            continue


def _claim(job: str, event: Mapping[str, Any]) -> _Claim:
    """担当の行。形が違えば ValueError・TypeError・KeyError。"""
    session, spec, number = event["agent"]["id"], event["spec"], event["seq"]
    if not (isinstance(session, str) and isinstance(spec, str) and isinstance(number, int)):
        raise TypeError(event)
    moment = datetime.fromisoformat(event["at"])
    if moment.tzinfo is None:
        raise ValueError(event["at"])
    return _Claim(moment, job, number, spec, {"session": session, "at": event["at"]})
