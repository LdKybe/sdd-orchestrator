"""反映の道具のテストの手助け: 一時のプロジェクトに、正の書類とスペックを書く。

git は起こさない。`commit` はその時のファイルの写しを覚え、反映の道具の git の口(`baseline.git`)を
覚えた写しから答える偽物に替える。偽物が答えるのは、道具が使う 2 つの形だけ:

- `cat-file -e <コミット>^{commit}`: 覚えたコミットなら 0、ほかは 128
- `show <コミット>:./<パス>`: そのコミットの写しにあれば中身と 0、無ければ 128

本物の git が同じ形で答えることは、test_kiro_boundary_baseline_git.py が確かめる。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from kiro_spec import baseline as baseline_tool
from kiro_spec import files
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    render_baseline_json,
    render_requirements,
)

DESIGN = "# {feature}\n\n## 概要\n今の姿。\n"


def files_of(root: Path) -> dict[str, bytes]:
    """フォルダの中の全部のファイル(`/` 区切りの相対パス → 中身)。"""
    return {
        p.relative_to(root).as_posix(): files.read_bytes(p)
        for p in sorted(files.walk(root))
        if files.is_file(p)
    }


class FakeBaselineGit:
    """覚えたコミットの写しから答える git の偽物。呼ばれた引数を calls に残す。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.commits: dict[str, dict[str, bytes]] = {}
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, project: Path, *args: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if project != self.root:
            # 本物の git も、ほかの場所で起動するとこのプロジェクトのリポジトリを読まない
            return self._done(args, 128, "", "fatal: not a git repository")
        if args[:2] == ("cat-file", "-e") and args[2].endswith("^{commit}"):
            found = args[2].removesuffix("^{commit}") in self.commits
            return self._done(args, 0 if found else 128, "", "" if found else "fatal: bad object")
        if args[:1] == ("show",) and ":./" in args[1]:
            commit, path = args[1].split(":./", 1)
            data = self.commits.get(commit, {}).get(path)
            if data is not None:
                return self._done(args, 0, data.decode("utf-8"), "")
            return self._done(args, 128, "", f"fatal: path '{path}' does not exist in '{commit}'")
        raise AssertionError(f"偽の git が知らない形です: {args}")

    @staticmethod
    def _done(args: tuple[str, ...], code: int, out: str, err: str):
        return subprocess.CompletedProcess(["git", *args], code, out, err)


class Project:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = root
        files.make_dir(root)
        self.fake_git = FakeBaselineGit(root)
        monkeypatch.setattr(baseline_tool, "git", self.fake_git)
        self._heads: list[str] = []
        self.write(".kiro/specs/.keep", "")
        self.commit("init")

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        files.make_dir(path.parent)
        files.write_text_atomic(path, text)
        return path

    def read(self, rel: str) -> str:
        return files.read_text(self.root / rel)

    def commit(self, message: str) -> str:
        """今のファイルの写しを、新しいコミットとして覚える(題は使わない)。"""
        sha = f"{len(self._heads) + 1:040x}"
        self.fake_git.commits[sha] = files_of(self.root)
        self._heads.append(sha)
        return sha

    def head(self) -> str:
        return self._heads[-1]

    def changed(self) -> list[str]:
        """最後のコミットから、足した・変えた・消したファイル(相対パスの並び)。"""
        before = self.fake_git.commits[self.head()]
        now = files_of(self.root)
        return sorted(p for p in before.keys() | now.keys() if before.get(p) != now.get(p))

    def baseline(
        self,
        feature: str,
        entries: list[tuple[int, str]],
        *,
        revision: int = 1,
        next_id: int | None = None,
        specs: list[str] | None = None,
        design: str | None = None,
    ) -> FeatureBaseline:
        names = specs or [f"spec-{k + 1}" for k in range(revision)]
        changes = tuple(
            ChangeRecord(
                k + 1, names[k], (), tuple(i for i, _ in entries) if k == 0 else (), (), ()
            )
            for k in range(revision)
        )
        b = FeatureBaseline(
            feature=feature,
            revision=revision,
            next_id=next_id if next_id is not None else max([i for i, _ in entries], default=0) + 1,
            entries=tuple(Entry(i, s) for i, s in entries),
            changes=changes,
        )
        self.write_baseline(b, design=design)
        return b

    def write_baseline(self, b: FeatureBaseline, *, design: str | None = None) -> None:
        folder = f".kiro/baseline/{b.feature}"
        self.write(f"{folder}/requirements.md", render_requirements(b))
        self.write(f"{folder}/baseline.json", render_baseline_json(b))
        self.write(f"{folder}/design.md", design or DESIGN.format(feature=b.feature))

    def spec(
        self, name: str, requirements: str, *, start: str | None = None, **extra: object
    ) -> None:
        data: dict[str, object] = {"feature_name": name, "baseline": True}
        data["baseline_start"] = start if start is not None else self.head()
        data.update(extra)
        self.write(f".kiro/specs/{name}/spec.json", json.dumps(data, ensure_ascii=False))
        self.write(f".kiro/specs/{name}/requirements.md", requirements)

    def spec_json(self, name: str) -> dict:
        return json.loads(self.read(f".kiro/specs/{name}/spec.json"))


def requirements(*blocks: tuple[str, str], removals: list[str] | None = None) -> str:
    """変更の要件の文書。blocks は (印, 題)。印は `agent-roles new` など。"""
    lines = ["# Requirements Document", "", "## Requirements", ""]
    for n, (mark, title) in enumerate(blocks, start=1):
        lines += [
            f"### Requirement {n}: {title}",
            f"_Baseline: {mark}_",
            f"**Objective:** {title}。",
            "",
            "#### Acceptance Criteria",
            f"1. {title} (brief)",
            "",
        ]
    if removals:
        lines += ["## Baseline Removals", *[f"- {r}" for r in removals], ""]
    return "\n".join(lines)
