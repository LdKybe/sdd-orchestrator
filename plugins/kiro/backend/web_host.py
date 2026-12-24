"""ScreenHost の Web チャットでの実装: 作業フォルダの引き方と、使うスペックの決め方。"""

from pathlib import Path

from kiro_spec.screens import ScreenHost
from kiro_spec.specs import SpecSummary, WorkInfo

from app import project_dirs

from . import notices, spec_holders


class WebHost(ScreenHost):
    def directory(self, project: str, agent: str | None) -> Path:
        return project_dirs.directory(project, agent)

    def rows(self, project: str) -> list[SpecSummary]:
        return spec_holders.project_rows(project)

    def place(self, project: str, spec: str) -> WorkInfo | None:
        return spec_holders.used(project, spec).work

    def copies(self, project: str, spec: str) -> list[Path]:
        tree = spec_holders.working_tree(project, spec)
        main = self.directory(project, None)
        return [main] if tree is None else [main, tree]

    def changed(self, project: str, spec: str) -> None:
        notices.NOTICES.settled(project, spec)
