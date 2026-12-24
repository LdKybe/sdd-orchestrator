"""git から、変えたファイルと足した行、コミットの時点のファイルを読む。

見るのは、コミット済みの `<base>..<head>` だけ(作業ツリーのコミットしていない変更は見ない)。
パスは、どれもリポジトリの最上位からの相対。
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kiro_spec.quality.model import Cut

# ファイルの名前を、引用符と 8 進数にせず、そのまま出させる
_GIT = ("git", "-c", "core.quotepath=false")
# 出力は UTF-8 の文字列で受ける。読めないバイトは、置き換えて進む
_CAPTURE = {"capture_output": True, "encoding": "utf-8", "errors": "replace", "check": False}
# 差分の出力の、ファイルごとの区切りと、塊の見出し(足した側の始まりの行と行数)。
# 中身の行は `+`・`-`・`\` で始まるので、行の頭のこの 2 つは、中身の行と重ならない
_FILE = re.compile(r"^diff --git ", re.MULTILINE)
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
# 消した行のある塊: 見出しと、すぐあとに並ぶ消した行(`-U0` なので、前後の行は挟まらない)
_CUT = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@.*\n((?:-.*\n)+)", re.MULTILINE)
# 新しい側のファイルの名前(空白を含む名前には、git が終わりにタブを足す)。消えたファイルは名前が無い
_NEW_FILE = re.compile(r"^\+\+\+ (?:b/([^\t\n]+)|/dev/null)", re.MULTILINE)
# git の設定(色、外の差分の道具、見出しの頭の文字)や、ファイルの属性(バイナリ扱い、差分の前の変換)に
# よらず、同じ形で出させる
_FIXED = ("--no-color", "--no-ext-diff", "--dst-prefix=b/", "--text", "--no-textconv")


class GitError(Exception):
    """git から読めなかった理由(コマンドが終了コード 2 にする)。"""


@dataclass(frozen=True)
class Repo:
    """リポジトリ(最上位のフォルダ)。"""

    root: Path

    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                [*_GIT, *args],
                # 理由: コマンドは最上位のフォルダで起動されるので、指定しなくても同じ場所になる
                cwd=self.root,  # pragma: no mutate
                **_CAPTURE,
            )
        except OSError as error:
            raise GitError(f"git を起動できません({type(error).__name__})。") from error

    def _read(self, *args: str) -> str:
        """確かめたコミットから読む。失敗は、リポジトリが壊れているときだけ。"""
        result = self._git(*args)
        if result.returncode != 0:
            # 理由: 先に確かめたコミットを読むので、試験では失敗させられず、文面に気づけない
            raise GitError(f"git {args[0]} が失敗: {result.stderr.strip()}")  # pragma: no mutate
        return result.stdout

    def resolve(self, revision: str) -> str:
        """コミットの SHA。git のリポジトリでない・コミットが無いときは GitError。"""
        if self._git("rev-parse").returncode != 0:
            raise GitError("git のリポジトリではありません。")
        # --verify: オプションの形の値(`--output=…` など)を、コミットとして確かめて断る
        found = self._git("rev-parse", "--verify", revision + "^{commit}")
        if found.returncode != 0:
            raise GitError(f"コミット「{revision}」がありません。")
        return found.stdout.strip()

    def changed(self, base: str, head: str) -> dict[str, set[int]]:
        """基準のコミットから先のコミットまでに、新しい側で足した・変えた行(ファイルごと)。

        消えたファイルと、行を消しただけのファイルは入れない。名前を変えたファイルは、新しい名前の
        ファイルの全部の行を足した行として数える(`--no-renames`)。
        """
        lines: dict[str, set[int]] = {}
        for section in self._sections(base, head):
            added = {line for hunk in _HUNK.finditer(section) for line in _lines(hunk)}
            if added:
                lines[_new_name(section)] = added
        return lines

    def cuts(self, base: str, head: str) -> dict[str, list[Cut]]:
        """基準のコミットから先のコミットまでに、行を消した所(ファイルごと)。消えたファイルは入れない。

        同じ所で行を消して別の行を足したときも入れる。
        """
        found: dict[str, list[Cut]] = {}
        for section in self._sections(base, head):
            cuts = [_cut(hunk) for hunk in _CUT.finditer(section)]
            name = _new_name(section) if cuts else ""
            if name:
                found[name] = cuts
        return found

    def _sections(self, base: str, head: str) -> list[str]:
        """差分の、ファイルごとの部分。"""
        return _FILE.split(self._read("diff", "-U0", "--no-renames", *_FIXED, base, head))

    def show(self, revision: str, path: str) -> str:
        """コミットの時点のファイルの中身。無ければ、空の文字列。"""
        return self._git("show", f"{revision}:{path}").stdout

    def files(self, head: str) -> list[str]:
        """コミットの時点のファイルの一覧。"""
        listed = self._read("ls-tree", "-r", "--name-only", "-z", head)
        return [path for path in listed.split("\0") if path]


def _lines(hunk: re.Match[str]) -> range:
    """塊の見出しから、足した側の行の範囲(行数が書かれていなければ 1 行)。"""
    start = int(hunk[1])
    return range(start, start + int(hunk[2])) if hunk[2] else range(start, start + 1)


def _new_name(section: str) -> str:
    """差分のファイルの部分から、新しい側のファイルの名前(消えたファイルは空)。"""
    name = _NEW_FILE.search(section)
    if name is None:
        # 引用符や制御文字を含む名前は、git が別の書き方にする。黙って落とさない
        raise GitError("差分の中に、名前を読み込めないファイルがあります。")
    return name[1] or ""


def _cut(hunk: re.Match[str]) -> Cut:
    """消した行のある塊から、消した所のすぐ前の行と、消した行の字下げの深さ。

    見出しの新しい側の行の番号は、足した行があればその始まり、無ければ(行数 0)すぐ前の行。
    """
    start = int(hunk[1])
    rows = [row[1:] for row in hunk[3].split("\n")]
    return {
        "after": start if hunk[2] == "0" else start - 1,
        "indent": next((depth(row) for row in rows if row.strip()), 0),
    }


def depth(row: str) -> int:
    """行の字下げの深さ(頭の空白の文字の数)。"""
    return len(row) - len(row.lstrip())
