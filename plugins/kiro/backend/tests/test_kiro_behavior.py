"""既存の動きが勝手に消えていないかの検査 kiro-behavior(keep-existing-behavior の要件 1〜6)。

一時のプロジェクトに書類を書き、カレントディレクトリをそこにして、コマンドの入口
(`behavior_check.main`)とフックの入口(`behavior_check.run_hook`)を動かす。出力は全文を比べる。
本物の git とプロセスは test_kiro_boundary_behavior.py が確かめる。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
from itertools import count
from pathlib import Path

import pytest
from behavior_project import (
    SPEC,
    WORDS,
    FakeTests,
    Project,
    blob_id,
    marked,
    requirements,
    run,
)
from kiro_spec import behavior_check, behavior_tests, files
from yaml_environment import without_ruamel

USAGE = "使い方: kiro-behavior requirements|tests|final <スペックの名前>\n"
PASSED = "demo: 合格(要件の段階)。\n"
FAILED = "demo: 不合格(要件の段階)。\n"
FINAL_PASSED = "demo: 合格(最終の段階)。\n"
FINAL_FAILED = "demo: 不合格(最終の段階)。\n"
DOC = ".kiro/specs/demo/requirements.md"


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    return new_project(mem_dir / "project", monkeypatch)


def new_project(top: Path, monkeypatch: pytest.MonkeyPatch, inside: str = "") -> Project:
    p = Project(top, inside)
    monkeypatch.setattr(behavior_check, "git", p.git)
    p.brief()
    return p


READS = re.compile(r"読む物:\n((?:(?:- |    ).*\n)*)")


def check(capsys: pytest.CaptureFixture[str], stage: str = "requirements") -> tuple[int, str, str]:
    """要件の段階の出力。「読む物」の一覧は除く(`reads` が確かめる)。"""
    code, out, err = run(capsys, stage, SPEC)
    return code, READS.sub("", out), err


def reads(capsys: pytest.CaptureFixture[str], stage: str = "final") -> tuple[int, list[str]]:
    """終了コードと、「読む物」の一覧。"""
    code, out, _ = run(capsys, stage, SPEC)
    found = READS.search(out)
    return code, found[1].removeprefix("- ").removesuffix("\n").split("\n- ") if found else []


# --- 要件の段階: 消すと決めた項目と根拠(1.2, 1.6, 2.1〜2.3, 4.4〜4.6) -------------------------


def refused(*lines: str, where: str = "") -> tuple[int, str, str]:
    """不合格の出力。where は、行き先の書き方の説明の行。"""
    listed = "".join(f"- {line}\n" for line in lines)
    return 1, FAILED + listed + where, ""


def test_no_removals_pass(project: Project, capsys) -> None:
    for none in ("なし", "none"):
        project.spec(requirements(removals=[none]))
        assert check(capsys) == (0, PASSED, "")


@pytest.mark.parametrize(
    "source",
    [
        f"利用者「{WORDS}」",
        "利用者「ロールという\n  考え方を 無くして」",
        f"利用者「依頼: 「{WORDS}」」",
        f'user "{WORDS}"',
        "Q-03",
        "demo Q-03",
        f"利用者「{WORDS}」、Q-03",
        f"Q-03, 利用者「{WORDS}」",
    ],
)
def test_founded_removal_passes(project: Project, capsys, source: str) -> None:
    project.question(3)
    for text in (f"D-1: 役を選べなくなる({source})", f"D-1: 役(ロール)を選べない ({source})。"):
        project.spec(requirements(removals=[text]))
        assert check(capsys) == (0, PASSED, "")


def test_quote_with_brackets_is_read_whole(project: Project, capsys) -> None:
    project.brief("## User's Words\n\n> 役(ロール)を、\n> Q-03、無くして(全部)\n")
    project.spec(
        requirements(removals=["D-1: 選べない(利用者「役(ロール)を、Q-03、無くして(全部)」)"])
    )
    assert check(capsys) == (0, PASSED, "")


def test_numbers_that_are_not_another_item(project: Project, capsys) -> None:
    project.question(3)
    project.brief("## 利用者の言葉\n\n「D-2: は消して」\n")
    removals = ["D-1: 通知(利用者「D-2: は消して」)", "D-2: GRID-2: の表示(Q-03)"]
    removals += ["D-3: 利用者が「一覧」を開けなくなる(Q-03)", 'D-4: The user "Save" button(Q-03)']
    project.spec(requirements(removals=removals))
    assert check(capsys) == (0, PASSED, "")


def test_quote_must_be_in_the_words_of_the_user(project: Project, capsys) -> None:
    project.spec(requirements(removals=["D-1: 通知が来なくなる(利用者「通知も無くす」)"]))
    assert check(capsys) == refused(
        "D-1: 「通知も無くす」が、利用者の言葉(brief.md の `## 利用者の言葉`)にありません。"
        "消さずに残すか、消す前に利用者に質問してください。"
    )
    # 節の無い brief では、代わりの文を使わない
    project.brief("# Brief\n\n## Scope\n\n- 通知も無くす\n")
    project.spec(
        requirements(removals=["D-1: 通知(利用者「通知も無くす」)"], project="通知も無くす")
    )
    assert check(capsys) == refused(
        "D-1: 「通知も無くす」が、利用者の言葉(brief.md の `## 利用者の言葉`)にありません。"
        "消さずに残すか、消す前に利用者に質問してください。"
    )


def test_without_a_brief_the_project_description_holds_the_words(project: Project, capsys) -> None:
    project.remove(".kiro/specs/demo/brief.md")
    project.spec(
        requirements(removals=["D-2: 通知(利用者「通知も無くす」)"], project="通知も無くす")
    )
    assert check(capsys) == (0, PASSED, "")
    project.spec(
        requirements(removals=["D-2: 通知(利用者「一覧も無くす」)"], project="通知も無くす")
    )
    assert check(capsys) == refused(
        "D-2: 「一覧も無くす」が、利用者の言葉"
        "(requirements.md の `## Project Description (Input)`)にありません。"
        "消さずに残すか、消す前に利用者に質問してください。"
    )


def test_question_must_be_answered(project: Project, capsys) -> None:
    project.question(3, status="未回答", answer="")
    project.question(4, status="回答済")
    items = [f"D-{n}: 通知(Q-0{n})" for n in (3, 4, 5)]
    project.spec(requirements(removals=[*items, f"D-6: 役(利用者「{WORDS}」、Q-05)"]))
    end = "消さずに残すか、消す前に利用者に質問してください。"
    assert check(capsys) == refused(
        f"D-3: Q-03 の状況が「未回答」で、「確定」ではありません。{end}",
        f"D-4: Q-04 の状況が「回答済」で、「確定」ではありません。{end}",
        f"D-5: Q-05 が、質問の記録(.kiro/specs/demo/qa)にありません。{end}",
        f"D-6: Q-05 が、質問の記録(.kiro/specs/demo/qa)にありません。{end}",
    )


def test_settled_question_without_an_answer_is_no_ground(project: Project, capsys) -> None:
    project.question(3, answer=" \n")
    project.spec(requirements(removals=["D-1: 通知(Q-03)"]))
    assert check(capsys) == refused(
        "D-1: Q-03 の記録に誤りがあり、根拠にできません(.kiro/specs/demo/qa/Q-03.yaml: answer: "
        "状況が「確定」ですが、選択も自由入力もありません。回答を書くか、状況を見直してください。)。"
    )


def test_questions_in_the_folders_of_the_qa_line(project: Project, capsys) -> None:
    line = "QA: `.kiro/specs/first/qa/`(聞き取り)、.kiro/specs/second/qa/"
    project.question(3, interview="first")
    project.question(4, interview="first")
    project.question(4, interview="second", status="未回答", answer="")
    project.question(5, interview="third")
    project.spec(requirements(removals=["D-1: 通知(Q-03)", "D-2: 一覧(first Q-04)"], project=line))
    assert check(capsys) == (0, PASSED, "")
    project.spec(
        requirements(
            removals=["D-1: 通知(Q-04)", "D-2: 一覧(second Q-04)", "D-3: 題(third Q-05)"],
            project=line,
        )
    )
    end = "消さずに残すか、消す前に利用者に質問してください。"
    assert check(capsys) == refused(
        "D-1: Q-04 が 2 つ以上の記録(first、second)にあります。"
        "`first Q-04` のように、スペックの名前を付けてください。",
        f"D-2: second Q-04 の状況が「未回答」で、「確定」ではありません。{end}",
        "D-3: third Q-05 が、質問の記録(.kiro/specs/demo/qa、.kiro/specs/first/qa、"
        f".kiro/specs/second/qa)にありません。{end}",
    )


def test_folders_on_two_qa_lines(project: Project, capsys) -> None:
    lines = "QA: .kiro/specs/first/qa\nQA: .kiro/specs/second/qa"
    project.question(3, interview="first")
    project.question(4, interview="second")
    project.spec(requirements(removals=["D-1: 通知(Q-03)", "D-2: 一覧(Q-04)"], project=lines))
    assert check(capsys) == (0, PASSED, "")


def test_empty_quote_is_no_ground(project: Project, capsys) -> None:
    for quote in (" ", "\u3000", ">"):
        project.spec(requirements(removals=[f"D-1: 通知(利用者「{quote}」)"]))
        assert check(capsys) == refused(
            f"D-1: 「{quote}」が、利用者の言葉(brief.md の `## 利用者の言葉`)にありません。"
            "消さずに残すか、消す前に利用者に質問してください。"
        )


def test_a_false_ground_is_not_hidden_by_the_next_one(project: Project, capsys) -> None:
    project.question(3)
    shape = (
        "`- D-<番号>: <できなくなること>(利用者「<引用>」)` か `(Q-<番号>)` の形にしてください: "
    )
    nested = "D-1: 通知(利用者「嘘の引用」)\n  - D-2: 一覧(Q-03)"
    joined = "D-1: 通知(利用者「嘘の引用」)と、一覧(題)(Q-03)"
    marks = ("* D-2", "1. D-2", "-\tD-2", "D-2")
    others = (
        "D-1: 通知(利用者「嘘」、一覧(Q-03)",
        "D-1: 通知(利用者「嘘」 と Q-03)と一覧(Q-03)",
        "D-1: 通知、D-2: 一覧(Q-03)",
        "D-1: 「通知」D-2: 一覧(Q-03)",
        "D-1: 通知\n  1) 一覧(Q-03)",
        "D-1: 通知\n  D-2：一覧(Q-03)",
        "D-1: 通知、D-2 : 一覧(Q-03)",
        "D-1: 通知(利用者 「嘘」)と一覧(Q-03)",
        "D-1: 通知(根拠: 利用者「嘘」)、一覧(Q-03)",
        "D-1: 通知(利用者の言葉「嘘」)と一覧(Q-03)",
        "D-1: 通知(役(ロール)、利用者「嘘」)と一覧(Q-03)",
        'D-1: "a を消す\n  - D-2: b" を消す(Q-03)',
    )
    for item in (nested, *(nested.replace("- D-2", mark) for mark in marks), joined, *others):
        project.spec(requirements(removals=[item]))
        shown = item.replace("\n  ", "\n")
        assert check(capsys) == refused(f"{DOC}: 10 行: {shape}- {shown}")


def test_section_is_required(project: Project, capsys) -> None:
    project.spec(requirements(removals=None))
    missing = (
        f"{DOC}: `## Behavior Removals` の節に、消すと決めた項目がありません。"
        "消す物が無ければ `- なし` と書いてください。"
    )
    assert check(capsys) == refused(missing)
    project.spec(requirements(removals=[]))
    assert check(capsys) == refused(missing)


def test_malformed_items(project: Project, capsys) -> None:
    project.question(3)
    project.spec(
        requirements(
            removals=[
                "なし",
                "D-1: 根拠が無い",
                "D-2:(Q-03)",
                "通知(Q-03)",
                "D-4: 通知(brief)",
                "D-5: 通知(Q-03)",
                "D-5: 一覧(Q-03)",
                "D-7: 題(利用者「ロール」と Q-03)",
            ]
        )
        + "地の文\n<!-- 説明\n- D-9 -->\n"
    )
    shape = (
        "`- D-<番号>: <できなくなること>(利用者「<引用>」)` か `(Q-<番号>)` の形にしてください: "
    )
    assert check(capsys) == refused(
        f"{DOC}: 11 行: {shape}- D-1: 根拠が無い",
        f"{DOC}: 12 行: {shape}- D-2:(Q-03)",
        f"{DOC}: 13 行: {shape}- 通知(Q-03)",
        f"{DOC}: 14 行: {shape}- D-4: 通知(brief)",
        f"{DOC}: 16 行: D-5 が 2 つあります(15 行と 16 行)。",
        f"{DOC}: 17 行: {shape}- D-7: 題(利用者「ロール」と Q-03)",
        f"{DOC}: 18 行: {shape}地の文",
        f"{DOC}: 10 行: `- なし` と、消すと決めた項目の両方があります。",
    )


def test_lines_are_counted_with_the_comments(project: Project, capsys) -> None:
    project.question(3)
    text = requirements(removals=["D-1: 役を\n 選べない(Q-03)", "D-2: 根拠が無い"])
    project.spec(f"<!-- 説明\n続き -->\n{text}")
    code, out, _ = check(capsys)
    assert (code, out.startswith(f"{FAILED}- {DOC}: 14 行: ")) == (1, True)


# --- 要件の段階: 書き換えるか消す現行仕様の条件(1.1, 4.1, 4.2, 4.5) ----------------------------

FATES = "書ける行き先: このスペックで新しく書いた条件の番号(例 `2.3`)、`D-<番号>`。"
WHERE = (
    ".kiro/specs/demo/behavior.md の `## Accounts` に、"
    "`- <左> -> <行き先>` の形で書いてください。\n"
)
ONE = "The 一覧 shall 名前を出す。(brief)"
TWO = "When 押す, the 一覧 shall 開く。(Q-01)"
THREE = "The 一覧 shall 並べ替える。(brief)"


@pytest.fixture
def listed(project: Project) -> Project:
    project.baseline("list", {4: [ONE, TWO], 5: [THREE]})
    project.baseline("chat", {1: ["The 会話 shall 送る。(brief)"]})
    return project


def rewritten(project: Project, *blocks: tuple[str, list[str]], drop: tuple[str, ...] = ()) -> None:
    project.spec(requirements(body=marked(*blocks, drop=drop)), baseline=True)


def test_rewrite_that_keeps_every_criterion_passes(listed: Project, capsys) -> None:
    # 印と空白、番号の違いは、同じ条件と見る
    moved = "When 押す,\n   the 一覧 shall  開く。(brief、Q-02)"
    rewritten(
        listed, ("list R-4", [moved, "The 一覧 shall 名前を出す。(brief)", "新しい。(brief)"])
    )
    assert check(capsys) == (0, PASSED, "")
    # 印の無い条件とも比べる
    listed.baseline("list", {4: ["The 一覧 shall 名前を出す。"]})
    rewritten(listed, ("list R-4", [ONE]))
    assert check(capsys) == (0, PASSED, "")


def test_dropped_criterion_needs_an_account(listed: Project, capsys) -> None:
    rewritten(
        listed,
        ("list R-4", [ONE, "一覧を開ける。(brief)"]),
        ("chat new", ["会話から開く。(brief)"]),
    )
    old = "前の条件「When 押す, the 一覧 shall 開く。(Q-01)」。"
    assert check(capsys) == refused(f"list R-4.2: 行き先がありません。{old}{FATES}", where=WHERE)
    # 書き換えた先と、別の機能の要件に移した先
    for target in ("1.2", "2.1"):
        listed.accounts(f"list R-4.2 -> {target}")
        assert check(capsys) == (0, PASSED, "")
    # 前からそのままある条件、無い番号、条件に使えない行き先
    for target, reason in {
        "1.1": "`1.1` は、このスペックで新しく書いた条件ではありません。",
        "9.9": "`9.9` は、このスペックで新しく書いた条件ではありません。",
        "app/a.py": "`app/a.py` は、このスペックで新しく書いた条件ではありません。",
        "internal: 使われていない": "現行仕様の条件に `internal` は使えません。",
        "commit 1234567": "現行仕様の条件に `commit` は使えません。",
        "D-1": "D-1 が `## Behavior Removals` にありません。",
    }.items():
        listed.accounts(f"list R-4.2 -> {target}")
        assert check(capsys) == refused(f"list R-4.2: {reason}{old}{FATES}", where=WHERE)


def test_same_criterion_of_another_feature_is_not_the_same(listed: Project, capsys) -> None:
    rewritten(listed, ("list R-5", ["別の条件。(brief)"]), ("chat new", [THREE]))
    code, out, _ = check(capsys)
    assert (code, "- list R-5.1: 行き先がありません。" in out) == (1, True)


def test_removed_requirement(listed: Project, capsys) -> None:
    listed.question(1)
    rewritten(listed, ("chat new", ["新しい。(brief)"]), drop=("list R-4: 要らない",))
    code, out, _ = check(capsys)
    assert (code, out.count("行き先がありません")) == (1, 2)
    text = requirements(
        removals=["D-1: 一覧を開けない(Q-01)"],
        body=marked(("chat new", ["新しい。(brief)"]), drop=("list R-4: 要らない",)),
    )
    listed.spec(text, baseline=True)
    # まとめて書けるのは、行き先が「消すと決めた項目」のときだけ
    listed.accounts("list R-4.* -> D-1")
    assert check(capsys) == (0, PASSED, "")
    listed.accounts("list R-4.* -> 1.1")
    code, out, _ = check(capsys)
    star = (
        ".kiro/specs/demo/behavior.md: 4 行: `*` を使えるのは、行き先が `D-<番号>` のときだけです: "
    )
    assert (code, out.splitlines()[1]) == (1, f"- {star}list R-4.* -> 1.1")


def test_malformed_accounts(listed: Project, capsys) -> None:
    listed.question(1)
    text = requirements(
        removals=["D-1: 一覧を開けない(Q-01)"],
        body=marked(("list R-4", ["新しい。(brief)"])),
    )
    listed.spec(text, baseline=True)
    listed.accounts(
        "list R-4.1 -> 1.1",
        "list R-4.1 -> D-1",
        "list R-4.* -> D-1",
        "list R-4.2 = 1.1",
        "list R-4.2 -> ",
        "list R-5.1 -> 1.1",
        "list R-7.* -> D-1",
    )
    behavior = ".kiro/specs/demo/behavior.md"
    shape = "`- <無くなった物> -> <行き先>` の形にしてください: "
    unused = "は、無くなった物ではありません。検査が挙げた形と違っていないかも確かめてください"
    assert check(capsys) == (
        1,
        FAILED
        + f"- {behavior}: 5 行: list R-4.1 の行き先が 2 つあります(4 行と 5 行)。\n"
        + f"- {behavior}: 6 行: list R-4.1 の行き先が 2 つあります(4 行と 6 行)。\n"
        + f"- {behavior}: 7 行: {shape}list R-4.2 = 1.1\n"
        + f"- {behavior}: 8 行: {shape}list R-4.2 ->\n"
        + f"知らせ:\n- {behavior}: 9 行: list R-5.1 {unused}。\n"
        + f"- {behavior}: 10 行: list R-7.* {unused}。\n",
        "",
    )


def test_accounts_without_a_left_or_a_mark(listed: Project, capsys) -> None:
    listed.spec(requirements(body=marked(("list R-4", [ONE, TWO]))), baseline=True)
    lines = ["# 記録", "- 前書き", "## Accounts", "list R-9.1 -> 1.1", "-  -> 1.1", ""]
    listed.write(".kiro/specs/demo/behavior.md", "\n".join(lines))
    behavior = ".kiro/specs/demo/behavior.md"
    shape = "`- <無くなった物> -> <行き先>` の形にしてください: "
    assert check(capsys) == refused(
        f"{behavior}: 4 行: {shape}list R-9.1 -> 1.1", f"{behavior}: 5 行: {shape} -> 1.1"
    )


def test_criteria_with_the_same_number(listed: Project, capsys) -> None:
    listed.baseline("list", {4: [ONE, TWO]})
    path = ".kiro/baseline/list/requirements.md"
    listed.write(path, files.read_text(listed.root / path).replace("2. When", "1. When"))
    rewritten(listed, ("list R-4", ["新。(brief)"]), ("chat new", ["送る。(brief)"]))
    listed.accounts("list R-4.1 -> 1.1")
    twice = "が 2 つあります。条件の番号が重ならないようにしてください。"
    assert check(capsys) == refused(f"{path}: 条件 4.1 {twice}")
    listed.baseline("list", {4: [ONE, TWO]})
    text = marked(("list R-4", [ONE, "新。(brief)"])).replace("2. 新", "1. 新")
    listed.spec(requirements(body=text), baseline=True)
    code, out, _ = check(capsys)
    assert (code, f"- {DOC}: 条件 1.1 {twice}\n" in out) == (1, True)


def test_requirements_with_the_same_number(listed: Project, capsys) -> None:
    for first, second in (("1. 新。", "2. 別。"), ("", "1. 別。")):
        body = marked(("list R-4", [ONE]), ("chat new", [ONE]))
        body = body.replace("Requirement 2", "Requirement 1")
        head, _, tail = body.partition(f"1. {ONE}")
        text = head + first + tail.replace(f"1. {ONE}", second)
        listed.spec(requirements(body=text), baseline=True)
        assert check(capsys) == refused(
            f"{DOC}: 要件 1 が 2 つあります。要件の番号が重ならないようにしてください。"
        )


HEADING = (
    "見出しが `### Requirement <番号>: <題>` の形でないので、下の印が読めません。"
    "この形に直してください: "
)


@pytest.mark.parametrize("heading", ["### Requirement 1 一覧", "### 要件 2: 一覧", "## 一覧"])
def test_marks_under_a_malformed_heading(listed: Project, capsys, heading: str) -> None:
    body = marked(("chat new", ["新。(brief)"]), ("list R-4", []))
    body = body.replace("### Requirement 2: 要件の題", heading)
    listed.spec(requirements(body=body), baseline=True)
    assert check(capsys) == refused(f"{DOC}: 15 行: {HEADING}{heading}")


def test_mark_before_the_first_heading(listed: Project, capsys) -> None:
    listed.spec(f"# 要件\n_Baseline: list R-4_\n{requirements()}", baseline=True)
    assert check(capsys) == refused(f"{DOC}: 1 行: {HEADING}")


def test_marks_of_requirement_zero(listed: Project, capsys) -> None:
    listed.write("app/a.py", "a = 1\n")
    listed.accounts(sources=["none: app/a.py"])
    for feature in ("list", "none"):
        rewritten(listed, (f"{feature} R-0", [ONE]))
        assert check(capsys) == refused(f"{DOC}: {feature} R-0 が現行仕様にありません。")
    rewritten(listed, ("list R-0", [ONE]), ("none R-0", [ONE]))
    assert check(capsys) == refused(
        *(f"{DOC}: {feature} R-0 が現行仕様にありません。" for feature in ("list", "none"))
    )


def test_criteria_that_the_baseline_will_not_get(listed: Project, capsys) -> None:
    """取り込みが読まない所にある条件は、残っている条件と数えない。"""
    lost = f"list R-4.2: 行き先がありません。前の条件「{TWO}」。{FATES}"
    level = marked(("list R-4", [ONE, TWO])).replace("#### Acceptance", "### Acceptance")
    listed.spec(requirements(body=level), baseline=True)
    title = "見出しを `#### Acceptance Criteria` にしてください: ### Acceptance Criteria"
    assert check(capsys) == refused(f"{DOC}: 12 行: {title}")
    for heading in ("### Requirement 1 一覧", "### 補足 5", "### 補足"):
        body = marked(("list R-4", [ONE]))
        body += f"\n{heading}\n\n#### Acceptance Criteria\n2. {TWO}\n"
        listed.spec(requirements(body=body), baseline=True)
        assert check(capsys) == refused(lost, where=WHERE)


def test_malformed_baseline_removals(listed: Project, capsys) -> None:
    for heading, shown in {
        "## Baseline removals": "15 行: 見出しを `## Baseline Removals` にしてください: ",
        "### Baseline Removals (消す)": "15 行: 見出しを `## Baseline Removals` にしてください: ",
        "## Baseline Removal": "15 行: 見出しを `## Baseline Removals` にしてください: ",
        "## Removals": "",
        "**Baseline Removals**": "",
    }.items():
        body = marked(("chat new", [ONE]), drop=["list R-4: 要らない"])
        listed.spec(requirements(body=body.replace("## Baseline Removals", heading)), baseline=True)
        outside = (
            f"{DOC}: 16 行: 消す現行仕様の要件は、`## Baseline Removals` の節に書いてください"
            "(消すのでなければ、行の頭を違う形にしてください): - list R-4: 要らない"
        )
        named = [f"{DOC}: {shown}{heading}"] if shown else []
        assert check(capsys) == refused(*named, outside)


def test_baseline_removals_with_spaces_at_the_end(listed: Project, capsys) -> None:
    listed.question(1)
    body = marked(("chat new", [ONE]), drop=["list R-4: 要らない"])
    body = body.replace("## Baseline Removals", "## Baseline Removals  ")
    listed.spec(requirements(removals=["D-1: 一覧(Q-01)"], body=body), baseline=True)
    listed.accounts("list R-4.* -> D-1", sources=["chat: なし(初めて作る機能)"])
    assert check(capsys) == (0, PASSED, "")


def test_baseline_without_criteria_is_not_compared(listed: Project, capsys) -> None:
    text = files.read_text(listed.root / ".kiro/baseline/list/requirements.md")
    listed.write(
        ".kiro/baseline/list/requirements.md", text.replace("Acceptance Criteria", "受け入れ条件")
    )
    rewritten(listed, ("list R-4", [ONE]))
    assert check(capsys) == refused(
        ".kiro/baseline/list/requirements.md: R-4 の条件を読めません。"
        "`#### Acceptance Criteria` の下に `1. ` の形で書いてください。"
    )


def test_baseline_that_is_not_text(listed: Project, capsys) -> None:
    rewritten(listed, ("list R-4", [ONE, TWO]))
    for file in ("requirements.md", "baseline.json"):
        kept = files.read_bytes(listed.root / f".kiro/baseline/list/{file}")
        listed.write(f".kiro/baseline/list/{file}", b"\xff\xfe")
        assert check(capsys) == (
            2,
            "",
            "demo: 確かめられませんでした。現行仕様の書類が UTF-8 の文書として読めません。\n",
        )
        listed.write(f".kiro/baseline/list/{file}", kept)
    listed.write(".kiro/baseline/list/requirements.md", "## bad\n")
    code, out, err = check(capsys)
    assert (code, out) == (2, "")
    assert err.startswith("demo: 確かめられませんでした。.kiro/baseline/list/requirements.md")


def test_account_of_a_kept_criterion_is_noted(listed: Project, capsys) -> None:
    rewritten(listed, ("list R-4", [ONE, TWO, "新。(brief)"]))
    listed.accounts("list R-4.1 -> 1.3")
    note = "4 行: list R-4.1 は、無くなった物ではありません。検査が挙げた形と違っていないかも"
    assert check(capsys) == (
        0,
        PASSED + f"知らせ:\n- .kiro/specs/demo/behavior.md: {note}確かめてください。\n",
        "",
    )


def test_accounts_of_code_are_left_to_the_final_stage(listed: Project, capsys) -> None:
    rewritten(listed, ("list R-4", [ONE, TWO]))
    listed.accounts("app/a.py:1-2 -> 1.1", "tests/test_a.py::test_x -> internal: 使われていない")
    assert check(capsys) == (0, PASSED, "")


def test_spec_without_baselines_has_no_criteria_to_compare(listed: Project, capsys) -> None:
    listed.spec(requirements(body=marked(("list R-4", ["新しい。(brief)"]))))
    assert check(capsys) == (0, PASSED, "")


def test_marks_must_be_readable(listed: Project, capsys) -> None:
    rewritten(listed, ("list R-9", [ONE]), ("none R-1", [ONE]))
    listed.write("app/a.py", "a = 1\n")
    listed.accounts(sources=["none: app/a.py"])
    assert check(capsys) == refused(
        f"{DOC}: 8 行: list R-9 は正の要件(.kiro/baseline/list/requirements.md)にありません。",
        f"{DOC}: 15 行: none R-1 を指していますが、.kiro/baseline/none/ に正の書類がありません。",
    )


# --- 要件の段階: 現行仕様の無い機能の、ソースの場所(4.3) --------------------------------------


def test_sources_of_features_without_a_baseline(listed: Project, capsys) -> None:
    behavior = ".kiro/specs/demo/behavior.md"
    fates = (
        "`- side: <今の動きを作っているファイル>、…` か `- side: なし(<理由>)` と書いてください。"
    )
    missing = (
        f"{behavior}: `## Sources` に、現行仕様の無い機能 side のソースの場所がありません。{fates}"
    )
    blocks = [(f"{name} new", [f"{name}。(brief)"]) for name in ("chat", "side", "tool")]
    rewritten(listed, *blocks)
    assert check(capsys) == refused(missing, missing.replace("side", "tool"))
    rewritten(listed, *blocks[:2])
    assert check(capsys) == refused(missing)
    listed.write("app/a.py", "a = 1\n")
    listed.write("app/b.ts", "")
    for outside in (Path("/etc/passwd"), listed.root / "../x.py"):
        files.make_dir(outside.parent)
        files.write_text_atomic(outside, "x\n")
    for sources, result in {
        "side: app/a.py、app/b.ts": (0, PASSED, ""),
        "side: `app/a.py`, app/b.ts": (0, PASSED, ""),
        "side: app/a.py、app/c.py、app": refused(
            f"{behavior}: 2 行: side のソースの app/c.py がありません。",
            f"{behavior}: 2 行: side のソースの app がありません。",
        ),
        "side: /etc/passwd、../x.py": refused(
            f"{behavior}: 2 行: side のソースの /etc/passwd がありません。",
            f"{behavior}: 2 行: side のソースの ../x.py がありません。",
        ),
        "side:": refused(
            f"{behavior}: 2 行: `- <機能>: <ファイル>、…` の形にしてください: - side:", missing
        ),
        "chat: app/c.py": refused(missing),
    }.items():
        listed.accounts(sources=[sources])
        assert check(capsys) == result
    for first in ("side: app/a.py", "side: なし(初めて作る機能)"):
        listed.accounts(sources=[first, "side: app/b.ts"])
        assert check(capsys) == refused(f"{behavior}: 3 行: side が 2 つあります(2 行と 3 行)。")
    listed.write("X/MAX", "1\n")
    listed.accounts(sources=["side: X/MAX"])
    assert check(capsys) == (0, PASSED, "")


def test_sources_that_this_spec_moved(project: Project, capsys) -> None:
    """このスペックが移すか消したファイルは、開始時点にあればよい。"""
    start = project.begin({"app/a.py": "a = 1\n"})
    body = marked(("side new", ["開く。(brief)"]))
    project.approve(requirements(body=body), baseline=True, baseline_start=start)
    project.change("feat(demo): 1", {"app/a.py": None, "app/b.py": "a = 1\n"})
    moved = "app/a.py:1 -> app/b.py「a = 1」"
    project.accounts(moved, sources=["side: app/a.py"])
    assert final(capsys) == (0, FINAL_PASSED, "")
    project.accounts(moved, sources=["side: app/c.py"])
    code, out, _ = final(capsys)
    assert (code, "2 行: side のソースの app/c.py がありません。" in out) == (1, True)


def test_feature_with_no_current_behavior_is_to_be_read(listed: Project, capsys) -> None:
    rewritten(listed, ("side new", ["開く。(brief)"]))
    for none in ("なし(初めて作る機能)", "none (初めて作る機能)"):
        listed.accounts(sources=[f"side: {none}"])
        assert run(capsys, "requirements", SPEC) == (
            0,
            PASSED + "読む物:\n- 今の動きが無いと書かれた機能: side(初めて作る機能)\n",
            "",
        )


# --- 対象と、確かめられないとき(4.1) ---------------------------------------------------------


def test_untargeted_specs_are_skipped(project: Project, capsys) -> None:
    for changes in ({"behavior_check": False}, {"behavior_check": "true"}):
        project.spec(requirements(removals=None), **changes)
        assert check(capsys) == (
            0,
            "demo: 対象外です(spec.json に behavior_check がありません)。\n",
            "",
        )


def test_unreadable_documents(project: Project, capsys) -> None:
    def cannot(reason: str) -> tuple[int, str, str]:
        return 2, "", f"demo: 確かめられませんでした。{reason}\n"

    assert check(capsys) == cannot(
        ".kiro/specs/demo/spec.json が読めません: No such file or directory"
    )
    project.spec(requirements())
    project.remove(f"{DOC}")
    assert check(capsys) == cannot(f"{DOC} が読めません: No such file or directory")
    files_of = project.root / DOC
    files.write_atomic(files_of, b"\xff")
    assert check(capsys) == cannot(f"{DOC} が UTF-8 の文書として読めません。")
    project.spec(requirements())
    behavior = ".kiro/specs/demo/behavior.md"
    files.make_dir(project.root / behavior)
    assert check(capsys) == cannot(f"{behavior} が読めません: Is a directory")


def test_usage(project: Project, capsys) -> None:
    for argv in ([], ["requirements"], ["requirements", "a", "b"], ["other", "demo"]):
        assert run(capsys, *argv) == (2, "", USAGE)
    assert run(capsys, "requirements", "../demo") == (
        2,
        "",
        "../demo: 確かめられませんでした。スペックの名前の形が違います。\n",
    )


# --- 最終の段階: 消えたファイルと実行の権限(1.1, 5.1, 5.2) ------------------------------------

FILE_FATES = (
    "書ける行き先: 移した先(例 `app/b.py`)、このスペックの要件の番号(例 `2.3`)、`D-<番号>`、"
    "`internal: <理由>`、`commit <SHA>`。"
)
GONE = f"行き先がありません。ファイルが無くなりました。{FILE_FATES}"
NOT_EXECUTABLE = f"行き先がありません。実行の権限が外れました。{FILE_FATES}"


def final(capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    """最終の段階の出力。「読む物」の一覧は除く。"""
    return check(capsys, "final")


def lost(*lines: str) -> tuple[int, str, str]:
    """最終の段階の不合格の出力。"""
    listed = "".join(f"- {line}\n" for line in lines)
    return 1, FINAL_FAILED + listed + WHERE, ""


def test_unchanged_sources_pass(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    project.write("app/b.py", "b = 1\n")
    project.git.commit("feat(demo): 1 足す")
    assert final(capsys) == (0, FINAL_PASSED, "")


@pytest.mark.parametrize("inside", ["", "services/shop"])
def test_files_without_lines_and_modes(mem_dir: Path, monkeypatch, capsys, inside: str) -> None:
    project = new_project(mem_dir / "repo", monkeypatch, inside)
    sources = {"app/__init__.py": "", "app/i.png": b"\0a", "bin/run": "#!/bin/sh\n", "bin/x": "x\n"}
    project.begin(sources, "bin/run", "bin/x")
    for path in ("app/__init__.py", "app/i.png"):
        project.remove(path)
    files.chmod(project.root / "bin/run", 0o644)
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == lost(
        f"app/__init__.py: {GONE}", f"app/i.png: {GONE}", f"bin/run:mode: {NOT_EXECUTABLE}"
    )
    project.accounts(
        "app/__init__.py -> internal: 使われていない",
        "app/i.png -> bin/run",
        "bin/run:mode -> bin/x",
    )
    assert final(capsys) == (0, FINAL_PASSED, "")


def test_fates_of_code_must_exist(project: Project, capsys) -> None:
    project.baseline("list", {4: [ONE]})
    body = marked(("list R-4", [ONE]))
    project.write("app/i.png", b"\0a")
    start = project.git.commit("始める前")
    project.question(1)
    text = requirements(removals=["D-1: 絵が出なくなる(Q-01)"], body=body)
    project.approve(text, baseline_start=start, baseline=True)
    project.remove("app/i.png")
    project.git.commit("feat(demo): 1 消す")
    for target in ("1.1", "D-1", "internal: 使われていない", ".kiro/specs/demo/spec.json"):
        project.accounts(f"app/i.png -> {target}")
        assert final(capsys) == (0, FINAL_PASSED, "")
    for target, reason in {
        "1.2": "`1.2` は、このスペックの要件にありません。",
        "D-2": "D-2 が `## Behavior Removals` にありません。",
        "app/i.png": "`app/i.png` は、今ある物ではありません。",
    }.items():
        project.accounts(f"app/i.png -> {target}")
        assert final(capsys) == lost(f"app/i.png: {reason}ファイルが無くなりました。{FILE_FATES}")


def test_moved_file_without_lines_is_to_be_read(project: Project, capsys) -> None:
    project.begin({"app/a.png": b"\0a", "app/b.png": b"\0a", "app/c.png": b"\0c"})
    for path in ("app/a.png", "app/b.png", "app/c.png"):
        project.remove(path)
    project.write("img/a.png", b"\0a")
    project.write(".kiro/specs/demo/c.png", b"\0c")
    project.git.commit("feat(demo): 1 移す")
    # 移した先は、消えた 1 つの物にしか使わない。書類のフォルダへは移したことにならない
    assert final(capsys) == lost(f"app/b.png: {GONE}", f"app/c.png: {GONE}")
    assert reads(capsys)[1] == [
        "中身を変えずに場所か名前が変わったファイル: app/a.png -> img/a.png"
    ]


def test_final_stage_compares_criteria_too(listed: Project, capsys) -> None:
    start = listed.git.commit("始める前")
    listed.approve(
        requirements(body=marked(("list R-4", [ONE]))), baseline=True, baseline_start=start
    )
    code, out, _ = final(capsys)
    assert (code, out.splitlines()[1].startswith("- list R-4.2: 行き先がありません。")) == (1, True)


def cannot(reason: str) -> tuple[int, str, str]:
    return 2, "", f"demo: 確かめられませんでした。{reason}\n"


def test_unreadable_start(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    text = "スペック開始時点のコミット(spec.json の baseline_start)が読めません: "
    for start in ("1234567", None):
        project.git.forget()
        project.approve(requirements(), baseline_start=start)
        assert final(capsys) == cannot(f"{text}{start or 'ありません'}")


def test_uncommitted_changes(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n", "app/b.py": "b = 1\n", ".gitignore": "*.log\n"})
    # 仕様の書類と、無視するファイルは、あってもよい
    project.accounts()
    project.write("app/x.log", "x\n")
    assert final(capsys) == (0, FINAL_PASSED, "")
    project.write("app/a.py", "a = 2\n")
    project.remove("app/b.py")
    project.write("app/new.py", "c = 1\n")
    assert final(capsys) == cannot(
        "コミットしていない変更があります。コミットしてから走らせてください: "
        "app/a.py、app/b.py、app/new.py"
    )


def test_outside_a_repository(project: Project, capsys, monkeypatch) -> None:
    project.begin({})
    project.git.top = project.root / "elsewhere"
    assert final(capsys) == cannot("git rev-parse が失敗しました: fatal: not a git repository")


def test_time_limit(project: Project, capsys, monkeypatch) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    # 始まりと、git を呼ぶ前の時刻
    for last, code in ((539.9, 0), (540.0, 2)):
        times = count()
        monkeypatch.setattr(
            behavior_check, "clock", lambda n=times, last=last: 1000.0 + last * (next(n) > 0)
        )
        result = final(capsys)
        assert result[0] == code
    assert result == cannot("時間の上限(9 分)を超えました。")


def test_time_limit_while_comparing(project: Project, capsys, monkeypatch) -> None:
    """git を呼んでいない間も、上限を確かめる。"""
    lines = [f"x{n} = {n}\n" for n in range(40)]
    project.begin({"app/a.py": "".join(lines), "app/b.py": "", "app/c.py": "a\nb\n"})
    text = "".join(line for one in zip(lines, ["\n"] * 40, strict=True) for line in one)
    project.change("feat(demo): 1", {"app/a.py": "", "app/b.py": text, "app/c.py": ""})
    calls: list[str] = []
    fake = project.git

    def git(root, args, data, timeout):
        calls.append("git")
        return fake(root, args, data, timeout)

    def clock() -> float:
        calls.append("clock")
        return 0.0

    monkeypatch.setattr(behavior_check, "git", git)
    monkeypatch.setattr(behavior_check, "clock", clock)
    assert final(capsys)[0] == 1
    # 時計を見た時の 1 つずつで、そこで上限を超えたことにする(初めの 1 回は、始まりの時刻)
    assert calls.count("clock") - calls.count("git") > 10
    monkeypatch.setattr(behavior_check, "git", fake)
    for last in range(1, calls.count("clock")):
        seen = count()
        monkeypatch.setattr(
            behavior_check, "clock", lambda n=seen, last=last: 600.0 * (next(n) >= last)
        )
        assert final(capsys) == cannot("時間の上限(9 分)を超えました。")


def test_time_limit_while_reading_tests(project: Project, capsys, monkeypatch) -> None:
    """テストを読んで組にする間も、テストごとに上限を確かめる。"""
    without_old_tests(project)
    old = [case(f"test_{n}") for n in range(40)]
    project.begin({A: "".join(old)})
    project.change("feat(demo): 1", {A: "".join(old).replace("pass", "assert 1")})
    fake = project.git
    calls: list[str] = []

    def git(root, args, data, timeout):
        calls.append("git")
        return fake(root, args, data, timeout)

    monkeypatch.setattr(behavior_check, "git", git)
    monkeypatch.setattr(behavior_check, "clock", lambda: calls.append("clock") or 0.0)
    assert final(capsys)[0] == 0
    assert calls.count("clock") - calls.count("git") > 40


# --- 最終の段階: 消えたテスト(1.1, 5.1, 5.2) --------------------------------------------------

TEST_FATES = (
    "書ける行き先: 移した先(例 `tests/test_b.py::test_new`)、このスペックの要件の番号(例 `2.3`)、"
    "`D-<番号>`、`internal: <理由>`、`commit <SHA>`。"
)
NO_TEST = f"行き先がありません。テストが無くなりました。{TEST_FATES}"

PY_TESTS = """import pytest


def test_kept():
    pass


@pytest.mark.parametrize("a", [1])
async def test_gone(a):
    pass


class TestBox:
    def test_kept(self):
        pass

    @pytest.mark.skip(reason="x")
    def test_already_off(self):
        pass

    @skip
    def test_off_too(self):
        text = "def test_in_text(): pass"


def helper_test_x():
    pass
"""

TS_TESTS = """import { it, test } from 'vitest'

describe('box', () => {
  it('opens', () => {})
  // it('commented', () => {})
  /* test('commented too', () => {}) */
  test("says \\"hi\\"", async () => {})
  it.each([['a)', 1], ["b", 2]])('adds %s', (a, b) => {})
  it.each<[string]>`
    a | b
  `(`multi
    line`, () => {})
  it.each([[X]])
    ('spaced', (a) => {})
  it.each`"a" | b`('table', () => {})
  it.skip('off', () => {})
  test.todo('later')
  it.skipIf(isWindows())('sometimes', () => { fit('x'); a.it('y') })
  it(name, () => {})
  const url = "it('in text')"
})
"""


def test_lost_python_tests(project: Project, capsys) -> None:
    project.begin({"tests/test_a.py": PY_TESTS})
    project.write("tests/test_a.py", "x = 1\n")
    project.git.commit("feat(demo): 1 消す")
    names = ["test_kept", "test_gone", "test_kept#2"]
    assert final(capsys) == lost(*(f"tests/test_a.py::{name}: {NO_TEST}" for name in names))
    # ファイルが残っているので、`*` ではまとめられない
    project.question(1)
    project.approve(requirements(removals=["D-1: 箱(Q-01)"]), baseline_start=project.git.first)
    project.accounts("tests/test_a.py::* -> D-1")
    assert final(capsys) == lost(
        ".kiro/specs/demo/behavior.md: 4 行: `*` を使えるのは、ファイルごと無くなった物と、"
        "現行仕様の条件だけです: tests/test_a.py::* -> D-1",
        *(f"tests/test_a.py::{name}: {NO_TEST}" for name in names),
    )
    project.remove("tests/test_a.py")
    project.git.commit("feat(demo): 2 消す")
    assert final(capsys)[0] == 0


def test_lost_typescript_tests(project: Project, capsys) -> None:
    project.begin({"src/box.test.tsx": TS_TESTS, "src/b.spec.mjs": "test('one', () => {})\n"})
    project.write("src/box.test.tsx", "")
    project.remove("src/b.spec.mjs")
    project.git.commit("feat(demo): 1 消す")
    names = ["opens", 'says "hi"', "adds %s", "multi line", "spaced", "table", "sometimes"]
    assert final(capsys) == lost(
        f"src/b.spec.mjs::one: {NO_TEST}",
        *(f"src/box.test.tsx::{name}: {NO_TEST}" for name in names),
    )


def test_test_on_a_line_without_an_end(project: Project, capsys) -> None:
    project.begin({"tests/test_a.py": "def test_a(): pass"})
    project.change("feat(demo): 1 消す", {"tests/test_a.py": ""})
    assert final(capsys) == lost(f"tests/test_a.py::test_a: {NO_TEST}")


def test_test_file_that_does_not_parse_is_read_by_lines(project: Project, capsys) -> None:
    project.begin({"tests/test_a.py": "def test_a(:\n    pass\n  async def test_b():\n"})
    project.write("tests/test_a.py", "")
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == lost(
        f"tests/test_a.py::test_a: {NO_TEST}", f"tests/test_a.py::test_b: {NO_TEST}"
    )


def test_deleted_test_file_without_tests_is_a_lost_file(project: Project, capsys) -> None:
    project.begin({"tests/conftest.py": "def helper():\n    pass\n", "tests/run.sh": "run\n"})
    project.remove("tests/conftest.py")
    project.remove("tests/run.sh")
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == lost(f"tests/conftest.py: {GONE}", f"tests/run.sh: {GONE}")


def without_old_tests(project: Project) -> None:
    """書き換えたテストの前の版を、走らせない設定。"""
    text = "version: 1\ntests: []\nreason: 端末が要る\n"
    project.write(".kiro/settings/behavior.yaml", text)


def test_moved_and_renamed_tests(project: Project, capsys) -> None:
    without_old_tests(project)
    one = "it('a -> b, c、* #2', () => {})\n"
    project.begin({"src/a.test.ts": one, "tests/test_a.py": "def test_x(): pass\n"})
    project.remove("tests/test_a.py")
    project.write("tests/unit/test_b.py", "def test_x(): return\n")
    project.write("src/a.test.ts", one.replace("a -> b", "z -> b"))
    project.git.commit("feat(demo): 1 移す")
    assert final(capsys) == lost(f"src/a.test.ts::a -> b, c、* #2: {NO_TEST}")
    # 名前の中の ` -> ` は、名前の一部として読む
    project.accounts("src/a.test.ts::a -> b, c、* #2 -> src/a.test.ts::z -> b, c、* #2")
    assert final(capsys)[0] == 0
    project.accounts("src/a.test.ts::a -> b, c、* #2 -> src/a.test.ts::none")
    code, out, _ = final(capsys)
    reason = "`src/a.test.ts::none` は、今ある物ではありません。"
    assert (code, f"- src/a.test.ts::a -> b, c、* #2: {reason}" in out) == (1, True)
    # 名前の中の `::` も、名前の一部
    project.change("feat(demo): 2 足す", {"src/b.test.ts": "it('x::y', () => {})\n"})
    project.accounts("src/a.test.ts::a -> b, c、* #2 -> src/b.test.ts::x::y")
    assert final(capsys)[0] == 0
    # 無いファイル
    project.accounts("src/a.test.ts::a -> b, c、* #2 -> src/c.test.ts::x")
    assert "`src/c.test.ts::x` は、今ある物ではありません。" in final(capsys)[1]


def test_test_after_the_one_that_another_spec_removed(project: Project, capsys) -> None:
    one, two = "def test_x(): pass\n", "def test_y(): pass\n"
    project.begin({"tests/test_a.py": one + two, ".kiro/specs/other/spec.json": "{}"})
    project.merge(project.elsewhere("feat(other): 1 消す", {"tests/test_a.py": two}))
    project.change("feat(demo): 1 消す", {"tests/test_a.py": ""})
    assert names(capsys) == ["tests/test_a.py::test_y"]


def test_account_of_code_that_is_not_gone(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    project.accounts("app/a.py:1 -> 1.1")
    note = "4 行: app/a.py:1 は、無くなった物ではありません。検査が挙げた形と違っていないかも"
    said = f"知らせ:\n- .kiro/specs/demo/behavior.md: {note}確かめてください。\n"
    assert final(capsys) == (0, FINAL_PASSED + said, "")


def test_rewritten_line_without_an_end(project: Project, capsys) -> None:
    project.begin({"app/a.zig": "x\nfoo bar"})
    project.change("feat(demo): 1 書き換える", {"app/a.zig": "x\nfoo bar baz"})
    said = "書き換えと見なした行: app/a.zig:2 -> 2\n    - foo bar\n    + foo bar baz"
    assert reads(capsys) == (0, [said])


def test_fewer_tests_of_the_same_name(project: Project, capsys) -> None:
    without_old_tests(project)
    two = "def test_x(): pass\n"
    project.begin({"tests/test_a.py": two, "tests/test_b.py": two * 2})
    # 残っている方でなく、無くなった方の場所が出る
    project.remove("tests/test_a.py")
    project.write("tests/test_b.py", two * 2 + "y = 1\n")
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == lost(f"tests/test_a.py::test_x: {NO_TEST}")
    project.accounts("tests/test_a.py::test_x -> tests/test_b.py::test_x#2")
    assert final(capsys)[0] == 0


def test_skipped_test_is_a_lost_test(project: Project, capsys) -> None:
    project.begin({"tests/test_a.py": "def test_x(): pass\n", "a.test.js": "it('x', f)\n"})
    project.write("tests/test_a.py", "@pytest.mark.skip\ndef test_x(): pass\n")
    project.write("a.test.js", "it.skip('x', f)\n")
    project.git.commit("feat(demo): 1 止める")
    assert final(capsys)[1].splitlines()[1:3] == [
        f"- a.test.js::x: {NO_TEST}",
        f"- tests/test_a.py::test_x: {NO_TEST}",
    ]


def test_lost_test_is_found_after_the_change_went_to_main(project: Project, capsys) -> None:
    start = project.begin({"tests/test_a.py": "def test_x(): pass\n"})
    project.remove("tests/test_a.py")
    work = project.git.commit("feat(demo): 1 消す")
    project.git.checkout(start)
    project.write("app/other.py", "x = 1\n")
    project.git.commit("feat(other): 1")
    # 途中で main に入れ、main を取り込み直す
    kept = project.git.commits[work].tree
    for path, (_, data) in kept.items():
        project.write(path, data)
    project.remove("tests/test_a.py")
    project.git.commit("merge: demo", project.git.head, work)
    assert f"- tests/test_a.py::test_x: {NO_TEST}" in final(capsys)[1]


# --- 最終の段階: 残ったファイルの中から消えた行(1.1, 4.3, 5.1, 5.2, 6.1) ----------------------

LINE_FATES = (
    "書ける行き先: 移した先(例 `app/b.py「def load(」`)、このスペックの要件の番号(例 `2.3`)、"
    "`D-<番号>`、`internal: <理由>`、`commit <SHA>`。"
)


def gone(*lines: str, more: str = "") -> str:
    """消えた行のまとまりの、不合格の理由。"""
    return (
        f"行き先がありません。消えた行: {'、'.join(f'`{li}`' for li in lines)}{more}。{LINE_FATES}"
    )


KINDS = {
    "app/a.py": "def f(a):\n    if a is None:\n        return 0\n    return a\n",
    "src/a.tsx": "function f(a) {\n  if (!a) {\n    return null\n  }\n  return a\n}\n",
    "conf/a.yaml": "one: 1\ntwo:\n  three: 3\nfour: 4\n",
    "docs/a.md": "# 題\n- 一つ目\n- 二つ目\n- 三つ目\n",
    "app/Main.zig": "a\nif (b)\n  c\nd\n",
}


@pytest.mark.parametrize("path", KINDS)
def test_lost_branch_in_a_kept_file(project: Project, capsys, path: str) -> None:
    lines = KINDS[path].splitlines(keepends=True)
    project.begin({path: KINDS[path], "app/b.py": "def load(rows):\n    pass\n"})
    project.write(path, "".join([lines[0], *lines[3:]]))
    project.git.commit("feat(demo): 1 消す")
    texts = [line.strip() for line in lines[1:3]]
    assert final(capsys) == lost(f"{path}:2-3: {gone(*texts)}")
    for target in ("internal: 使われていない", "app/b.py「def load(」"):
        project.accounts(f"{path}:2-3 -> {target}")
        assert final(capsys)[0] == 0
    for target in ("app/b.py「def save(」", "app/c.py「def load(」", "app/b.py", "app/b.py::load"):
        project.accounts(f"{path}:2-3 -> {target}")
        shown = f"`{target}` は、今ある物ではありません。"
        assert final(capsys) == lost(
            f"{path}:2-3: {shown}" + gone(*texts).removeprefix("行き先がありません。")
        )


def test_lost_lines_are_grouped_by_blank_lines(project: Project, capsys) -> None:
    text = "a\nb1\n\nc1\nc2\nc3\nc4\nc5\n  \nd\n)\ne\n"
    long = "z" * 100
    sources = {"app/b.py": "x\n" + "y" * 200 + "\n", "app/c.py": f"x\n{long}\nq1\nq2\n"}
    project.begin({"app/a.py": text, **sources})
    project.write("app/a.py", "a\ne\n")
    project.write("app/b.py", "x\n")
    project.write("app/c.py", "x\n")
    project.git.commit("feat(demo): 1 消す")
    assert final(capsys) == lost(
        f"app/a.py:2: {gone('b1')}",
        f"app/a.py:4-8: {gone('c1', 'c2', 'c3', more='(ほか 2 行)')}",
        f"app/a.py:10-11: {gone('d')}",
        f"app/b.py:2: {gone('y' * 100 + '…')}",
        f"app/c.py:2-4: {gone(long, 'q1', 'q2')}",
    )
    # 消した途中のコミットでも、同じ検査が同じ物を見つける
    project.accounts("app/a.py:2 -> internal: 使われていない", "app/a.py:4-8 -> 1.1")
    code, out, _ = final(capsys)
    reason = "`1.1` は、このスペックの要件にありません。"
    assert (code, out.splitlines()[1].startswith(f"- app/a.py:4-8: {reason}")) == (1, True)


def test_rewritten_lines(project: Project, capsys) -> None:
    def rewritten_as(old: str, new: str) -> list[str]:
        project.write("app/a.zig", "top\n" + old + "end\n")
        project.restart()
        project.write("app/a.zig", "top\n" + new + "end\n")
        project.git.commit("feat(demo): 1 書き換える")
        _, out, _ = final(capsys)
        return [line.split(": ")[0] for line in out.splitlines() if line.startswith("- app/a.zig")]

    # 語が全部残っていれば、足しても、並べ替えても、書き換えと見る
    assert rewritten_as("f(a, b)\n", "return f(b, a, c)\n") == []
    assert rewritten_as("役を選ぶ foo_$1\n", "foo_$1 で 役を選ぶ、。\n") == []
    assert rewritten_as("}\n", "") == []
    # 語か演算子が 1 つでも消えれば、消えた行と見る
    assert rewritten_as("if a and b:\n", "if a:\n") == ["- app/a.zig:2"]
    assert rewritten_as("if a < b\n", "if a <= b\n") == ["- app/a.zig:2"]
    assert rewritten_as("if !a\n", "if a\n") == ["- app/a.zig:2"]
    assert rewritten_as("役を選ぶ\n", "役を選び直す\n") == ["- app/a.zig:2"]
    assert rewritten_as("naïve\n", "x\n") == ["- app/a.zig:2"]
    # 足された行 1 つは、消えた行 1 つの書き換えた先にしかならない
    assert rewritten_as("f(a)\nf(a)\n", "f(a, b)\n") == ["- app/a.zig:2-3"]
    assert rewritten_as("f(a)\n\nf(a)\n", "f(a, b)\n") == ["- app/a.zig:4"]


def test_many_files_are_read_at_once(project: Project, capsys) -> None:
    """サブモジュールのように中身の無い物があっても、1 度に読んだ中身を取り違えない。"""
    project.git.links.add("vendor/x")
    files_now = {f"app/m{n}.py": f"a = {n}\nb{n} = 1\n" for n in range(12)}
    project.begin({**files_now, "vendor/x": f"Subproject commit {'1' * 40}\n"})
    calls = len(project.git.calls)
    less = {path: text.partition("\n")[0] + "\n" for path, text in files_now.items()}
    project.change("feat(demo): 1", {**less, "vendor/x": f"Subproject commit {'2' * 40}\n"})
    found = [line.split(": ")[0] for line in final(capsys)[1].splitlines()[1:-1]]
    assert found == [f"- app/m{n}.py:2" for n in (0, 1, 10, 11, *range(2, 10))]
    reads = [call for call in project.git.calls[calls:] if "cat-file" in call]
    assert len(reads) < 6


def test_lines_without_an_end_and_with_late_nulls(project: Project, capsys) -> None:
    """改行で終わらないファイルと、git が文書と見る、後ろの方に NUL のあるファイル。"""
    long = "x = 1\n" * 1500
    project.begin({"app/a.py": "a = 1\nb = 1", "app/b.zig": f"{long}y\0\0\nz\n"})
    project.change("feat(demo): 1", {"app/a.py": "a = 1\nc = 2", "app/b.zig": f"{long}y\0\0\n"})
    assert names(capsys) == ["app/a.py:2", "app/b.zig:1502"]
    # 足された行が、`\\` の行の後ろから読まれる
    project.change("feat(demo): 2", {"app/a.py": "a = 1\nb = 1, 2", "app/b.zig": long})
    assert names(capsys) == ["app/b.zig:1501-1502"]


def test_files_outside_the_project(mem_dir: Path, monkeypatch, capsys) -> None:
    """プロジェクトの外の、同じ場所に見えるファイルは、別の物。"""
    top = mem_dir / "project"
    project = new_project(top, monkeypatch, "services/shop")
    files.make_dir(top / "app")
    files.write_text_atomic(top / "app/a.py", "b = 1\nc = 1\n")
    project.begin({"app/a.py": "a = 1\nb = 1\n"})
    files.write_text_atomic(top / "app/a.py", "c = 1\n")
    outside = project.git.commit("直す")
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    assert names(capsys) == ["app/a.py:2"]
    project.accounts(f"app/a.py:2 -> commit {outside[:7]}")
    code, out, _ = final(capsys)
    assert (code, "は、この物を消していません。" in out) == (1, True)


def test_deleted_file_is_counted_by_lines(project: Project, capsys) -> None:
    sources = {"app/a.py": "a = 1\n\nb = 2\n", "app/b.sh": "}\n", "app/c.py": "c = 1\nd = 1\n"}
    project.begin(sources)
    for path in ("app/a.py", "app/b.sh"):
        project.remove(path)
    project.write("app/c.py", "d = 1\n")
    project.git.commit("feat(demo): 1 消す")
    kept = f"app/c.py:1: {gone('c = 1')}"
    assert final(capsys) == lost(
        f"app/b.sh: {GONE}",
        f"app/a.py:1: {gone('a = 1')}",
        f"app/a.py:3: {gone('b = 2')}",
        kept,
    )
    project.question(1)
    project.approve(requirements(removals=["D-1: 数(Q-01)"]), baseline_start=project.git.first)
    # ファイルごと無くなった物だけを、`*` でまとめられる
    project.accounts("app/a.py:* -> D-1", "app/b.sh -> D-1", "app/c.py:* -> D-1")
    star = (
        ".kiro/specs/demo/behavior.md: 6 行: `*` を使えるのは、ファイルごと無くなった物と、"
        "現行仕様の条件だけです: app/c.py:* -> D-1"
    )
    assert final(capsys) == lost(star, kept)
    project.accounts("app/a.py:* -> internal: 使わない", "app/b.sh -> D-1", "app/c.py:1 -> D-1")
    code, out, _ = final(capsys)
    star = "4 行: `*` を使えるのは、行き先が `D-<番号>` のときだけです: app/a.py:* -> internal:"
    assert (code, f"behavior.md: {star}" in out) == (1, True)


# --- 最終の段階: 移動とコメントの見分けと、数えない物(5.1) ------------------------------------

LONG = "def load_all_the_rows(table):\n    return table.rows\n"


def test_moved_lines(project: Project, capsys) -> None:
    text = f"a = 1\n\n\n# 読む\n{LONG}b = 1\n"
    project.begin({"app/a.py": text, "docs/a.md": f"題\n{LONG}"})
    project.write("app/a.py", "a = 1\nb = 1\n")
    project.write(
        "app/b.py", "class A:\n    def load_all_the_rows(table):\n\n        return table.rows\n"
    )
    project.write("docs/a.md", "題\n")
    project.write("docs/b.txt", f"{LONG}")
    project.git.commit("feat(demo): 1 移す")
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == [
        "移動と見なした行: app/a.py:5-6 -> app/b.py:2-4「def load_all_the_rows(table):」",
        "移動と見なした行: docs/a.md:2-3 -> docs/b.txt:1-2「def load_all_the_rows(table):」",
        "コメントの行を除いた場所: app/a.py:4",
    ]


@pytest.mark.parametrize(
    "path", ["docs/b.md", "tests/b.py", ".kiro/specs/demo/b.py", ".kiro/baseline/a/b.py"]
)
def test_lines_do_not_move_to_other_kinds_of_files(project: Project, capsys, path: str) -> None:
    project.begin({"app/a.py": f"a = 1\n{LONG}"})
    project.write("app/a.py", "a = 1\n")
    project.write(path, LONG)
    project.git.commit("feat(demo): 1 移す")
    assert final(capsys)[1].splitlines()[1].startswith("- app/a.py:2-3: 行き先がありません。")


def moved(project: Project, capsys, old: str, new: str) -> list[str]:
    """app/a.zig から old を消し、app/b.zig に new を足したときの、無くなった物の場所。"""
    project.write("app/a.zig", "top\n" + old)
    project.write("app/b.zig", "top\n")
    project.restart()
    project.write("app/a.zig", "top\n")
    project.write("app/b.zig", "top\n" + new)
    project.git.commit("feat(demo): 1 移す")
    lines = final(capsys)[1].splitlines()
    return [line.split(": ")[0] for line in lines if line.startswith("- app/a.zig")]


def test_short_runs_are_not_moves(project: Project, capsys) -> None:
    # 英数字と日本語の文字を合わせて 20 から、移動と見る
    assert moved(
        project, capsys, "f(abcdefghi, 0123456, 日本)\n", "f(abcdefghi, 0123456, 日本)\n"
    ) == ["- app/a.zig:2"]
    assert (
        moved(project, capsys, "f(abcdefghi, 01234567, 日本)\n", "f(abcdefghi, 01234567, 日本)\n")
        == []
    )
    # 並びが途切れると、それぞれの長さで見る
    ten = [f"{c * 10}\n" for c in "abc"]
    assert moved(project, capsys, ten[0] + ten[1], ten[0] + "x\n" + ten[1]) == ["- app/a.zig:2-3"]
    assert moved(project, capsys, ten[0] + "x\n" + ten[1], ten[0] + ten[1]) == ["- app/a.zig:2-4"]
    # 空白の違いは見ない
    text = "f(abcdefghi, 01234567, 日本)\n"
    assert moved(project, capsys, text, text.replace(", ", ",")) == []
    # 記号だけの行も並びに入る。並びは、語のある行から始まる
    assert moved(project, capsys, f"}}\n{ten[0]}}}\n{ten[1]}", f"{ten[0]}}}\n{ten[1]}") == []
    # 短い並びを見つけても、その中から始まる長い並びを探す
    new = f"aa\nbb\n---\nbb\n{ten[2]}{ten[0]}"
    moved(project, capsys, f"aa\nbb\n{ten[2]}{ten[0]}", new)
    assert reads(capsys)[1] == ["移動と見なした行: app/a.zig:3-5 -> app/b.zig:5-7「bb」"]
    # 移した行の残りを、別の場所に移したとは見ない
    two = [f"{c * 20}\n" for c in "ab"]
    assert moved(project, capsys, "".join(two), f"{''.join(two)}---\n{two[1]}") == []
    assert reads(capsys)[1] == [f"移動と見なした行: app/a.zig:2-3 -> app/b.zig:2-3「{'a' * 20}」"]
    # いちばん長い並びを選ぶ
    three = "".join(ten)
    assert moved(project, capsys, three, ten[0] + ten[1] + "x\n" + three) == []
    assert reads(capsys)[1] == ["移動と見なした行: app/a.zig:2-4 -> app/b.zig:5-7「aaaaaaaaaa」"]


def test_added_line_is_used_once(project: Project, capsys) -> None:
    text = "f(abcdefghi, 01234567, 日本)\n"
    assert moved(project, capsys, f"{text}\n{text}", text) == ["- app/a.zig:4"]
    # 移動に使った行は、書き換えた先にならない
    project.write("app/c.zig", f"top\n{text}\ng(abcdefghi)\nend\n")
    project.restart()
    project.write("app/a.zig", "")
    project.write("app/b.zig", "")
    project.write("app/c.zig", f"top\n{text.replace('f(', 'g(')}end\n")
    project.git.commit("feat(demo): 1 書き換える")
    assert "- app/c.zig:2: " in final(capsys)[1]


COMMENTS = {
    "app/a.py": ('x = "# a"  # b\n', "# x = 1\n", 'y = """\n# z\n"""\n'),
    "src/a.ts": ('x = "// a" // b\n', "// x = 1\n", "y = `\n// z\n`\n"),
    "src/a.jsx": ("x = 'a' // b\n", "{/* x = 1\n x */}\n", "<a>http://b.c</a>\n"),
    "src/a.css": (".x { a: b } /* c */\n", "/* .x\n y */\n", '.y { a: "/* z */" }\n//z {}\n'),
    "app/a.sh": ("x a # b\n", "  # x a\n", 'x "a # b"\n'),
    "app/a.yaml": ("x: a # b\n", "# x: a\n", "y: ' # b'\n"),
    "app/a.toml": ("x = 1 # b\n", "# x = 1\n", 'y = "\\" # b"\n'),
}


@pytest.mark.parametrize("path", COMMENTS)
def test_comments(project: Project, capsys, path: str) -> None:
    def places(old: str, new: str) -> list[str]:
        project.write(path, f"{top}{old}{end}")
        project.restart()
        project.write(path, f"{top}{new}{end}")
        project.git.commit("feat(demo): 1 消す")
        lines = final(capsys)[1].splitlines()
        return [line.split(": ")[0][2:] for line in lines if line.startswith(f"- {path}")]

    code, comment, text = COMMENTS[path]
    top, end = ("/* 0 */\n", "/* 9 */\n") if path.endswith("css") else ("# 0\n", "# 9\n")
    top, end = ("// 0\n", "// 9\n") if path[-2:] in ("ts", "sx") else (top, end)
    assert places(comment, "") == []
    last = 1 + comment.count("\n")
    place = "2" if last == 2 else f"2-{last}"
    assert reads(capsys)[1] == [f"コメントの行を除いた場所: {path}:{place}"]
    # 文字列の中の印は、コメントではない
    last = 1 + text.count("\n")
    assert places(text, "") == [f"{path}:2" if last == 2 else f"{path}:2-{last}"]
    # コードの行をコメントに変えると、消えたと数える。コードの後ろに付けたときも同じ
    mark = code.replace(" # b", "").replace(" // b", "").replace(" /* c */", "")
    end_mark = " */\n" if path.endswith(("css", "jsx")) else "\n"
    assert places(mark, comment[:3] + mark[:-1] + end_mark) == [f"{path}:2"]
    assert places(code, code.replace("b", "b c").replace("c", "c b")) == []


# コメントに見えて、コメントとは限らない行(前の行、その行、後の行)
NOT_COMMENTS = {
    "app/a.sh": ('usage="\n', "# --force x\n", '"\n'),
    "app/b.sh": ("x 'a\n", "# x\n", "'\n"),
    "app/a.yaml": ('a: "b\n', "  # x\n", '  c"\n'),
    "app/c.sh": ('x "a\n', "# x\n", "y\n"),
    "app/d.sh": ("x \\\n", "  --force\n", "y\n"),
    "src/a.ts": ("const re = /[/*]/;\n", "if (a) stop();\n", "f(); /* x */\n"),
    "src/c.ts": ("const x = `${f(`a`)}\n", "// x\n", "`\n"),
    "src/a.tsx": ("<p>\n", "// 注意: 消せません\n", "</p>\n"),
    "src/b.tsx": ("<p>{a}\n", "// 注意\n", "</p>\n"),
    "src/d.tsx": ("<p>\n", "// 注意\n", "{a}</p>\n"),
    "src/c.jsx": ("<p>\n文\n", "// 注意\n", "続き</p>\n"),
}


@pytest.mark.parametrize("path", NOT_COMMENTS)
def test_lines_that_may_not_be_comments(project: Project, capsys, path: str) -> None:
    before, line, after = NOT_COMMENTS[path]
    project.begin({path: before + line + after})
    project.change("feat(demo): 1", {path: before + after})
    [place] = [one for one in final(capsys)[1].splitlines() if one.startswith(f"- {path}")]
    assert place.split(": ")[0] == f"- {path}:{before.count(chr(10)) + 1}"


# コメントと見分けられる行
KNOWN_COMMENTS = {
    "app/a.py": ("a = 1\n\x0c\n", "# x\n", "b = 2\n"),
    "app/b.py": ("a = 1\rb = 2\n", "# x\n", "c = 3\n"),
    "app/a.sh": ("x \"a\" 'b' # it's\ny \\\n  z\n", "# don't\n", "z\n"),
    "src/a.ts": ("const re = /[/*]/;\nf(a / b, /`/);\n", "// x\n", "g(c) / 2 / 1;\n"),
    "src/b.ts": ("const x = `${f(`a`)} ${{ b: 1 }.b}`;\n", "/* x */\n", "g();\n"),
    "src/d.ts": ("if (a) /`/.test(b)\n", "// x\n", "f(`a`)\n"),
    "src/c.ts": ("return /'/.test(a)\n", "// x\n", "f<T>()\n"),
    "src/f.ts": ("/`/.test(a)\n", "// x\n", "f(`a`)\n"),
    "src/g.ts": ("return /`/.test(a)\n", "// x\n", "f(`a`)\n"),
    "src/h.ts": ("// 0\n/`/.test(a)\n", "// x\n", "f(`a`)\n"),
    "src/a.tsx": ("const f = () =>\n", "// x\n", "  g(a);\n"),
    "src/b.tsx": ("f(a);\n", "// x\n", "const [b] = c<d>();\n"),
    "src/c.tsx": ("return (\n<p>\n", "{/* x */}\n", "</p>\n);\n"),
    "src/d.tsx": ("", "// x\n// y\n", "import a;\n"),
    "src/e.tsx": ("import 'a'\n", "// x\n", "f()\n"),
    "src/f.tsx": ("<p></p>;\nf(a);\n", "// x\n", "const b = <p></p>\n"),
    "src/i.ts": ("a = 1;\n// 0\nb = 2;\n", "// x\n", "c = 3;\n"),
    "app/b.sh": ('x ""\n', "# x\n", "y\n"),
}


@pytest.mark.parametrize("path", KNOWN_COMMENTS)
def test_lines_that_are_comments(project: Project, capsys, path: str) -> None:
    before, line, after = KNOWN_COMMENTS[path]
    project.begin({path: before + line + after})
    project.change("feat(demo): 1", {path: before + after})
    assert final(capsys)[0] == 0
    first = before.count("\n") + 1
    last = first + line.count("\n") - 1
    place = f"{first}" if first == last else f"{first}-{last}"
    assert reads(capsys)[1] == [f"コメントの行を除いた場所: {path}:{place}"]


@pytest.mark.parametrize("value", ["a", "f(a)", "{ a }"])
def test_word_left_only_after_a_division(project: Project, capsys, value: str) -> None:
    """割り算の `/` を正規表現の始まりと読むと、後ろのコメントの中の語が、コードの語に見える。"""
    project.begin({"src/a.ts": f"{value} / b\n"})
    project.change("feat(demo): 1", {"src/a.ts": f"{value} / 1 // b\n"})
    assert final(capsys)[1].splitlines()[1].startswith("- src/a.ts:1: 行き先がありません。")


def test_words_in_the_code_and_in_the_comment(project: Project, capsys) -> None:
    """コードの語だけを除いた物と、コメントの語を除いた物を、取り違えない。"""
    long = "a = 1\n" * 3
    project.begin({"app/a.py": f"{long}y = b  # b\n", "app/b.py": "x = (c)  #\nz = 1\n"})
    project.change("feat(demo): 1", {"app/b.py": "x = c\nz = 1\n"})
    assert final(capsys)[0] == 0
    project.change("feat(demo): 2", {"app/a.py": f"{long}y = 1  # b b\n"})
    assert names(capsys) == ["app/a.py:4"]


# 文字の読み方が違う物、行の終わりが `\r` の物、行の途中に改ページのある物
PYTHON_TEXTS = {
    b'# -*- coding: latin-1 -*-\nNAME = "caf\xe9"\nb = 1\n': ["1-3"],
    b"a = 1\r# x\rb = 2\nc = 3\n": ["1-2"],
    b"a = 1\n\x0c\n# x\nb = 2\n": ["1", "3-4"],
}


@pytest.mark.parametrize("text", PYTHON_TEXTS)
def test_python_that_is_read_in_other_ways(project: Project, capsys, text: bytes) -> None:
    project.begin({"app/a.py": text})
    project.change("feat(demo): 1", {"app/a.py": b"# y\n"})
    out = final(capsys)[1]
    assert re.findall(r"^- app/a\.py:(\S+): ", out, re.MULTILINE) == PYTHON_TEXTS[text]


STRANGE = ('a"b.py', "b\\c.py", "c\td.py", "e\x1b f.py", "g h.py")


def test_names_that_git_quotes(project: Project, capsys) -> None:
    text = "".join(f"f{n}()\n" for n in range(8))
    project.begin({"a.py": "a = 1\n", **dict.fromkeys(STRANGE, text), 'i"j.png': b"\0a"})
    project.change("feat(demo): 1", {'i"j.png': b"\0b"})
    assert reads(capsys)[1] == ['中身を読めないファイルの変更: i"j.png']
    changes = dict.fromkeys(STRANGE, text.replace("f7()\n", ""))
    project.change("feat(demo): 1", {"a.py": "a = 1\nb = 1\n", **changes})
    out = final(capsys)[1]
    assert [f"- {path}:8: " in out for path in STRANGE] == [True] * len(STRANGE)


def test_files_whose_comments_are_not_known(project: Project, capsys) -> None:
    texts = {
        "app/a.sh": "cat <<E\n# x\nE\n",
        "app/b.yaml": "a: |\n  # x\n",
        "app/c.toml": "a = '''\n# x\n'''\n",
        "app/d.py": "def f(:\n# x\n",
        "app/e.go": "a\n// x\n",
        "docs/f.md": "a\n# x\n",
        "app/g.py": "#!/usr/bin/env python\n# x\n",
    }
    project.begin(texts)
    for path, text in texts.items():
        project.write(path, text.replace("# x\n", "").replace("// x\n", ""))
    project.write("app/g.py", "# x\n")
    project.git.commit("feat(demo): 1 消す")
    found = [line.split(": ")[0] for line in final(capsys)[1].splitlines()[1:-1]]
    assert found == [f"- {path}:{1 if 'g.py' in path else 2}" for path in sorted(texts)]
    # 種類の分からないファイルでも、コメントに変えた行は書き換えと見ない
    project.write("app/h.go", "f(a)\ng(b)\n")
    project.restart()
    project.write("app/h.go", "// f(a)\nh(c) // g(b)\n")
    project.git.commit("feat(demo): 2 書き換える")
    assert "- app/h.go:1-2: " in final(capsys)[1]


def test_things_that_are_only_listed(project: Project, capsys) -> None:
    without_old_tests(project)
    project.baseline("list", {4: [ONE]})
    sources = {
        "app/a.ts": "f(\n  a,\n)\ng()\nh()\nif (a)\n  b()\n\nc()\n\nd = 1\n",
        "app/i.png": b"\0a",
        "app/uv.lock": "a\n",
        "uv.lock": "a\n",
        "tests/conftest.py": "a = 1\nb = 1\nc = 1\nd = 1\ne = 1\n",
        "tests/run.sh": "run\n",
        "tests/test_a.py": "def test_a():\n    pass\n",
    }
    project.begin(sources)
    project.write("app/a.ts", "f(\n  a,\ng()\nh()\n)\nif (a)\n    b()\n\n  c()\n\nd = 1\n")
    project.write("app/i.png", b"\0b")
    project.write("app/uv.lock", "b\n")
    project.remove("uv.lock")
    project.write("tests/conftest.py", "b = 1\n")
    project.write("tests/run.sh", "walk\n")
    project.write("tests/test_a.py", "@skipif(True)\ndef test_a():\n    pass\n\n\nx = 1  # xfail\n")
    project.write(".kiro/baseline/list/requirements.md", "")
    project.git.commit("feat(demo): 1 直す")
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == [
        "語の無い行として除いた場所: app/a.ts:3",
        "ロックファイルの変更: app/uv.lock",
        "ロックファイルの変更: uv.lock",
        "中身を読めないファイルの変更: app/i.png",
        "空白だけの変更: app/a.ts:7、9",
        "テストのファイルの中で消えた行: tests/conftest.py:1、3-5",
        "テストのファイルの中で消えた行: tests/run.sh:1",
        "テストを実行しない指定が足されたテストのファイル: tests/test_a.py:1、6",
        "名前を読めない言語のテストのファイル: tests/run.sh",
        "このスペックが変えた現行仕様の書類: .kiro/baseline/list/requirements.md",
        "前の版のテストは確かめていません(端末が要る):\n    tests/test_a.py::test_a",
    ]


def test_baselines_changed_by_other_specs_are_not_listed(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    project.write(".kiro/baseline/list/design.md", "a\n")
    project.git.commit("feat(demo-two): 1 直す")
    project.write(".kiro/baseline/chat/design.md", "a\n")
    project.git.commit("直す")
    assert reads(capsys) == (0, [])
    project.write(".kiro/baseline/list/design.md", "b\n")
    project.git.commit("docs(demo)!: 1 直す")
    assert reads(capsys)[1] == ["このスペックが変えた現行仕様の書類: .kiro/baseline/list/design.md"]


def test_approved_document_without_a_line_end(project: Project, capsys) -> None:
    start = project.git.commit("始める前")
    project.question(1)
    text = requirements(removals=["D-1: 役を選べなくなる(Q-01)"]).rstrip()
    project.approve(text, baseline_start=start)
    assert (final(capsys)[0], reads(capsys)[1]) == (0, [])


def test_only_test_files_have_tests(project: Project, capsys) -> None:
    text = "def test_x():\n    pass\n"
    project.begin({"app/a.py": text, ".kiro/specs/demo/test_a.py": text})
    project.change("feat(demo): 1", {"app/a.py": "", ".kiro/specs/demo/test_a.py": ""})
    assert names(capsys) == ["app/a.py:1-2"]


def test_test_that_stays_is_paired_with_itself(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({B: case("test_x")})
    project.change("feat(demo): 1", {A: case("test_x"), B: case("test_x") + case("test_y")})
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == []


# --- 最終の段階: 別のスペックだけが消した物(5.1) ----------------------------------------------

SHARED = {
    "app/a.py": "a = 1\nb = 1\nc = 1\n",
    "tests/test_a.py": "def test_x():\n    pass\n",
    "app/__init__.py": "",
    "bin/run": "x\n",
    ".kiro/specs/other/spec.json": "{}",
}
DROPPED = {"app/a.py": "a = 1\nc = 1\n", "tests/test_a.py": "", "app/__init__.py": None}
ALL_LOST = ["tests/test_a.py::test_x", "app/__init__.py", "bin/run:mode", "app/a.py:2"]


def names(capsys) -> list[str]:
    """無くなった物の名前。"""
    return [
        line[2:].split(": 行き先がありません。")[0]
        for line in final(capsys)[1].splitlines()
        if ": 行き先がありません。" in line
    ]


def test_what_only_another_spec_removed_is_not_counted(project: Project, capsys) -> None:
    project.begin(SHARED, "bin/run")
    other = project.elsewhere("feat(other): 1 消す", DROPPED, "bin/run")
    project.merge(other)
    assert final(capsys) == (0, FINAL_PASSED, "")
    who = f"(コミット {other[:7]})"
    assert reads(capsys)[1] == [
        "テストのファイルの中で消えた行: tests/test_a.py:1-2",
        f"別のスペックだけが消したので除いた物: tests/test_a.py::test_x{who}",
        f"別のスペックだけが消したので除いた物: app/a.py:2{who}",
        f"別のスペックだけが消したので除いた物: app/__init__.py{who}",
        f"別のスペックだけが消したので除いた物: bin/run:mode{who}",
    ]


@pytest.mark.parametrize("subject", ["直す", "feat: 1", "feat(gone): 1", "Feat (other): 1"])
def test_commits_that_do_not_name_another_spec(project: Project, capsys, subject: str) -> None:
    project.begin(SHARED, "bin/run")
    project.merge(project.elsewhere(subject, DROPPED, "bin/run"))
    assert names(capsys) == ALL_LOST


def test_other_specs_on_the_branch_itself(project: Project, capsys) -> None:
    project.begin(SHARED, "bin/run")
    project.change("feat(other): 1 消す", DROPPED, "bin/run")
    assert names(capsys) == ALL_LOST


def test_what_this_spec_removed_too(project: Project, capsys) -> None:
    project.begin(SHARED, "bin/run")
    other = project.elsewhere("feat(other): 1 消す", DROPPED, "bin/run")
    # このスペックのコミットは、どちらの側から入っても数える
    project.merge(project.elsewhere("feat(demo): 1 消す", DROPPED, "bin/run"))
    project.merge(other)
    assert names(capsys) == ALL_LOST


def test_what_the_merge_removed(project: Project, capsys) -> None:
    project.begin(SHARED, "bin/run")
    more = {"app/a.py": "a = 1\nb = 1\nc = 1\nd = 1\n", "tests/test_a.py": "x = 1\n" + PY_TESTS}
    project.change("feat(demo): 1 足す", more)
    other = project.elsewhere("feat(other): 1", {"app/a.py": "a = 1\nb = 1\nc = 1\ne = 1\n"})
    project.merge(other, {"app/a.py": "a = 1\nc = 1\n", "app/__init__.py": None})
    # ほかのスペックが足した行も、マージの中で落としている
    late = f"{other[:7]}:app/a.py:4"
    assert names(capsys) == ["tests/test_a.py::test_x", "app/__init__.py", "app/a.py:2", late]


def test_only_as_many_as_the_other_spec_removed(project: Project, capsys) -> None:
    text = "k1\ng(a)\nk2\nk3\ng(a)\nk4\nk5\n"
    tests = "def test_x(): pass\n"
    sources = {"app/a.py": text, "tests/test_a.py": tests * 3, ".kiro/specs/other/spec.json": "{}"}
    project.begin(sources)
    less = {"app/a.py": "k1\nk2\nk3\ng(a)\nk4\nk5\n", "tests/test_a.py": tests * 2}
    project.merge(project.elsewhere("feat(other): 1 消す", less))
    assert names(capsys) == []
    # 残った行の場所を変えると、差分では 2 行が消える。別のスペックが消したのは 1 行だけ
    project.change("feat(demo): 1 移す", {"app/a.py": "k1\nk2\nk3\nk4\nk5\ng(a)\n"})
    assert names(capsys) == ["app/a.py:5"]
    project.change("feat(demo): 2 消す", {"tests/test_a.py": tests})
    assert names(capsys) == ["tests/test_a.py::test_x#2", "tests/test_a.py::test_x#3", "app/a.py:5"]


# --- 最終の段階: 行き先の `commit <SHA>`(5.1, 5.2) -------------------------------------------


def test_fate_of_what_another_change_removed(project: Project, capsys) -> None:
    project.begin(SHARED, "bin/run")
    sha = project.change("直す", DROPPED, "bin/run")
    project.change("feat(demo): 1 足す", {"app/b.py": "b = 1\n"})
    for name in (sha[:7], sha):
        project.accounts(*(f"{key} -> commit {name}" for key in ALL_LOST))
        assert final(capsys) == (0, FINAL_PASSED, "")
        assert reads(capsys)[1][-4:] == [
            f"行き先を確かめる物: tests/test_a.py::test_x -> commit {name}",
            f"行き先を確かめる物: app/__init__.py -> commit {name}",
            f"行き先を確かめる物: bin/run:mode -> commit {name}",
            f"行き先を確かめる物: app/a.py:2 -> commit {name}\n    b = 1",
        ]


def test_commits_that_did_not_remove_it(project: Project, capsys) -> None:
    start = project.begin(SHARED, "bin/run")
    ours = project.change("feat(demo): 1 消す", DROPPED, "bin/run")
    other = project.change("直す", {"app/a.py": "c = 1\n", "app/b.py": "b\n", "bin/run": "x\ny\n"})
    range_ = "は、スペック開始時点から今までの間のコミットではありません。"
    for name, reason in {
        start[:7]: range_,
        "ffffff1": range_,
        ours[:7]: "は、このスペックのコミットです。",
        other[:7]: "は、この物を消していません。",
    }.items():
        keys = [*ALL_LOST[:3], "app/a.py:1-2"]
        project.accounts(*(f"{key} -> commit {name}" for key in keys))
        code, out, _ = final(capsys)
        found = [line[2:].partition("。")[0] for line in out.splitlines()[1:5]]
        # 行のまとまりは、消えた行の全部を、そのコミットが消していなければならない
        assert (code, found) == (1, [f"{key}: `commit {name}` {reason[:-1]}" for key in keys])


# --- 最終の段階: ほかのスペックがあとから足した物(5.1, 5.2) ----------------------------------

BASE = {
    "app/a.py": "a = 1\nshared = load()\nb = 1\n",
    "app/m.py": "m1 = 1\nm2 = 2\n",
    "tests/test_a.py": "def test_a(): pass\n",
    ".kiro/specs/other/spec.json": "{}",
}
TEXT = BASE["app/a.py"]
NEW = {
    "app/a.py": TEXT + "added = load()\n",
    "tests/test_a.py": "def test_a(): pass\ndef test_new(): pass\n",
}
OLD = {path: BASE[path] for path in NEW}
OTHER, OURS = "feat(other): 1 足す", "feat(demo): 1 消す"
LOST_NEW = ["tests/test_a.py::test_new", "app/a.py:4"]


def dropped_in_a_merge(project: Project) -> list[str]:
    project.merge(project.elsewhere(OTHER, NEW), OLD)
    return LOST_NEW


def dropped_after_a_fast_forward(project: Project) -> list[str]:
    project.change(OTHER, NEW)
    project.change(OURS, OLD)
    return LOST_NEW


def dropped_after_a_rebase(project: Project) -> list[str]:
    start = project.git.first
    project.git.checkout(start)
    project.change(OTHER, NEW)
    project.approve(requirements(), baseline_start=start)
    project.change(OURS, OLD)
    return LOST_NEW


def dropped_one_of_the_same_lines(project: Project) -> list[str]:
    project.merge(project.elsewhere(OTHER, {"app/a.py": TEXT + "shared = load()\n"}))
    project.change(OURS, {"app/a.py": TEXT})
    return ["app/a.py:4"]


def dropped_from_the_file_it_moved_to(project: Project) -> list[str]:
    project.merge(project.elsewhere(OTHER, {"app/m.py": None, "app/n.py": BASE["app/m.py"]}))
    project.change(OURS, {"app/n.py": "m1 = 1\n"})
    return ["app/n.py:2"]


def dropped_by_a_commit_without_a_name(project: Project) -> list[str]:
    project.change(OTHER, NEW)
    project.change("直す", OLD)
    return LOST_NEW


def dropped_file(project: Project) -> list[str]:
    project.merge(project.elsewhere(OTHER, {"app/new/__init__.py": "", "app/i.png": b"\0a"}))
    project.change(OURS, {"app/new/__init__.py": None, "app/i.png": None})
    return ["app/i.png", "app/new/__init__.py"]


def dropped_mode(project: Project) -> list[str]:
    project.change(OTHER, {"bin/new": "x\n"})
    files.chmod(project.root / "bin/new", 0o755)
    project.git.commit("feat(other): 2")
    project.change(OURS, {}, "bin/new")
    return ["bin/new:mode"]


def dropped_on_the_other_side(project: Project) -> list[str]:
    other = project.elsewhere(OTHER, NEW)
    project.merge(project.elsewhere(OURS, OLD, base=other))
    return LOST_NEW


@pytest.mark.parametrize(
    "drop",
    [
        dropped_in_a_merge,
        dropped_after_a_fast_forward,
        dropped_after_a_rebase,
        dropped_one_of_the_same_lines,
        dropped_from_the_file_it_moved_to,
        dropped_by_a_commit_without_a_name,
        dropped_file,
        dropped_mode,
        dropped_on_the_other_side,
    ],
)
def test_what_another_spec_added_later(project: Project, capsys, drop) -> None:
    project.begin(BASE)
    expected = drop(project)
    found = names(capsys)
    # 左には、物を足した側のコミットの短い SHA が付く
    assert [name.partition(":")[2] for name in found] == expected
    [sha] = {name.partition(":")[0] for name in found}
    assert project.git.commits[sha.ljust(40, "a")].subject.startswith("feat(other): ")
    project.accounts(*(f"{name} -> internal: 使われていない" for name in found))
    assert final(capsys)[0] == 0


def test_taking_in_another_spec_loses_nothing(project: Project, capsys) -> None:
    project.begin(BASE)
    other = project.elsewhere(OTHER, {**NEW, "app/__init__.py": ""})
    project.merge(other)
    project.change("feat(demo): 1 足す", {"app/a.py": NEW["app/a.py"] + "mine = 1\n"})
    # このスペックが足した物は、始める前からある動きではない
    project.merge(project.elsewhere("feat(other): 2", {"app/m.py": "m1 = 1\nm2 = 3\n"}, base=other))
    project.change("feat(demo): 2 直す", {"app/a.py": NEW["app/a.py"]})
    assert final(capsys) == (0, FINAL_PASSED, "")


def test_one_loss_is_listed_once(project: Project, capsys) -> None:
    project.begin(BASE)
    added = {"app/__init__.py": "", "app/c.py": "added = load()\n"}
    first = project.elsewhere(OTHER, {**NEW, **added})
    project.merge(first)
    second = project.elsewhere("feat(other): 2", {"app/b.py": "x = 1\n"}, base=first)
    project.merge(second)
    project.change(OURS, {**OLD, "app/__init__.py": None, "app/c.py": "", "app/m.py": "m2 = 2\n"})
    # 文が同じでも、足された場所の違う行は、別に数える
    late = f"{first[:7]}:"
    assert names(capsys) == [
        f"{late}tests/test_a.py::test_new",
        f"{late}app/__init__.py",
        "app/m.py:1",
        f"{late}app/a.py:4",
        f"{late}app/c.py:1",
    ]


def test_each_file_and_mode_is_counted(project: Project, capsys) -> None:
    """同じコミットが足した物でも、ファイルごと、権限ごとに数える。"""
    start = project.begin(BASE)
    back = project.git.head
    project.git.checkout(start)
    project.write("bin/a", b"\0a")
    files.chmod(project.root / "bin/a", 0o755)
    lines = {"app/p.py": "p1()\np2()\n", "app/q.py": "q1()\n"}
    other = project.change(OTHER, {"app/one.py": "", "app/two.py": "", **lines})
    # 1 つ目の側には、two.py と、bin/a の実行の権限と、p2・q1 の行が無い
    less = {"app/two.py": None, "app/p.py": "p1()\n", "app/q.py": None}
    first = project.change("feat(gone): 1", less, "bin/a")
    project.git.checkout(back)
    project.merge(first)
    second = project.elsewhere("feat(other): 3", {"app/z.py": "z = 1\n"}, base=other)
    project.merge(second)
    project.change(OURS, {"app/one.py": None, "app/p.py": None, "bin/a": b"\0b"})
    assert sorted(names(capsys)) == [
        f"{first[:7]}:app/one.py",
        f"{first[:7]}:app/p.py:1",
        f"{second[:7]}:app/p.py:1-2",
        f"{second[:7]}:app/q.py:1",
        f"{second[:7]}:app/two.py",
        f"{second[:7]}:bin/a:mode",
    ]


def test_changed_file_is_listed_once(project: Project, capsys) -> None:
    project.begin(BASE)
    first = project.elsewhere(OTHER, {"app/i.png": b"\0a"})
    project.merge(first)
    project.merge(project.elsewhere("feat(other): 2", {"app/i.png": b"\0b"}, base=first))
    project.change(OURS, {"app/i.png": None})
    assert names(capsys) == [f"{first[:7]}:app/i.png"]


def test_line_that_one_side_removed(project: Project, capsys) -> None:
    """片方の側だけで、別のスペックが消した行。マージは、それを取り込んだだけ。"""
    project.begin(BASE)
    base = project.elsewhere(OTHER, {"app/a.py": TEXT + "added = load()\n"})
    project.merge(project.elsewhere("feat(other): 2", {"app/a.py": TEXT}, base=base))
    more = {"app/a.py": f"top = 1\n{TEXT}added = load()\n"}
    project.merge(
        project.elsewhere("feat(other): 3", more, base=base), {"app/a.py": f"top = 1\n{TEXT}"}
    )
    assert names(capsys) == []


def test_what_a_merge_of_others_dropped(project: Project, capsys) -> None:
    """ほかの人のマージが落とした物も、その親を起点にして見つける。"""
    project.begin(BASE)
    back = project.git.head
    first = project.elsewhere(OTHER, NEW)
    second = project.elsewhere("feat(other): 2", {"app/z.py": "z = 1\n"})
    project.git.checkout(second)
    made = project.merge(first, OLD)
    project.git.checkout(back)
    project.merge(made)
    assert names(capsys) == [f"{first[:7]}:{name}" for name in LOST_NEW]


def test_lines_that_two_commits_removed(project: Project, capsys) -> None:
    text = "k1\ng(a)\nk2\ng(a)\nk3\n"
    project.begin({"app/a.py": text, ".kiro/specs/other/spec.json": "{}"})
    less = {"app/a.py": "k1\nk2\nk3\n"}
    one, two = (project.elsewhere(f"feat(other): {n}", less) for n in (1, 2))
    project.merge(one)
    assert names(capsys) == []
    project.merge(two)
    assert names(capsys) == []
    who = f"{two[:7]}、{one[:7]}"
    assert reads(capsys)[1] == [
        f"別のスペックだけが消したので除いた物: app/a.py:2、4(コミット {who})"
    ]


def test_line_of_this_spec_uses_up_the_rewrite(project: Project, capsys) -> None:
    project.begin({"app/a.py": "f(a)\n", "tests/test_a.py": "x = 1\n", ".kiro/specs/other/a": ""})
    other = project.elsewhere(
        OTHER, {"app/a.py": "g(a)\nf(a)\n", "tests/test_a.py": "def test_x(): pass\n"}
    )
    project.merge(other)
    project.change("feat(demo): 1", {"tests/test_b.py": "def test_x(): pass\n"})
    project.merge(project.elsewhere("feat(other): 2", {"app/z.py": "z = 1\n"}, base=other))
    project.change(OURS, {"app/a.py": "f(g, a)\n", "tests/test_a.py": ""})
    # f(a) の書き換えた先は、消えた g(a) の書き換えた先にはならない
    assert names(capsys)[-1:] == [f"{other[:7]}:app/a.py:1-2"]


def test_moved_line_of_this_spec_leaves_the_rewrite(project: Project, capsys) -> None:
    line = "f(abcdefghi, 01234567, 日本)\n"
    project.begin({"app/a.py": line, ".kiro/specs/other/spec.json": "{}"})
    project.merge(project.elsewhere(OTHER, {"app/a.py": f"g(日本)\n{line}"}))
    now = "h(g, f, abcdefghi, 01234567, 日本)\n"
    project.change(OURS, {"app/a.py": now, "app/b.py": line})
    assert names(capsys) == []


def test_later_origins_list_only_what_others_added(project: Project, capsys) -> None:
    project.begin({**BASE, "app/i.png": b"\0a"})
    long = "    return the_rows_of(the_table)\n"
    other = project.elsewhere(
        OTHER,
        {
            "app/a.py": f"{TEXT}def f():\n{long}\n  # 題\n)\nif a:\n  c = 1\n",
            "app/j.png": b"\0a",
            "app/n/uv.lock": "a\n",
            "tests/conftest.py": "x = 1\n",
        },
    )
    project.merge(other)
    project.change(
        OURS,
        {
            "app/a.py": f"{TEXT}def f():\nif a:\n    c = 1\n",
            "app/b.py": f"{long}",
            "app/i.png": b"\0b",
            "app/j.png": b"\0b",
            "app/n/uv.lock": "b\n",
            "tests/conftest.py": "x = 2\n",
        },
    )
    late = f"{other[:7]}:"
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == [
        "中身を読めないファイルの変更: app/i.png",
        f"移動と見なした行: {late}app/a.py:5 -> app/b.py:1「return the_rows_of(the_table)」",
        f"語の無い行として除いた場所: {late}app/a.py:8",
        f"コメントの行を除いた場所: {late}app/a.py:7",
        f"ロックファイルの変更: {late}app/n/uv.lock",
        f"中身を読めないファイルの変更: {late}app/j.png",
        f"空白だけの変更: {late}app/a.py:10",
        f"テストのファイルの中で消えた行: {late}tests/conftest.py:1",
    ]


# --- `spec.json` の履歴と、承認のあとの書き換え(3.1, 3.2, 4.1, 5.1, 5.2) ----------------------

WORDS_REMOVAL = f"D-1: 役を選べなくなる(利用者「{WORDS}」)"


def test_removal_added_after_the_approval(project: Project, capsys) -> None:
    start = project.begin({"app/a.py": "a = 1\n"})
    project.question(1)
    after = (
        "D-{}: 要件の承認のあとに加えた項目です。"
        "消してよいかを利用者に質問し、回答の番号(`Q-<番号>`)を根拠に書いてください。"
    )
    project.approve(requirements(removals=[WORDS_REMOVAL]), baseline_start=start)
    assert final(capsys) == (1, FINAL_FAILED + f"- {after.format(1)}\n", "")
    project.approve(requirements(removals=["D-1: 役を選べなくなる(Q-01)"]), baseline_start=start)
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == [
        "承認のあとに変わった消す項目: D-1\n    前: (なし)\n    今: 役を選べなくなる(Q-01)"
    ]
    # 承認のあとに `spec.json` を書き換えたコミットは、承認ではない
    project.approve(requirements(), baseline_start=start)
    changes = {"baseline_start": start, "phase": "tasks-generated"}
    project.approve(requirements(removals=[WORDS_REMOVAL]), **changes)
    assert final(capsys) == (1, FINAL_FAILED + f"- {after.format(1)}\n", "")
    # 要件の段階では、まだ承認の前なので、引用だけでよい
    project.approve(requirements(removals=[WORDS_REMOVAL]), baseline_start=start)
    assert check(capsys) == (0, PASSED, "")


def test_removal_in_the_approved_requirements(project: Project, capsys) -> None:
    start = project.git.commit("始める前")
    project.approve(requirements(removals=[WORDS_REMOVAL]), baseline_start=start)
    assert final(capsys) == (0, FINAL_PASSED, "")
    assert reads(capsys)[1] == []
    # 番号か文が違えば、承認された項目ではない
    for number, item in ((1, "D-1: 一覧を"), (2, "D-2: 役を")):
        text = f"{item}選べなくなる(利用者「{WORDS}」)"
        project.approve(requirements(removals=[text]), baseline_start=start)
        assert final(capsys)[1].startswith(f"{FINAL_FAILED}- D-{number}: 要件の承認のあとに")
    # 承認を取り消して、承認し直すと、そのコミットの要件と比べる
    project.spec(requirements(removals=[text]), baseline_start=start, approvals=[])
    project.git.commit("docs(demo): 要件を直す")
    project.approve(requirements(removals=[text]), baseline_start=start)
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    assert final(capsys) == (0, FINAL_PASSED, "")


def later(capsys) -> list[str]:
    """承認のあとに変わった物。"""
    return [line for line in reads(capsys)[1] if line.startswith("承認のあとに")]


def test_what_changed_after_the_approval_is_to_be_read(project: Project, capsys) -> None:
    project.baseline("list", {4: [ONE, TWO]})
    start = project.git.commit("始める前")
    body = [("list R-4", [ONE, "一覧を開ける。(brief)"]), ("list new", ["新。(brief)"])]
    project.accounts("list R-4.2 -> 1.2")
    project.approve(requirements(body=marked(*body)), baseline=True, baseline_start=start)
    assert later(capsys) == []
    body[0] = ("list R-4", [ONE, "一覧を  開ける。(Q-01)", "一覧を\n   押せる。(Q-01)"])
    project.accounts("list R-4.2 -> 1.3", "app/a.py -> 1.3")
    project.approve(requirements(body=marked(body[0])), baseline=True, baseline_start=start)
    assert later(capsys) == [
        "承認のあとに変わった条件: 1.2\n    前: 一覧を開ける。(brief)\n"
        "    今: 一覧を 開ける。(Q-01)",
        "承認のあとに変わった条件: 2.1\n    前: 新。(brief)\n    今: (なし)",
        "承認のあとに変わった条件: 1.3\n    前: (なし)\n    今: 一覧を 押せる。(Q-01)",
        "承認のあとに変わった行き先: list R-4.2\n    前: 1.2\n    今: 1.3",
    ]
    project.accounts("list R-4.1 -> internal: a -> b")
    assert later(capsys)[-2:] == [
        "承認のあとに変わった行き先: list R-4.2\n    前: 1.2\n    今: (なし)",
        "承認のあとに変わった行き先: list R-4.1\n    前: (なし)\n    今: internal: a -> b",
    ]


def test_no_approval(project: Project, capsys) -> None:
    start = project.git.commit("始める前")
    for approvals in (None, {}, {"requirements": {"approved": "true"}}, {"requirements": 1}):
        project.spec(requirements(), baseline_start=start, approvals=approvals)
        project.git.commit("docs(demo): 要件")
        assert final(capsys) == cannot("要件を承認したコミットがありません(spec.json の履歴)。")


def test_approval_that_came_in_with_a_merge(project: Project, capsys) -> None:
    start = project.git.commit("始める前")
    project.write("app/a.py", "a = 1\n")
    project.git.commit("直す")
    head = project.git.head
    project.git.checkout(start)
    project.approve(requirements(removals=[WORDS_REMOVAL]), baseline_start=start)
    approved = project.git.head
    project.git.checkout(head)
    project.merge(approved)
    assert final(capsys) == (0, FINAL_PASSED, "")


def both(capsys) -> list[tuple[int, str, str]]:
    """要件の段階と最終の段階の結果。"""
    return [check(capsys), final(capsys)]


def test_start_must_not_be_changed(project: Project, capsys) -> None:
    start = project.begin({"app/a.py": "a = 1\n"})
    later = project.change("feat(demo): 1 消す", {"app/a.py": ""})
    reason = (
        f"spec.json の baseline_start が、初めに記録した値({start})と違います。元に戻してください。"
    )
    for value in (later, None):
        for commit in (False, True):
            project.spec(
                requirements(),
                baseline_start=value,
                approvals={"requirements": {"approved": True}},
            )
            if commit:
                project.git.commit("docs(demo): 直す")
            assert both(capsys) == [
                (1, f"{FAILED}- {reason}\n", ""),
                (1, f"{FINAL_FAILED}- {reason}\n", ""),
            ]


def test_target_must_not_be_dropped(project: Project, capsys) -> None:
    start = project.begin({"app/a.py": "a = 1\n"})
    reason = "spec.json の behavior_check が true から変えられています。true に戻してください。"
    for value in (False, None, "true"):
        project.approve(requirements(), baseline_start=start, behavior_check=value)
        assert both(capsys) == [
            (1, f"{FAILED}- {reason}\n", ""),
            (1, f"{FINAL_FAILED}- {reason}\n", ""),
        ]


def test_reflection_must_be_recorded(project: Project, capsys) -> None:
    start = project.begin({"app/a.py": "a = 1\n"})
    project.approve(requirements(), baseline_start=start, baseline_reflected="2026-12-24")
    reason = (
        "spec.json に baseline_reflected がありますが、現行仕様の記録"
        "(.kiro/baseline/<機能>/baseline.json の changes)に、このスペックがありません。"
    )
    failed = [(1, f"{head}- {reason}\n", "") for head in (FAILED, FINAL_FAILED)]
    assert both(capsys) == failed
    project.baseline("list", {4: [ONE]}, specs=["first", "demo2"])
    assert both(capsys) == failed
    project.baseline("chat", {4: [ONE]}, specs=["first", "demo"])
    skipped = "demo: 対象外です(現行仕様への取り込みが済んでいます)。\n"
    assert both(capsys) == [(0, skipped, "")] * 2


def test_untargeted_spec_outside_a_repository(project: Project, capsys) -> None:
    project.spec(requirements(removals=None), behavior_check=False)
    project.git.top = project.root / "elsewhere"
    assert check(capsys)[0] == 0
    project.spec(requirements())
    assert check(capsys) == cannot("git rev-parse が失敗しました: fatal: not a git repository")


def test_broken_history_of_the_spec(project: Project, capsys) -> None:
    project.write(".kiro/specs/demo/spec.json", "{")
    start = project.git.commit("始める前")
    project.write(".kiro/specs/demo/spec.json", "[1]")
    project.git.commit("docs(demo): 直す")
    project.approve(requirements(), baseline_start=start)
    assert both(capsys) == [(0, PASSED, ""), (0, FINAL_PASSED, "")]


# --- 「読む物」の一覧(3.1, 3.2, 4.3, 5.1, 5.2)。ほかの種類は、それぞれの節で確かめる ---------


def test_accounts_of_criteria_are_to_be_read(listed: Project, capsys) -> None:
    listed.question(1)
    body = marked(("list R-4", ["一覧を\n  開ける。(brief)"]))
    listed.spec(requirements(removals=["D-1: 名前(Q-01)"], body=body), baseline=True)
    listed.accounts("list R-4.1 -> D-1", "list R-4.2 -> 1.1")
    expected = [
        "行き先を確かめる物: list R-4.2 -> 1.1「一覧を 開ける。(brief)」\n    " + TWO,
        "D-1 で消す物: 名前(Q-01)\n    list R-4.1",
    ]
    assert reads(capsys, "requirements") == (0, expected)
    # 誤った行き先は、不合格の行に出るので、ここには出さない
    listed.accounts("list R-4.1 -> D-2", "list R-4.2 -> 1.2")
    assert reads(capsys, "requirements") == (1, [])
    listed.accounts("list R-4.1 -> D-2", "list R-4.2 -> 1.1")
    assert reads(capsys, "requirements") == (1, expected[:1])
    # 文の空白は 1 つにする
    listed.spec(requirements(removals=["D-1: 名前  を(Q-01)"], body=body), baseline=True)
    listed.accounts("list R-4.1 -> D-1", "list R-4.2 -> 1.1")
    assert reads(capsys, "requirements")[1][1] == "D-1 で消す物: 名前 を(Q-01)\n    list R-4.1"


def test_accounts_of_code_are_to_be_read(project: Project, capsys) -> None:
    project.baseline("list", {4: [ONE]})
    project.question(1)
    for path in ("app/a.py", "app/b.py", "app/c.py"):
        project.write(path, "a = 1\nif a:\n    b = 1\n\nc = 1\n")
    project.write("tests/test_a.py", "def test_x(): pass\n")
    start = project.git.commit("始める前")
    project.approve(
        requirements(
            removals=["D-1: 名前(Q-01)", "D-2: 開く(Q-01)", "D-3: 無い(Q-01)"],
            body=marked(("list R-4", [ONE])),
        ),
        baseline=True,
        baseline_start=start,
    )
    project.change(
        "feat(demo): 1",
        {
            "app/a.py": "a = 1\n",
            "app/b.py": None,
            "app/c.py": "a = 1\nc = 1\n",
            "tests/test_a.py": "",
        },
    )
    project.accounts(
        "app/a.py:2-3 -> 1.1",
        "app/a.py:5 -> D-2",
        "app/b.py:* -> D-1",
        "app/c.py:2-3 -> app/c.py「a = 1」",
        "tests/test_a.py::test_x -> internal: 使わない",
    )
    assert reads(capsys) == (
        0,
        [
            "テストのファイルの中で消えた行: tests/test_a.py:1",
            f"行き先を確かめる物: app/a.py:2-3 -> 1.1「{ONE}」\n    if a:\n        b = 1",
            "行き先を確かめる物: app/c.py:2-3 -> app/c.py「a = 1」\n    if a:\n        b = 1",
            "行き先を確かめる物: tests/test_a.py::test_x -> internal: 使わない",
            "D-1 で消す物: 名前(Q-01)\n    app/b.py:1-3\n    app/b.py:5",
            "D-2 で消す物: 開く(Q-01)\n    app/a.py:5",
        ],
    )


def test_rewrites_are_to_be_read(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\nf(a)\n)\ng(a)\nb = 1\nc = 1\n"})
    project.change(
        "feat(demo): 1",
        {"app/a.py": "a = 1\nf(a, b)\nx = 1\n    g(b, a)\nb = 1\nc = 1 + 1\n"},
    )
    assert reads(capsys) == (
        0,
        [
            "語の無い行として除いた場所: app/a.py:3",
            "書き換えと見なした行: app/a.py:2、4 -> 2、4\n"
            "    - f(a)\n    + f(a, b)\n    - g(a)\n    +     g(b, a)",
            "書き換えと見なした行: app/a.py:6 -> 6\n    - c = 1\n    + c = 1 + 1",
        ],
    )


def test_tests_found_in_another_file_are_to_be_read(project: Project, capsys) -> None:
    without_old_tests(project)
    one, two = "def test_x(): pass\n", "def test_y(): pass\n"
    project.begin({"tests/test_a.py": one + two + one, "tests/test_b.py": two})
    project.change(
        "feat(demo): 1",
        {"tests/test_a.py": two, "tests/test_c.py": one, "tests/test_d.py": one + "y = 1\n"},
    )
    assert reads(capsys) == (
        0,
        [
            "テストのファイルの中で消えた行: tests/test_a.py:1、3",
            "別のファイルに同じ名前で見つかったテスト: "
            "tests/test_a.py::test_x -> tests/test_c.py::test_x",
            "別のファイルに同じ名前で見つかったテスト: "
            "tests/test_a.py::test_x#2 -> tests/test_d.py::test_x",
            "前の版のテストは確かめていません(端末が要る):\n    tests/test_a.py::test_x#2",
        ],
    )


# --- 前の版のテスト(`tests`)(5.1, 5.2) ------------------------------------------------------

RECORD = ".kiro/specs/demo/behavior-tests.json"
SETTINGS = """
version: 1
tests:
- name: backend
  root: app
  include: ['app/tests/**/test_*.py', 'plugin/tests/test_*.py']
  helpers: ['app/tests/**']
  setup: [[install, lock.txt]]
  command: [pytest, '--rootdir=..', '--junitxml={report}', '{files}']
  timeout_seconds: 60
  env: {CACHE: '{home}/.cache'}
- name: web
  root: web
  include: ['web/src/**/*.test.ts', 'web/plugin/*.test.ts']
  command: [vitest, run, '--outputFile={report}', '{files}']
exclude:
- include: ['**/*_lean.py', 'site/**']
  reason: Lean のビルドが要る
"""
HOW = (
    ".kiro/settings/behavior.yaml に、テストの起動の仕方を、次の形で書いてください。\n"
    "    version: 1\n"
    "    tests:\n"
    "    - name: backend\n"
    "      root: app/backend\n"
    "      include: ['app/backend/tests/**/test_*.py']\n"
    "      helpers: ['app/backend/tests/**']\n"
    "      setup: [[uv, sync, -q]]\n"
    "      command: [uv, run, pytest, -q, --continue-on-collection-errors, "
    "'--junitxml={report}', '{files}']\n"
    "      timeout_seconds: 1800\n"
    "走らせないテストは、`exclude: [{include: [<場所>], reason: <理由>}]` に書きます。"
    "テストを走らせられないプロジェクトでは、`tests: []` と `reason: <理由>` を書きます。"
)
A, B = "app/tests/test_a.py", "app/tests/test_b.py"
FALL = "AssertionError: 文が無い"


@pytest.fixture
def ran(project: Project, monkeypatch: pytest.MonkeyPatch) -> FakeTests:
    """プロジェクトのテストのコマンドの代わり。設定とロックファイルも置く。"""
    made = FakeTests()
    monkeypatch.setattr(behavior_tests, "run", made)
    monkeypatch.setenv("HOME", "/home/me")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/home/me/.claude")
    project.write(".kiro/settings/behavior.yaml", SETTINGS)
    project.write("app/lock.txt", "1\n")
    return made


def case(name: str, *calls: str) -> str:
    """Python のテスト 1 つ。calls は、代わりのコマンドが読む呼び出し。"""
    return f"def {name}():\n" + "".join(f"    {call}\n" for call in calls or ("pass",)) + "\n\n"


def has(text: str, place: str = "a.py") -> str:
    return f"has('{place}', '{text}')"


def old_tests(capsys) -> tuple[int, str, str]:
    return run(capsys, "tests", SPEC)


def results(project: Project, capsys) -> dict[str, str]:
    """`tests` を走らせて記録した、前の版のテストの結果(起点の印は短くする)。"""
    code, _, err = old_tests(capsys)
    assert (code, err) == (0, "")
    first = project.git.first
    return {
        ("" if one["origin"] == first else f"{one['origin'][:7]}:") + one["test"]: " ".join(
            filter(None, [one["result"], one.get("reason")])
        )
        for one in record(project)["results"]
    }


def record(project: Project) -> dict:
    return json.loads(files.read_text(project.root / RECORD))


def test_record_of_the_old_tests(project: Project, ran: FakeTests, capsys) -> None:
    old = case("test_x", has("v = 1")) + case("test_y", has("w = 1")) + case("test_z")
    start = project.begin({"app/a.py": "v = 1\nw = 1\n", A: old, B: case("test_b")})
    now = case("test_x", has("v = 2")) + case("test_y", has("w = 1"), "1") + case("test_z")
    project.change("feat(demo): 1", {"app/a.py": "v = 2\nw = 1\n", A: now})
    assert old_tests(capsys) == (
        0,
        "demo: 前の版のテストを走らせました(通った物 1 件、落ちた物 1 件)。"
        f"結果は {RECORD} に書きました。\n"
        f"- {A}::test_x: 落ちました({FALL})。\n",
        "",
    )
    source = hashlib.sha256()
    for path in sorted([".kiro/settings/behavior.yaml", A, B, "app/a.py", "app/lock.txt"]):
        source.update(f"{blob_id(files.read_bytes(project.root / path))} {path}\0".encode())
    assert record(project) == {
        "version": 1,
        "source": source.hexdigest(),
        "results": [
            {"origin": start, "test": f"{A}::test_x", "result": "failed", "reason": FALL},
            {"origin": start, "test": f"{A}::test_y", "result": "passed"},
        ],
        "same_text_failed": [],
        "excluded": [],
    }
    # 人が差分で読める形で書く
    text = json.dumps(record(project), ensure_ascii=False, indent=2)
    assert files.read_text(project.root / RECORD) == f"{text}\n"
    # 作業フォルダの、記録のほかのファイルは変えない。複製も残さない
    assert project.git.commits[project.git.head].tree.items() <= project.git.tree().items()
    assert not [path for path in project.git.copies if files.exists(path)]


def test_every_old_test_that_failed_is_listed(project: Project, ran, capsys) -> None:
    old = case("test_x", has("v = 1")) + case("test_y", has("v = 1"))
    project.begin({"app/a.py": "v = 1\n", A: old})
    project.change("feat(demo): 1", {"app/a.py": "v = 2\n", A: case("test_x") + case("test_y")})
    listed = "".join(f"- {A}::test_{one}: 落ちました({FALL})。\n" for one in "xy")
    assert old_tests(capsys)[1].endswith(f"に書きました。\n{listed}")


def test_how_the_command_is_started(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/a.py": "v = 1\n", A: case("test_x", has("v = 1"))})
    project.change("feat(demo): 1", {A: case("test_x")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}
    install, tests = ran.calls
    folder = tests.cwd.parent
    assert install.command == ("install", "lock.txt")
    report = tests.command[2].removeprefix("--junitxml=")
    assert tests.command == (
        "pytest",
        "--rootdir=..",
        f"--junitxml={report}",
        "tests/test_a.py",
    )
    assert not Path(report).is_relative_to(folder)
    for one in ran.calls:
        assert (one.cwd, one.timeout) == (folder / "app", 60)
        assert one.env["CACHE"] == "/home/me/.cache"
        assert one.env["HOME"] == str(folder.parent / "home")
        assert "CLAUDE_CONFIG_DIR" not in one.env
        assert one.env["PATH"] == os.environ["PATH"]


def test_the_shortest_limit_of_a_command_is_one_second(
    project: Project, ran: FakeTests, capsys
) -> None:
    project.write(".kiro/settings/behavior.yaml", SETTINGS.replace("60", "1"))
    project.begin({"app/a.py": "v = 1\n", A: case("test_x", has("v = 1"))})
    project.change("feat(demo): 1", {A: case("test_x")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}
    assert [one.timeout for one in ran.calls] == [1, 1]


def test_only_rewritten_tests_are_recorded(project: Project, ran: FakeTests, capsys) -> None:
    marked_case = "@pytest.mark.parametrize('n', [{}])\n" + case("test_y")
    old = case("test_x") + marked_case.format("1, 2") + case("test_z")
    kept, gone = case("test_k"), case("test_only_here") + case("test_l")
    project.begin({A: old, B: kept, "app/tests/test_c.py": gone})
    now = case("test_x") + marked_case.format("1, 3") + case("test_z") + case("test_new")
    project.change("feat(demo): 1", {A: now, "app/tests/test_c.py": case("test_l")})
    assert results(project, capsys) == {f"{A}::test_y": "passed"}
    assert ran.files() == [["tests/test_a.py"]]


def test_moved_and_rewritten_test(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/a.py": "v = 1\n", A: case("test_x", has("v = 1")) + case("test_y")})
    changes = {A: None, B: case("test_y") + case("test_x", has("v = 2")), "app/a.py": "v = 2\n"}
    project.change("feat(demo): 1", changes)
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}
    assert ran.files()[0] == ["tests/test_a.py"]


def test_helpers_of_the_old_version(project: Project, ran: FakeTests, capsys) -> None:
    helper, added = "app/tests/helper.py", "app/tests/added.py"
    old = case("test_old", has("old", "tests/helper.py"))
    old += case("test_new", has("new", "tests/helper.py"), has("x", "tests/added.py"))
    old += case("test_no", has("neither", "tests/helper.py"))
    project.begin({helper: "old\n", A: old, B: case("test_b", has("old", "tests/helper.py"))})
    now = old.replace("():", "(tmp):")
    project.change("feat(demo): 1", {helper: "new\n", added: "x\n", A: now, B: case("test_b")})
    assert results(project, capsys) == {
        f"{A}::test_old": "passed",
        f"{A}::test_new": "passed",
        # 始める前のソースでも落ちる
        f"{A}::test_no": f"failed_before {FALL}",
        f"{B}::test_b": "passed",
    }
    # 落ちたファイルだけを走らせ直す
    both, one = ["tests/test_a.py", "tests/test_b.py"], ["tests/test_a.py"]
    assert ran.files() == [both, one, one]


def test_helpers_that_came_and_went(project: Project, ran: FakeTests, capsys) -> None:
    """前の版だけにある補助は置き、今の版だけにある補助は取り除き、権限も前の版にする。"""
    gone, tool = "app/tests/gone.py", "app/tests/tool.sh"
    old = case("test_x", has("g", "tests/gone.py"), "runs('tests/tool.sh')")
    project.begin({"app/a.py": "", gone: "g\n", tool: "x\n", A: old}, tool)
    added = {"app/tests/conftest.py": "needs('a.py', '無い')\n", gone: None}
    project.change("feat(demo): 1", {A: case("test_x"), **added}, tool)
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_results_of_the_two_helpers_are_put_together(project: Project, ran, capsys) -> None:
    """同じ名前の 1 つは前の補助で、もう 1 つは今の補助で通る。始める前は 1 つだけ通っていた。"""
    helper = "app/tests/helper.py"
    texts = [
        f"class Test{word}:\n    def test_s(self):\n        {has(word, 'tests/helper.py')}\n\n\n"
        for word in ("Old", "New")
    ]
    project.begin({helper: "Old\n", A: "".join(texts)})
    now = "".join(texts).replace("self", "me")
    project.change("feat(demo): 1", {helper: "New\n", A: now})
    assert set(results(project, capsys).values()) == {f"failed_before {FALL}"}


def test_failure_is_not_replaced_by_a_test_that_did_not_run(project, ran, capsys) -> None:
    helper = "app/tests/helper.py"
    old = "needs('tests/helper.py', 'old')\n" + case("test_x", has("v = 1"))
    project.begin({"app/a.py": "v = 1\n", helper: "old\n", A: old})
    project.change("feat(demo): 1", {"app/a.py": "", helper: "new\n", A: case("test_x")})
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}


def test_one_report_is_enough(project: Project, ran: FakeTests, capsys) -> None:
    """今の版の補助でも、始める前のソースでも XML が出なくても、前の版の補助での結果を使う。"""
    old = {"app/a.py": "v = 1\n", "app/lock.txt": "broken\n", A: case("test_x", has("v = 1"))}
    project.begin({**old, "app/tests/conftest.py": ""})
    now = {"app/a.py": "", "app/lock.txt": "", A: case("test_x")}
    project.change("feat(demo): 1", {**now, "app/tests/conftest.py": "needs('a.py', '無い')\n"})
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}


def test_old_source_that_cannot_be_tried(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/a.py": "", "app/lock.txt": "broken\n", A: case("test_x", has("v = 1"))})
    project.change("feat(demo): 1", {"app/lock.txt": "2\n", A: case("test_x")})
    # 準備に失敗したら、始める前は通っていたと見る
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}


def test_file_that_cannot_be_loaded(project: Project, ran: FakeTests, capsys) -> None:
    old = "needs('a.py', 'v = 1')\n" + case("test_x") + case("test_y") + case("test_z")
    project.begin({"app/a.py": "v = 1\n", A: old, B: case("test_b")})
    now = case("test_x", "f()") + case("test_y", "f()") + case("test_z")
    changes = {"app/a.py": "v = 2\n", A: now, B: case("test_b", "f()")}
    project.change("feat(demo): 1", changes)
    why = "not_run ModuleNotFoundError: No module named 'gone'"
    assert results(project, capsys) == {
        f"{A}::test_x": why,
        f"{A}::test_y": why,
        f"{B}::test_b": "passed",
    }
    assert record(project)["same_text_failed"] == [f"{A}::test_z"]
    assert ran.files()[1:] == [["tests/test_a.py"]] * 2


def test_file_that_cannot_be_loaded_for_no_reason(project: Project, ran, capsys) -> None:
    project.write(".kiro/settings/behavior.yaml", SETTINGS.replace("[pytest,", "[terse,"))
    old = "needs('a.py', 'v = 1')\n" + case("test_x")
    project.begin({"app/a.py": "v = 1\n", A: old})
    project.change("feat(demo): 1", {"app/a.py": "v = 2\n", A: case("test_x", "1")})
    assert results(project, capsys) == {f"{A}::test_x": "not_run"}


def test_tests_at_the_folder_they_run_in(project: Project, ran: FakeTests, capsys) -> None:
    text = SETTINGS.replace("root: app\n", "root: app/tests\n").replace("'--rootdir=..', ", "")
    project.write(".kiro/settings/behavior.yaml", text.replace("lock.txt", "../lock.txt"))
    project.begin({"app/tests/a.py": "", A: case("test_x")})
    project.change("feat(demo): 1", {A: case("test_x", "1")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_reasons_that_are_not_in_the_message(project: Project, ran, capsys) -> None:
    old = case("test_x", has("v = 1")) + case("test_y", "breaks()")
    project.begin({"app/a.py": "v = 1\n", "app/lock.txt": "broken\n", A: old})
    now = {"app/a.py": "", "app/lock.txt": "", A: case("test_x") + case("test_y")}
    project.change("feat(demo): 1", now)
    broken = {f"{A}::test_x": f"failed {FALL}", f"{A}::test_y": "failed failed on setup"}
    assert results(project, capsys) == broken
    settings = SETTINGS.replace("[pytest,", "[terse,")
    project.change("feat(demo): 2", {".kiro/settings/behavior.yaml": settings})
    assert results(project, capsys) == {f"{A}::test_x": "failed E  文", f"{A}::test_y": "failed"}
    assert "::test_y: 落ちました。\n" in old_tests(capsys)[1]


def test_files_whose_places_end_alike(project: Project, ran: FakeTests, capsys) -> None:
    deep = "app/tests/app/tests/test_a.py"
    project.begin({"app/a.py": "v = 1\n", A: case("test_x", has("v = 1")), deep: case("test_x")})
    now = {"app/a.py": "", A: case("test_x"), deep: case("test_x", "1")}
    project.change("feat(demo): 1", now)
    assert results(project, capsys) == {
        f"{A}::test_x": f"failed {FALL}",
        f"{deep}::test_x": "passed",
    }


def test_result_without_a_test_in_the_source(project: Project, ran, capsys) -> None:
    """ソースから名前を読めないテスト(ここではコメントの中の物)の結果は、使わない。"""
    place = "web/src/a.test.ts"
    text = "// it('y', () => {})\nit('x', () => {})\n"
    project.begin({place: text})
    project.change("feat(demo): 1", {place: text.replace("{}", "{ 1 }")})
    assert results(project, capsys) == {f"{place}::x": "passed"}


def test_home_that_is_not_set(project: Project, ran: FakeTests, capsys, monkeypatch) -> None:
    monkeypatch.delenv("HOME")
    one_rewritten(project)
    project.remove(RECORD)
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}
    assert {one.env["CACHE"] for one in ran.calls} == {"/.cache"}


def test_source_with_a_name_that_is_not_text(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/\udce9.py": "", A: case("test_x")})
    project.change("feat(demo): 1", {A: case("test_x", "1")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_classes_parameters_and_same_names(project: Project, ran: FakeTests, capsys) -> None:
    def text(mark: str) -> str:
        grouped = "class TestIn:\n    def test_in(self):\n        has('a.py', 'v = 1')"
        values = "@pytest.mark.parametrize('n', [1, 2, 3])\n" + case("test_p", has("w"), mark)
        same = case("test_s", mark) + case("test_s", has("v = 1"), mark)
        return f"{grouped}; {mark}\n\n\n{values}{same}"

    project.begin({"app/a.py": "v = 1\nw\n", A: text("1"), B: case("test_p")})
    changes = {"app/a.py": "", A: text("2"), B: case("test_p", "2")}
    project.change("feat(demo): 1", changes)
    assert results(project, capsys) == {
        f"{A}::test_in": f"failed {FALL}",
        f"{A}::test_p": f"failed {FALL}",
        f"{A}::test_s": f"failed {FALL}",
        f"{A}::test_s#2": f"failed {FALL}",
        f"{B}::test_p": "passed",
    }


def test_script_tests(project: Project, ran: FakeTests, capsys) -> None:
    def text(mark: str) -> str:
        lines = [
            "describe('box', () => {",
            f"  it('opens', () => {{ has('src/a.ts', 'v = 1'); {mark} }})",
            f"  it('adds 1 also', () => {{ {mark} }})",
            f"  it.each([1, 2])('adds %i', () => {{ has('src/a.ts', 'v = 1'); {mark} }})",
            f"  it('adds 1 more', () => {{ {mark} }})",
            f"  it('adds  $n of  it', () => {{ {mark} }})",
            "})",
            f"it('opens > \"it\"', () => {{ {mark} }})",
        ]
        return "\n".join(lines) + "\n"

    place, bad = "web/src/lib/a.test.ts", "web/src/lib/b.test.ts"
    broken = "needs('src/a.ts', 'v = 1')\nit('%s', () => {})\n"
    project.begin({"web/src/a.ts": "v = 1\n", place: text("1"), bad: broken})
    changes = {"web/src/a.ts": "", place: text("2"), bad: "it('%s', () => { 1 })\n"}
    project.change("feat(demo): 1", changes)
    assert results(project, capsys) == {
        f"{place}::opens": "failed expected 1",
        f"{place}::adds %i": "failed expected 1",
        f"{place}::adds 1 also": "passed",
        f"{place}::adds 1 more": "passed",
        f"{place}::adds $n of it": "passed",
        f'{place}::opens > "it"': "passed",
        f"{bad}::%s": "not_run Cannot find module",
    }


def test_only_the_lines_of_a_test_are_compared(project: Project, ran: FakeTests, capsys) -> None:
    """ファイルのほかのテストを変えても、書き換えたテストとは見ない。"""
    script, broken = "web/src/a.test.ts", "app/tests/test_c.py"
    old = "needs('a.py', '無い')\ndef test_a(:\n    1\ndef test_b():\n    1\ndef test_c():\n    1\n"
    project.begin({"app/a.py": "", script: "it('a', () => {})\nit('b', () => {})\n", broken: old})
    now = old.replace("    1\ndef test_b", "    2\ndef test_b").replace("test_c()", "test_c(x)")
    changes = {script: "it('a', () => {})\nit('b', () => { 1 })\n", broken: now}
    project.change("feat(demo): 1", changes)
    why = "failed_before ModuleNotFoundError: No module named 'gone'"
    assert results(project, capsys) == {
        f"{broken}::test_a": why,
        f"{broken}::test_c": why,
        f"{script}::b": "passed",
    }


def test_no_report_from_the_old_helpers(project: Project, ran: FakeTests, capsys) -> None:
    conftest = "app/tests/conftest.py"
    old = case("test_x", has("v = 1")) + case("test_y")
    project.begin({"app/a.py": "v = 1\n", conftest: "needs('a.py', 'v = 1')\n", A: old})
    now = {"app/a.py": "v = 2\n", conftest: "", A: old.replace("()", "(tmp)", 1) + "x = 1\n"}
    project.change("feat(demo): 1", now)
    assert results(project, capsys) == {
        f"{A}::test_x": f"failed {FALL}",
        f"{A}::test_y": "passed",
    }
    # 今の版の補助でも XML が出なければ、全部を走らなかった物とする
    project.change("feat(demo): 2", {conftest: "needs('a.py', 'v = 3')\n"})
    assert results(project, capsys) == {f"{A}::test_x": "not_run", f"{A}::test_y": "not_run"}
    # 始める前のソースでも出なければ、設定の誤りと見る
    project.git.checkout(project.git.first)
    project.write(conftest, "needs('a.py', 'v = 3')\n")
    project.restart()
    project.change("feat(demo): 1", {A: now[A]})
    assert old_tests(capsys) == cannot(
        "テストのコマンドが、結果の XML を書きません(backend)。"
        "設定の command を確かめてください。コマンドの出力:\n"
        "ImportError while loading conftest\nE   ImportError: 古い補助"
    )
    assert not files.exists(project.root / RECORD)


def test_tests_that_were_skipped_before(project: Project, ran: FakeTests, capsys) -> None:
    old = case("test_x", "only_if('a.py', 'gpu')") + case("test_y", "only_if('a.py', 'v = 1')")
    project.begin({"app/a.py": "v = 1\n", A: old})
    project.change("feat(demo): 1", {"app/a.py": "", A: old.replace("()", "(tmp)")})
    assert results(project, capsys) == {
        f"{A}::test_x": "failed_before",
        f"{A}::test_y": "not_run",
    }


def test_results_that_hide_a_test(project: Project, ran: FakeTests, capsys) -> None:
    """引数や同じ名前で分かれた結果の 1 つだけが、走らなくなるか、落ちるようになる。"""
    values = "@pytest.mark.parametrize('n', [1, 2])\n"
    now, before, never = (f"only_if('a.py', '{word}')" for word in ("v = 1", "w", "gpu"))

    def text(mark: str) -> str:
        first = f"class TestA:\n    def test_s(self):\n        {mark}\n\n\n"
        second = f"class TestB:\n    def test_s(self):\n        {now}; {mark}\n\n\n"
        return (
            first
            + second
            + values
            + case("test_p", now, mark)
            + values
            + case("test_q", never, mark)
            + values
            + case("test_r", before, mark)
        )

    project.begin({"app/a.py": "v = 1\nw\n", A: text("1")})
    project.change("feat(demo): 1", {"app/a.py": "w\n", A: text("2")})
    assert results(project, capsys) == {
        f"{A}::test_s": "not_run",
        f"{A}::test_s#2": "not_run",
        f"{A}::test_p": "not_run",
        f"{A}::test_q": "failed_before",  # 始める前から 1 つが飛ばされ、残りは今も通る
        f"{A}::test_r": "passed",
    }


def test_one_result_that_failed_before(project: Project, ran: FakeTests, capsys) -> None:
    """始める前から落ちる物があっても、前は通っていた別の結果が落ちれば数える。"""
    a = "class TestA:\n    def test_s(self):\n        has('a.py', 'never')\n\n\n"
    b = "class TestB:\n    def test_s(self):\n        has('a.py', 'v = 1')\n"
    project.begin({"app/a.py": "v = 1\n", A: a + b})
    project.change("feat(demo): 1", {"app/a.py": "", A: (a + b).replace("self", "me")})
    assert set(results(project, capsys).values()) == {f"failed {FALL}"}


def test_excluded_tests(project: Project, ran: FakeTests, capsys) -> None:
    lean, site = "app/tests/test_x_lean.py", "site/test_site.py"
    same = case("test_same")
    project.begin({lean: case("test_x") + same, site: case("test_s"), B: case("test_b")})
    now = {lean: case("test_x", "1") + same, site: case("test_s", "1"), B: case("test_b", "1")}
    project.change("feat(demo): 1", now)
    assert old_tests(capsys)[1] == (
        "demo: 前の版のテストを走らせました(通った物 1 件、走らせない物 2 件)。"
        f"結果は {RECORD} に書きました。\n"
    )
    reason = "Lean のビルドが要る"
    assert record(project)["excluded"] == [
        {"test": f"{lean}::test_x", "reason": reason},
        {"test": f"{site}::test_s", "reason": reason},
    ]
    assert ran.files() == [["tests/test_b.py"]]


def test_files_outside_the_root(project: Project, ran: FakeTests, capsys) -> None:
    outside = "plugin/tests/test_a.py"
    old = {A: case("test_x", has("v = 1")), outside: case("test_x", has("w = 1"))}
    project.begin({"app/a.py": "v = 1\nw = 1\n", **old})
    now = dict.fromkeys(old, case("test_x"))
    project.change("feat(demo): 1", {"app/a.py": "w = 1\n", **now})
    assert results(project, capsys) == {
        f"{A}::test_x": f"failed {FALL}",
        f"{outside}::test_x": "passed",
    }
    assert ran.files()[0] == ["tests/test_a.py", "../plugin/tests/test_a.py"]
    # 外のファイルの結果が、どのファイルの物か分からないときは、設定の誤りと見る
    project.write(".kiro/settings/behavior.yaml", SETTINGS.replace("'--rootdir=..', ", ""))
    project.git.commit("feat(demo): 2")
    assert old_tests(capsys) == cannot(
        "結果の XML に、どのファイルの物か分からない結果があります(backend、test_x)。"
        "pytest では、設定の command に、走らせるファイルを全部含むフォルダを"
        "`--rootdir` で書いてください。"
    )


def test_script_tests_outside_the_folder(project: Project, ran: FakeTests, capsys) -> None:
    # vitest は、起動したフォルダの外のファイルを `../` から書く
    place, source = "web/plugin/a.test.ts", "web/ui/a.ts"
    settings = SETTINGS.replace("  root: web\n", "  root: web/ui\n")
    project.write(".kiro/settings/behavior.yaml", settings)
    project.begin({source: "v = 1\n", place: "it('x', () => { has('a.ts', 'v = 1') })\n"})
    project.change("feat(demo): 1", {source: "v = 2\n", place: "it('x', () => { 1 })\n"})
    assert results(project, capsys) == {f"{place}::x": "failed expected 1"}
    assert ran.files()[0] == ["../plugin/a.test.ts"]


def test_results_that_do_not_say_the_file(project: Project, ran: FakeTests, capsys) -> None:
    # `node --test` は、どのテストの場所も `test` と書く
    place = "web/src/a.test.ts"
    project.write(".kiro/settings/behavior.yaml", SETTINGS.replace("[vitest, run", "[node, --test"))
    project.begin({place: "it('x', () => { 1 })\n"})
    project.change("feat(demo): 1", {place: "it('x', () => { 2 })\n"})
    assert old_tests(capsys) == cannot(
        "結果の XML に、どのファイルの物か分からない結果があります(web、x)。"
        "pytest では、設定の command に、走らせるファイルを全部含むフォルダを"
        "`--rootdir` で書いてください。"
    )


def test_files_that_only_other_specs_rewrote(project: Project, ran: FakeTests, capsys) -> None:
    base = {A: case("test_x"), B: case("test_b") + case("test_c"), "app/a.py": "v = 1\n"}
    project.begin({**base, ".kiro/specs/other/spec.json": "{}"})
    changes = {A: case("test_x", "1"), B: case("test_b", "1") + case("test_c")}
    project.merge(project.elsewhere("feat(other): 1", changes))
    assert old_tests(capsys) == (
        0,
        "demo: 書き換えたテストはありません。前の版のテストの結果は要りません。\n",
        "",
    )
    assert not files.exists(project.root / RECORD)
    # 両方が変えたファイルでは、ほかのスペックが書き換えたテストも数える
    project.change("feat(demo): 1", {B: case("test_b", "1") + case("test_c", "1")})
    assert list(results(project, capsys)) == [f"{B}::test_b", f"{B}::test_c"]


def test_line_ends_that_only_python_counts(project: Project, ran: FakeTests, capsys) -> None:
    """`\\r` だけの改行は、Python は行の終わりと数え、git は数えない。"""
    head = "X = '''a\rb\rc'''\n"
    project.begin({A: head + case("test_x", "f() == 1", "x = 1", "y = 2")})
    changed = {A: head + case("test_x", "f() == 2", "x = 1", "y = 2")}
    project.change("feat(demo): 1", changed)
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_line_ends_in_a_merged_test(project: Project, capsys) -> None:
    project.begin({"app/a.py": "", ".kiro/specs/other/spec.json": "{}"})
    text = "X = '''a\rb\rc'''\n" + case("test_x", "assert X").rstrip()
    project.merge(project.elsewhere("feat(other): 1", {A: text}))
    project.change("feat(demo): 1", {A: f"{text}\n\n\n{case('test_y')}"})
    assert final(capsys) == (0, FINAL_PASSED, "")


def test_versions_that_came_in_later(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/a.py": "v = 1\n", ".kiro/specs/other/spec.json": "{}"})
    first = project.elsewhere(
        "feat(other): 1", {A: case("test_x", has("v = 1")) + case("test_k", has("v = 1"))}
    )
    project.merge(first)
    # 取り込んだテストを書き換えて、main に入れたあとに、もう一度取り込む
    mine = {"app/a.py": "v = 2\n", A: case("test_x", "1") + case("test_k", has("v = 1"))}
    done = project.change("feat(demo): 1", mine)
    second = project.elsewhere("feat(other): 2", {"app/b.py": "b = 1\n"}, base=done)
    project.merge(second)
    project.change("feat(demo): 2", {A: case("test_x", "2") + case("test_k", has("v = 1"))})
    late = first[:7]
    assert results(project, capsys) == {f"{late}:{A}::test_x": f"failed {FALL}"}
    assert record(project)["same_text_failed"] == [f"{late}:{A}::test_k"]
    # 始める前のソースには、そのテストを書いた側のソースを使う
    assert ran.files() == [["tests/test_a.py"]] * 3


@pytest.mark.parametrize("after", ["\ndef test_y(): pass", ""])
@pytest.mark.parametrize("ours", ["def test_x(): b()", "def test_x():\n    b()"])
def test_version_of_this_spec_between_the_lines_of_others(
    project: Project, ran: FakeTests, capsys, ours: str, after: str
) -> None:
    """このスペックの書き換えたテストの、前後の行だけを、ほかの人が変えた。"""
    project.begin({A: "x = 1\ndef test_x(): a()"})
    project.change("feat(demo): 1", {A: f"x = 1\n{ours}"})
    theirs = f"x = 2\n{ours}{after}"
    project.change("feat(other): 2", {A: theirs})
    project.change("feat(demo): 2", {A: theirs.replace("b()", "c()")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_version_that_comes_in_twice(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({A: case("test_x"), ".kiro/specs/other/spec.json": "{}"})
    project.merge(project.elsewhere("feat(other): 1", {A: case("test_x", "1")}))
    project.merge(project.elsewhere("feat(other): 2", {"app/z.py": "z = 1\n"}))
    project.change("feat(demo): 1", {A: case("test_x", "1") + case("test_y")})
    assert results(project, capsys) == {f"{A}::test_x": "passed"}


def test_same_version_is_run_once(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({A: case("test_x"), ".kiro/specs/other/spec.json": "{}"})
    other = project.elsewhere("feat(other): 1", {A: case("test_x") + case("test_y")})
    project.merge(other)
    project.change("feat(demo): 1", {A: case("test_x", "1") + case("test_y", "1")})
    assert results(project, capsys) == {
        f"{A}::test_x": "passed",
        f"{other[:7]}:{A}::test_y": "passed",
    }


@pytest.mark.parametrize("subject", ["直す", "feat(ui): 直す", None])
def test_commits_without_a_spec_that_rewrote(project, ran, capsys, subject: str | None) -> None:
    project.begin({A: case("test_x"), ".kiro/specs/other/spec.json": "{}"})
    if subject:
        project.change(subject, {A: case("test_x", "1")})
    else:  # マージの中で、どの親とも違う中身にする
        other = project.elsewhere("feat(other): 1", {A: case("test_x", "2")})
        project.merge(other, {A: case("test_x", "1")})
    assert results(project, capsys)[f"{A}::test_x"] == "passed"


def test_two_files_that_no_setting_names(project: Project, ran: FakeTests, capsys) -> None:
    places = ["lib/test_a.py", "lib/test_b.py"]
    project.begin(dict.fromkeys(places, case("test_x")))
    project.change("feat(demo): 1", dict.fromkeys(places, case("test_x", "1")))
    assert old_tests(capsys) == cannot(unmatched("、".join(places)))


def one_rewritten(project: Project) -> None:
    project.begin({"app/a.py": "v = 1\n", A: case("test_x", has("v = 1"))})
    project.change("feat(demo): 1", {"app/a.py": "v  = 1\n", A: case("test_x")})
    project.write(RECORD, "前の記録")


def unmatched(place: str) -> str:
    return f"設定の include にも exclude にも合わないテストがあります: {place}。{HOW}"


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (SETTINGS, None, f"設定がありません。{HOW}"),
        ("app/tests/**/test_*", "app/tests/test_z*", unmatched(A)),
        ("app/tests/**/test_*", "app/tests/*/test_*", unmatched(A)),
        ("app/tests/**/test_*", "app/tes?s*", unmatched(A)),
        ("install, lock.txt", "missing", "missing を起動できません: No such file or directory"),
        ("[pytest,", "[missing,", "missing を起動できません: No such file or directory"),
        ("[pytest,", "[slow,", "slow が、時間の上限(60 秒)を超えました。"),
        ("install, lock.txt", "slow", "slow が、時間の上限(60 秒)を超えました。"),
        (
            "install, lock.txt",
            "install, tests/broken.txt",
            "準備(install tests/broken.txt)に失敗しました:\n入れられません\ufffd",
        ),
    ],
)
@pytest.mark.usefixtures("ran")
def test_nothing_is_recorded_when_it_cannot_be_checked(
    project: Project, capsys, old: str, new: str | None, reason: str
) -> None:
    project.write("app/tests/broken.txt", "broken")
    if new is None:
        project.remove(".kiro/settings/behavior.yaml")
    else:
        project.write(".kiro/settings/behavior.yaml", SETTINGS.replace(old, new))
    one_rewritten(project)
    assert old_tests(capsys) == cannot(reason)
    assert not files.exists(project.root / RECORD)
    assert not [path for path in project.git.copies if files.exists(path)]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("tests: [", "YAML として読めません("),
        (b"version: 1 # \xff\n", "UTF-8 の文書として読めません。"),
        (
            SETTINGS.replace("- name: backend\n  root", "- root"),
            "tests の 1 番目の name は、文字で書いてください。",
        ),
        (
            SETTINGS.replace("['app/tests/**']", "app/tests"),
            "tests の 1 番目の helpers は、文字の並びで書いてください。",
        ),
        (
            SETTINGS.replace("[vitest, run, '--outputFile={report}', '{files}']", "vitest"),
            "tests の 2 番目の command は、文字の並びで書いてください。",
        ),
        (
            SETTINGS.replace("['**/*_lean.py', 'site/**']", "site"),
            "exclude の 1 番目の include は、文字の並びで書いてください。",
        ),
        ("version: 2\ntests: []\nreason: 無い\n", "version は 1 にしてください。"),
        ("version: 1\n", "tests は、1 つずつの起動の仕方の並びで書いてください。"),
        ("version: 1\ntests: [1]\n", "tests は、1 つずつの起動の仕方の並びで書いてください。"),
        ("version: 1\ntests: []\n", "tests が空のときは、reason に理由を書いてください。"),
        ("version: 1\ntests: []\nreason: ' '\n", "tests が空のときは、reason に"),
        (
            SETTINGS.replace("  root: app\n", ""),
            "tests の 1 番目の root は、文字で書いてください。",
        ),
        (
            SETTINGS.replace("['web/src/**/*.test.ts', 'web/plugin/*.test.ts']", "web/src"),
            "tests の 2 番目の include は、文字の並びで書いてください。",
        ),
        (
            SETTINGS.replace("[[install, lock.txt]]", "[install]"),
            "tests の 1 番目の setup は、コマンドの並びで書いてください。",
        ),
        (
            SETTINGS.replace("[[install, lock.txt]]", "[[]]"),
            "tests の 1 番目の setup は、コマンドの並びで書いてください。",
        ),
        (
            SETTINGS.replace("={report}", "=x"),
            "tests の 1 番目の command に、`{report}` と `{files}` を書いてください。",
        ),
        (
            SETTINGS.replace("'{files}'", "'x{files}'"),
            "tests の 1 番目の command に、`{report}` と `{files}` を書いてください。",
        ),
        (
            SETTINGS.replace("60", "0"),
            "tests の 1 番目の timeout_seconds は、1 以上の整数で書いてください。",
        ),
        (
            SETTINGS.replace("60", "true"),
            "tests の 1 番目の timeout_seconds は、1 以上の整数で書いてください。",
        ),
        (
            SETTINGS.replace("{CACHE: '{home}/.cache'}", "{CACHE: 1}"),
            "tests の 1 番目の env は、名前と文字の対応で書いてください。",
        ),
        (
            SETTINGS.replace("  reason: Lean のビルドが要る\n", ""),
            "exclude の 1 番目の reason は、文字で書いてください。",
        ),
        (
            SETTINGS.partition("exclude:")[0] + "exclude: site\n",
            "exclude は、include と reason の組の並びで書いてください。",
        ),
    ],
)
def test_settings_that_cannot_be_used(project, ran, capsys, text: str | bytes, reason: str) -> None:
    project.write(".kiro/settings/behavior.yaml", text)
    one_rewritten(project)
    code, out, err = old_tests(capsys)
    assert (code, out) == (2, "")
    start = "demo: 確かめられませんでした。.kiro/settings/behavior.yaml が使えません: "
    assert err.startswith(start + reason)
    assert "None" not in err
    assert err.endswith(f"{HOW}\n")


def test_without_the_yaml_packages_it_says_it_could_not_check(
    project: Project, capsys, monkeypatch
) -> None:
    project.question(3)
    project.spec(requirements(removals=["D-1: 通知(Q-03)"]))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(project.root / "claude"))

    def offline(command, **options):
        raise FileNotFoundError(2, "No such file or directory", command[0])

    monkeypatch.setattr(subprocess, "Popen", offline)
    with without_ruamel():
        code, out, err = check(capsys)
    assert (code, out) == (2, "")
    assert err.splitlines()[-1] == (
        "demo: 確かめられませんでした。YAML のパッケージ(ruamel.yaml と ruamel.yaml.clib)を"
        "インストールできませんでした: [Errno 2] No such file or directory: 'uv'"
    )


def test_project_that_cannot_run_tests(project: Project, ran: FakeTests, capsys) -> None:
    without_old_tests(project)
    one_rewritten(project)
    assert old_tests(capsys) == (
        0,
        "demo: 前の版のテストは走らせません(端末が要る)。\n",
        "",
    )
    assert record(project)["reason"] == "端末が要る"
    assert record(project)["results"] == []
    assert ran.calls == []


def test_tests_of_specs_that_cannot_be_checked(project: Project, ran, capsys) -> None:
    one_rewritten(project)
    project.write("app/new.py", "")
    assert old_tests(capsys) == cannot(
        "コミットしていない変更があります。コミットしてから走らせてください: app/new.py"
    )
    assert not files.exists(project.root / RECORD)
    project.approve(requirements(), baseline_start=project.git.first, behavior_check=False)
    assert old_tests(capsys) == cannot(
        "spec.json の behavior_check が true から変えられています。true に戻してください。"
    )
    changes = {"baseline_start": "1234567", "baseline_reflected": "2026-12-24"}
    project.approve(requirements(), **changes)
    code, out, err = old_tests(capsys)
    assert (code, out) == (2, "")
    assert "違います。元に戻してください。spec.json に baseline_reflected が" in err
    # 対象でないスペックでは、何も消さない
    project.git.forget()
    project.spec(requirements(), behavior_check=False)
    project.write(RECORD, "前の記録")
    assert old_tests(capsys)[0] == 0
    assert files.exists(project.root / RECORD)
    project.spec(requirements())
    project.write(".kiro/specs/demo/spec.json", "{")
    assert old_tests(capsys)[0] == 2
    assert not files.exists(project.root / RECORD)


def test_old_tests_are_run_without_the_nine_minutes(project, ran, capsys, monkeypatch) -> None:
    one_rewritten(project)
    times = count(step=1000)
    monkeypatch.setattr(behavior_check, "clock", lambda: next(times))
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}


def test_old_tests_in_a_lower_folder(mem_dir: Path, monkeypatch, capsys) -> None:
    project = new_project(mem_dir / "repository", monkeypatch, "services/shop")
    made = FakeTests()
    monkeypatch.setattr(behavior_tests, "run", made)
    project.write(".kiro/settings/behavior.yaml", SETTINGS)
    project.write("app/lock.txt", "1\n")
    one_rewritten(project)
    assert results(project, capsys) == {f"{A}::test_x": f"failed {FALL}"}
    assert made.calls[0].cwd.parts[-3:] == ("services", "shop", "app")


# --- 最終の段階: 前の版のテストの結果(5.1, 5.2) ---------------------------------------------


def old_record(capsys) -> None:
    """`tests` で結果を記録する。"""
    assert old_tests(capsys)[0] == 0


def unfinished(reason: str, lost: str = "") -> tuple[int, str, str]:
    """前の版のテストの結果が使えないときの、最終の段階の出力。lost は、ほかの無くなった物。"""
    where = ".kiro/specs/demo/behavior.md の `## Accounts` に、`- <左> -> <行き先>` の形で"
    listed = f"- {lost}\n{where}書いてください。\n" if lost else ""
    head = "demo: 前の版のテストのほかは、終わりまで確かめました(最終の段階)。\n"
    again = "`kiro-behavior tests demo` を走らせてください。"
    return 2, head + listed, cannot(f"{RECORD} {reason}{again}")[2]


OLD_FATES = (
    "書ける行き先: このスペックの要件の番号(例 `2.3`)、`D-<番号>`、`internal: <理由>`、"
    "`commit <SHA>`。"
)


def old_gone(key: str, why: str = f"落ちました({FALL})", fault: str = "") -> str:
    fault = fault or "行き先がありません。"
    return f"old {key}: {fault}前の版のテストが、今のソースで{why}。{OLD_FATES}"


def test_old_test_that_fails_now(project: Project, ran: FakeTests, capsys) -> None:
    old = case("test_x", has("v = 1")) + "needs('a.py', 'v')\n" + case("test_y", has("v = 1"))
    project.begin({"app/a.py": "v = 1\n", A: old, B: "needs('a.py', 'v = 1')\n" + case("test_b")})
    now = case("test_x", has("v  = 1")) + case("test_y", "1")
    changes = {"app/a.py": "v  = 1\n", A: now, B: case("test_b", "1")}
    project.change("feat(demo): 1", changes)
    old_record(capsys)
    broken = "走りませんでした(ModuleNotFoundError: No module named 'gone')"
    lost = [old_gone(f"{A}::test_x"), old_gone(f"{A}::test_y"), old_gone(f"{B}::test_b", broken)]
    code, out, err = final(capsys)
    assert (code, err) == (1, "")
    assert out.startswith(FINAL_FAILED + "".join(f"- {line}\n" for line in lost))
    accounts = [f"old {A}::test_x -> 1.1", f"old {A}::test_y -> D-1"]
    accounts.append(f"old {B}::test_b -> internal: 内部の名前を使っていた")
    project.spec(
        requirements(
            removals=[f"D-1: 名前(利用者「{WORDS}」)"], body=marked(("side new", ["開く。(brief)"]))
        ),
        baseline_start=project.git.first,
        approvals={"requirements": {"approved": True}},
    )
    project.accounts(*accounts)
    code, found = reads(capsys)
    # 行き先を書いても、前と今の中身は読む物に出る
    texts = [one for one in found if one.startswith("前の版が通らないテスト: ")]
    assert (code, len(texts)) == (1, 3)
    assert texts[0] == (
        f"前の版が通らないテスト: old {A}::test_x(今は {A}::test_x)\n"
        "    前:\n"
        "        def test_x():\n"
        "            has('a.py', 'v = 1')\n"
        "        \n"
        "        \n"
        "        needs('a.py', 'v')\n"
        "    今:\n"
        "        def test_x():\n"
        "            has('a.py', 'v  = 1')"
    )
    assert f"行き先を確かめる物: old {A}::test_x -> 1.1「開く。(brief)」" in found
    assert f"D-1 で消す物: 名前(利用者「{WORDS}」)\n    old {A}::test_y" in found
    # 承認のあとに加えた D-1 だけが残る
    assert [line for line in final(capsys)[1].split("\n") if line.startswith("- D-1: ")]
    project.accounts(
        accounts[0], accounts[0].replace("test_x -> 1.1", "test_y -> 1.1"), accounts[2]
    )
    project.spec(
        requirements(body=marked(("side new", ["開く。(brief)"]))),
        baseline_start=project.git.first,
        approvals={"requirements": {"approved": True}},
    )
    assert final(capsys) == (0, FINAL_PASSED, "")


def test_fates_that_old_tests_cannot_have(project: Project, ran: FakeTests, capsys) -> None:
    one_rewritten(project)
    old_record(capsys)
    key = f"{A}::test_x"
    faults = {
        f"{A}::test_x": "前の版のテストに、移した先は書けません。",
        "app/a.py「v  = 1」": "前の版のテストに、移した先は書けません。",
        "9.9": "`9.9` は、このスペックの要件にありません。",
        "D-9": "D-9 が `## Behavior Removals` にありません。",
    }
    for target, fault in faults.items():
        project.accounts(f"old {key} -> {target}")
        code, out, _ = final(capsys)
        assert (code, f"- {old_gone(key, fault=fault)}\n" in out) == (1, True), target
    project.accounts(f"old {A}::* -> D-1")
    assert "`*` を使えるのは、ファイルごと無くなった物と、" in final(capsys)[1]


def test_old_test_that_another_change_rewrote(project: Project, ran: FakeTests, capsys) -> None:
    text = case("test_x", has("v = 1")) + case("test_y")
    project.begin({"app/a.py": "v = 1\n", A: text, ".kiro/specs/other/spec.json": "{}"})
    beside = project.elsewhere("feat(other): 1", {A: text + case("test_z")})
    first = project.elsewhere("feat(other): 2", {A: text.replace("()", "(tmp)", 1)}, base=beside)
    changes = {"app/a.py": "v  = 1\n", A: case("test_x") + case("test_y")}
    second = project.elsewhere("feat(other): 3", changes, base=first)
    project.merge(second)
    ours = project.change("feat(demo): 1", {A: case("test_x") + case("test_y", "1")})
    late = project.elsewhere("feat(other): 4", {A: "x = 1\n"})
    old_record(capsys)
    key = f"{A}::test_x"
    for sha in (first, second):  # 途中の版を変えたコミットでもよい
        project.accounts(f"old {key} -> commit {sha[:7]}")
        code, out, _ = final(capsys)
        assert (code, old_gone(key) in out) == (0, False)
        assert f"行き先を確かめる物: old {key} -> commit {sha[:7]}" in reads(capsys)[1]
    reasons = {
        beside: "このテストの中身を変えていません",
        ours: "このスペックのコミットです",
        late: "スペック開始時点から今までの間のコミットではありません",
        project.git.first: "スペック開始時点から今までの間のコミットではありません",
    }
    for sha, reason in reasons.items():
        project.accounts(f"old {key} -> commit {sha[:7]}")
        code, out, _ = final(capsys)
        fault = f"`commit {sha[:7]}` は、{reason}。"
        assert (code, f"- {old_gone(key, fault=fault)}\n" in out) == (1, True)


def test_record_that_cannot_be_used(project: Project, ran: FakeTests, capsys) -> None:
    project.begin({"app/a.py": "v = 1\n\nw = 1\n", A: case("test_x") + case("test_y")})
    project.change(
        "feat(demo): 1", {"app/a.py": "v = 1\n", A: case("test_x", "1") + case("test_y", "1")}
    )
    gone = lines_lost("app/a.py:3", "w = 1")
    assert final(capsys) == unfinished("がありません。", gone)
    old_record(capsys)
    good = files.read_text(project.root / RECORD)
    project.accounts("app/a.py:3 -> internal: 使わない")
    assert final(capsys) == (0, FINAL_PASSED, "")
    data = json.loads(good)
    less = {**data, "results": data["results"][:1]}
    results_of = [
        {**data, "results": [{**data["results"][0], "result": "good"}, data["results"][1]]},
        {**data, "results": [1]},
        {**data, "results": 1},
        {**data, "results": [{"origin": "x"}]},
        {**data, "same_text_failed": [1]},
        {**data, "version": 2},
        [1],
    ]
    shape = "の形が違います。"
    for text, reason in [
        (json.dumps({**data, "source": "0"}), "は、今のソースで走らせた結果ではありません。"),
        (json.dumps(less), f"に、{A}::test_y の結果がありません。"),
        *((json.dumps(one), shape) for one in results_of),
        ("{", shape),
    ]:
        project.write(RECORD, text)
        assert final(capsys) == unfinished(reason)
    project.write(RECORD, good)
    project.change("feat(demo): 2", {"app/a.py": "v = 1\nmore = 1\n"})
    assert final(capsys) == unfinished("は、今のソースで走らせた結果ではありません。")
    project.remove(".kiro/settings/behavior.yaml")
    project.git.commit("feat(demo): 3")
    code, _, err = final(capsys)
    assert (code, err) == (2, cannot(f"設定がありません。{HOW}")[2])


def lines_lost(place: str, text: str) -> str:
    fates = (
        "書ける行き先: 移した先(例 `app/b.py「def load(」`)、このスペックの要件の番号(例 `2.3`)、"
        "`D-<番号>`、`internal: <理由>`、`commit <SHA>`。"
    )
    return f"{place}: 行き先がありません。消えた行: `{text}`。{fates}"


def test_test_of_another_spec_rewritten_in_the_merge(project, ran, capsys) -> None:
    project.begin({"app/a.py": "v = 1\n", ".kiro/specs/other/spec.json": "{}"})
    other = project.elsewhere("feat(other): 1", {A: case("test_x", has("v = 1"))})
    project.change("feat(demo): 1", {"app/a.py": "v  = 1\n"})
    project.merge(other, {A: case("test_x", has("v  = 1"))})
    old_record(capsys)
    key = f"{other[:7]}:{A}::test_x"
    assert old_gone(key) in final(capsys)[1]
    # 記録をコミットすると、マージが起点になる
    project.git.commit("docs(demo): 結果")
    code, out, err = final(capsys)
    assert (code, err, f"- {old_gone(key)}\n" in out) == (1, "", True)
    project.accounts(f"old {key} -> internal: 数だけを変えた")
    assert final(capsys) == (0, FINAL_PASSED, "")


def test_old_tests_that_are_to_be_read(project: Project, ran: FakeTests, capsys) -> None:
    lean = "app/tests/test_x_lean.py"
    old = case("test_x", "only_if('a.py', 'gpu')") + case("test_y", has("v = 1"))
    project.begin(
        {"app/a.py": "v = 1\n", A: old, lean: case("test_l"), B: case("test_b", has("z"))}
    )
    now = {A: old.replace("()", "(tmp)", 1), lean: case("test_l", "1"), B: case("test_b")}
    project.change("feat(demo): 1", {"app/a.py": "v  = 1\n", **now})
    old_record(capsys)
    code, found = reads(capsys)
    assert code == 0
    assert found[-4:] == [
        f"走らせなかった前の版のテスト: {lean}::test_l(Lean のビルドが要る)",
        f"始める前から通らないテスト: {A}::test_x",
        f"始める前から通らないテスト: {B}::test_b({FALL})",
        f"文は同じなのに、前の版のファイルでは通らなかったテスト: {A}::test_y",
    ]


def test_only_excluded_tests_need_no_record(project: Project, ran: FakeTests, capsys) -> None:
    lean = "app/tests/test_x_lean.py"
    project.begin({lean: case("test_l")})
    project.change("feat(demo): 1", {lean: case("test_l", "1")})
    line = f"走らせなかった前の版のテスト: {lean}::test_l(Lean のビルドが要る)"
    assert reads(capsys) == (0, [f"テストのファイルの中で消えた行: {lean}:2", line])


def test_project_without_tests_needs_no_record(project: Project, ran: FakeTests, capsys) -> None:
    without_old_tests(project)
    one_rewritten(project)
    project.remove(RECORD)
    code, found = reads(capsys)
    assert (code, found[-1]) == (
        0,
        f"前の版のテストは確かめていません(端末が要る):\n    {A}::test_x",
    )


# --- フック: `spec.json` への書き込み(4.1, 5.2) ----------------------------------------------

SPEC_JSON = ".kiro/specs/demo/spec.json"
TOLD = "検査の結果を直してから、もう一度記録してください。\n"


def hook(tool: str, cwd: Path, **tool_input: object) -> tuple[int, str]:
    """フックの終了コードと、エージェントに見せる文。"""
    data = {"tool_name": tool, "cwd": str(cwd), "tool_input": tool_input}
    result = behavior_check.run_hook(json.dumps(data, ensure_ascii=False), {"HOME": "/home/me"})
    return result.code, result.stderr


def stopped(what: str, stage: str, out: str, told: str = TOLD) -> tuple[int, str]:
    return 2, f"{what}を止めました。{stage}の検査に合格していません。{told}{out}"


def spec_text(project: Project, **changes: object) -> str:
    data = json.loads(files.read_text(project.root / SPEC_JSON))
    return json.dumps(data | changes, ensure_ascii=False)


WRITTEN = {"requirements": {"generated": True, "approved": False}}
DONE = {"phase": "implementation-complete"}
WRITE = "spec.json への書き込み"


def write_spec(project: Project, **changes: object) -> tuple[int, str]:
    path = str(project.root / SPEC_JSON)
    return hook("Write", project.root, file_path=path, content=spec_text(project, **changes))


def test_requirements_record_needs_the_check(project: Project, capsys) -> None:
    project.spec(requirements(removals=None), phase="initialized")
    said = check(capsys)[1]
    for record in ({"phase": "requirements-generated"}, {"approvals": WRITTEN}):
        assert write_spec(project, **record) == stopped(WRITE, "要件の段階", said)
    # 記録でない書き込みと、別の形の値
    for other in ({"phase": "design-generated"}, {"approvals": {"requirements": 1}}, {"x": 1}):
        assert write_spec(project, **other) == (0, "")
    project.spec(requirements(), phase="initialized")
    assert write_spec(project, phase="requirements-generated", approvals=WRITTEN) == (0, "")
    # すでに同じ記録がある
    project.spec(requirements(removals=None), phase="requirements-generated", approvals=WRITTEN)
    assert write_spec(project, language="ja") == (0, "")
    assert write_spec(project, phase="tasks-generated") == (0, "")
    assert write_spec(project, phase="requirements-generated", approvals={}) == (0, "")


def test_completion_record_needs_the_final_check(project: Project, capsys) -> None:
    project.begin({"app/a.py": "a = 1\nb = 1\n"})
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    said = final(capsys)[1]
    assert write_spec(project, **DONE) == stopped(WRITE, "最終の段階", said)
    # 要件の記録と同時でも、最終の段階を確かめる
    assert write_spec(project, **DONE, approvals=WRITTEN)[0] == 2
    project.accounts("app/a.py:2 -> internal: 使わない")
    assert write_spec(project, **DONE) == (0, "")
    # 確かめられないときも断る
    project.write("app/new.py", "")
    code, out, err = final(capsys)
    assert (code, out) == (2, "")
    assert write_spec(project, **DONE) == stopped(WRITE, "最終の段階", err)


def test_every_tool_that_writes_the_record(project: Project) -> None:
    project.spec(requirements(removals=None), phase="initialized", approvals={}, note="initialized")
    path = str(project.root / SPEC_JSON)

    def edit(old: str, new: str, **more: object) -> int:
        texts = {"old_string": old, "new_string": new, **more}
        multi = hook("MultiEdit", project.root, file_path=path, edits=[texts])
        one = hook("Edit", project.root, file_path=path, **texts)
        assert one == multi
        return one[0]

    assert edit('"phase": "initialized"', '"phase": "requirements-generated"') == 2
    assert edit('"phase": "init', '"phase": "design') == 0
    assert edit("initialized", "requirements-generated", replace_all=True) == 2
    # 道具が断る書き換え
    assert edit("initialized", "requirements-generated") == 0
    assert edit("none", "requirements-generated") == 0
    wrong = {"old_string": '"phase": "initialized"', "new_string": 1}
    assert hook("Edit", project.root, file_path=path, **wrong) == (0, "")
    assert hook("Write", project.root, file_path=path, content=1) == (0, "")
    two = [
        {"old_string": '"phase": "initialized"', "new_string": '"phase": "x"'},
        {"old_string": '"x"', "new_string": '"requirements-generated"'},
    ]
    assert hook("MultiEdit", project.root, file_path=path, edits=two)[0] == 2
    text = files.read_text(Path(path)).replace("initialized", "requirements-generated")
    project.remove(SPEC_JSON)
    assert hook("Edit", project.root, file_path=path, old_string="", new_string=text)[0] == 2
    assert hook("Edit", project.root, file_path=path, old_string="a", new_string=text)[0] == 0
    made = [
        {"old_string": "", "new_string": text.replace("requirements-generated", "x")},
        {"old_string": '"phase": "x"', "new_string": '"phase": "requirements-generated"'},
    ]
    assert hook("MultiEdit", project.root, file_path=path, edits=made)[0] == 2


def test_writes_that_are_not_records(project: Project) -> None:
    project.spec(requirements(removals=None), phase="initialized", behavior_check=False)
    # 対象でないスペック
    assert write_spec(project, **DONE) == (0, "")
    project.spec(requirements(removals=None), phase="initialized")
    text = spec_text(project, phase="requirements-generated")
    for rel in ("requirements.md", "qa/spec.json", "../spec.json", "../../spec.json"):
        path = str(project.root / ".kiro/specs/demo" / rel)
        assert hook("Write", project.root, file_path=path, content=text) == (0, "")
    path = str(project.root / SPEC_JSON)
    assert hook("Write", project.root, file_path=path, content="{") == (0, "")
    assert hook("Write", project.root, file_path=path, content="[]") == (0, "")
    assert hook("Read", project.root, file_path=path, content=text) == (0, "")
    # 場所の書き方が違っても、同じファイル
    files.make_symlink(project.root / "link", project.root / ".kiro/specs/demo")
    for path in (
        SPEC_JSON,
        f"app/../{SPEC_JSON}",
        ".kiro/specs/demo/./spec.json",
        "link/spec.json",
    ):
        assert hook("Write", project.root, file_path=path, content=text)[0] == 2


def test_dropping_the_target_does_not_skip_the_check(project: Project, capsys) -> None:
    project.spec(requirements(removals=None), phase="initialized")
    record = {"phase": "requirements-generated", "behavior_check": None}
    # まだコミットしていない印も、消したことが分かる
    assert write_spec(project, **record) == stopped(WRITE, "要件の段階", check(capsys)[1])
    project.git.commit("docs(demo): 初め")
    said = f"{FAILED}- {behavior_check.TARGET_DROPPED}\n"
    assert write_spec(project, **record) == stopped(WRITE, "要件の段階", said)


def test_write_into_another_worktree(project: Project, mem_dir: Path, monkeypatch, capsys) -> None:
    here = project.git
    project.spec(requirements(), phase="initialized")
    other = Project(mem_dir / "worktree")
    monkeypatch.setattr(
        behavior_check,
        "git",
        lambda root, *rest: (other.git if root.is_relative_to(other.root) else here)(root, *rest),
    )
    other.brief()
    other.spec(requirements(removals=None), phase="initialized")
    path = str(other.root / SPEC_JSON)
    text = spec_text(other, phase="requirements-generated")
    # 検査するのは、書き込む側の書類
    code, said = hook("Write", project.root, file_path=path, content=text)
    assert (code, FAILED in said) == (2, True)
    assert write_spec(project, phase="requirements-generated") == (0, "")


def test_hook_input_that_cannot_be_read(project: Project) -> None:
    for text in ("{", "[]", '{"tool_name": "Write"}', '{"tool_name": "Write", "tool_input": 1}'):
        result = behavior_check.run_hook(text, {})
        assert (result.code, result.stderr) == (2, "フックの入力が読めないので、止めました。\n")
    assert hook("Write", project.root) == (0, "")
    assert hook("Write", project.root, file_path=1, content="{}") == (0, "")
    assert hook("Bash", project.root, command=1) == (0, "")


# --- フック: コミット(4.1, 5.2) ---------------------------------------------------------------


def test_entry_of_the_hook(project: Project, capsys, monkeypatch) -> None:
    project.spec(requirements(removals=None), phase="initialized")
    text = spec_text(project, phase="requirements-generated")
    for content, code in ((text, 2), ("{}", 0)):
        tool_input = {"file_path": "~/.kiro/specs/demo/spec.json", "content": content}
        command = {"command": "cd ~; git commit"}
        write = {"tool_name": "Write", "cwd": str(project.root), "tool_input": tool_input}
        tool_input["file_path"] = str(project.root / SPEC_JSON)
        monkeypatch.setattr("sys.argv", ["kiro-behavior", "hook"])
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(write)))
        assert behavior_check.main() == code
        out, err = capsys.readouterr()
        assert (out, err.startswith(f"{WRITE}を止めました。")) == ("", code == 2)
    # 環境変数の HOME を使う
    project.write(SPEC_JSON, text)
    monkeypatch.setenv("HOME", str(project.root))
    bash_input = {"tool_name": "Bash", "cwd": "/none", "tool_input": command}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(bash_input)))
    assert behavior_check.main() == 2
    assert capsys.readouterr().err.startswith("git commitを止めました。")


COMMIT = "git commit"
TOLD_COMMIT = (
    "spec.json に書いた記録を元に戻し(`git add` したあとなら、`git restore --staged <場所>` も、"
    "コミットとは別に走らせ)、実装を先にコミットしてください。"
    "検査に合格してから、もう一度記録します。"
    "ほかのスペックの変更を取り込んでいるなら、`git merge` で取り込み直すか、"
    "取ってきた変更にブランチの名前を付けて(`git branch <名前> <コミット>`)から、"
    "コミットしてください。\n"
)


def bash(project: Project, command: str, cwd: str = "") -> tuple[int, str]:
    return hook("Bash", project.root / cwd, command=command)


def recorded_by_a_script(project: Project) -> str:
    """コマンドで、完了の記録を `spec.json` に書いた所。検査の出力を返す。"""
    project.begin({"app/a.py": "a = 1\nb = 1\n"})
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    project.write(SPEC_JSON, spec_text(project, **DONE))
    return (
        f"{FINAL_FAILED}- {lines_lost('app/a.py:2', 'b = 1')}\n"
        ".kiro/specs/demo/behavior.md の `## Accounts` に、`- <左> -> <行き先>` の形で"
        "書いてください。\n"
    )


def test_commit_of_a_record_that_did_not_pass(project: Project) -> None:
    said = recorded_by_a_script(project)
    refused_commit = stopped(COMMIT, "最終の段階", said, TOLD_COMMIT)
    for command in (
        "git commit -m x",
        "git add -A && git commit -qm 'x'",
        "git -c user.name=a commit",
        "cd app\ngit commit -m x",
        "cd app; cd ..; git -C app commit",
        "(cd app && git commit)",
        "if true; then git commit; fi",
        "GIT_EDITOR=true command git commit --amend",
        "/usr/bin/git commit",
        "bash -c 'cd app && git commit'",
        'x="$(git commit -m "a b")"',
        "echo `git commit`",
        "env A=1 timeout 60 git commit",
        "git commit -F - <<'EOF'\nfeat: it's $(x) `y` \"\nEOF",
        "cat <<EOF | tee x\n'\nEOF\ngit commit",
        "git log # it's\ngit commit",
        "git add x\\\n y && git \\\n commit",
        "{ git commit; } > /dev/null 2>&1",
        "git log|git commit",
        "! git commit&",
        "git commit; cd /none",
        "n=$((1 << 3))\ngit commit",
        "(( n << 2 ))\ngit commit",
        "ls > x\ngit commit\nx",
        "cat <<EOF\n\tEOF\nEOF\ngit commit",
        "cat <<EOF\nEOF\nls\ngit commit",
        " git commit",
        "X=1 git commit",
        "echo 'a' && git commit -m 'b'",
        "git comm\\it",
        "git com\\\nmit",
        'git "commit"',
        'git "com\\\nmit"',
        'git commit -m "a \\" X',
        'git commit -m "X',
        "cat <(git commit)",
        "echo `git commit",
        "echo `ls`; git commit",
        "git commit; echo `ls`",
        "echo `echo \\`git commit\\``",
        "echo `cd /none`; git commit",
        "time ls; git commit",
        "eval git commit",
        "eval 'cd app; git commit'",
        "sh -c 'git commit'",
        "zsh -lc 'git commit'",
        "dash -c 'git commit'",
        "git -C app commit; git -C /none commit",
    ):
        assert bash(project, command) == refused_commit, command
    for command in (
        "git status",
        "git log --grep commit",
        "echo git commit",
        "echo 'x; git commit'",
        'echo "x; git commit"',
        "rg 'git commit' docs # git commit",
        "cat <<EOF\ngit commit\nEOF",
        "cat <<-'EOF'\n\tgit commit\n\tEOF\nls",
        "ls\nEOF\ncat <<EOF\ngit commit\nEOF",
        "echo > git commit",
        "git commit-tree x",
        "cd /none && git commit",
        "cd /none/X && git commit",
        "git",
        "git -C",
        "git -c",
        "time",
        "ls",
    ):
        assert bash(project, command) == (0, ""), command


def test_one_reason_for_two_commits(project: Project) -> None:
    said = recorded_by_a_script(project)
    refused_commit = stopped(COMMIT, "最終の段階", said, TOLD_COMMIT)
    assert bash(project, "git commit; git -C app commit; git -C .. commit") == refused_commit


def test_every_command_of_a_hook_has_the_time_limit(
    project: Project, worktrees: Project, monkeypatch
) -> None:
    """どの道を通っても、残りの時間を git に渡す。"""
    limits: list[float | None] = []
    before = behavior_check.git

    def git(root, args, data, timeout):
        limits.append(timeout)
        return before(root, args, data, timeout)

    monkeypatch.setattr(behavior_check, "git", git)
    monkeypatch.setattr(behavior_check, "clock", lambda: 0.0)
    assert write_spec(project, phase="requirements-generated") == (0, "")
    # まだコミットしていないスペックの印を消す書き込みでは、2 度確かめる
    project.spec(requirements(), name="second")
    path = str(project.root / ".kiro/specs/second/spec.json")
    content = '{"phase": "requirements-generated"}'
    assert hook("Write", project.root, file_path=path, content=content) == (0, "")
    project.write(SPEC_JSON, spec_text(project, phase="requirements-generated"))
    for command in (
        "git commit",
        f"git -C {worktrees.root} commit",
        "cd $WORK; git commit",
        "kiro-baseline apply demo",
    ):
        assert bash(project, command)[0] in (0, 2)
    assert set(limits) == {540.0}


def test_commit_that_cannot_be_judged_in_time(project: Project, monkeypatch) -> None:
    recorded_by_a_script(project)
    seen = count()
    monkeypatch.setattr(behavior_check, "clock", lambda: 600.0 * (next(seen) > 0))
    said = "検査を走らせられないので、止めました。時間の上限(9 分)を超えました。\n"
    assert bash(project, "git commit") == (2, said)


def test_commit_of_a_record_that_passes(project: Project) -> None:
    recorded_by_a_script(project)
    project.accounts("app/a.py:2 -> internal: 使わない")
    assert bash(project, "git commit") == (0, "")
    project.git.commit("docs(demo): 済み")
    # 記録がコミットされていれば、もう調べない
    project.accounts()
    assert bash(project, "git commit") == (0, "")


def test_commit_of_a_staged_record(project: Project) -> None:
    """コミットされるのは、`git add` した中身。今のファイルだけを戻しても通さない。"""
    said = recorded_by_a_script(project)
    refused_commit = stopped(COMMIT, "最終の段階", said, TOLD_COMMIT)
    recorded = files.read_text(project.root / SPEC_JSON)
    project.git.stage()
    assert bash(project, "git commit") == refused_commit
    project.write(SPEC_JSON, spec_text(project, phase="tasks-generated"))
    assert bash(project, "git commit") == refused_commit
    # 場所が決まらないときも、同じ記録を 1 度だけ挙げる
    said = UNKNOWN_PLACE.format(place=project.root / SPEC_JSON) + said
    assert bash(project, "cd $WORK && git commit") == (2, said)
    project.write(SPEC_JSON, recorded)
    assert bash(project, "cd $WORK && git commit") == (2, said)
    # ステージからも戻す
    project.write(SPEC_JSON, spec_text(project, phase="tasks-generated"))
    project.git.stage()
    assert bash(project, "git commit") == (0, "")


def test_commit_of_a_staged_record_whose_file_is_gone(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    project.write(".kiro/specs/late/spec.json", json.dumps({"behavior_check": True, **DONE}))
    project.git.stage()
    project.remove(".kiro/specs/late/spec.json")
    files.remove_tree(project.root / ".kiro/specs/late")
    assert bash(project, "git commit")[0] == 2


def test_commit_of_an_untargeted_project_whose_folder_is_gone(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    project.write("new/.kiro/specs/old/spec.json", json.dumps(DONE))
    project.git.stage()
    files.remove_tree(project.root / "new")
    for command in ("git commit", "cd $WORK; git commit"):
        assert bash(project, command) == (0, "")
    # 対象のスペックなら、確かめられないので止める
    project.write("new/.kiro/specs/old/spec.json", json.dumps({"behavior_check": True, **DONE}))
    project.git.stage()
    files.remove_tree(project.root / "new")
    for command in ("git commit", "cd $WORK; git commit"):
        code, said = bash(project, command)
        assert (code, "git を動かせません" in said) == (2, True)


def test_one_time_limit_for_a_whole_call(project: Project, monkeypatch) -> None:
    """1 回のフックで 2 つのスペックを調べても、上限は合わせて 9 分。"""
    start = project.begin({"app/a.py": "a = 1\n"})
    approved = {"requirements": {"generated": True, "approved": True}}
    project.spec(requirements(), name="second", baseline_start=start, approvals=approved)
    project.git.commit("docs(second): 要件")
    for name in ("demo", "second"):
        path = f".kiro/specs/{name}/spec.json"
        data = json.loads(files.read_text(project.root / path))
        project.write(path, json.dumps(data | DONE))
    seen = count()
    monkeypatch.setattr(behavior_check, "clock", lambda: 0.0 * next(seen))
    assert bash(project, "git commit") == (0, "")
    step = 540 / (next(seen) * 0.75)
    again = count()
    monkeypatch.setattr(behavior_check, "clock", lambda: step * next(again))
    code, said = bash(project, "git commit")
    assert (code, "時間の上限(9 分)を超えました。" in said) == (2, True)


def test_commit_without_records_starts_few_commands(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\n"})
    old = {"feature_name": "old", "phase": "implementation-complete"}
    for number in range(30):
        project.write(f".kiro/specs/old-{number}/spec.json", json.dumps(old))
    project.write(".kiro/specs/README.md", "")
    project.git.commit("docs(old): 前からある物")
    project.write("app/a.py", "a = 2\n")
    project.git.calls.clear()
    assert bash(project, "git commit") == (0, "")
    # スペックの数だけ git を起動しない。新しい記録が無ければ、履歴も読まない
    assert not [call for call in project.git.calls if "log" in call]
    assert len(project.git.calls) <= 7
    # 対象でないスペックの記録
    project.write(".kiro/specs/new/spec.json", json.dumps({**old, "feature_name": "new"}))
    assert bash(project, "git commit") == (0, "")


def test_commit_in_a_repository_without_commits(project: Project) -> None:
    project.spec(requirements(removals=None), phase="requirements-generated")
    code, said = bash(project, "git commit")
    assert (code, FAILED in said) == (2, True)
    project.git.top = project.root / "elsewhere"
    for command in ("git commit", "cd $WORK; git commit"):
        assert bash(project, command) == (0, "")
        assert bash(project, command, "none") == (0, "")


def test_commit_in_the_middle_of_a_merge(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\nb = 1\n", ".kiro/specs/other/spec.json": "{}"})
    record = {"feature_name": "other", "behavior_check": True, **DONE}
    text = json.dumps(record)
    other = project.elsewhere("docs(other): 済み", {".kiro/specs/other/spec.json": text})
    project.write(".kiro/specs/other/spec.json", text)
    assert bash(project, "git commit")[0] == 2
    project.git.merge_head = other
    assert bash(project, "git commit") == (0, "")
    # 取り込まれる側に無い記録は、マージの途中でも調べる
    recorded = spec_text(project, phase="requirements-generated")
    project.spec(requirements(removals=None))
    project.write(SPEC_JSON, recorded)
    assert bash(project, "git commit")[0] == 2


OTHER_JSON = ".kiro/specs/other/spec.json"


def taken_without_a_merge(project: Project) -> str:
    """別のスペックの完了の記録を、マージでない方法で取り込んでいる所。元のコミットを返す。"""
    project.begin({"app/a.py": "a = 1\n", OTHER_JSON: '{"behavior_check": true}'})
    text = json.dumps({"behavior_check": True, "note": "済み", **DONE})
    other = project.elsewhere("docs(other): 済み", {OTHER_JSON: text})
    project.change("docs(demo): 進める", {"app/b.py": ""})
    project.write(OTHER_JSON, text)
    project.git.stage()
    return other


def test_commit_of_a_record_on_another_branch(project: Project) -> None:
    other = taken_without_a_merge(project)
    commands = ("git commit", "cd $WORK && git commit")
    # どのブランチにも無い記録では、進め方を伝えて断る。`git stash` した物は、ブランチではない
    code, said = bash(project, "git commit")
    assert (code, TOLD_COMMIT in said) == (2, True)
    project.git.point("refs/stash", other)
    assert [bash(project, command)[0] for command in commands] == [2, 2]
    for ref in ("refs/heads/other", "refs/remotes/origin/other", "refs/tags/v1"):
        project.git.refs = {ref: other}
        assert [bash(project, command) for command in commands] == [(0, "")] * 2, ref
    # 履歴の全部のファイルは読まない
    [read] = {call for call in project.git.calls if "--branches" in call}
    assert read[-2:] == ("--", OTHER_JSON)
    # 字下げの違いは見ない。値が違えば、新しい記録
    record = json.loads(files.read_text(project.root / OTHER_JSON))
    project.write(OTHER_JSON, json.dumps(record, indent=2))
    assert bash(project, "git commit") == (0, "")
    project.write(OTHER_JSON, json.dumps(record | {"note": "別"}))
    assert bash(project, "git commit")[0] == 2


def test_record_of_this_spec_is_checked_with_the_ones_taken(project: Project) -> None:
    other = taken_without_a_merge(project)
    project.git.point("refs/heads/other", other)
    done = files.read_text(project.root / OTHER_JSON)
    # 同じ中身でも、別の場所の記録は新しい
    project.write(".kiro/specs/third/spec.json", done)
    code, said = bash(project, "git commit")
    assert (code, "\nthird: " in said, "\nother: " in said) == (2, True, False)
    project.remove(".kiro/specs/third/spec.json")
    project.spec(requirements(removals=None), phase="requirements-generated")
    code, said = bash(project, "git commit")
    assert (code, FAILED in said) == (2, True)


@pytest.fixture
def worktrees(project: Project, mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    """記録の無い project と、合格しない記録のある、もう 1 つのワークツリー。"""
    project.begin({"app/a.py": "a = 1\n"})
    other = Project(mem_dir / "worktree")
    here = project.git
    here.worktrees = other.git.worktrees = [here.top, other.git.top]
    monkeypatch.setattr(
        behavior_check,
        "git",
        lambda root, *rest: (other.git if root.is_relative_to(other.root) else here)(root, *rest),
    )
    other.brief()
    other.spec(requirements(removals=None))
    other.git.commit("始める前")
    other.write(SPEC_JSON, spec_text(other, phase="requirements-generated"))
    return other


def test_commit_in_another_worktree(project: Project, worktrees: Project) -> None:
    root = worktrees.root
    for command in (
        f"cd {root} && git commit",
        f"cd '{root}/.kiro'\ngit commit",
        f"git -C {root} commit",
        f"cd -- {root}; git -C .kiro -C .. commit",
        f"pushd {root}; git commit",
        f"git -C {root} commit; git commit",
        f"cd {root}; eval git commit",
        f"eval cd {root}; git commit",
        f"cd $WORK; cd {root}; git commit",
    ):
        code, said = bash(project, command)
        assert (code, FAILED in said) == (2, True), command
    for command in (
        "git commit",
        f"(cd {root}); git commit",
        f"(cd {root} && ls) && git commit",
        f"x=$(cd {root}; ls); git commit",
        f"cd {root}; cd {project.root}; git commit",
    ):
        assert bash(project, command) == (0, ""), command


def test_commit_at_home(project: Project, worktrees: Project) -> None:
    home = str(worktrees.root)
    for command, code in {
        "cd; git commit": 2,
        "cd ~ && git commit": 2,
        "git -C ~/.kiro commit": 2,
        "cd ~/none; git commit": 0,
        "git commit": 0,
    }.items():
        data = {"tool_name": "Bash", "cwd": str(project.root), "tool_input": {"command": command}}
        assert behavior_check.run_hook(json.dumps(data), {"HOME": home}).code == code, command


WRITE_PLACE = "変数や記号を使わずに、フォルダの場所をそのまま書いてください。\n"
UNKNOWN_PLACE = (
    "git commit を止めました。検査するフォルダを、コマンドの文から決められません。"
    "まだ検査に合格していない記録が {place} にあります。" + WRITE_PLACE
)


def test_commit_in_a_place_that_cannot_be_read(
    project: Project, worktrees: Project, capsys
) -> None:
    good = files.read_text(project.root / DOC)
    project.write(DOC, requirements(removals=None))
    failed = check(capsys)[1]
    project.write(DOC, good)
    said = UNKNOWN_PLACE.format(place=worktrees.root / SPEC_JSON) + failed
    for command in (
        "cd $WORK && git commit",
        'cd "$WORK/a"; git commit',
        "git -C $WORK commit",
        "cd $(cat place); git commit",
        "cd - && git commit",
        "cd ~other && git commit",
        "cd $WORK; cd app; git commit",
        "cd /tmp/*; git commit",
        "popd; git commit",
        "git --git-dir=x commit",
        "git --work-tree x commit",
        "GIT_DIR=x git commit",
        'bash -c "cd $WORK && git commit"',
    ):
        assert bash(project, command) == (2, said), command
    # 合格した記録では断らず、残りのワークツリーも調べる
    project.write(SPEC_JSON, spec_text(project, phase="requirements-generated"))
    assert bash(project, "cd $WORK && git commit") == (2, said)
    # 合格しない記録が見つかったら、残りは調べない
    project.write(DOC, requirements(removals=None))
    worktrees.git.calls.clear()
    first = UNKNOWN_PLACE.format(place=project.root / SPEC_JSON) + failed
    assert bash(project, "cd $WORK && git commit") == (2, first)
    assert not worktrees.git.calls
    project.write(DOC, good)
    project.write(SPEC_JSON, spec_text(project, phase="initialized"))
    # 知っている場所に着けば、そこを調べる
    assert bash(project, f"cd $WORK; cd {project.root}; git commit") == (0, "")
    # ホームは分かる
    assert bash(project, "cd ~/x; git commit") == (0, "")
    assert bash(project, "cd; git commit") == (0, "")
    # どのワークツリーにも新しい記録が無ければ通す
    worktrees.git.commit("docs(demo): 書く")
    assert bash(project, "cd $WORK && git commit") == (0, "")
    worktrees.write(SPEC_JSON, spec_text(worktrees, behavior_check=False, **DONE))
    worktrees.git.forget()
    worktrees.git.commit("始める前")
    assert bash(project, "cd $WORK && git commit") == (0, "")


UNKNOWN = "cd $WORK && git commit"


def test_records_of_another_worktree_that_pass(project: Project, worktrees: Project) -> None:
    """場所が読めなくても、別のワークツリーの記録が全部合格なら、関係の無いコミットを止めない。"""
    worktrees.spec(requirements(), phase="requirements-generated")
    worktrees.spec(requirements(), name="second", phase="requirements-generated")
    assert bash(project, UNKNOWN) == (0, "")
    second = ".kiro/specs/second"
    worktrees.write(f"{second}/requirements.md", requirements(removals=None))
    code, said = bash(project, UNKNOWN)
    place = UNKNOWN_PLACE.format(place=worktrees.root / second / "spec.json")
    assert (code, said.startswith(place + "second: 不合格(要件の段階)。\n")) == (2, True)


def test_record_of_another_worktree_that_cannot_be_checked(
    project: Project, worktrees: Project
) -> None:
    worktrees.write(SPEC_JSON, spec_text(worktrees, **DONE))
    worktrees.write("app/x.py", "x = 1\n")
    code, said = bash(project, UNKNOWN)
    place = UNKNOWN_PLACE.format(place=worktrees.root / SPEC_JSON)
    assert (code, said.startswith(place + "demo: 確かめられませんでした。")) == (2, True)


def test_one_time_limit_for_all_worktrees(
    project: Project, worktrees: Project, monkeypatch
) -> None:
    """別々のワークツリーの記録を調べても、上限は合わせて 9 分。"""
    project.write(SPEC_JSON, spec_text(project, phase="requirements-generated"))
    worktrees.spec(requirements(), phase="requirements-generated")
    seen = count()
    monkeypatch.setattr(behavior_check, "clock", lambda: 0.0 * next(seen))
    assert bash(project, UNKNOWN) == (0, "")
    # どこで上限を超えても、記録かワークツリーの場所と、進め方を伝える
    places = []
    for last in range(1, next(seen)):
        now = count()
        monkeypatch.setattr(behavior_check, "clock", lambda n=now, at=last: 600.0 * (next(n) >= at))
        code, said = bash(project, UNKNOWN)
        assert (code, "時間の上限(9 分)を超えました。" in said) == (2, True), last
        assert TOLD_COMMIT not in said
        if WRITE_PLACE in said:
            places.append(re.search(r"(/\S+) (?:にあります|の記録を)", said)[1])
        else:
            assert not places  # ワークツリーの一覧を取る前
    assert list(dict.fromkeys(places)) == [
        str(one)
        for root in (project.git.top, worktrees.git.top)
        for one in (root, root / SPEC_JSON)
    ]


def test_commit_in_a_lower_folder(mem_dir: Path, monkeypatch) -> None:
    project = new_project(mem_dir / "repository", monkeypatch, "services/shop")
    recorded_by_a_script(project)
    files.make_dir(project.root / "app/deep")
    assert bash(project, "git commit", "app/deep")[0] == 2
    # プロジェクトの上のフォルダからのコミットも、同じ記録を含む
    assert bash(project, "cd ../..; git commit")[0] == 2


# --- フック: 現行仕様への取り込み(5.2) ------------------------------------------------------

APPLY = "kiro-baseline"
TOLD_APPLY = (
    "最終の検証(/kiro:validate-impl)をやり直してください。"
    "取り込みを頼まれたエージェントは、この文を呼び出し元にそのまま返してください。\n"
)
UNKNOWN_SPEC = (
    "kiro-baseline を止めました。検査するフォルダかスペックを、コマンドの文から決められません。"
    "変数や記号を使わずに、フォルダの場所とスペックの名前をそのまま書いてください。\n"
)


def test_baselines_take_in_only_what_passes(project: Project) -> None:
    said = recorded_by_a_script(project)
    project.git.commit("docs(demo): 済み")
    refused_apply = stopped(APPLY, "最終の段階", said, TOLD_APPLY)
    for command in (
        "kiro-baseline apply demo",
        f"cd {project.root} && kiro-baseline archive demo",
        "kiro-baseline plan demo && kiro-baseline apply 'demo' 2>&1 | tail",
        "app/plugins/kiro/bin/kiro-baseline apply demo",
        "env A=1 kiro-baseline apply demo",
        "bash -c 'kiro-baseline apply demo'",
    ):
        assert bash(project, command) == refused_apply, command
    for command in (
        "kiro-baseline plan demo",
        "kiro-baseline check list",
        "kiro-baseline apply --help",
        "kiro-baseline apply -h",
        "kiro-baseline",
        "rg 'kiro-baseline apply demo' docs",
        "echo kiro-baseline apply demo",
        "kiro-baseline apply none",
        "cd /none && kiro-baseline apply demo",
    ):
        assert bash(project, command) == (0, ""), command
    project.accounts("app/a.py:2 -> internal: 使わない")
    assert bash(project, "kiro-baseline apply demo") == (0, "")


def test_baselines_with_a_name_that_cannot_be_read(project: Project) -> None:
    for command in (
        "kiro-baseline apply $SPEC",
        "for s in a b; do kiro-baseline archive $s; done",
        "echo demo | xargs kiro-baseline apply",
        "kiro-baseline $WHAT demo",
        "cd $WORK && kiro-baseline apply demo",
        "kiro-baseline apply ./demo",
    ):
        assert bash(project, command) == (2, UNKNOWN_SPEC), command


def test_archive_after_the_reflection(project: Project) -> None:
    project.begin({"app/a.py": "a = 1\nb = 1\n"})
    project.change("feat(demo): 1", {"app/a.py": "a = 1\n"})
    project.baseline("list", {1: [ONE]}, specs=["demo"])
    project.write(SPEC_JSON, spec_text(project, baseline_reflected="2026-12-24", **DONE))
    assert bash(project, "kiro-baseline archive demo") == (0, "")
    # 取り込んでいないのに書いた記録では、通さない
    project.baseline("list", {1: [ONE]}, specs=["first"])
    assert bash(project, "kiro-baseline archive demo")[0] == 2


def test_baselines_of_another_worktree(project: Project, worktrees: Project) -> None:
    command = "kiro-baseline apply demo"
    assert bash(project, command) == (0, "")
    assert bash(project, f"cd {worktrees.root} && {command}")[0] == 2
