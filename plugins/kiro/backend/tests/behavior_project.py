"""既存の動きの検査(kiro-behavior)のテストの手助け: 一時のプロジェクトに、スペックの書類を書く。"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from fnmatch import fnmatch
from html import escape
from pathlib import Path

import pytest
from kiro_spec import behavior_check, files, qa_yaml
from kiro_spec.baseline import Unreadable
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    render_baseline_json,
    render_requirements,
)

SPEC = "demo"
WORDS = "ロールという考え方を無くして"
BRIEF = f"# Brief\n\n## 利用者の言葉\n\n- 依頼: 「{WORDS}」\n\n## Scope\n\n- 通知も無くす\n"


class Project:
    """一時のプロジェクト。inside を渡すと、リポジトリの下のフォルダに置く。"""

    def __init__(self, top: Path, inside: str = "", git: FakeGit | None = None) -> None:
        self.root = top / inside
        self.git = git or FakeGit(top)
        files.make_dir(self.root)
        if git is None:  # 本物のファイルのときは、試験がカレントディレクトリを移す
            files.FILES.chdir(self.root)

    def begin(self, sources: Mapping[str, str | bytes], *executables: str) -> str:
        """始める前のソースをコミットし、要件を承認したスペックを、その次にコミットする。"""
        for path, text in sources.items():
            self.write(path, text)
        for path in executables:
            files.chmod(self.root / path, 0o755)
        start = self.git.commit("始める前")
        self.approve(requirements(), baseline_start=start)
        return start

    def restart(self) -> str:
        """今のファイルを、始める前のソースとして、初めからやり直す。"""
        self.git.forget()
        start = self.git.commit("始める前")
        self.approve(requirements(), baseline_start=start)
        return start

    def approve(self, text: str, **changes: object) -> str:
        """要件を承認したことを、コミットする。"""
        approvals = {"requirements": {"generated": True, "approved": True}}
        self.spec(text, approvals=approvals, **changes)
        return self.git.commit(f"docs({SPEC}): 要件を承認する")

    def change(self, subject: str, changes: Mapping[str, str | bytes | None], *modes: str) -> str:
        """ファイルを書き換えて(None なら消して)コミットする。modes は実行の権限を外す物。"""
        for path, text in changes.items():
            self.remove(path) if text is None else self.write(path, text)
        for path in modes:
            files.chmod(self.root / path, 0o644)
        return self.git.commit(subject)

    def elsewhere(
        self, subject: str, changes: Mapping[str, str | bytes | None], *modes: str, base: str = ""
    ) -> str:
        """base(無ければ始める前)から枝分かれした所で、ほかの人が変更をコミットする。"""
        back = self.git.head
        self.git.checkout(base or self.git.first)
        made = self.change(subject, changes, *modes)
        self.git.checkout(back)
        return made

    def merge(self, other: str, changes: Mapping[str, str | bytes | None] | None = None) -> str:
        """枝分かれした所から後の other の変更を取り込む。changes は、マージの中で直した物。"""
        head = self.git.head
        self.git.take(other)
        for path, text in (changes or {}).items():
            self.remove(path) if text is None else self.write(path, text)
        return self.git.commit("Merge branch 'main'", head, other)

    def write(self, rel: str, text: str | bytes) -> None:
        path = self.root / rel
        files.make_dir(path.parent)
        files.write_atomic(path, text.encode() if isinstance(text, str) else text)

    def remove(self, rel: str) -> None:
        files.remove(self.root / rel)

    def spec(self, requirements: str, *, name: str = SPEC, **changes: object) -> None:
        """検査の対象のスペック。"""
        data = {"feature_name": name, "behavior_check": True, **changes}
        self.write(f".kiro/specs/{name}/spec.json", json.dumps(data, ensure_ascii=False))
        self.write(f".kiro/specs/{name}/requirements.md", requirements)

    def brief(self, text: str = BRIEF) -> None:
        self.write(f".kiro/specs/{SPEC}/brief.md", text)

    def accounts(self, *lines: str, sources: Sequence[str] = ()) -> None:
        """無くなった物の行き先の記録。"""
        text = ["## Sources", *(f"- {line}" for line in sources), ""]
        text += ["## Accounts", *(f"- {line}" for line in lines), ""]
        self.write(f".kiro/specs/{SPEC}/behavior.md", "\n".join(text))

    def baseline(
        self, feature: str, entries: dict[int, Sequence[str]], specs: Sequence[str] = ("first",)
    ) -> None:
        """現行仕様の書類。entries は、番号ごとの条件の文。specs は、取り込んだスペック。"""
        document = FeatureBaseline(
            feature=feature,
            revision=len(specs),
            next_id=max(entries) + 1,
            entries=tuple(Entry(n, criteria("一覧の題", lines)) for n, lines in entries.items()),
            changes=tuple(
                ChangeRecord(n, spec, (), (), (), ()) for n, spec in enumerate(specs, start=1)
            ),
        )
        folder = f".kiro/baseline/{feature}"
        self.write(f"{folder}/requirements.md", render_requirements(document))
        self.write(f"{folder}/baseline.json", render_baseline_json(document))

    def question(
        self, number: int, *, interview: str = SPEC, status: str = "確定", answer: str = "消す"
    ) -> None:
        """QA の記録の質問 1 つ。"""
        folder = f".kiro/specs/{interview}/qa"
        self.write(
            f"{folder}/Q-{number:02d}.yaml",
            qa_yaml.dump(
                {
                    "id": f"Q-{number:02d}",
                    "interview": interview,
                    "title": "消すか",
                    "status": status,
                    "select": "1 つだけ",
                    "background": "決めたいこと。",
                    "question": "消しますか。",
                    "why": "変わるため。",
                    "choices": [
                        {"id": "A", "recommended": False, "text": "消す"},
                        {"id": "B", "recommended": True, "text": "残す"},
                    ],
                    "recommendation": "B。",
                    "answer": {"selected": [], "text": answer},
                    "conclusion": "決まったこと。" if status == "確定" else "",
                    "history": [],
                    "version": 1,
                }
            ),
        )


def criteria(title: str, lines: Sequence[str]) -> str:
    """要件 1 つの本文。"""
    numbered = [f"{n}. {line}" for n, line in enumerate(lines, start=1)]
    return "\n".join([title, "**Objective:** 目的。", "", "#### Acceptance Criteria", *numbered])


def marked(*blocks: tuple[str, Sequence[str]], drop: Sequence[str] = ()) -> str:
    """要件の並び。blocks は (現行仕様の印, 条件の文)、drop は `## Baseline Removals` の行。"""
    parts: list[str] = []
    for number, (mark, lines) in enumerate(blocks, start=1):
        title = f"### Requirement {number}: 要件の題\n_Baseline: {mark}_"
        parts += [criteria(title, lines), ""]
    if drop:
        parts += ["## Baseline Removals", *(f"- {line}" for line in drop), ""]
    return "\n".join(parts)


def requirements(
    *, removals: Sequence[str] | None = ("なし",), project: str = "困っている。", body: str = ""
) -> str:
    """要件の書類。removals は `## Behavior Removals` の節の行(None なら節が無い)。"""
    lines = ["# Requirements Document", "", "## Project Description (Input)", project, ""]
    lines += ["## Requirements", "", body]
    if removals is not None:
        lines += ["## Behavior Removals", *(f"- {line}" for line in removals), ""]
    return "\n".join(lines)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = behavior_check.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


# --- git の代わり -----------------------------------------------------------------------------

Tree = dict[str, tuple[str, bytes]]  # 場所(リポジトリの一番上から) → (種類と権限, 中身)
NO_BLOB = "0" * 40
NO_MODE = "000000"


def squeezed(line: str) -> str:
    return "".join(line.split())


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _quoted(path: str) -> str:
    """git が差分の文に書く場所。引用符・逆斜線・制御文字のある物は、引用符で囲む。"""
    names = {'"': '\\"', "\\": "\\\\", "\t": "\\t", "\n": "\\n", "\x1b": "\\033"}
    text = "".join(names.get(one, one) for one in path)
    return path if text == path else f'"{text}"'


def lines_of(data: bytes) -> list[str]:
    text = data.decode("utf-8", "surrogateescape")
    return text.removesuffix("\n").split("\n") if text else []


@dataclass(frozen=True)
class FakeCommit:
    parents: tuple[str, ...]
    subject: str
    tree: Tree


class FakeGit:
    """覚えたコミットの中身から答える git の代わり。検査が使う呼び出し方だけに答える。

    本物の git が同じ形で答えることは、test_kiro_boundary_behavior.py が確かめる。
    """

    def __init__(self, top: Path) -> None:
        self.top = top
        self.commits: dict[str, FakeCommit] = {}
        self.first = ""
        self.head = ""
        self.merge_head = ""
        self.staged: Tree = {}  # `git add` しただけのファイル
        self.refs: dict[str, str] = {}  # 今のブランチのほかの、ブランチ・タグなどの指すコミット
        self.links: set[str] = set()  # サブモジュールの場所。ファイルの中身を、差分に出る文とする
        self.calls: list[tuple[str, ...]] = []
        self.worktrees = [top]
        self.copies: dict[Path, Tree] = {}  # 複製のフォルダの、git が置いたファイル

    def __call__(self, root: Path, args: Sequence[str], data: bytes, timeout: float):
        self.calls.append(tuple(args))
        options, rest = list(args), []
        while options[:1] == ["-c"] or options[0].startswith("-"):
            del options[: 2 if options[0] == "-c" else 1]
        if root.is_relative_to(self.top) and not files.is_dir(root):
            raise Unreadable(behavior_check.NO_GIT.format(reason=f"No such file: {root}"))
        if not root.is_relative_to(self.top) and root not in self.copies:
            return self._done(args, 128, "", "fatal: not a git repository")
        if "--" in options:
            at = options.index("--")
            options, rest = options[:at], options[at + 1 :]
        assert not data or options[0] == "cat-file", args  # ほかの呼び出しに、渡す中身は無い
        answer = getattr(self, "_" + options[0].replace("-", "_"))
        found = answer(options[1:], rest, root, data)
        if found is None:
            return self._done(args, 128, "", f"fatal: {options[0]}: 知らないコミットです")
        return self._done(args, 0, found, "")

    @staticmethod
    def _done(args: Sequence[str], code: int, out: str, err: str):
        raw = out.encode("utf-8", "surrogateescape")
        return subprocess.CompletedProcess(["git", *args], code, raw, err.encode())

    # コミットの作り方

    def forget(self) -> None:
        """コミットの無いリポジトリに戻す。"""
        self.commits.clear()
        self.staged = {}
        self.first = self.head = ""
        self.refs = {}

    def point(self, ref: str, sha: str) -> None:
        """`refs/heads/…` などの名前を、コミットに付ける。"""
        self.refs[ref] = sha

    def tree(self) -> Tree:
        """今のファイルの写し。`.gitignore` にあるファイルは除く。"""
        found: Tree = {}
        ignored: list[str] = []
        for path in sorted(files.walk(self.top)):
            if files.is_file(path) and ".git" not in path.parts:
                mode = "100755" if files.stat(path).mode & 0o100 else "100644"
                name = path.relative_to(self.top).as_posix()
                mode = "160000" if name in self.links else mode
                found[name] = (mode, files.read_bytes(path))
                ignored += files.read_text(path).split() if path.name == ".gitignore" else []
        return {
            path: version
            for path, version in found.items()
            if not any(fnmatch(Path(path).name, pattern) for pattern in ignored)
        }

    def commit(self, subject: str, *parents: str) -> str:
        """今のファイルを、新しいコミットとして覚える。parents を渡すと、その親の子にする。"""
        above = parents or ((self.head,) if self.head else ())
        self.head = self._new_id(above, subject)
        self.first = self.first or self.head
        self.staged = {}
        self.commits[self.head] = FakeCommit(above, subject, self.tree())
        return self.head

    def _new_id(self, parents: Sequence[str], subject: str) -> str:
        return f"{len(self.commits) + 1:07x}".ljust(40, "a")

    def stage(self) -> None:
        """今のファイルを、コミットせずに `git add` する。"""
        self.staged = self.tree()

    def checkout(self, sha: str) -> None:
        for path in self.tree():
            files.remove(self.top / path)
        for path, (mode, data) in self.commits[sha].tree.items():
            files.make_dir((self.top / path).parent)
            files.write_atomic(self.top / path, data)
            files.chmod(self.top / path, 0o755 if mode == "100755" else 0o644)
        self.head = sha

    def take(self, other: str) -> None:
        """今のファイルに、枝分かれした所から other までの変更を加える。"""
        common = set(self.ancestors(self.head))
        base = next(sha for sha in self.ancestors(other) if sha in common)
        old, new = self.commits[base].tree, self.commits[other].tree
        for path in old.keys() | new.keys():
            if old.get(path) == new.get(path):
                continue
            if path not in new:
                if files.is_file(self.top / path):
                    files.remove(self.top / path)
                continue
            files.make_dir((self.top / path).parent)
            files.write_atomic(self.top / path, new[path][1])
            files.chmod(self.top / path, 0o755 if new[path][0] == "100755" else 0o644)

    def _worktree(self, options: list[str], rest, root, data) -> str:
        assert options == ["list", "--porcelain", "-z"], options
        return "".join(
            f"worktree {top}\0HEAD {self.head}\0branch refs/heads/main\0\0"
            for top in self.worktrees
        )

    # 複製

    def _clone(self, options: list[str], rest, root: Path, data) -> str:
        assert options[:-2] == ["-q", "--shared", "--no-checkout"], options
        assert options[-2] == str(self.top), options
        self.copies[Path(options[-1])] = {}
        return ""

    def _reset(self, options: list[str], rest, root: Path, data) -> str:
        assert options[:-1] == ["-q", "--hard"], options
        self._place(root, self.commits[options[-1]].tree)
        return ""

    def _checkout(self, options: list[str], rest: list[str], root: Path, data) -> str:
        assert options[:-1] == ["-q"], options
        old = self.commits[options[-1]].tree
        self._place(root, self.copies[root] | {path: old[path] for path in rest})
        return ""

    def _place(self, root: Path, tree: Tree) -> None:
        """複製のファイルを tree のとおりにする。前に置いた物で、tree に無い物は消す。"""
        for path in self.copies[root].keys() - tree.keys():
            files.remove(root / path, missing_ok=True)
        for path, (mode, data) in tree.items():
            files.make_dir((root / path).parent)
            files.write_atomic(root / path, data)
            files.chmod(root / path, 0o755 if mode == "100755" else 0o644)
        self.copies[root] = dict(tree)

    # コミットのたどり方

    def _resolve(self, name: str) -> str | None:
        name = {"HEAD": self.head, "MERGE_HEAD": self.merge_head}.get(name, name)
        found = [sha for sha in self.commits if name and sha.startswith(name)]
        return found[0] if len(found) == 1 else None

    def ancestors(self, sha: str) -> list[str]:
        """自分を含む祖先。子が親より前に並ぶ。"""
        order: list[str] = []

        def visit(one: str) -> None:
            if one not in order:
                for parent in self.commits[one].parents:
                    visit(parent)
                order.append(one)

        visit(sha)
        return order[::-1]

    def _range(self, name: str) -> list[str]:
        """`A..B` か `B` のコミット。ブランチとタグの全部なら、そこからたどれるコミット。"""
        if name == "--branches --remotes --tags":
            named = ("refs/heads/", "refs/remotes/", "refs/tags/")
            tips = [self.head, *(sha for ref, sha in self.refs.items() if ref.startswith(named))]
            return [*dict.fromkeys(one for tip in tips if tip for one in self.ancestors(tip))]
        start, _, end = name.rpartition("..")
        old = set(self.ancestors(self._resolve(start) or "")) if start else set()
        return [sha for sha in self.ancestors(self._resolve(end) or "") if sha not in old]

    # 呼び出し方ごとの答え

    def _rev_parse(self, options: list[str], rest, root: Path, data) -> str | None:
        if options == ["--show-toplevel", "--show-prefix"]:
            inside = root.relative_to(self.top).as_posix()
            return f"{self.top}\n{'' if inside == '.' else inside + '/'}\n"
        assert options[:2] == ["--verify", "--quiet"], options
        found = self._resolve(options[2].removesuffix("^{commit}"))
        return found + "\n" if found else None

    def _status(self, options: list[str], rest: list[str], root, data) -> str:
        assert options == ["--porcelain=v1", "-z", "--no-renames", "--untracked-files=all"]
        now, before = self.tree(), self.commits[self.head].tree
        lines = []
        for path in sorted(now.keys() | before.keys()):
            if now.get(path) == before.get(path) or not path.startswith(tuple(rest) or ""):
                continue
            lines.append(
                f"{'??' if path not in before else ' D' if path not in now else ' M'} {path}\0"
            )
        return "".join(sorted(lines, key=lambda line: line.startswith("??")))

    def _ls_tree(self, options: list[str], rest: list[str], root, data) -> str:
        assert options[:2] == ["-r", "-z"], options
        tree = self.commits[self._resolve(options[2]) or ""].tree
        return "".join(
            f"{mode} blob {blob_id(body)}\t{path}\0"
            for path, (mode, body) in tree.items()
            if path.startswith(tuple(rest) or "")
        )

    def _ls_files(self, options: list[str], rest: list[str], root, data) -> str:
        assert (options, rest) == (["--stage", "-z"], []), options
        tree = self.staged or (self.commits[self.head].tree if self.head else {})
        return "".join(f"{mode} {blob_id(body)} 0\t{path}\0" for path, (mode, body) in tree.items())

    def _cat_file(self, options: list[str], rest, root, data: bytes) -> str:
        assert options == ["--batch"], options
        trees = [commit.tree.values() for commit in self.commits.values()]
        trees.append(self.staged.values())
        blobs = {blob_id(b): b for tree in trees for mode, b in tree if mode != "160000"}
        out = []
        for name in data.decode("utf-8", "surrogateescape").splitlines():
            commit, _, path = name.partition(":")
            if path:
                tree = self.commits[self._resolve(commit) or ""].tree
                name = blob_id(tree[path][1]) if path in tree else name
            if name in blobs:
                body = blobs[name].decode("utf-8", "surrogateescape")
                out.append(f"{name} blob {len(blobs[name])}\n{body}\n")
            else:
                out.append(f"{name} missing\n")
        return "".join(out)

    def _log(self, options: list[str], rest: list[str], root, data) -> str:
        fixed = ["-c", "--raw", "-z", "--no-renames", "--no-abbrev", "--topo-order"]
        fixed += ["--full-history", "--format=%x01%H%x02%P%x02%s"]
        assert options[: len(fixed)] == fixed, options
        out = []
        for sha in self._range(" ".join(options[len(fixed) :])):
            commit = self.commits[sha]
            parents = [self.commits[parent].tree for parent in commit.parents] or [{}]
            changed = self._changed(parents, commit.tree, rest)
            if rest and not changed:
                continue
            head = f"\x01{sha}\x02{' '.join(commit.parents)}\x02{commit.subject}\0"
            out.append(head + ("\0" if len(parents) > 1 else "\n" * bool(changed)) + changed)
        return "".join(out)

    @staticmethod
    def _changed(befores: list[Tree], now: Tree, rest: Sequence[str]) -> str:
        """どの親とも違うファイルの、`--raw -z` の並び。"""
        out = []
        for path in sorted({p for tree in [*befores, now] for p in tree}):
            olds, new = [tree.get(path) for tree in befores], now.get(path)
            if new in olds or not path.startswith(tuple(rest) or ""):
                continue
            ends = [*olds, new]
            modes = " ".join(one[0] if one else NO_MODE for one in ends)
            blobs = " ".join(blob_id(one[1]) if one else NO_BLOB for one in ends)
            marks = "".join("A" if not old else "D" if not new else "M" for old in olds)
            out.append(f"{':' * len(olds)}{modes} {blobs} {marks}\0{path}\0")
        return "".join(out)

    def _diff(self, options: list[str], rest: list[str], root, data) -> str:
        spaces = "-w" in options
        fixed = ["--raw", "-z", "--patch", "-U0", "--no-renames", "--no-abbrev", "--no-ext-diff"]
        fixed += ["--no-textconv", "--no-color", "--diff-algorithm=myers"]
        fixed += ["--src-prefix=a/", "--dst-prefix=b/", "--inter-hunk-context=0"]
        assert [o for o in options[:-2] if o != "-w"] == fixed, options
        old, new = (self.commits[self._resolve(name) or ""].tree for name in options[-2:])
        raw = self._changed([old], new, rest)
        patch = "".join(
            self._patch(path, old.get(path), new.get(path), spaces)
            for path in sorted(old.keys() | new.keys())
            if old.get(path) != new.get(path) and path.startswith(tuple(rest) or "")
        )
        return f"{raw}\0{patch}" if raw else ""

    @staticmethod
    def _patch(path: str, old, new, spaces: bool) -> str:
        before, after = (one[1] if one else b"" for one in (old, new))
        head = f"diff --git {_quoted(f'a/{path}')} {_quoted(f'b/{path}')}\n"
        if old and new and old[0] != new[0]:
            head += f"old mode {old[0]}\nnew mode {new[0]}\n"
        elif not old or not new:
            head += f"new file mode {new[0]}\n" if new else f"deleted file mode {old[0]}\n"
        if b"\0" in before[:8000] + after[:8000]:  # git は、中身の初めの方だけを見る
            return f"{head}Binary files {_quoted(f'a/{path}')} and {_quoted(f'b/{path}')} differ\n"
        a, b = lines_of(before), lines_of(after)
        key = squeezed if spaces else str
        matcher = SequenceMatcher(None, [*map(key, a)], [*map(key, b)], autojunk=False)
        hunks = [op for op in matcher.get_opcodes() if op[0] != "equal"]
        if not hunks:
            return head if not old or not new or old[0] != new[0] else ""
        a_name, b_name = (
            _quoted(f"{side}/{path}") + ("\t" if " " in path else "") for side in "ab"
        )
        out = [head, f"--- {a_name}\n" if old else "--- /dev/null\n"]
        out.append(f"+++ {b_name}\n" if new else "+++ /dev/null\n")
        for _, i1, i2, j1, j2 in hunks:
            sides = [(i1, i2 - i1), (j1, j2 - j1)]
            texts = [
                f"{at + (count > 0)}" + ("" if count == 1 else f",{count}") for at, count in sides
            ]
            out.append(f"@@ -{texts[0]} +{texts[1]} @@ \n")
            for mark, lines, first, last, data in (
                ("-", a, i1, i2, before),
                ("+", b, j1, j2, after),
            ):
                out += [f"{mark}{line}\n" for line in lines[first:last]]
                if first < last == len(lines) and not data.endswith(b"\n"):
                    out.append("\\ No newline at end of file\n")
        return "".join(out)

    def _blame(self, options: list[str], rest: list[str], root, data) -> str:
        assert options[:3] == ["--no-follow", "-w", "--line-porcelain"], options
        inside = set(self._range(options[-1]))
        out = []
        end = options[-1].rpartition("..")[2]
        for number, origin in enumerate(self._origins(self._resolve(end) or "", rest[0]), start=1):
            sha, line, text = origin
            boundary = "" if sha in inside else "boundary\n"
            out.append(
                f"{sha} {line} {number} 1\nauthor a\n{boundary}filename {rest[0]}\n\t{text}\n"
            )
        return "".join(out)

    def _origins(self, sha: str, path: str) -> list[tuple[str, int, str]]:
        """行ごとの、足したコミットとその時の行の番号。"""
        commit = self.commits[sha]
        texts = lines_of(commit.tree[path][1])
        found: list[tuple[str, int, str]] = [(sha, n, t) for n, t in enumerate(texts, start=1)]
        for parent in commit.parents:
            if path not in self.commits[parent].tree:
                continue
            old = self._origins(parent, path)
            keys = [squeezed(text) for _, _, text in old]
            matcher = SequenceMatcher(None, keys, [*map(squeezed, texts)], autojunk=False)
            for i, j, size in matcher.get_matching_blocks():
                for at in range(size):
                    if found[j + at][0] == sha:
                        found[j + at] = (*old[i + at][:2], texts[j + at])
        return found


# --- プロジェクトのテストのコマンドの代わり ---------------------------------------------------


@dataclass(frozen=True)
class Ran:
    """コマンドの 1 回の起動。"""

    command: tuple[str, ...]
    cwd: Path
    env: Mapping[str, str]
    timeout: float


class FakeTests:
    """プロジェクトのテストのコマンドの代わり。pytest と vitest が本当に書く形の XML を書く。

    テストのファイルに書いた、次の呼び出しだけを読む。場所は、走らせたフォルダからの物。
    `has(場所, 文)`: ファイルに文が無ければ、そのテストは落ちる。
    `only_if(場所, 文)`: 無ければ、そのテストを飛ばす。
    `runs(場所)`: 実行の権限が無ければ、そのテストは落ちる。
    `breaks()`: そのテストは、準備の途中で壊れる。
    `needs(場所, 文)`: 無ければ、そのファイルを読み込めない(`conftest.py` なら XML も書かない)。
    準備のコマンド `install <場所>` は、ファイルの中身が `broken` なら失敗する。
    """

    def __init__(self) -> None:
        self.calls: list[Ran] = []

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: float
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(Ran(tuple(command), cwd, dict(env), timeout))
        assert files.is_dir(Path(env["HOME"]))
        code, out = getattr(self, "_" + command[0])(list(command[1:]), cwd)
        return subprocess.CompletedProcess(command, code, out.encode(errors="surrogateescape"))

    def files(self) -> list[list[str]]:
        """テストを走らせた回ごとの、テストのファイル。"""
        runs = [ran.command for ran in self.calls if ran.command[0] in ("pytest", "vitest")]
        return [[arg for arg in run[1:] if "." in arg and arg[0] != "-"] for run in runs]

    def _missing(self, args, cwd):
        raise FileNotFoundError(2, "No such file or directory", "missing")

    def _slow(self, args, cwd):
        raise subprocess.TimeoutExpired("slow", 1)

    def _terse(self, args: list[str], cwd: Path) -> tuple[int, str]:
        """落ちた理由を message に書かず、ほかの理由は、どこにも書かない pytest。"""
        done = self._pytest(args, cwd)
        [report] = [Path(arg.partition("=")[2]) for arg in args if arg.startswith("--junitxml=")]
        text = re.sub("<error [^>]*>[^<]*", "<error>", files.read_text(report))
        text = re.sub('<failure message="[^"]*"', "<failure", text)
        files.write_text_atomic(report, text)
        return done

    def _install(self, args: list[str], cwd: Path) -> tuple[int, str]:
        broken = files.read_text(cwd / args[0]).strip() == "broken"
        return int(broken), "入れられません\udcff" if broken else ""

    def _pytest(self, args: list[str], cwd: Path) -> tuple[int, str]:
        options = [arg for arg in args if arg.startswith("-")]
        [report] = [arg.partition("=")[2] for arg in options if arg.startswith("--junitxml=")]
        inside = cwd.parent if "--rootdir=.." in options else cwd
        paths = [arg for arg in args if arg not in options]
        if any(self._unmet(cwd, path) for path in self._helpers(cwd, paths)):
            return 4, "ImportError while loading conftest\nE   ImportError: 古い補助"
        cases = [case for path in paths for case in self._python(cwd, path, inside)]
        head = '<?xml version="1.0" encoding="utf-8"?><testsuites name="pytest tests">'
        text = f'{head}<testsuite name="pytest">{"".join(cases)}</testsuite></testsuites>'
        files.write_text_atomic(Path(report), text)
        return 1, "1 failed"

    @staticmethod
    def _helpers(cwd: Path, paths: Sequence[str]) -> list[str]:
        """テストのファイルと同じフォルダの `conftest.py`。"""
        places = {f"{path.rpartition('/')[0]}/conftest.py" for path in paths}
        return [place for place in places if files.is_file(cwd / place)]

    @staticmethod
    def _met(cwd: Path, name: str, text: str) -> bool:
        """テストの中の、name の呼び出しの 1 つずつが成り立つか。"""
        pairs = re.findall(rf"\b{name}\(['\"](.+?)['\"], ['\"](.+?)['\"]\)", text)
        return all(
            files.is_file(cwd / place) and wanted in files.read_text(cwd / place)
            for place, wanted in pairs
        )

    def _unmet(self, cwd: Path, path: str) -> bool:
        return not self._met(cwd, "needs", files.read_text(cwd / path))

    def _python(self, cwd: Path, path: str, inside: Path) -> list[str]:
        place = files.resolve(cwd / path)
        out = not place.is_relative_to(inside)
        module = "" if out else ".".join(place.relative_to(inside).with_suffix("").parts)
        text = files.read_text(place)
        if self._unmet(cwd, path):
            return [
                f'<testcase classname="" name="{module}" time="0.000">'
                '<error message="collection failure">ImportError while importing test module '
                f"'{place}'.\nTraceback:\nE   ModuleNotFoundError: No module named 'gone'"
                "</error></testcase>"
            ]
        cases = []
        for owner, node in self._functions(ast.parse(text)):
            name = escape(f"{module}.{owner}" if owner else module, True)
            marks = [mark for mark in node.decorator_list if "parametrize" in ast.unparse(mark)]
            values = marks[0].args[1].elts if marks else []
            names = [f"{node.name}[{ast.unparse(one)}]" for one in values] or [node.name]
            body = ast.get_source_segment(text, node) or ""
            skipped = not self._met(cwd, "only_if", body)
            modes = [files.stat(cwd / one).mode for one in re.findall(r"runs\('(.+?)'\)", body)]
            failed = not self._met(cwd, "has", body) or not all(mode & 0o100 for mode in modes)
            inner = (
                '<error message="failed on setup">E  壊れた</error>'
                if "breaks()" in body
                else '<skipped type="pytest.skip" message="ない">place:1: ない</skipped>'
                if skipped
                else '<failure message="AssertionError: 文が無い&#10;assert False">E  文</failure>'
                if failed
                else ""
            )
            for at, one in enumerate(
                names
            ):  # 引数で分かれた物は、初めの 1 つだけが落ちるか、飛ばされる
                result = "" if at else inner
                cases.append(
                    f'<testcase classname="{name}" name="{one}" time="0.000">{result}</testcase>'
                )
        return cases

    @staticmethod
    def _functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef]]:
        found = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                found += [(node.name, one) for one in node.body if isinstance(one, ast.FunctionDef)]
            elif isinstance(node, ast.FunctionDef):
                found.append(("", node))
        return [(owner, node) for owner, node in found if node.name.startswith("test_")]

    def _vitest(self, args: list[str], cwd: Path) -> tuple[int, str]:
        [report] = [arg.partition("=")[2] for arg in args if arg.startswith("--outputFile=")]
        suites = [self._script(cwd, path) for path in args[1:] if path[0] != "-"]
        text = "".join(f'    <testsuite name="t">\n{suite}    </testsuite>\n' for suite in suites)
        head = '<?xml version="1.0" encoding="UTF-8" ?>\n<testsuites name="vitest tests">\n'
        files.write_text_atomic(Path(report), f"{head}{text}</testsuites>")
        return 1, ""

    def _node(self, args: list[str], cwd: Path) -> tuple[int, str]:
        """`node --test`。結果のどのテストにも、場所として `test` と書く。"""
        done = self._vitest(args, cwd)
        [report] = [Path(arg.partition("=")[2]) for arg in args if arg.startswith("--outputFile=")]
        text = re.sub('classname="[^"]*"', 'classname="test"', files.read_text(report))
        files.write_text_atomic(report, text)
        return done

    def _script(self, cwd: Path, path: str) -> str:
        """1 行に 1 つずつ書かれた `it`。`describe` は、行の初めの `})` で終わる。"""
        failure = '            <failure message="{0}&#10;続き" type="Error">\n{0}\n</failure>\n'
        if self._unmet(cwd, path):
            return self._case(path, path, failure.format("Cannot find module"))
        group, cases = "", []
        for line in files.read_text(cwd / path).split("\n"):
            if found := re.match(r"describe\('(.+?)'", line):
                group = f"{found[1]} > "
            elif line.startswith("})"):
                group = ""
            elif found := re.search(r"\bit(?:\.each\(\[(.+?)\]\))?\('(.+?)'", line):
                for value in (found[1] or "-").split(", "):
                    failed = not self._met(cwd, "has", line)
                    name = f"{group}{found[2].replace('%i', value)}"
                    cases.append(
                        self._case(path, name, failure.format("expected 1") if failed else "")
                    )
        return "".join(cases)

    @staticmethod
    def _case(path: str, name: str, inner: str) -> str:
        names = f'classname="{path}" name="{escape(name, True)}"'
        return f'        <testcase {names} time="0">\n{inner}        </testcase>\n'
