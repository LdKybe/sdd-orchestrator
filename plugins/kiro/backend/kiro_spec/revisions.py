"""要件の修正の依頼(`.kiro/specs/<名前>/revisions/RR-NN.yaml`)の読み書き。1 件を 1 ファイルに置く。

利用者は新しいファイルを作るだけで、直し終えたエージェントが同じファイルの status を「対処済」に
する。対処済と読めない物は、どれも対処の済んでいない依頼として扱う(読めない依頼を無い物とすると、
直っていない要件が承認待ちに戻るため)。
"""

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from kiro_spec import files, qa_store, qa_yaml, spec_writes

REVISIONS_DIR = "revisions"
REVISION_FILE = re.compile(r"(RR-(\d+))\.yaml", re.ASCII)
OPEN = "未対処"
HANDLED = "対処済"


class RevisionOut(TypedDict):
    """対処の済んでいない修正の依頼。"""

    # 番号(RR-01 の形)。依頼のフォルダそのものが読めなければ空
    id: str
    # プロジェクトからの相対パス
    file: str
    # 利用者の文。ファイルが読めなければ None
    text: str | None


def open_revision(directory: Path, spec: str) -> RevisionOut | None:
    """対処の済んでいない依頼のうち、番号の最も大きい物。無ければ None。"""
    relative = f"{qa_store.SPECS_DIR}/{spec}/{REVISIONS_DIR}"
    folder = directory / relative
    try:
        if files.is_symlink(folder):
            return {"id": "", "file": relative, "text": None}
        names = numbered(folder)
    except FileNotFoundError:
        return None
    except OSError:
        return {"id": "", "file": relative, "text": None}
    for _, name in reversed(names):
        file = f"{relative}/{name}"
        data = qa_store.read_yaml(directory / file)
        if data is not None and data.get("status") == HANDLED:
            continue
        text = data.get("text") if data is not None else None
        return {
            "id": name.removesuffix(".yaml"),
            "file": file,
            "text": text if isinstance(text, str) else None,
        }
    return None


def request(directory: Path, spec: str, text: str, check: Callable[[], datetime]) -> None:
    """新しい依頼を、次の番号のファイルに書く。すでにあるファイルは変えない。

    check は錠の中で呼ぶ。受けられなければ例外を送出し、受けるなら依頼の時刻を返す。text に
    書けない文字があれば ValueError。スペックのフォルダが外れていれば spec_writes.Missing。
    """
    folder = spec_writes.spec_folder(directory, spec)
    with files.lock(folder):
        requested_at = check()
        place = folder / REVISIONS_DIR
        numbers = [number for number, _ in numbered(place)] if files.exists(place) else []
        revision_id = f"RR-{max(numbers, default=0) + 1:02d}"
        content = qa_yaml.dump(
            {
                "version": 1,
                "id": revision_id,
                "status": OPEN,
                "requested_at": requested_at.isoformat(timespec="seconds"),
                "text": text,
                "handled_at": "",
                "response": "",
            }
        )
        files.make_dir(place)
        with files.lock(place):
            qa_store.replace_file(place, f"{revision_id}.yaml", content, new=True)


def numbered(folder: Path) -> list[tuple[int, str]]:
    """依頼のファイルの (番号, 名前)。番号の小さい順。"""
    matches = (REVISION_FILE.fullmatch(entry.name) for entry in files.list_dir(folder))
    return sorted((int(match.group(2)), match.group()) for match in matches if match)
