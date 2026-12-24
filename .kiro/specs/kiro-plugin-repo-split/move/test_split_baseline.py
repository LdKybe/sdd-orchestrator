"""split_baseline.py のテスト。小さな 2 つのフォルダを一時フォルダに作り、本物のファイルで確かめる。

PYTHONPATH=<kiro の backend/> uv run --no-project python -m unittest discover -s <このフォルダ>
"""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

import kiro_spec
import split_baseline
from kiro_spec.baseline_doc import (
    ChangeRecord,
    Entry,
    FeatureBaseline,
    parse_baseline,
    render_baseline_json,
    render_requirements,
)

SPEC = "kiro-plugin-repo-split"
KIRO_BASELINE = Path(kiro_spec.__file__).resolve().parents[2] / "bin" / "kiro-baseline"
# 取り込みのとき(反映の前)の、機能ごとの要件の番号
IMPORTED = {
    "kiro-orchestration": [1, 2],
    "lean-model": [1, 2, 3, 4, 5, 6, 7, 8],
    "project-settings": [1],
    "spec-viewer": [1, 3],  # 欠番のある機能
    "spec-workflow": [1, 34, 35, 53],
}
# このスペックの反映で加わる要件
ADDED = {"kiro-orchestration": [3], "spec-viewer": [4], "spec-workflow": [54]}


def body(feature: str, number: int, text: str = "本文") -> str:
    return f"{feature} の {number}\n_From: old 要件 {number}_\n\n1. {text}\n\n| 表 | の行 |"


def baseline(feature: str, entries: dict[int, str], specs: list[str]) -> FeatureBaseline:
    return FeatureBaseline(
        feature=feature,
        revision=len(specs),
        next_id=max(entries) + 1,
        entries=tuple(Entry(number, entries[number]) for number in sorted(entries)),
        changes=tuple(
            ChangeRecord(n, spec, (), (), (), ()) for n, spec in enumerate(specs, start=1)
        ),
    )


def place(root: Path, value: FeatureBaseline) -> None:
    folder = root / ".kiro" / "baseline" / value.feature
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "requirements.md").write_text(render_requirements(value))
    (folder / "baseline.json").write_text(render_baseline_json(value))
    (folder / "design.md").write_text(f"# {value.feature}\n")


def read(root: Path, feature: str) -> FeatureBaseline:
    folder = root / ".kiro" / "baseline" / feature
    return parse_baseline(
        feature,
        (folder / "requirements.md").read_text(),
        (folder / "baseline.json").read_text(),
    )


def entries(root: Path, feature: str) -> dict[int, str]:
    return {entry.id: entry.body for entry in read(root, feature).entries}


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class BoundarySplitTest(unittest.TestCase):
    """マーク boundary に当たるテスト: 本物のファイルと、本物の kiro-baseline を使う。"""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.web = Path(temporary.name) / "web"
        self.sdd = Path(temporary.name) / "sdd"
        # sdd は取り込みのときの写し、web はこのスペックを反映したあと
        for feature, numbers in IMPORTED.items():
            before = {n: body(feature, n) for n in numbers}
            place(self.sdd, baseline(feature, before, ["old"]))
            after = before | {n: body(feature, n) for n in ADDED.get(feature, [])}
            if feature in ("kiro-orchestration", "lean-model"):
                after[1] = body(feature, 1, "反映したあとの文")
            if feature == "lean-model":
                after = {n: after[n] for n in (1, 8)}
            specs = ["old"] if feature == "project-settings" else ["old", SPEC]
            place(self.web, baseline(feature, after, specs))
        tests = {n: body("project-tests", n) for n in (1, 2)}
        place(self.web, baseline("project-tests", tests, ["old"]))

    def run_main(self, *argv: object) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = split_baseline.main([str(a) for a in argv])
        return code, said.getvalue()

    def finish(self) -> tuple[int, str]:
        return self.run_main("finish", "--web", self.web, "--sdd", self.sdd)

    def remove(self) -> tuple[int, str]:
        return self.run_main("remove", "--web", self.web)

    def assert_check_passes(self, root: Path) -> None:
        done = subprocess.run([KIRO_BASELINE, "check"], cwd=root, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_finish_writes_every_moved_requirement_with_its_number_and_text(self):
        web = snapshot(self.web)
        code, said = self.finish()
        self.assertEqual(code, 0, said)
        moved = {feature: entries(self.sdd, feature) for feature in IMPORTED}
        expected = {
            feature: {n: body(feature, n) for n in (*numbers, *ADDED.get(feature, []))}
            for feature, numbers in IMPORTED.items()
        }
        for feature in ("kiro-orchestration", "lean-model"):
            expected[feature][1] = body(feature, 1, "反映したあとの文")
        # web に残す 3 つは入らない
        del expected["lean-model"][8], expected["spec-workflow"][34], expected["spec-workflow"][53]
        self.assertEqual(moved, expected)
        self.assertEqual(snapshot(self.web), web)
        self.assert_check_passes(self.sdd)

    def test_finish_adds_one_change_record_and_never_reuses_a_number(self):
        self.assertEqual(self.finish()[0], 0)
        lean = read(self.sdd, "lean-model")
        self.assertEqual([c.spec for c in lean.changes], ["old", SPEC, SPEC])
        self.assertEqual(
            (lean.changes[-1].added, lean.changes[-1].removed), ((2, 3, 4, 5, 6, 7), (8,))
        )
        self.assertEqual(lean.next_id, 9)
        workflow = read(self.sdd, "spec-workflow")
        self.assertEqual((workflow.changes[-1].removed, workflow.next_id), ((34, 53), 55))
        settings = read(self.sdd, "project-settings")
        self.assertEqual([c.spec for c in settings.changes], ["old", SPEC])

    def test_remove_leaves_only_the_kept_requirements(self):
        workflow = entries(self.web, "spec-workflow")
        before = entries(self.web, "project-tests")
        code, said = self.remove()
        self.assertEqual(code, 0, said)
        left = sorted(p.name for p in (self.web / ".kiro" / "baseline").iterdir())
        self.assertEqual(left, ["lean-model", "project-tests"])
        self.assertEqual(entries(self.web, "lean-model"), {8: body("lean-model", 8)})
        self.assertEqual(
            entries(self.web, "project-tests"), before | {3: workflow[34], 4: workflow[53]}
        )
        tests = read(self.web, "project-tests")
        self.assertEqual((tests.changes[-1].spec, tests.changes[-1].added), (SPEC, (3, 4)))
        self.assertEqual(tests.next_id, 5)
        self.assertEqual(read(self.web, "lean-model").changes[-1].removed, (1,))
        self.assert_check_passes(self.web)

    def test_a_missing_number_writes_nothing(self):
        def without(root: Path, feature: str, number: int) -> None:
            value = read(root, feature)
            left = {e.id: e.body for e in value.entries if e.id != number}
            place(root, baseline(feature, left, [c.spec for c in value.changes]))

        cases = [
            ("finish", self.sdd, "lean-model", 5),
            ("finish", self.web, "spec-workflow", 53),
            ("remove", self.web, "spec-workflow", 34),
            ("remove", self.web, "lean-model", 8),
        ]
        for command, root, feature, number in cases:
            with self.subTest(command=command, feature=feature, number=number):
                self.setUp()
                root = self.sdd if root.name == "sdd" else self.web
                without(root, feature, number)
                before = snapshot(self.web), snapshot(self.sdd)
                code, said = getattr(self, command)()
                self.assertEqual(code, 1)
                self.assertIn(f"R-{number}", said)
                self.assertIn(feature, said)
                self.assertEqual((snapshot(self.web), snapshot(self.sdd)), before)

    def test_a_web_folder_without_the_reflection_writes_nothing(self):
        value = read(self.web, "spec-viewer")
        place(self.web, baseline("spec-viewer", {e.id: e.body for e in value.entries}, ["old"]))
        before = snapshot(self.web), snapshot(self.sdd)
        for command in (self.finish, self.remove):
            code, said = command()
            self.assertEqual(code, 1)
            self.assertIn("反映されていません", said)
        self.assertEqual((snapshot(self.web), snapshot(self.sdd)), before)

    def test_remove_that_stopped_halfway_does_not_add_the_kept_requirements_again(self):
        folders = self.web / ".kiro" / "baseline"
        saved = {p: p.read_bytes() for p in folders.rglob("*") if p.is_file()}
        self.assertEqual(self.remove()[0], 0)
        # 要件を書き終え、フォルダを消し終わる前に止まった形にする
        for path, data in saved.items():
            if path.parent.name not in ("lean-model", "project-tests"):
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(data)
        before = snapshot(self.web)
        code, said = self.remove()
        self.assertEqual(code, 1)
        self.assertIn("project-tests", said)
        self.assertEqual(snapshot(self.web), before)

    def test_a_missing_or_broken_document_writes_nothing(self):
        (self.web / ".kiro/baseline/project-tests/baseline.json").write_text("{")
        (self.sdd / ".kiro/baseline/spec-viewer/requirements.md").unlink()
        before = snapshot(self.web), snapshot(self.sdd)
        for command, feature in ((self.finish, "spec-viewer"), (self.remove, "project-tests")):
            code, said = command()
            self.assertEqual(code, 1)
            self.assertIn(feature, said)
        self.assertEqual((snapshot(self.web), snapshot(self.sdd)), before)


if __name__ == "__main__":
    unittest.main()
