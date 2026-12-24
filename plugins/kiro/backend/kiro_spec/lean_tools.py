"""Lean の道具のコマンド `kiro-lean` の入口。

- `init`: Lean の道具を、プロジェクトの `lean/` に写す。
- `install`: Lean と bubblewrap が使えるかを確かめ、無ければインストールする(lean_install)。
- `run <コマンド> …`: 同じことをしてから、2 つを `PATH` に加えてコマンドを走らせる。コマンドの
  終了コードを返す(シグナルで止まれば 128 + 番号、コマンドが無ければ 127)。
  Lean をインストールできなければ 1。bubblewrap は、警告を出して続ける。

インストールする Lean の版は、プロジェクトの `lean/lean-toolchain`、無ければ写す元の
`lean-toolchain` に書いた物。

`init` は次のとおりに動く。
写す元は、プラグインの `lean-tools/`(イメージでは `/opt/app/plugins/kiro/lean-tools`。
開発とテストは環境変数 `KIRO_LEAN_TOOLS` で上書きする)。
プロジェクトは、カレントディレクトリを含む git のワークツリー。
無いファイルだけを写し、すでにあるファイルは変えない。写した物と飛ばした物を 1 行に 1 つ出す。
コミットはしない(Lean の対象のスペックの設計が、モデルと一緒にコミットする)。

`init` の終了コード: 0 = 写せた、または全部あった。1 = 書けない(git のワークツリーの外、
`lean/` がシンボリックリンクかフォルダでない、書く権限が無い、写す元が無い)。2 = 使い方の誤り。
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Final

from kiro_spec import files, lean_install

DEFAULT_SOURCE: Final = "/opt/app/plugins/kiro/lean-tools"
# 写す物。並びは出力の順。check と formulas は実行の権限を付ける
FILES: Final = (
    "check",
    "formulas",
    "OracleLib.lean",
    "lean-toolchain",
    "lake-manifest.json",
    "README.md",
    "lakefile.toml",
    ".gitignore",
)
EXECUTABLE: Final = frozenset({"check", "formulas"})
USAGE: Final = "使い方: kiro-lean init | kiro-lean install | kiro-lean run <コマンド> …"
# `run` が走らせるコマンドに付ける印。lean/check は、これがあれば自分を走らせ直さない
RUN_MARK: Final = "KIRO_LEAN_RUN"


class Refused(Exception):
    """書けない理由。利用者に見せる日本語の 1 文。"""


def init(project: Path, source: Path) -> list[str]:
    """無いファイルだけを写し、出力の行を返す。書けないときは Refused。"""
    missing = [name for name in FILES if not files.is_file(source / name)]
    if missing:
        raise Refused(f"コピー元の {source} に {'・'.join(missing)} がありません")
    lean = project / "lean"
    if files.is_symlink(lean):
        raise Refused("lean/ がシンボリックリンクなので書きません")
    if files.exists(lean) and not files.is_dir(lean):
        raise Refused("lean/ がフォルダではないので書きません")
    lines = []
    try:
        files.make_dir(lean)
        for name in FILES:
            target = lean / name
            if files.exists(target) or files.is_symlink(target):
                lines.append(f"飛ばした(すでにある): lean/{name}")
                continue
            mode = 0o755 if name in EXECUTABLE else 0o644
            files.write_atomic(target, files.read_bytes(source / name), mode=mode)
            lines.append(f"コピーした: lean/{name}")
    except OSError as exc:
        raise Refused(f"lean/ に書けません: {exc}") from exc
    return lines


def git(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """git のつなぎ目(試験は偽物に替える)。終了コードは確かめない。"""
    return subprocess.run(["git", *args], cwd=directory, capture_output=True, text=True)


def _worktree(directory: Path) -> Path:
    result = git(directory, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        raise Refused("カレントディレクトリが git のワークツリーの中ではありません")
    return Path(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    source = Path(os.environ.get("KIRO_LEAN_TOOLS") or DEFAULT_SOURCE)
    try:
        if args == ["init"]:
            for line in init(_worktree(files.cwd()), source):
                print(line)
            return 0
        if args == ["install"]:
            lean_install.ensure(_toolchain(source))
            return 0
        if args[:1] == ["run"] and len(args) > 1:
            return _run(args[1:], lean_install.ensure(_toolchain(source)))
    except (Refused, lean_install.InstallError) as error:
        print(f"kiro-lean {args[0]}: {error}", file=sys.stderr)
        return 1
    print(USAGE, file=sys.stderr)
    return 2


def _toolchain(source: Path) -> str:
    """使う Lean の版。プロジェクトが指定していなければ、道具の原本と同じ版。"""
    places = [source / "lean-toolchain"]
    try:
        places.insert(0, _worktree(files.cwd()) / "lean" / "lean-toolchain")
    except Refused:  # プロジェクトの外でも使える
        pass
    try:
        return files.read_text(next(filter(files.is_file, places), places[-1])).strip()
    except OSError as error:
        raise Refused(f"Lean の版の指定を読めません: {error}") from error


def _run(command: list[str], places: dict[str, str]) -> int:
    try:
        code = subprocess.run(command, env={**os.environ, **places, RUN_MARK: "1"}).returncode
    except OSError as error:
        print(f"kiro-lean run: {error}", file=sys.stderr)
        return 127
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
