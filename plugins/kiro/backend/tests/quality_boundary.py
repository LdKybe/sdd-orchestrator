"""品質の確かめの本物の試験(test_kiro_boundary_quality_*.py・test_kiro_boundary_bin_quality.py)の土台。

- `GitProject`: 本物の git のリポジトリと、道具の台本(子プロセス)を使う `Project`
- `script_tool`: 偽の道具(quality_project.Fake)と同じ動きをする台本を、子プロセスで起動する形で作る

本物のプロセスを起動するので、本物の試験だけが読む(印 boundary を付ける)。
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from quality_project import Project

pytestmark = pytest.mark.boundary

# 道具の台本。引数は、動きを書いた JSON のファイルと、コマンドが続けた引数。偽物(`Fake`)と同じ動き。
# `--version` が付いていれば(入っているかの確かめ)、何もせず `version` の終了コードで終わる。
# `hangs` なら、動き始めた合図の 1 行を標準出力に出してから、止められるまで待つ
TOOL_SCRIPT = r"""
import json, os, pathlib, sys, threading

spec = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
args = sys.argv[2:]
if "--version" in args:
    sys.exit(spec.get("version", 0))
with open(spec["log"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args, ensure_ascii=False) + "\n")
if any(os.environ.get(key) != value for key, value in spec.get("env", {}).items()):
    sys.exit(97)
if spec.get("hangs"):
    print("waiting", flush=True)
    threading.Event().wait()
for path, text in spec.get("write", {}).items():
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
with open(spec["log"], encoding="utf-8") as log:
    call = len(log.readlines())
outputs = spec.get("stdouts", [])
sys.stdout.write(outputs[call - 1] if call <= len(outputs) else spec.get("stdout", ""))
sys.stderr.write(spec.get("stderr", ""))
sys.exit(spec.get("exit", 0))
"""
_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


@dataclass
class ScriptFake:
    """台本の道具の 1 つ。`calls` は、台本が残した呼ばれた引数。"""

    command: list[str]
    log: Path

    @property
    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]


def script_tool(folder: Path, name: str, **spec: Any) -> ScriptFake:
    """台本の道具を `folder` に作る(spec は `quality_project.Project.fake` と同じ)。"""
    script = folder / "tool.py"
    if not script.exists():
        script.write_text(TOOL_SCRIPT, encoding="utf-8")
    log = folder / f"{name}.log"
    path = folder / f"{name}.json"
    path.write_text(json.dumps({**spec, "log": str(log)}, ensure_ascii=False), encoding="utf-8")
    return ScriptFake([sys.executable, str(script), str(path)], log)


class GitProject(Project):
    """本物の git のリポジトリと、台本の道具(子プロセス)。本物の試験だけが使う。"""

    def start(self) -> None:
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=self.root,
            env={**os.environ, **_GIT_ENV},
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return done.stdout.strip()

    def move(self, old: str, new: str) -> None:
        self.git("mv", old, new)

    def commit(self, message: str = "変更") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def fake(self, **spec: Any) -> ScriptFake:  # type: ignore[override]
        self.count += 1
        return script_tool(self.tools, f"tool-{self.count}", **spec)
