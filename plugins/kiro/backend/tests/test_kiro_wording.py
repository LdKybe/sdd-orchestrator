"""コマンド kiro-wording の入口 `kiro_spec.wording.cli.main` を通す試験。

スペック spec-japanese-check の design.md の Testing Strategy の Items。
書類・質問のファイル・設定は、試験がメモリの上のプロジェクトに用意する入力である。
プロジェクトの場所は、コマンドと同じくカレントディレクトリ(`hook` では環境変数と Hook の入力)で
決まる。読み直しの記録の保存先は、記録をメモリに持つ保存先(`MemoryStore`)に替える
(Test Boundaries の「ファイルの書き出し」)。
"""

import hashlib
import io
import json
import re
from pathlib import Path

import pytest
from kiro_spec import files
from kiro_spec.wording.cli import main

SPEC = "demo"
PLUGIN_RULE = Path(__file__).resolve().parents[2] / "rules/wording-review.md"

WORDING = """version: 1
words:
- word: 足す決まり
  instead: 加わる決まり、追加する規則
  why: ふつうは使わない言い方
  allow: [足す決まりごと]
- word: 印
  instead: マーク
  why: 意味が広い
"""


@pytest.fixture
def project(mem_dir: Path) -> Path:
    """言葉の一覧を持つプロジェクト。カレントディレクトリをそこにする。"""
    root = mem_dir / "project"
    files.write_text_atomic(root / ".kiro" / "settings" / "wording.yaml", WORDING)
    files.make_dir(root / ".kiro" / "specs" / SPEC)
    files.FILES.chdir(root)
    return root


def write(project: Path, relative: str, text: str) -> str:
    path = project / ".kiro" / "specs" / SPEC / relative
    files.write_text_atomic(path, text)
    return str(path.relative_to(project))


# --- lint: Markdown と設定 -----------------------------------------------------------------------


def test_lint_reports_word_line_and_replacement(project, capsys):
    doc = write(project, "design.md", "# 設計\n\nここに足す決まりは 1 つだけで、\n残りは無い。\n")

    code = main(["lint", doc])

    out = capsys.readouterr().out
    assert code == 1
    lines = out.strip().splitlines()
    assert len(lines) == 1
    assert doc in lines[0]
    assert ":3:" in lines[0]
    assert "足す決まり" in lines[0]
    assert "加わる決まり、追加する規則" in lines[0]


def test_lint_reports_each_occurrence_on_its_own_line(project, capsys):
    doc = write(project, "requirements.md", "印を付ける。\n\n足す決まりと印。\n")

    code = main(["lint", doc])

    lines = capsys.readouterr().out.strip().splitlines()
    assert code == 1
    assert len(lines) == 3
    assert ":1:" in lines[0] and "印" in lines[0]
    assert all(":3:" in line for line in lines[1:])


def test_lint_returns_0_when_no_word_is_present(project, capsys):
    doc = write(project, "design.md", "# 設計\n\n加わる規則は 1 つです。\n")

    assert main(["lint", doc]) == 0
    assert capsys.readouterr().out.strip() == ""


def test_lint_skips_quotes_code_and_allowed_forms(project, capsys):
    text = (
        "利用者は「足す決まりは…だけで」と書かれて困った。\n"
        "「引用の中の『印』も数えない」\n"
        "```\n足す決まり\n```\n"
        "コードの `印` も数えない。\n"
        "足す決まりごとは問題の無い言い方。\n"
    )
    doc = write(project, "brief.md", text)

    assert main(["lint", doc]) == 0
    assert capsys.readouterr().out.strip() == ""


def test_lint_counts_words_after_a_quote_closes(project, capsys):
    doc = write(project, "brief.md", "「引用」のあとの足す決まり。\n")

    assert main(["lint", doc]) == 1
    assert "足す決まり" in capsys.readouterr().out


def test_lint_without_settings_uses_an_empty_list(project, capsys):
    files.remove(project / ".kiro" / "settings" / "wording.yaml")
    doc = write(project, "design.md", "足す決まりは 1 つ。\n")

    assert main(["lint", doc]) == 0


@pytest.mark.parametrize(
    "settings",
    [
        "words: [",  # YAML として読めない
        "words:\n- word: 足す決まり\n",  # instead と why が無い
        "words: 足す決まり\n",  # 並びでない
        "words:\n- word: ''\n  instead: x\n  why: y\n",  # 空の言葉
        "review:\n  max_reviews: 0\n",  # 上限が 1 より小さい
        "review:\n  documents: design.md\n",  # 並びでない
        "words:\n- word: 印\n  instead: x\n  why: y\n  allow: 印\n",  # allow が並びでない
    ],
)
def test_lint_with_malformed_settings_returns_2(project, capsys, settings):
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", settings)
    doc = write(project, "design.md", "足す決まりは 1 つ。\n")

    assert main(["lint", doc]) == 2
    assert "wording.yaml" in capsys.readouterr().err


def test_lint_of_an_unreadable_file_returns_2(project, capsys):
    assert main(["lint", ".kiro/specs/demo/missing.md"]) == 2
    assert "missing.md" in capsys.readouterr().err


def test_lint_reports_across_several_files(project, capsys):
    clean = write(project, "design.md", "加わる規則。\n")
    dirty = write(project, "tasks.md", "足す決まり。\n")

    assert main(["lint", clean, dirty]) == 1
    out = capsys.readouterr().out
    assert dirty in out and clean not in out


# --- lint: 質問のファイル ------------------------------------------------------------------------

QUESTION = """id: Q-03
interview: demo
title: {title}
status: 未回答
select: 1 つだけ
background: |
  決めたいこと: どちらにするかを決めます。
question: |
  {question}
why: |
  進め方が変わります。
choices:
- id: A
  recommended: true
  text: |
    {choice}
- id: B
  recommended: false
  text: |
    もう一方。
recommendation: |
  A。速いからです。
answer:
  selected: []
  text: '{answer}'
conclusion: '{conclusion}'
history: []
version: 1
"""


def question(**fields: str) -> str:
    values = {
        "title": "進め方",
        "question": "どちらにしますか。",
        "choice": "片方。",
        "answer": "",
        "conclusion": "",
    }
    values.update(fields)
    return QUESTION.format(**values)


def test_lint_of_a_question_reports_the_field(project, capsys):
    q = write(project, "qa/Q-03.yaml", question(question="足す決まりはどれですか。"))

    code = main(["lint", q])

    lines = capsys.readouterr().out.strip().splitlines()
    assert code == 1
    assert len(lines) == 1
    assert q in lines[0] and "question" in lines[0] and "足す決まり" in lines[0]


@pytest.mark.parametrize("field", ["title", "choice"])
def test_lint_of_a_question_reads_title_and_choices(project, capsys, field):
    q = write(project, "qa/Q-03.yaml", question(**{field: "印を付ける"}))

    assert main(["lint", q]) == 1
    assert "印" in capsys.readouterr().out


def test_lint_of_a_question_skips_answer_and_conclusion(project, capsys):
    q = write(project, "qa/Q-03.yaml", question(answer="足す決まり", conclusion="印を付ける"))

    assert main(["lint", q]) == 0
    assert capsys.readouterr().out.strip() == ""


def test_lint_of_a_broken_question_returns_2(project, capsys):
    q = write(project, "qa/Q-03.yaml", "title: [\n")

    assert main(["lint", q]) == 2
    assert "Q-03.yaml" in capsys.readouterr().err


# --- reviewed と status ---------------------------------------------------------------------------

REQUIREMENTS = "# Requirements Document\n\n## Requirements\n\n### Requirement 1: 一覧\n\n本文。\n"
REQUIREMENTS_INIT = "# Requirements Document\n\n## Requirements\n<!-- まだ無い -->\n"


class MemoryStore:
    """読み直しの記録をメモリに持つ保存先(既定の保存先はスペックのフォルダの JSON に書く)。"""

    def __init__(self) -> None:
        self.records: dict[Path, dict] = {}

    def read(self, folder: Path) -> dict:
        return json.loads(
            json.dumps(self.records.get(folder.resolve(), {"version": 1, "files": {}}))
        )

    def write(self, folder: Path, record: dict) -> None:
        self.records[folder.resolve()] = json.loads(json.dumps(record))


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


def spec_json(project: Path, **values: object) -> None:
    data = {
        "feature_name": SPEC,
        "wording_review": True,
        "approvals": {
            "requirements": {"generated": True, "approved": True},
            "design": {"generated": False, "approved": False},
            "tasks": {"generated": False, "approved": False},
        },
        "ready_for_implementation": False,
    }
    data.update(values)
    write(project, "spec.json", json.dumps(data, ensure_ascii=False, indent=2))


def status(store: MemoryStore, capsys) -> tuple[int, str]:
    capsys.readouterr()
    code = main(["status", SPEC], store=store)
    return code, capsys.readouterr().out


def test_status_is_0_after_a_review_without_findings(project, store, capsys):
    spec_json(project)
    doc = write(project, "requirements.md", REQUIREMENTS)
    assert status(store, capsys)[0] == 1

    assert main(["reviewed", doc, "--findings", "0"], store=store) == 0

    code, out = status(store, capsys)
    assert code == 0
    assert "requirements.md" in out


def test_status_lists_the_files_not_yet_reviewed(project, store, capsys):
    spec_json(project)
    reviewed = write(project, "brief.md", "# brief\n")
    write(project, "design.md", "# 設計\n")
    main(["reviewed", reviewed, "--findings", "0"], store=store)

    code, out = status(store, capsys)

    assert code == 1
    not_yet = [line for line in out.splitlines() if "design.md" in line]
    assert not_yet and "まだ" in not_yet[0]
    assert all("まだ" not in line for line in out.splitlines() if "brief.md" in line)


def test_status_counts_only_existing_documents_and_skips_an_initial_requirements(
    project, store, capsys
):
    spec_json(project)
    write(project, "requirements.md", REQUIREMENTS_INIT)
    write(project, "notes.md", "# 対象の書類でない\n")

    code, out = status(store, capsys)

    assert code == 0
    assert "requirements.md" not in out and "design.md" not in out and "notes.md" not in out


def test_status_reads_the_documents_from_the_settings(project, store, capsys):
    settings = project / ".kiro" / "settings" / "wording.yaml"
    files.write_text_atomic(settings, WORDING + "review:\n  documents: [notes.md]\n")
    spec_json(project)
    write(project, "design.md", "# 設計\n")
    write(project, "notes.md", "# メモ\n")

    code, out = status(store, capsys)

    assert code == 1
    assert "notes.md" in out and "design.md" not in out


def test_changing_a_reviewed_document_makes_it_not_reviewed(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")
    main(["reviewed", doc, "--findings", "0"], store=store)

    write(project, "design.md", "# 設計\n\n書き足した。\n")

    assert status(store, capsys)[0] == 1


def test_trailing_spaces_do_not_change_a_document(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n本文。\n")
    main(["reviewed", doc, "--findings", "0"], store=store)

    write(project, "design.md", "# 設計  \n本文。\t\n")

    assert status(store, capsys)[0] == 0


def test_status_passes_over_questions_that_cannot_be_read(project, store, capsys):
    spec_json(project)
    write(project, "qa/Q-01.yaml", question())
    assert status(store, capsys)[0] == 1
    files.chmod(project / ".kiro" / "specs" / SPEC / "qa", 0o000)
    assert status(store, capsys)[0] == 0


def test_reviewed_refuses_a_file_behind_a_loop_of_links(project, store, capsys):
    loop = project / "loop"
    files.make_symlink(loop, loop)
    assert main(["reviewed", "loop/../../design.md", "--findings", "0"], store=store) == 2
    assert capsys.readouterr().err != ""


def test_status_counts_open_questions_and_an_answer_keeps_them_reviewed(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", question())
    write(project, "qa/Q-01.yaml", question().replace("status: 未回答", "status: 確定"))
    write(project, "qa/Q-02.yaml", question().replace("status: 未回答", "status: 取り下げ"))

    code, out = status(store, capsys)
    assert code == 1
    assert "Q-03.yaml" in out and "Q-01.yaml" not in out and "Q-02.yaml" not in out

    main(["reviewed", q, "--findings", "0"], store=store)
    write(
        project, "qa/Q-03.yaml", question(answer="A にします").replace("version: 1", "version: 2")
    )

    assert status(store, capsys)[0] == 0


def test_changing_the_question_text_makes_it_not_reviewed(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", question())
    main(["reviewed", q, "--findings", "0"], store=store)

    write(project, "qa/Q-03.yaml", question(question="どれにしますか。"))

    assert status(store, capsys)[0] == 1


def test_status_checks_a_spec_in_implementation(project, store, capsys):
    spec_json(project, ready_for_implementation=True)
    write(project, "design.md", "# 設計\n")

    assert status(store, capsys)[0] == 1


def test_status_reports_nothing_for_a_spec_without_the_key(project, store, capsys):
    write(project, "spec.json", json.dumps({"feature_name": SPEC}))
    write(project, "design.md", "# 設計\n")

    code, out = status(store, capsys)

    assert code == 0
    assert out.strip() == ""


def test_status_checks_a_folder_with_a_brief_and_no_spec_json(project, store, capsys):
    write(project, "brief.md", "# brief\n")

    code, out = status(store, capsys)

    assert code == 1
    assert "brief.md" in out


def test_status_checks_a_folder_with_only_a_question(project, store, capsys):
    q = write(project, "qa/Q-01.yaml", question())

    code, out = status(store, capsys)

    assert code == 1
    assert out.splitlines() == ["qa/Q-01.yaml: まだ読み直しを受けていません"]

    main(["reviewed", q, "--findings", "0"], store=store)

    assert status(store, capsys)[0] == 0


def test_status_is_0_for_a_folder_with_only_settled_questions(project, store, capsys):
    for name, settled in (("Q-01", "確定"), ("Q-02", "取り下げ")):
        text = question().replace("status: 未回答", f"status: {settled}")
        write(project, f"qa/{name}.yaml", text)

    code, out = status(store, capsys)

    assert code == 0
    assert out.strip() == ""


def test_reviewed_with_self_is_recorded_as_reviewed(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")

    assert main(["reviewed", doc, "--findings", "0", "--self"], store=store) == 0

    code, out = status(store, capsys)
    assert code == 0
    assert "本人" in out


@pytest.mark.parametrize(
    "path",
    [
        ".kiro/specs/demo/missing.md",  # 読めない
        ".kiro/steering/product.md",  # スペックのフォルダの外
        ".kiro/specs/demo/baseline-seed/requirements.md",  # 下位のフォルダの書類
    ],
)
def test_reviewed_of_an_unreadable_or_other_file_returns_2(project, store, capsys, path):
    target = project / path
    if "missing" not in path:
        files.write_text_atomic(target, "# x\n")

    assert main(["reviewed", path, "--findings", "0"], store=store) == 2
    assert path in capsys.readouterr().err


def test_status_of_a_missing_spec_returns_2(project, store, capsys):
    assert main(["status", "nothing"], store=store) == 2


# --- 読み直しの回数と settle ----------------------------------------------------------------------


def test_a_review_with_findings_keeps_the_file_not_reviewed_until_the_next_review(
    project, store, capsys
):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n足す決まり。\n")

    assert main(["reviewed", doc, "--findings", "2"], store=store) == 0
    write(project, "design.md", "# 設計\n加わる規則。\n")
    assert status(store, capsys)[0] == 1

    assert main(["reviewed", doc, "--findings", "0"], store=store) == 0
    assert status(store, capsys)[0] == 0


def test_settle_after_the_last_review_with_findings_and_a_fix(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n二回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n直した。\n")
    capsys.readouterr()

    assert main(["settle", doc], store=store) == 0

    out = capsys.readouterr().out
    assert out.startswith(f"{doc}: ") and "読み直し済み" in out
    assert status(store, capsys)[0] == 0


def test_settle_before_the_limit_returns_1(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n直した。\n")
    capsys.readouterr()

    assert main(["settle", doc], store=store) == 1

    assert "読み直し" in capsys.readouterr().out
    assert status(store, capsys)[0] == 1


def test_settle_without_a_change_after_the_last_review_returns_1(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n二回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)

    assert main(["settle", doc], store=store) == 1
    assert status(store, capsys)[0] == 1


def test_settle_reads_the_limit_from_the_settings(project, store, capsys):
    settings = project / ".kiro" / "settings" / "wording.yaml"
    files.write_text_atomic(settings, WORDING + "review:\n  max_reviews: 1\n")
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n直した。\n")

    assert main(["settle", doc], store=store) == 0
    assert status(store, capsys)[0] == 0


def test_a_settled_file_is_reviewed_again_after_a_change(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n二回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)
    write(project, "design.md", "# 設計\n直した。\n")
    main(["settle", doc], store=store)

    write(project, "design.md", "# 設計\n書き足した。\n")
    assert status(store, capsys)[0] == 1
    # 読み直し済みにしたあとは回数が 0 に戻るので、もう一度の settle は通らない
    assert main(["settle", doc], store=store) == 1


def test_settle_of_an_unreadable_file_returns_2(project, store):
    assert main(["settle", ".kiro/specs/demo/missing.md"], store=store) == 2


# --- hook ----------------------------------------------------------------------------------------


def hook_input(file_path: str, *, cwd: str = "/nowhere", original: object = "…") -> str:
    response: dict[str, object] = {"filePath": file_path}
    if original != "…":
        response["originalFile"] = original
    return json.dumps(
        {
            "hook_event_name": "PostToolUse",
            "cwd": cwd,
            "tool_name": "Write",
            "tool_input": {"file_path": file_path, "content": "…"},
            "tool_response": response,
        },
        ensure_ascii=False,
    )


def run_hook(project: Path, store: MemoryStore, capsys, file_path: str, **options):
    capsys.readouterr()
    environ = {"CLAUDE_PROJECT_DIR": str(project)}
    code = main(
        ["hook"], io.StringIO(hook_input(file_path, **options)), environ=environ, store=store
    )
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def notice(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""


def absolute(project: Path, relative: str) -> str:
    return str(project / relative)


def test_hook_reports_listed_words_with_code_2(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n足す決まり。\n")

    code, out, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 2
    assert "足す決まり" in err and "加わる決まり" in err
    assert "まだ読み直し" in err


def test_hook_gives_a_notice_for_a_document_not_yet_reviewed(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n加わる規則。\n")

    code, out, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 0
    assert err == ""
    assert "design.md" in notice(out) and "まだ読み直し" in notice(out)


def test_hook_is_silent_for_a_reviewed_document_without_words(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n加わる規則。\n")
    main(["reviewed", doc, "--findings", "0"], store=store)

    assert run_hook(project, store, capsys, absolute(project, doc)) == (0, "", "")


def test_hook_gives_a_notice_for_an_open_question_not_yet_reviewed(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", question())

    code, out, _ = run_hook(project, store, capsys, absolute(project, q))

    assert code == 0
    assert "Q-03.yaml" in notice(out)


def test_hook_reports_words_in_a_document_outside_the_review_list(project, store, capsys):
    spec_json(project)
    doc = write(project, "implementation.md", "# 実装\n足す決まり。\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 2
    assert "足す決まり" in err and "まだ読み直し" not in err


def test_hook_blocks_spec_json_while_files_are_not_reviewed(project, store, capsys):
    spec_json(project)
    write(project, "requirements.md", REQUIREMENTS)
    write(project, "qa/Q-03.yaml", question())
    reviewed = write(project, "brief.md", "# brief\n")
    main(["reviewed", reviewed, "--findings", "0"], store=store)

    code, _, err = run_hook(project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"))

    assert code == 2
    assert "requirements.md" in err and "qa/Q-03.yaml" in err and "brief.md" not in err


@pytest.mark.parametrize("written", ["design.md", "spec.json"])
@pytest.mark.parametrize("copied", [True, False], ids=["project-copy", "plugin-only"])
def test_hook_always_points_to_the_rule_of_the_plugin(project, store, capsys, copied, written):
    copy = project / ".kiro" / "settings" / "rules" / "wording-review.md"
    if copied:
        files.write_text_atomic(copy, "# 読み直しの決まり\n")
    spec_json(project)
    write(project, "design.md", "# 設計\n")

    _, out, err = run_hook(project, store, capsys, absolute(project, f".kiro/specs/demo/{written}"))

    found = re.search(r"[A-Za-z0-9_./-]+/wording-review\.md", notice(out) if out else err)
    named = project / (found[0] if found else "(決まりの場所が無い)")
    assert files.is_file(named)
    # プロジェクトに残った前の版の写しは使わない
    assert named == PLUGIN_RULE


def test_hook_lets_spec_json_through_when_everything_is_reviewed(project, store, capsys):
    spec_json(project)
    doc = write(project, "requirements.md", REQUIREMENTS)
    main(["reviewed", doc, "--findings", "0"], store=store)

    code, _, _ = run_hook(project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"))

    assert code == 0


def test_hook_judges_spec_json_by_its_content_before_the_write(project, store, capsys):
    before = json.dumps({"feature_name": SPEC, "wording_review": True})
    spec_json(project, approvals={"tasks": {"approved": True}})
    write(project, "tasks.md", "# タスク\n")

    code, _, err = run_hook(
        project,
        store,
        capsys,
        absolute(project, ".kiro/specs/demo/spec.json"),
        original=before,
    )

    assert code == 2
    assert "tasks.md" in err


def test_hook_lets_spec_json_through_when_it_was_already_in_implementation(project, store, capsys):
    before = json.dumps({"wording_review": True, "approvals": {"tasks": {"approved": True}}})
    spec_json(project, approvals={"tasks": {"approved": True}})
    write(project, "tasks.md", "# タスク\n")

    result = run_hook(
        project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"), original=before
    )

    assert result == (0, "", "")


def test_hook_judges_a_new_spec_json_as_before_implementation(project, store, capsys):
    spec_json(project, ready_for_implementation=True)
    write(project, "brief.md", "# brief\n")

    code, _, err = run_hook(
        project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"), original=None
    )

    assert code == 2
    assert "brief.md" in err


@pytest.mark.parametrize(
    "values",
    [{"ready_for_implementation": True}, {"approvals": {"tasks": {"approved": True}}}],
)
def test_hook_in_implementation_reports_words_as_a_notice_only(project, store, capsys, values):
    spec_json(project, **values)
    dirty = write(project, "tasks.md", "# タスク\n足す決まり。\n")
    clean = write(project, "design.md", "# 設計\n")

    code, out, err = run_hook(project, store, capsys, absolute(project, dirty))
    assert code == 0 and err == ""
    assert "足す決まり" in notice(out) and "まだ読み直し" not in notice(out)

    assert run_hook(project, store, capsys, absolute(project, clean)) == (0, "", "")


@pytest.mark.parametrize(
    "relative",
    [
        "src/app.py",
        ".kiro/steering/product.md",
        ".kiro/specs/demo/baseline-seed/requirements.md",
        ".kiro/specs/demo/qa/interview.yaml",
    ],
)
def test_hook_is_silent_for_files_outside_the_spec_documents(project, store, capsys, relative):
    spec_json(project)
    path = project / relative
    files.write_text_atomic(path, "足す決まり\n")

    assert run_hook(project, store, capsys, str(path)) == (0, "", "")


def test_hook_is_silent_outside_the_project(project, store, capsys, mem_dir):
    other = mem_dir / "other" / "design.md"
    files.write_text_atomic(other, "足す決まり\n")

    assert run_hook(project, store, capsys, str(other)) == (0, "", "")


def test_hook_is_silent_for_a_spec_without_the_key(project, store, capsys):
    write(project, "spec.json", json.dumps({"feature_name": SPEC}))
    doc = write(project, "design.md", "足す決まり\n")

    assert run_hook(project, store, capsys, absolute(project, doc)) == (0, "", "")
    result = run_hook(project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"))
    assert result == (0, "", "")


def test_hook_checks_a_brief_in_a_folder_without_spec_json(project, store, capsys):
    doc = write(project, "brief.md", "# brief\n")

    code, out, _ = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 0
    assert "brief.md" in notice(out)


def test_hook_reports_words_and_the_review_in_a_folder_with_only_a_question(project, store, capsys):
    q = write(project, "qa/Q-01.yaml", question(question="足す決まりはどれですか。"))

    code, _, err = run_hook(project, store, capsys, absolute(project, q))

    assert code == 2
    assert "足す決まり" in err and "加わる決まり" in err
    assert "まだ読み直し" in err


def test_hook_gives_a_notice_in_a_folder_with_only_a_question_until_it_is_reviewed(
    project, store, capsys
):
    q = write(project, "qa/Q-01.yaml", question())

    code, out, err = run_hook(project, store, capsys, absolute(project, q))

    assert (code, err) == (0, "")
    assert "Q-01.yaml" in notice(out) and "まだ読み直し" in notice(out)

    main(["reviewed", q, "--findings", "0"], store=store)

    assert run_hook(project, store, capsys, absolute(project, q)) == (0, "", "")


def test_hook_finds_the_project_from_the_input_cwd(project, store, capsys, monkeypatch, mem_dir):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    files.make_dir(mem_dir / "elsewhere")
    files.FILES.chdir(mem_dir / "elsewhere")
    capsys.readouterr()

    code = main(
        ["hook"],
        io.StringIO(hook_input(doc, cwd=str(project))),
        environ={},
        store=store,
    )

    assert code == 2
    assert "足す決まり" in capsys.readouterr().err


def test_hook_prefers_the_project_dir_over_the_input_cwd(project, store, capsys, mem_dir):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    elsewhere = mem_dir / "elsewhere"
    capsys.readouterr()

    code = main(
        ["hook"],
        io.StringIO(hook_input(doc, cwd=str(elsewhere))),
        environ={"CLAUDE_PROJECT_DIR": str(project)},
        store=store,
    )

    assert code == 2


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"tool_input": {}}'])
def test_hook_is_silent_for_an_unreadable_input(project, store, capsys, text):
    capsys.readouterr()
    code = main(["hook"], io.StringIO(text), environ={}, store=store)

    assert code == 0
    assert capsys.readouterr().out == ""


# --- 書いてから知らせるまでの流れ --------------------------------------------------------------


def approve_tasks(project: Path, store: MemoryStore, capsys):
    """タスクの承認を true にする spec.json への書き込みと、その Hook。"""
    folder = project / ".kiro" / "specs" / SPEC
    before = files.read_text(folder / "spec.json")
    spec_json(project, approvals={"tasks": {"approved": True}})
    return run_hook(project, store, capsys, str(folder / "spec.json"), original=before)


def test_flow_from_writing_to_telling_the_user(project, store, capsys):
    spec_json(project)
    doc = write(project, "tasks.md", "# タスク\n一回目。\n")
    code, out, _ = run_hook(project, store, capsys, absolute(project, doc))
    assert code == 0 and "まだ読み直し" in notice(out)

    assert main(["reviewed", doc, "--findings", "2"], store=store) == 0
    write(project, "tasks.md", "# タスク\n二回目。\n")
    assert main(["reviewed", doc, "--findings", "1"], store=store) == 0
    write(project, "tasks.md", "# タスク\n直した。\n")
    assert main(["settle", doc], store=store) == 0
    assert status(store, capsys)[0] == 0

    assert approve_tasks(project, store, capsys)[0] == 0


def test_flow_that_skips_the_review_is_stopped(project, store, capsys):
    spec_json(project)
    doc = write(project, "tasks.md", "# タスク\n一回目。\n")
    run_hook(project, store, capsys, absolute(project, doc))

    assert status(store, capsys)[0] == 1
    code, _, err = approve_tasks(project, store, capsys)
    assert code == 2
    assert "tasks.md" in err


# --- hook: 検査できなかったことを伝える ------------------------------------------------------


def test_hook_reports_malformed_settings_instead_of_staying_silent(project, store, capsys):
    settings = project / ".kiro" / "settings" / "wording.yaml"
    files.write_text_atomic(settings, "words:\n- word: 足す決まり\n  instead: 加わる決まり\n")
    doc = write(project, "brief.md", "# brief\n足す決まり。\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 2
    assert "検査できませんでした" in err and "why" in err


def test_hook_reports_malformed_settings_on_a_spec_json_write(project, store, capsys):
    spec_json(project)
    write(project, "design.md", "# 設計\n")
    settings = project / ".kiro" / "settings" / "wording.yaml"
    files.write_text_atomic(settings, "review:\n  max_reviews: 0\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"))

    assert code == 2
    assert "検査できませんでした" in err and "max_reviews" in err


def test_hook_reports_an_unreadable_spec_json(project, store, capsys):
    write(project, "spec.json", '{"wording_review": true,')
    doc = write(project, "design.md", "# 設計\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 2
    assert "検査できませんでした" in err and "spec.json" in err


def test_hook_reports_a_broken_question(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", "title: [\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, q))

    assert code == 2
    assert "検査できませんでした" in err and "Q-03.yaml" in err


# --- 出力の行の形 ----------------------------------------------------------------------------

LINE_REST = "「足す決まり」→ 加わる決まり、追加する規則(ふつうは使わない言い方)"


def test_lint_prints_the_whole_line(project, capsys):
    doc = write(project, "design.md", "# 設計\n\n足す決まり。\n")

    assert main(["lint", doc]) == 1

    assert capsys.readouterr().out == f"{doc}:3: {LINE_REST}\n"


def test_lint_of_a_question_prints_the_field_and_the_line_in_it(project, capsys):
    q = write(project, "qa/Q-03.yaml", question(question="一行目。\n  足す決まりはどれですか。"))

    assert main(["lint", q]) == 1

    assert capsys.readouterr().out == f"{q}: question:2: {LINE_REST}\n"


def test_lint_names_a_choice_without_an_id_by_its_place(project, capsys):
    text = question().replace("- id: B\n  recommended: false\n", "- recommended: false\n")
    text = text.replace("もう一方。", "足す決まり。")
    q = write(project, "qa/Q-03.yaml", text)

    assert main(["lint", q]) == 1

    assert capsys.readouterr().out == f"{q}: choices[2]:1: {LINE_REST}\n"


def test_lint_skips_choices_that_are_not_items(project, capsys):
    text = question().replace("choices:\n", "choices:\n- 足す決まり\n", 1)
    q = write(project, "qa/Q-03.yaml", text)
    other = write(
        project,
        "qa/Q-04.yaml",
        question().replace("choices:\n- id: A", "choices: 足す決まり\nx:\n- id: A"),
    )

    assert main(["lint", q, other]) == 0


def test_lint_goes_on_after_an_unreadable_file(project, capsys):
    dirty = write(project, "design.md", "足す決まり\n")

    assert main(["lint", ".kiro/specs/demo/missing.md", dirty]) == 2

    captured = capsys.readouterr()
    assert captured.out == f"{dirty}:1: {LINE_REST}\n"
    assert "missing.md" in captured.err


def test_lint_of_a_file_that_is_not_utf8_returns_2(project, capsys):
    path = project / ".kiro" / "specs" / SPEC / "design.md"
    files.write_atomic(path, b"\xff\xfe\x00")

    assert main(["lint", ".kiro/specs/demo/design.md"]) == 2
    assert "design.md" in capsys.readouterr().err


def test_lint_keeps_line_numbers_after_code_and_quotes(project, capsys):
    text = "```\nコード\n```\n「引用の\n続き」\n足す決まり\n"
    doc = write(project, "design.md", text)

    assert main(["lint", doc]) == 1
    assert capsys.readouterr().out == f"{doc}:6: {LINE_REST}\n"


def test_status_prints_one_line_per_file(project, store, capsys):
    spec_json(project)
    reviewed = write(project, "brief.md", "# brief\n")
    by_self = write(project, "design.md", "# 設計\n")
    write(project, "tasks.md", "# タスク\n")
    main(["reviewed", reviewed, "--findings", "0"], store=store)
    main(["reviewed", by_self, "--findings", "0", "--self"], store=store)

    code, out = status(store, capsys)

    assert code == 1
    assert out.splitlines() == [
        "brief.md: 読み直し済み",
        "design.md: 読み直し済み(点検は本人)",
        "tasks.md: まだ読み直しを受けていません",
    ]


def test_reviewed_and_settle_name_the_file_in_their_messages(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")
    capsys.readouterr()

    main(["reviewed", doc, "--findings", "1"], store=store)
    first = capsys.readouterr().out
    main(["settle", doc], store=store)
    second = capsys.readouterr().out
    main(["reviewed", doc, "--findings", "0"], store=store)
    third = capsys.readouterr().out

    assert first.startswith(f"{doc}: ") and "1 件" in first
    assert second.startswith(f"{doc}: ") and "2 回" in second
    assert third.startswith(f"{doc}: ") and "読み直し済み" in third


def test_errors_name_the_file_on_stderr(project, store, capsys):
    capsys.readouterr()
    assert main(["reviewed", ".kiro/specs/demo/missing.md", "--findings", "0"], store=store) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "missing.md" in captured.err

    assert main(["status", "nothing"], store=store) == 2
    assert "nothing" in capsys.readouterr().err


# --- 引数 --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["lint"],
        ["reviewed", ".kiro/specs/demo/design.md"],
        ["reviewed", ".kiro/specs/demo/design.md", "--findings", "two"],
        ["reviewed", ".kiro/specs/demo/design.md", "--findings", "-1"],
        ["unknown"],
    ],
)
def test_wrong_arguments_return_2(project, store, capsys, argv):
    write(project, "design.md", "# 設計\n")

    assert main(argv, store=store) == 2


def test_help_returns_0(project, capsys):
    assert main(["--help"]) == 0
    assert "kiro-wording" in capsys.readouterr().out


def test_main_reads_the_command_line_when_no_arguments_are_given(
    project, store, capsys, monkeypatch
):
    spec_json(project)
    monkeypatch.setattr("sys.argv", ["kiro-wording", "status", SPEC])

    assert main(store=store) == 0


def test_hook_reads_standard_input_and_the_environment_by_default(
    project, store, capsys, monkeypatch
):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setattr("sys.stdin", io.StringIO(hook_input(doc)))
    capsys.readouterr()

    assert main(["hook"], store=store) == 2
    err = capsys.readouterr().err
    assert "足す決まり" in err and "検査できませんでした" not in err


# --- 記録の形 ---------------------------------------------------------------------------------


def doc_hash(text: str) -> str:
    source = "\n".join(line.rstrip() for line in text.splitlines()).rstrip("\n")
    return "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()


def files_of(project: Path, store: MemoryStore) -> dict:
    return store.records[(project / ".kiro" / "specs" / SPEC).resolve()]["files"]


def test_the_record_follows_the_reviews(project, store, capsys):
    spec_json(project)
    first, second, fixed = "# 設計\n一回目。\n", "# 設計\n二回目。\n", "# 設計\n直した。\n\n\n"
    doc = write(project, "design.md", first)
    main(["reviewed", doc, "--findings", "2"], store=store)
    assert files_of(project, store)["design.md"] == {
        "settled": None,
        "reviewed": doc_hash(first),
        "findings": 2,
        "round": 1,
        "by": "reviewer",
    }

    write(project, "design.md", second)
    main(["reviewed", doc, "--findings", "1"], store=store)
    assert files_of(project, store)["design.md"]["round"] == 2

    write(project, "design.md", fixed)
    main(["settle", doc], store=store)
    assert files_of(project, store)["design.md"] == {
        "settled": doc_hash("# 設計\n直した。"),
        "reviewed": doc_hash(second),
        "findings": 1,
        "round": 0,
        "by": "reviewer",
    }

    main(["reviewed", doc, "--findings", "0", "--self"], store=store)
    assert files_of(project, store)["design.md"] == {
        "settled": doc_hash(fixed),
        "reviewed": doc_hash(fixed),
        "findings": 0,
        "round": 0,
        "by": "self",
    }


def test_the_hash_of_a_question_covers_the_question_text_only(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", question())
    main(["reviewed", q, "--findings", "0"], store=store)

    pieces = [
        ["title", "進め方"],
        ["background", "決めたいこと: どちらにするかを決めます。\n"],
        ["question", "どちらにしますか。\n"],
        ["why", "進め方が変わります。\n"],
        ["choices[A]", "片方。\n"],
        ["choices[B]", "もう一方。\n"],
        ["recommendation", "A。速いからです。\n"],
    ]
    source = json.dumps(pieces, ensure_ascii=False)
    expected = "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert files_of(project, store)["qa/Q-03.yaml"]["settled"] == expected


@pytest.mark.parametrize("value", [True, "2", None])
def test_a_round_that_is_not_a_number_counts_as_0(project, store, capsys, value):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")
    folder = (project / ".kiro" / "specs" / SPEC).resolve()
    store.records[folder] = {"version": 1, "files": {"design.md": {"round": value}}}

    main(["reviewed", doc, "--findings", "1"], store=store)

    assert files_of(project, store)["design.md"]["round"] == 1


def test_a_broken_entry_is_read_as_no_review(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")
    folder = (project / ".kiro" / "specs" / SPEC).resolve()
    store.records[folder] = {"version": 1, "files": {"design.md": "broken"}}
    assert status(store, capsys)[0] == 1

    store.records[folder] = {"version": 1}
    assert status(store, capsys)[0] == 1
    main(["reviewed", doc, "--findings", "0"], store=store)
    assert status(store, capsys)[0] == 0


def test_settle_needs_a_review_on_record(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")
    folder = (project / ".kiro" / "specs" / SPEC).resolve()
    store.records[folder] = {"version": 1, "files": {"design.md": {"round": 2}}}

    assert main(["settle", doc], store=store) == 1


# --- 対象のファイルと書類 --------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        ".kiro/specs/demo/qa/notes.md",
        ".kiro/specs/demo/qa/Q-1.yml",
        ".kiro/specs/demo/qa/Q-x.yaml",
        ".kiro/specs/Demo/design.md",
        ".kiro/specs/demo/notes.txt",
        ".kiro/specs/demo",
        "other/specs/demo/design.md",
    ],
)
def test_reviewed_refuses_files_outside_the_targets(project, store, capsys, path):
    target = project / path
    if not files.exists(target):
        files.write_text_atomic(target, "# x\n")

    assert main(["reviewed", path, "--findings", "0"], store=store) == 2


def test_reviewed_accepts_an_absolute_path(project, store, capsys):
    spec_json(project)
    write(project, "design.md", "# 設計\n")

    path = str(project / ".kiro" / "specs" / SPEC / "design.md")
    assert main(["reviewed", path, "--findings", "0"], store=store) == 0
    assert status(store, capsys)[0] == 0


def test_status_skips_files_that_only_look_like_questions(project, store, capsys):
    spec_json(project)
    write(project, "qa/Q-1x.yaml", question())

    code, out = status(store, capsys)
    assert code == 0 and out == ""


@pytest.mark.parametrize(
    ("text", "counted"),
    [
        ("# Requirements Document\n### 見出し\n## Requirements\n<!-- -->\n", False),
        ("# Requirements\n### 見出し\n", False),
        ("## Requirements\n#### 4 段目\n", False),
        ("## Introduction\n### 見出し\n", False),
        ("## REQUIREMENTS\n### Requirement 1\n", True),
        ("## Requirements\n\n本文\n### Requirement 1\n", True),
    ],
)
def test_status_counts_requirements_with_a_requirement_heading(
    project, store, capsys, text, counted
):
    spec_json(project)
    write(project, "requirements.md", text)

    code, out = status(store, capsys)

    assert (code == 1) is counted
    assert ("requirements.md" in out) is counted


# --- 設定 -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "settings",
    [
        "review:\nwords:\n- word: '  足す決まり  '\n  instead: x\n  why: y\n  allow:\n",
        "review: {}\nwords:\n- word: 足す決まり\n  instead: x\n  why: y\n  allow: ['  ない  ']\n",
    ],
)
def test_settings_accept_empty_sections_and_spaces(project, store, capsys, settings):
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", settings)
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    capsys.readouterr()

    assert main(["lint", doc]) == 1
    assert "「足す決まり」→ x(y)" in capsys.readouterr().out
    assert status(store, capsys)[0] == 1


def test_settings_allow_entries_are_trimmed(project, capsys):
    settings = "words:\n- word: 印\n  instead: x\n  why: y\n  allow: ['  目印  ']\n"
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", settings)
    doc = write(project, "design.md", "目印を付ける。\n")

    assert main(["lint", doc]) == 0


def test_settings_without_words_use_an_empty_list(project, capsys):
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", "words:\n")
    doc = write(project, "design.md", "足す決まり\n")

    assert main(["lint", doc]) == 0


def test_settings_documents_are_trimmed(project, store, capsys):
    settings = "review:\n  documents: ['  notes.md  ']\n"
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", settings)
    spec_json(project)
    write(project, "notes.md", "# メモ\n")

    code, out = status(store, capsys)
    assert code == 1 and out.startswith("notes.md: ")


@pytest.mark.parametrize(
    ("settings", "named"),
    [
        ("review: [1]\n", "review"),
        ("review:\n  max_reviews: true\n", "max_reviews"),
        ("review:\n  documents: ['']\n", "documents"),
        ("words:\n- word: 印\n  instead: x\n  why: y\n- 足す決まり\n", "2 番目"),
        (
            "words:\n- word: 印\n  instead: x\n  why: y\n- word: 足す\n  instead: x\n",
            "2 番目に why",
        ),
        ("words:\n- word: 印\n  instead: x\n  why: y\n  allow: ['']\n", "allow"),
    ],
)
def test_malformed_settings_name_the_problem(project, capsys, settings, named):
    files.write_text_atomic(project / ".kiro" / "settings" / "wording.yaml", settings)
    doc = write(project, "design.md", "# 設計\n")

    assert main(["lint", doc]) == 2
    assert named in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["directory", "binary"])
def test_unreadable_settings_return_2(project, capsys, kind):
    path = project / ".kiro" / "settings" / "wording.yaml"
    files.remove(path)
    if kind == "directory":
        files.make_dir(path)
    else:
        files.write_atomic(path, b"\xff\xfe\x00")
    doc = write(project, "design.md", "# 設計\n")

    assert main(["lint", doc]) == 2
    assert "wording.yaml" in capsys.readouterr().err


# --- hook の出力の形 ---------------------------------------------------------------------------


def test_hook_notice_is_the_json_for_claude_code(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")

    code, out, _ = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 0
    assert out.endswith("}\n") and "まだ読み直し" in out  # ensure_ascii=False で日本語のまま
    data = json.loads(out)
    assert list(data) == ["hookSpecificOutput"]
    assert data["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert data["hookSpecificOutput"]["additionalContext"].startswith(
        f"{doc}: まだ読み直しを受けていません。"
    )
    assert "\n" not in data["hookSpecificOutput"]["additionalContext"]


def test_hook_lists_the_words_and_the_review_line_in_order(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, doc))

    lines = err.splitlines()
    assert code == 2 and err.endswith("\n")
    assert lines[1:3] == [f"{doc}:1: {LINE_REST}", lines[2]]
    assert lines[2].startswith(f"{doc}: まだ読み直しを受けていません。")
    assert len(lines) == 3


def test_hook_notice_in_implementation_lists_each_word_on_its_own_line(project, store, capsys):
    spec_json(project, ready_for_implementation=True)
    doc = write(project, "tasks.md", "足す決まり\n\n足す決まり\n")

    _, out, _ = run_hook(project, store, capsys, absolute(project, doc))

    lines = notice(out).split("\n")
    assert lines[1:] == [f"{doc}:1: {LINE_REST}", f"{doc}:3: {LINE_REST}"]


def test_hook_question_words_name_the_field(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", question(title="足す決まり"))

    _, _, err = run_hook(project, store, capsys, absolute(project, q))

    assert f"{q}: title:1: {LINE_REST}" in err.splitlines()


def test_hook_spec_json_lists_each_file_as_a_line(project, store, capsys):
    spec_json(project)
    write(project, "requirements.md", REQUIREMENTS)
    write(project, "qa/Q-03.yaml", question())

    _, _, err = run_hook(project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"))

    lines = err.splitlines()
    assert err.endswith("\n")
    assert lines[1:] == ["- .kiro/specs/demo/requirements.md", "- .kiro/specs/demo/qa/Q-03.yaml"]


@pytest.mark.parametrize("original", ["not json", 5, "[1]"])
def test_hook_uses_the_current_spec_json_when_the_original_cannot_be_read(
    project, store, capsys, original
):
    spec_json(project, ready_for_implementation=True)
    write(project, "tasks.md", "# タスク\n")

    result = run_hook(
        project, store, capsys, absolute(project, ".kiro/specs/demo/spec.json"), original=original
    )

    assert result == (0, "", "")


@pytest.mark.parametrize(
    "spec",
    [
        {"approvals": {"tasks": {"approved": "yes"}}},
        {"approvals": {"tasks": True}},
        {"approvals": []},
        {"ready_for_implementation": "true"},
    ],
)
def test_hook_does_not_take_other_values_as_implementation(project, store, capsys, spec):
    spec_json(project, **spec)
    doc = write(project, "design.md", "足す決まり\n")

    assert run_hook(project, store, capsys, absolute(project, doc))[0] == 2


def test_hook_falls_back_to_the_input_cwd_when_the_project_dir_is_empty(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    capsys.readouterr()

    code = main(
        ["hook"],
        io.StringIO(hook_input(doc, cwd=str(project))),
        environ={"CLAUDE_PROJECT_DIR": ""},
        store=store,
    )

    assert code == 2


@pytest.mark.parametrize("cwd", ["", 5])
def test_hook_falls_back_to_the_current_directory(project, store, capsys, cwd):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    data = json.loads(hook_input(doc))
    data["cwd"] = cwd
    capsys.readouterr()

    code = main(["hook"], io.StringIO(json.dumps(data)), environ={}, store=store)

    assert code == 2
    err = capsys.readouterr().err
    assert "足す決まり" in err and "検査できませんでした" not in err


def test_hook_reports_an_unexpected_error_as_not_checked(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")

    class Broken(MemoryStore):
        def read(self, folder: Path) -> dict:
            return {"files": []}  # 形の崩れた記録(entry が読めない)

    code, _, err = run_hook(project, Broken(), capsys, absolute(project, doc))

    assert code == 2
    assert "検査できませんでした" in err and "AttributeError" in err
    assert "'list' object has no attribute 'get'" in err


def test_hook_reports_a_spec_json_that_is_not_an_object(project, store, capsys):
    write(project, "spec.json", "[]")
    doc = write(project, "design.md", "# 設計\n")

    code, _, err = run_hook(project, store, capsys, absolute(project, doc))

    assert code == 2 and "spec.json" in err


# --- 使い方の表示と、誤りの文面に入るわけ ------------------------------------------------------


def test_help_lists_each_command_with_its_explanation(project, capsys):
    assert main(["--help"]) == 0

    out = capsys.readouterr().out
    assert "日本語を点検します" in out
    for explanation in (
        "言葉の一覧の言葉を探す",
        "読み直しの結果を記録する",
        "上限の回数のあとの直しを",
        "読み直し済みかどうかを出す",
        "PostToolUse フックの入口",
    ):
        assert explanation in out


@pytest.mark.parametrize(
    ("command", "names"),
    [
        ("lint", ["ファイル"]),
        ("reviewed", ["ファイル", "--findings 数"]),
        ("settle", ["ファイル"]),
        ("status", ["スペックの名前"]),
    ],
)
def test_help_of_a_command_names_its_arguments_in_japanese(project, capsys, command, names):
    assert main([command, "--help"]) == 0

    out = capsys.readouterr().out
    assert all(name in out for name in names)


def test_settings_errors_carry_the_reason(project, capsys):
    settings = project / ".kiro" / "settings" / "wording.yaml"
    doc = write(project, "design.md", "# 設計\n")

    files.write_text_atomic(settings, "words: [")
    assert main(["lint", doc]) == 2
    assert "1 行 9 列" in capsys.readouterr().err

    files.write_atomic(settings, b"\xff")
    assert main(["lint", doc]) == 2
    assert "can't decode" in capsys.readouterr().err

    files.write_text_atomic(settings, WORDING + "- word: 外\n  instead: x\n  why: y\n  allow: 外\n")
    assert main(["lint", doc]) == 2
    assert "3 番目の allow" in capsys.readouterr().err


def test_reading_errors_of_documents_carry_the_reason(project, store, capsys):
    doc = write(project, "design.md", "")
    files.write_atomic(project / doc, b"\xff")
    assert main(["lint", doc]) == 2
    assert "design.md" in (err := capsys.readouterr().err) and "can't decode" in err

    write(project, "spec.json", "{")
    assert main(["status", SPEC], store=store) == 2
    err = capsys.readouterr().err
    assert "spec.json" in err and "Expecting property name" in err


def test_a_broken_question_is_named_with_the_reason(project, store, capsys):
    spec_json(project)
    q = write(project, "qa/Q-03.yaml", "title: [\n")

    assert main(["lint", q]) == 2
    assert "2 行 1 列" in capsys.readouterr().err
    assert main(["reviewed", q, "--findings", "0"], store=store) == 2
    err = capsys.readouterr().err
    assert "Q-03.yaml" in err and "2 行 1 列" in err
    assert main(["status", SPEC], store=store) == 2
    err = capsys.readouterr().err
    assert "Q-03.yaml" in err and "2 行 1 列" in err


def test_negative_findings_name_the_option(project, store, capsys):
    doc = write(project, "design.md", "# 設計\n")
    capsys.readouterr()

    assert main(["reviewed", doc, "--findings", "-1"], store=store) == 2
    assert "--findings" in capsys.readouterr().err


def test_reviewed_of_an_absolute_path_outside_the_project_returns_2(
    project, store, capsys, mem_dir
):
    other = mem_dir / "other" / "design.md"
    files.write_text_atomic(other, "# 設計\n")

    assert main(["reviewed", str(other), "--findings", "0"], store=store) == 2
    assert str(other) in capsys.readouterr().err


def test_reviewed_of_an_absolute_path_inside_the_project_is_recorded(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n")

    assert main(["reviewed", absolute(project, doc), "--findings", "0"], store=store) == 0
    assert status(store, capsys) == (0, "design.md: 読み直し済み\n")


# --- 質問の欄、要件の数え方、記録の更新 ----------------------------------------------------------


def test_lint_of_a_question_without_choices_or_with_a_list_field(project, capsys):
    text = question(question="足す決まりは。").split("choices:")[0]
    text += "recommendation:\n- 印\n"
    q = write(project, "qa/Q-03.yaml", text)

    assert main(["lint", q]) == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and "question" in lines[0]


def test_requirements_headings_outside_the_requirements_section_do_not_count(
    project, store, capsys
):
    spec_json(project)
    text = (
        "### 前置き\n"
        "# Requirements Document\n"
        "## Introduction\n"
        "### 背景\n"
        "## Requirements\n"
        "<!-- まだ無い -->\n"
    )
    write(project, "requirements.md", text)

    assert status(store, capsys) == (0, "")


def test_returning_to_the_reviewed_content_after_a_review_with_findings(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n一回目。\n")
    main(["reviewed", doc, "--findings", "0"], store=store)
    write(project, "design.md", "# 設計\n二回目。\n")
    main(["reviewed", doc, "--findings", "1"], store=store)

    write(project, "design.md", "# 設計\n一回目。\n")

    assert status(store, capsys)[0] == 0


def test_lint_skips_a_word_inside_doubly_nested_quotes(project, capsys):
    doc = write(project, "brief.md", "「外「内」の足す決まり」\n")

    assert main(["lint", doc]) == 0


# --- Hook の入力とプロジェクトの場所 -----------------------------------------------------------


def test_hook_is_silent_for_a_file_path_that_is_not_text(project, store, capsys):
    data = json.loads(hook_input("x"))
    data["tool_input"]["file_path"] = 5
    capsys.readouterr()

    assert main(["hook"], io.StringIO(json.dumps(data)), environ={}, store=store) == 0
    assert capsys.readouterr().out == ""


def test_hook_is_silent_for_a_spec_json_write_in_a_folder_without_a_brief(project, store, capsys):
    path = absolute(project, ".kiro/specs/demo/spec.json")

    assert run_hook(project, store, capsys, path) == (0, "", "")


def test_hook_takes_a_relative_file_path_from_the_project(project, store, capsys):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")

    code, _, err = run_hook(project, store, capsys, doc)

    assert code == 2 and "足す決まり" in err


def test_hook_finds_a_file_under_a_project_reached_through_a_link(project, store, capsys, mem_dir):
    spec_json(project)
    doc = write(project, "design.md", "足す決まり\n")
    files.make_dir(mem_dir / "links")
    link = mem_dir / "links" / "project"
    files.make_symlink(link, project)
    capsys.readouterr()

    code = main(
        ["hook"],
        io.StringIO(hook_input(str(project.resolve() / doc))),
        environ={"CLAUDE_PROJECT_DIR": str(link)},
        store=store,
    )

    assert code == 2
    assert "足す決まり" in capsys.readouterr().err


def test_removing_the_last_letter_makes_a_document_not_reviewed(project, store, capsys):
    """ハッシュが末尾から除くのは改行だけ(末尾の文字の違いは、中身の違いとして数える)。"""
    spec_json(project)
    doc = write(project, "design.md", "# 設計\n案X\n")
    main(["reviewed", doc, "--findings", "0"], store=store)
    assert status(store, capsys)[0] == 0

    write(project, "design.md", "# 設計\n案\n")

    assert status(store, capsys)[0] == 1
