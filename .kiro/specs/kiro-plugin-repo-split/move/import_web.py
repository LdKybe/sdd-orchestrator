"""web の移す範囲を、design.md の「web と sdd の置き場所の対応」のとおりに写し、両方向に比べる(1 回だけの移行用)。

import_web.py copy <web のフォルダ> <web の SHA>      今のフォルダの移す範囲を、その SHA の中身に置き換えてステージする
import_web.py compare <web のフォルダ> <web の SHA> <sdd のコミット>   有無・中身・実行権限の差を出す。差があれば 1
"""

import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

MODELS = (
    "BaselineReflect", "MutationScope", "OrchestrationGuard", "QaAnswer",
    "QualityGate", "SpecAttention", "SpecHolders", "BehaviorKeep",
)
BASELINES = ("kiro-orchestration", "spec-workflow", "spec-viewer", "project-settings", "lean-model")
PLACES = {
    "app/plugins/kiro/": "plugins/kiro/",
    **{f"lean/Models/{name}/": f"lean/Models/{name}/" for name in MODELS},
    **{f"lean/{name}": f"lean/{name}" for name in ("lakefile.toml", "lean-toolchain", "lake-manifest.json", "README.md")},
    "lean/tests/": "lean/tests/",
    ".kiro/trials/": ".kiro/trials/",
    **{f".kiro/baseline/{name}/": f".kiro/baseline/{name}/" for name in BASELINES},
}


def git(repo: str, *args: str) -> bytes:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True).stdout


def place_of(path: str) -> str | None:
    for web, sdd in PLACES.items():
        if path == web or (web.endswith("/") and path.startswith(web)):
            return sdd + path[len(web):]
    return None


def tree(repo: str, commit: str) -> dict[str, tuple[str, str]]:
    """道筋ごとの (権限, 中身のハッシュ)。"""
    files = {}
    for line in git(repo, "ls-tree", "-r", "-z", commit).decode().split("\0"):
        if line:
            meta, path = line.split("\t", 1)
            mode, _, blob = meta.split()
            files[path] = (mode, blob)
    return files


def moved(web: str, sha: str) -> dict[str, tuple[str, str]]:
    return {place: value for path, value in tree(web, sha).items() if (place := place_of(path))}


def copy(web: str, sha: str) -> int:
    for place in PLACES.values():
        target = Path(place)
        shutil.rmtree(target) if target.is_dir() else target.unlink(missing_ok=True)
    with tarfile.open(fileobj=io.BytesIO(git(web, "archive", sha))) as archive:
        for member in archive.getmembers():
            place = place_of(member.name)
            if place is None or member.isdir():
                continue
            member.name = place
            archive.extract(member, ".", filter="tar")
            Path(place).chmod(0o755 if member.mode & 0o100 else 0o644)
    git(".", "add", "-f", "-A", "--", *(p for p in PLACES.values() if Path(p).exists() or git(".", "ls-files", p)))
    return 0


def compare(web: str, sha: str, commit: str) -> int:
    want, got = moved(web, sha), tree(".", commit)
    bad = sorted(path for path in want.keys() | got.keys() if want.get(path) != got.get(path))
    print(f"web {len(want)} 個、sdd {len(got)} 個、差 {len(bad)} 個", *bad, sep="\n")
    return 1 if bad or not want else 0


if __name__ == "__main__":
    sys.exit({"copy": copy, "compare": compare}[sys.argv[1]](*sys.argv[2:]))
