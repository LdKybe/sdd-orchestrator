"""スペックと QA の画面の口(ScreenService)のテストの手助け: 一時フォルダにスペックを書く。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kiro_spec import files, qa_yaml, specs
from kiro_spec.screens import ScreenHost
from kiro_spec.specs import SpecSummary, WorkInfo

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-22T09:00:00+00:00"
PROJECT = "shop"
AGENT = "agent-1"
WORK: WorkInfo = {"session": AGENT, "title": "カートを作る", "worktree": True}


@contextmanager
def opened_files() -> Iterator[list[str]]:
    """囲んだあいだに読んだファイルの道筋(インメモリ実装の、読むたびに呼ばれる口で覚える)。"""
    opened: list[str] = []
    before = files.FILES.after_read
    files.FILES.after_read = lambda path, data: opened.append(str(path))
    try:
        yield opened
    finally:
        files.FILES.after_read = before


def now() -> datetime:
    return NOW


def spec_json(**changes: Any) -> dict[str, Any]:
    """要件を書き終えて、承認を待っているスペックの spec.json。"""
    return {
        "feature_name": "題",
        "phase": "requirements-generated",
        "approvals": {
            "requirements": {"generated": True, "approved": False},
            "design": {"generated": False, "approved": False},
            "tasks": {"generated": False, "approved": False},
        },
        "ready_for_implementation": False,
        "updated_at": "2026-12-01T00:00:00Z",
        **changes,
    }


APPROVED = {
    "requirements": {"generated": True, "approved": True},
    "design": {"generated": False, "approved": False},
    "tasks": {"generated": False, "approved": False},
}
NOT_WRITTEN = {
    "requirements": {"generated": False, "approved": False},
    "design": {"generated": False, "approved": False},
    "tasks": {"generated": False, "approved": False},
}


def question(spec: str, number: int, status: str = "未回答") -> dict[str, Any]:
    answered = status in ("回答済", "確定")
    return {
        "id": f"Q-{number:02d}",
        "interview": spec,
        "title": "件名",
        "status": status,
        "select": "1 つだけ",
        "background": "背景。",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "recommended": True, "text": "A にする。"},
            {"id": "B", "recommended": False, "text": "B にする。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": ["A"] if answered else [], "text": ""},
        "conclusion": "" if status in ("未回答", "回答済") else "A にする。",
        "history": [],
        "version": 1,
    }


def revision(number: int, status: str = "未対処", **changes: Any) -> dict[str, Any]:
    return {
        "version": 1,
        "id": f"RR-{number:02d}",
        "status": status,
        "requested_at": NOW_TEXT,
        "text": "要件 2 を直す。\n",
        "handled_at": "",
        "response": "",
        **changes,
    }


class Folder:
    """`.kiro/specs/` を持つ一時の作業フォルダ。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        files.make_dir(root / specs.SPECS_DIR)

    def path(self, spec: str, name: str = "") -> Path:
        return self.root / specs.SPECS_DIR / spec / name

    def file(self, relative: str, text: str, at: int = 0) -> None:
        """`.kiro/` の下のファイル(steering・現行仕様)を書く。"""
        path = self.root / ".kiro" / relative
        files.make_dir(path.parent)
        files.write_text_atomic(path, text)
        if at:
            files.set_mtime(path, at * 1_000_000_000)

    def write(self, spec: str, name: str, content: str | dict[str, Any], at: int = 0) -> Path:
        """ファイルを書く。at を付けると、更新時刻をその秒にする。"""
        path = self.path(spec, name)
        files.make_dir(path.parent)
        if isinstance(content, str):
            text = content
        elif name.endswith(".json"):
            text = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
        else:
            text = qa_yaml.dump(content)
        files.write_text_atomic(path, text)
        if at:
            files.set_mtime(path, at * 1_000_000_000)
        return path

    def spec(
        self, name: str, requirements: str = "# 要件\n", at: int = 100, **changes: Any
    ) -> None:
        self.write(name, "requirements.md", requirements, at)
        self.write(name, "spec.json", spec_json(**changes), at)

    def question(self, spec: str, number: int, status: str = "未回答", at: int = 0) -> Path:
        return self.write(spec, f"qa/Q-{number:02d}.yaml", question(spec, number, status), at)

    def read_json(self, spec: str) -> dict[str, Any]:
        return json.loads(files.read_text(self.path(spec, "spec.json")))

    def files(self) -> dict[str, bytes]:
        """今あるファイルの全部(相対パス → 中身)。"""
        return {
            path.relative_to(self.root).as_posix(): files.read_bytes(path)
            for path in files.walk(self.root)
            if files.is_file(path)
        }


class TwoFolderHost(ScreenHost):
    """本体と、進めている会話の作業用フォルダを持つ環境の偽物。working の名前は作業用の方を使う。"""

    def __init__(self, main: Folder, worktree: Folder, working: set[str]) -> None:
        self._main = main.root
        self._worktree = worktree.root
        self._working = working
        self.changes: list[tuple[str, str]] = []

    def directory(self, project: str, agent: str | None) -> Path:
        if project != PROJECT or agent not in (None, AGENT):
            raise LookupError(project)
        return self._main if agent is None else self._worktree

    def rows(self, project: str) -> list[SpecSummary]:
        main = specs.list_specs(self.directory(project, None))
        rows = [row for row in main if row["name"] not in self._working]
        for row in specs.list_specs(self._worktree):
            if row["name"] in self._working:
                rows.append({**row, "work": WORK})
        return rows

    def place(self, project: str, spec: str) -> WorkInfo | None:
        self.directory(project, None)
        return WORK if spec in self._working else None

    def copies(self, project: str, spec: str) -> list[Path]:
        self.directory(project, None)
        roots = [self._main, self._worktree]
        return roots if any(files.exists(root / specs.SPECS_DIR / spec) for root in roots) else []

    def changed(self, project: str, spec: str) -> None:
        self.changes.append((project, spec))
