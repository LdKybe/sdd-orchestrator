"""利用者の操作を待つスペックの決まりの差分テスト。

Lean のモデル SpecAttention の操作を、決まりの関数 kiro_spec.attention に直に比べる(ファイルも時計も
通さない)。モデルの版と質問の番号は数なので、実装の文字列("r3"、"Q-03")に置き換えて渡す。

| モデルの操作 | 実装の呼び出し |
| --- | --- |
| waits(awaitingApproval・awaitingAnswer) | attention.waits |
| act の approve・revise を受けるか | attention.accepts |
| qa_list | attention.qa_list |
| notify(notifyApproval・notifyAnswer・remember) | attention.new_notices。覚えは attention.waits |
| settle | attention.settle |
| panel | attention.panel_order |

act の全体(受けるか断るかと、操作のあとの状態)は、画面と同じ ScreenService を通し、一時フォルダに
書いたスペックで比べる。エージェントがする resolve だけは、依頼と要件のファイルを直に書き換える。
counts(件数)と spec_list(スペックの一覧の並び)も、フォルダに書いたスペックを
ScreenService.counts と ScreenService.spec_rows に通して比べる。
作った入力が、モデルが返す結果の種類の全部に届いたことを数えて確かめる。乱数だけでは届かない回が
あるので、種類ごとに 1 つ以上の決まった入力を `example` で必ず通し、残りを乱数で作る。
Lean が無い・ビルドできない所では、飛ばさずに失敗する(tests.lean_oracle)。
"""

from __future__ import annotations

from collections import Counter
from itertools import count
from pathlib import Path
from typing import Any

from hypothesis import example, given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec import attention, files, screens
from kiro_spec.screens import FolderHost, ScreenService, SpecDetail
from screen_project import Folder, now, revision

from tests.lean_oracle import LeanOracle, session_oracle

lean = session_oracle("spec_attention", lean_dir=LEAN_DIR)

EXAMPLES = 300
quick = settings(max_examples=EXAMPLES, deadline=None)

numbers = st.lists(st.integers(1, 4), unique=True, max_size=3).map(sorted)
any_specs = st.fixed_dictionaries(
    {
        "name": st.sampled_from(["a", "b", "c", "d"]),
        "updated": st.integers(0, 2),
        "hasQa": st.booleans(),
        "written": st.booleans(),
        "rev": st.integers(0, 1),
        "approved": st.booleans(),
        "openRevision": st.booleans(),
        "unanswered": numbers,
        "archived": st.booleans(),
    }
)
# 承認待ちは 4 つの値がそろったときだけなので、そのままでは珍しい。承認待ちのスペックを混ぜる
WAITING = {"written": True, "approved": False, "openRevision": False, "archived": False}
model_specs = st.one_of(any_specs, any_specs.map(lambda spec: {**spec, **WAITING}))
model_seen = st.fixed_dictionaries({"approval": st.booleans(), "questions": numbers})


def a_spec(**given: Any) -> dict[str, Any]:
    """決まった入力のスペック。書かない値は、承認待ちで質問の無いスペックの物。"""
    rest = {"name": "a", "updated": 0, "hasQa": True, "rev": 0, "unanswered": []}
    return {**rest, **WAITING, **given}


SAME = (True, False)
# (版が同じか, 受けるか)
BY_REV = {(True, True), (True, False), (False, False)}


def question(number: int) -> str:
    return f"Q-{number:02d}"


def state_of(spec: dict[str, Any]) -> attention.SpecState:
    """モデルのスペックを、実装の状態の形にする。"""
    return {
        "name": spec["name"],
        "qa_updated": float(spec["updated"]),
        "has_qa": spec["hasQa"],
        "written": spec["written"],
        "rev": f"r{spec['rev']}",
        "approved": spec["approved"],
        "open_revision": spec["openRevision"],
        "unanswered": [question(n) for n in spec["unanswered"]],
        "archived": spec["archived"],
    }


def waits_of(seen: dict[str, Any]) -> attention.Waits:
    return {"approval": seen["approval"], "questions": [question(n) for n in seen["questions"]]}


def requirements(rev: int) -> str:
    return f"# 要件 {rev}\n"


def put_spec(folder: Folder, spec: dict[str, Any]) -> None:
    """モデルのスペックと同じ状態のスペックを、ファイルに書く。"""
    entry = {"generated": spec["written"], "approved": spec["approved"]}
    rest = {"generated": False, "approved": False}
    archived = {"archived_at": "2026-12-01T00:00:00+00:00"} if spec["archived"] else {}
    folder.spec(
        spec["name"],
        requirements(spec["rev"]),
        approvals={"requirements": entry, "design": rest, "tasks": rest},
        **archived,
    )
    # 対処の済んだ依頼は、いつも 1 つある
    folder.write(spec["name"], "revisions/RR-01.yaml", revision(1, "対処済"))
    if spec["openRevision"]:
        folder.write(spec["name"], "revisions/RR-02.yaml", revision(2))
    for number in spec["unanswered"]:
        folder.question(spec["name"], number)


def do_act(folder: Folder, service: ScreenService, name: str, act: str, read: str) -> None:
    """利用者かエージェントの操作。read は、利用者が読んだ(エージェントが直した)要件の本文。"""
    project = folder.root.name
    if act in ("archive", "unarchive"):
        service.set_archived(project, name, act == "archive")
        return
    if act == "resolve":
        folder.write(name, "requirements.md", read)
        folder.write(name, "revisions/RR-02.yaml", revision(2, "対処済"))
        return
    # 版は、その本文を読んだときに口が返す物
    text = folder.path(name, "requirements.md").read_text(encoding="utf-8")
    folder.write(name, "requirements.md", read)
    rev = service.spec_detail(project, name)["requirements_rev"]
    folder.write(name, "requirements.md", text)
    if act == "approve":
        service.approve(project, name, rev)
    else:
        service.request_revision(project, name, rev, "直す。")


def seen_state(detail: SpecDetail) -> dict[str, Any]:
    """読み直した詳細から分かる、スペックの状態。"""
    assert detail["approvals"] is not None
    return {
        "approved": detail["approvals"]["requirements"],
        "openRevision": detail["revision"] is not None,
        "archived": detail["archived_at"] is not None,
        "waits": detail["waits"],
    }


def model_state(spec: dict[str, Any], waits: dict[str, bool]) -> dict[str, Any]:
    questions = [] if spec["archived"] else spec["unanswered"]
    assert waits["answer"] is bool(questions)
    return {
        "approved": spec["approved"],
        "openRevision": spec["openRevision"],
        "archived": spec["archived"],
        "waits": waits_of({"approval": waits["approval"], "questions": questions}),
    }


def test_acts_through_the_screen_match_model(
    lean: LeanOracle, tmp_path: Path, fake_file_sync: object
) -> None:
    kinds: set[tuple[str, bool, bool]] = set()
    folders = count()
    acts = st.sampled_from(["approve", "revise", "resolve", "archive", "unarchive"])

    @quick
    @example(a_spec(), "approve", 0)
    @example(a_spec(approved=True), "approve", 0)
    @example(a_spec(), "approve", 1)
    @example(a_spec(), "revise", 0)
    @example(a_spec(approved=True), "revise", 0)
    @example(a_spec(), "revise", 1)
    @example(a_spec(), "resolve", 0)
    @example(a_spec(), "resolve", 1)
    @example(a_spec(), "archive", 0)
    @example(a_spec(), "archive", 1)
    @example(a_spec(archived=True), "unarchive", 0)
    @example(a_spec(archived=True), "unarchive", 1)
    @given(model_specs, acts, st.integers(0, 1))
    def run(spec: dict[str, Any], act: str, rev: int) -> None:
        if act == "resolve":  # 依頼が無ければ、エージェントが対処済にする物も無い
            spec = {**spec, "openRevision": True}
        name = spec["name"]
        folder = Folder(tmp_path / str(next(folders)))
        project = folder.root.name
        put_spec(folder, spec)
        service = ScreenService(FolderHost(folder.root), now)
        before = folder.files()
        expected = lean.call("act", spec=spec, act=act, rev=rev)["spec"]
        try:
            do_act(folder, service, name, act, requirements(rev))
        except screens.Refused:
            assert expected is None, (spec, act, rev)
            assert folder.files() == before
        else:
            assert expected is not None, (spec, act, rev)
            waits = lean.call("waits", spec=expected)
            after = seen_state(service.spec_detail(project, name))
            assert after == model_state(expected, waits), (spec, act, rev)
            text = folder.path(name, "requirements.md").read_text(encoding="utf-8")
            assert text == requirements(expected["rev"])
            # QA はどの操作でも変わらない
            assert {k: v for k, v in folder.files().items() if "/qa/" in k} == {
                k: v for k, v in before.items() if "/qa/" in k
            }
        kinds.add((act, rev == spec["rev"], expected is not None))

    run()
    # 承認と依頼は、版が同じで受ける・同じで断る・違って断る。ほかは断らない
    asked = {(act, *kind) for act in ("approve", "revise") for kind in BY_REV}
    always = {(act, same, True) for act in ("resolve", "archive", "unarchive") for same in SAME}
    assert kinds == asked | always


def test_waits_match_model(lean: LeanOracle) -> None:
    kinds: set[str] = set()

    @quick
    @example(a_spec(unanswered=[1]))
    @example(a_spec(archived=True))
    @given(model_specs)
    def run(spec: dict[str, Any]) -> None:
        expected = lean.call("waits", spec=spec)
        actual = attention.waits(state_of(spec))
        assert (actual["approval"], bool(actual["questions"])) == (
            expected["approval"],
            expected["answer"],
        ), spec
        if spec["archived"]:
            kinds.add("archived")
        kinds.add(f"approval {expected['approval']}")
        kinds.add(f"answer {expected['answer']}")

    run()
    assert kinds == {"archived", "approval True", "approval False", "answer True", "answer False"}


def service_of(root: Path) -> tuple[Folder, ScreenService, str]:
    """空の作業フォルダと、画面と同じ ScreenService と、プロジェクトの名前。"""
    folder = Folder(root)
    return folder, ScreenService(FolderHost(root), now), root.name


def test_counts_through_the_screen_match_model(
    lean: LeanOracle, tmp_path: Path, fake_file_sync: object
) -> None:
    # 場合ごとの、作った入力の数
    kinds: Counter[str] = Counter()
    folders = count()

    @quick
    @example([a_spec(approved=True)])
    @example([a_spec()])
    @example([a_spec(approved=True, unanswered=[1, 2])])
    @example([a_spec(), a_spec(name="b", approved=True, unanswered=[1, 2]), a_spec(name="c")])
    @example([a_spec(archived=True, unanswered=[1]), a_spec(name="b", unanswered=[1])])
    @given(st.lists(model_specs, max_size=4, unique_by=lambda s: s["name"]))
    def run(specs: list[dict[str, Any]]) -> None:
        folder, service, project = service_of(tmp_path / str(next(folders)))
        for spec in specs:
            put_spec(folder, spec)
        expected = lean.call("counts", specs=specs)
        assert service.counts(project) == {
            "specs": expected["approval"],
            "qa": expected["answer"],
        }, specs
        kinds[f"approval {expected['approval'] > 0}, answer {expected['answer'] > 0}"] += 1
        # アーカイブしていなければ、件数に入る物
        if any(s["archived"] and s["unanswered"] for s in specs):
            kinds["archived"] += 1

    run()
    cases = [f"approval {a}, answer {b}" for a in (True, False) for b in (True, False)]
    assert all(kinds[case] > 0 for case in [*cases, "archived"]), kinds


def put_row(folder: Folder, row: dict[str, Any]) -> None:
    """スペックを書き、全部のファイルを、その行の更新の時刻にする(一覧はいちばん新しい物を使う)。"""
    put_spec(folder, row["spec"])
    for path in files.walk(folder.path(row["spec"]["name"])):
        if files.is_file(path):
            files.set_mtime(path, (100 + row["changed"]) * 1_000_000_000)


def a_row(changed: int, **given: Any) -> dict[str, Any]:
    return {"spec": a_spec(**given), "changed": changed}


def waits_kind(lean: LeanOracle, spec: dict[str, Any]) -> tuple[bool, bool]:
    waits = lean.call("waits", spec=spec)
    return waits["approval"], waits["answer"]


def test_spec_rows_order_matches_model(
    lean: LeanOracle, tmp_path: Path, fake_file_sync: object
) -> None:
    # 場合ごとの、作った入力の数
    kinds: Counter[str] = Counter()
    folders = count()
    model_rows = st.fixed_dictionaries({"spec": model_specs, "changed": st.integers(0, 2)})

    @quick
    @example([a_row(0, name="b"), a_row(0)])
    @example([a_row(0, name="b", approved=True), a_row(0, approved=True)])
    @example([a_row(1, approved=True), a_row(0, name="b")])
    @example([a_row(0), a_row(1, name="b", approved=True, unanswered=[1])])
    @example([a_row(1), a_row(0, name="b", approved=True, unanswered=[1])])
    @given(st.lists(model_rows, max_size=4, unique_by=lambda row: row["spec"]["name"]))
    def run(rows: list[dict[str, Any]]) -> None:
        folder, service, project = service_of(tmp_path / str(next(folders)))
        for row in rows:
            put_row(folder, row)
        # 同じ時刻の物は、渡した順(名前の順)のまま残る
        given_rows = sorted(rows, key=lambda row: row["spec"]["name"])
        expected = lean.call("spec_list", rows=given_rows)["names"]
        assert [row["name"] for row in service.spec_rows(project)] == expected, rows
        waits = [waits_kind(lean, row["spec"]) for row in rows]
        groups = [(any(w), row["changed"]) for w, row in zip(waits, rows, strict=True)]
        if len(set(groups)) < len(groups):
            kinds["same time"] += 1
        if len({any(w) for w in waits}) == 2:
            kinds["waiting and settled"] += 1
        if {(True, False), (False, True)} <= set(waits):
            kinds["approval only and answer only"] += 1

    run()
    cases = ["same time", "waiting and settled", "approval only and answer only"]
    assert all(kinds[case] > 0 for case in cases), kinds


def test_accepts_matches_the_acts_the_model_takes(lean: LeanOracle) -> None:
    kinds: set[tuple[bool, bool]] = set()

    @quick
    @example(a_spec(), "approve", 0)
    @example(a_spec(approved=True), "approve", 0)
    @example(a_spec(), "approve", 1)
    @given(model_specs, st.sampled_from(["approve", "revise"]), st.integers(0, 1))
    def run(spec: dict[str, Any], act: str, rev: int) -> None:
        expected = lean.call("act", spec=spec, act=act, rev=rev)["spec"] is not None
        assert attention.accepts(state_of(spec), f"r{rev}") is expected, (spec, act, rev)
        kinds.add((rev == spec["rev"], expected))

    run()
    # 版が同じで受ける・同じで断る・違って断る
    assert kinds == BY_REV


def test_qa_list_matches_model(lean: LeanOracle) -> None:
    kinds: set[str] = set()

    @quick
    @example([a_spec(archived=True), a_spec(name="b", hasQa=False)])
    @example([a_spec(), a_spec(name="b")])
    @example([a_spec(), a_spec(name="b", unanswered=[1])])
    @given(st.lists(model_specs, max_size=4, unique_by=lambda s: s["name"]))
    def run(specs: list[dict[str, Any]]) -> None:
        expected = lean.call("qa_list", specs=specs)["names"]
        actual = [s["name"] for s in attention.qa_list([state_of(s) for s in specs])]
        assert actual == expected, specs
        shown = [s for s in specs if s["name"] in expected]
        if any(s["archived"] and s["hasQa"] for s in specs):
            kinds.add("archived")
        if any(not s["hasQa"] for s in specs):
            kinds.add("no qa")
        if len({(bool(s["unanswered"]), s["updated"]) for s in shown}) < len(shown):
            kinds.add("same time")
        if len({bool(s["unanswered"]) for s in shown}) == 2:
            kinds.add("waiting and settled")

    run()
    assert kinds == {"archived", "no qa", "same time", "waiting and settled"}


def test_notices_match_model(lean: LeanOracle) -> None:
    kinds: set[tuple[bool, bool]] = set()

    @quick
    @example({"approval": False, "questions": []}, a_spec(unanswered=[1]))
    @example({"approval": False, "questions": []}, a_spec())
    @example({"approval": True, "questions": []}, a_spec(unanswered=[1]))
    @example({"approval": True, "questions": []}, a_spec())
    @given(model_seen, model_specs)
    def run(seen: dict[str, Any], spec: dict[str, Any]) -> None:
        expected = lean.call("notify", seen=seen, spec=spec)
        state = state_of(spec)
        assert attention.new_notices(waits_of(seen), state) == (
            expected["approval"],
            expected["answer"],
        ), (seen, spec)
        # 通知したあとの覚えは、今の待ちそのもの
        assert attention.waits(state) == waits_of(expected["next"]), (seen, spec)
        kinds.add((expected["approval"], expected["answer"]))

    run()
    assert kinds == {(True, True), (True, False), (False, True), (False, False)}


def test_settle_matches_model(lean: LeanOracle) -> None:
    kinds: set[str] = set()

    @quick
    @example({"approval": True, "questions": [1]}, a_spec(unanswered=[1]))
    @example({"approval": True, "questions": [1, 2]}, a_spec(approved=True, unanswered=[1]))
    @example({"approval": True, "questions": [1]}, a_spec())
    @given(model_seen, model_specs)
    def run(seen: dict[str, Any], spec: dict[str, Any]) -> None:
        expected = lean.call("settle", seen=seen, spec=spec)["next"]
        assert attention.settle(waits_of(seen), state_of(spec)) == waits_of(expected), (seen, spec)
        if seen["approval"]:
            kinds.add(f"approval kept {expected['approval']}")
        if seen["questions"]:
            kept = len(expected["questions"])
            kinds.add("all" if kept == len(seen["questions"]) else "some" if kept else "none")

    run()
    assert kinds == {"approval kept True", "approval kept False", "all", "some", "none"}


def a_panel(name: str, **given: Any) -> dict[str, Any]:
    return {"name": name, "unanswered": 0, "own": False, "revision": 0, **given}


def test_panel_order_matches_model(lean: LeanOracle) -> None:
    kinds: set[str] = set()
    panels = st.fixed_dictionaries(
        {
            "name": st.sampled_from(["a", "b", "c", "d"]),
            "unanswered": st.integers(0, 2),
            "own": st.booleans(),
            "revision": st.integers(0, 2),
        }
    )

    @quick
    @example([a_panel("a"), a_panel("b", unanswered=1)])
    @example([a_panel("a"), a_panel("b", own=True)])
    @example([a_panel("a"), a_panel("b", revision=1)])
    @example([a_panel("a"), a_panel("b")])
    @given(st.lists(panels, max_size=4, unique_by=lambda p: p["name"]))
    def run(given_panels: list[dict[str, Any]]) -> None:
        expected = lean.call("panel", panels=given_panels)["names"]
        actual = [p["name"] for p in attention.panel_order(given_panels)]  # type: ignore[type-var]
        assert actual == expected, given_panels
        by_name = {p["name"]: p for p in given_panels}
        for a, b in zip(expected, expected[1:], strict=False):
            first, second = by_name[a], by_name[b]
            if bool(first["unanswered"]) != bool(second["unanswered"]):
                kinds.add("unanswered first")
            elif first["own"] != second["own"]:
                kinds.add("own first")
            elif first["revision"] != second["revision"]:
                kinds.add("newer first")
            else:
                kinds.add("same")

    run()
    assert kinds == {"unanswered first", "own first", "newer first", "same"}
