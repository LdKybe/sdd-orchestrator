"""qa_check.py のテスト。検査のコマンドと、フックからの呼び出しの入口を確かめる。

- コマンド: 終了コード(誤りあり 1・なし 0・確かめるだけで古い 1)、名前なしで全面談(7.1〜7.5)
- フックの入口: 1.4 で実測した PostToolUse の入力の形を渡し、QA の記録でない・誤り・知らせだけ・
  一覧の手書き・版の増やし忘れの出力と終了コード(6.1〜6.4、11.3、11.8)。入力が読めないときと
  予期しない例外は何もせず 0(design.md の Error Handling)
- 質問と面談のファイルを書き換えないこと(6.9)、30 問の面談で 2 秒以内(6.7)
"""

import io
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa_check, qa_store, qa_yaml
from kiro_spec.qa_store import FileQaStore

INTERVIEW = "sample-feature"
OTHER = "other-feature"
BACKEND = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.usefixtures("fake_file_sync")


def qa_rel(name: str, interview: str = INTERVIEW) -> str:
    return f".kiro/specs/{interview}/qa/{name}"


def question_data(qid: str = "Q-01", interview: str = INTERVIEW, **changes: Any) -> dict[str, Any]:
    """選択肢のある、検査に通る質問の例。"""
    data: dict[str, Any] = {
        "id": qid,
        "interview": interview,
        "title": f"{qid} の件名",
        "status": "未回答",
        "select": "1 つだけ",
        "background": "背景の文章。\n2 行目。\n",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "recommended": True, "text": "A にする。"},
            {"id": "B", "recommended": False, "text": "B にする。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


def interview_data(interview: str = INTERVIEW, **changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "interview": interview,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": [],
        "assumptions": [],
        "version": 1,
    }
    data.update(changes)
    return data


def write(project: Path, name: str, content: str | dict[str, Any], interview: str = INTERVIEW):
    path = project / qa_rel(name, interview)
    files.make_dir(path.parent)
    files.write_text_atomic(path, content if isinstance(content, str) else qa_yaml.dump(content))
    return path


def make_interview(project: Path, interview: str = INTERVIEW, questions: int = 2) -> None:
    write(project, "interview.yaml", interview_data(interview), interview)
    for number in range(1, questions + 1):
        qid = f"Q-{number:02d}"
        write(project, f"{qid}.yaml", question_data(qid, interview), interview)


def index_path(project: Path, interview: str = INTERVIEW) -> Path:
    return project / qa_rel("index.yaml", interview)


def snapshot(project: Path, interview: str = INTERVIEW) -> dict[str, tuple[bytes, int]]:
    directory = project / qa_rel("", interview)
    return {
        entry.name: (files.read_bytes(entry), files.stat(entry).mtime_ns)
        for entry in sorted(files.list_dir(directory))
        if files.is_file(entry)
    }


def age(path: Path) -> None:
    # 更新の時刻を過去にしておく。書き直されたら時刻が変わるので、書かなかったことを確かめられる。
    files.set_mtime(path, 1_000_000_000)


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = mem_dir / "project"
    files.make_dir(root)
    files.FILES.chdir(root)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    return root


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = qa_check.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# --- コマンド ---------------------------------------------------------------------------------


def test_command_without_errors_rebuilds_index_and_succeeds(project, capsys):
    make_interview(project)
    code, out, _ = run(capsys, INTERVIEW)
    assert code == 0  # 7.4
    assert files.is_file(index_path(project))  # 7.1
    assert FileQaStore(project).index_is_current(INTERVIEW)
    assert INTERVIEW in out


def test_command_with_errors_prints_each_problem_and_fails(project, capsys):
    make_interview(project)
    write(project, "Q-01.yaml", question_data(status="済み"))
    write(project, "Q-02.yaml", question_data("Q-02", version="1"))
    code, out, _ = run(capsys, INTERVIEW)
    assert code == 1  # 7.3
    lines = out.splitlines()
    assert any(line.startswith(f"{qa_rel('Q-01.yaml')}: status: ") for line in lines), out
    assert any(line.startswith(f"{qa_rel('Q-02.yaml')}: version: ") for line in lines), out
    # 誤りがあるときは一覧を作り直さない(3.8)。
    assert not files.exists(index_path(project))


def test_command_prints_whole_file_problem_without_field(project, capsys):
    make_interview(project)
    files.remove(project / qa_rel("interview.yaml"))
    code, out, _ = run(capsys, INTERVIEW)
    assert code == 1
    line = next(line for line in out.splitlines() if qa_rel("interview.yaml") in line)
    # 項目の無い誤り(ファイル全体)は `ファイル: 文面` の形にする。
    head = f"{qa_rel('interview.yaml')}: インタビューのファイル interview.yaml が"
    assert line.startswith(head), line


def test_command_prints_notices_distinguishably_and_succeeds(project, capsys):
    make_interview(project)
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["A"], "text": ""}))
    code, out, _ = run(capsys, INTERVIEW)
    assert code == 0  # 知らせは誤りではない(5.9)
    notice = [line for line in out.splitlines() if qa_rel("Q-02.yaml") in line]
    assert notice and notice[0].startswith("[知らせ] "), out
    assert f"{qa_rel('Q-02.yaml')}: answer: " in notice[0]
    assert files.is_file(index_path(project))


def test_command_without_names_checks_every_interview(project, capsys):
    make_interview(project)
    make_interview(project, OTHER)
    write(project, "Q-01.yaml", question_data(interview=OTHER, status="済み"), OTHER)
    code, out, _ = run(capsys)
    assert code == 1  # 7.2: どれかの面談に誤りがあれば失敗
    assert qa_rel("Q-01.yaml", OTHER) in out
    # 誤りの無い面談の一覧は作り直す(7.1)。誤りのある面談は作り直さない(3.8)。
    assert files.is_file(index_path(project))
    assert not files.exists(index_path(project, OTHER))


def test_command_without_names_succeeds_when_every_interview_is_clean(project, capsys):
    make_interview(project)
    make_interview(project, OTHER)
    code, _, _ = run(capsys)
    assert code == 0
    assert files.is_file(index_path(project)) and files.is_file(index_path(project, OTHER))


def test_command_rejects_unknown_interview(project, capsys):
    make_interview(project)
    code, _, err = run(capsys, "no-such-feature")
    assert code == 1
    assert "no-such-feature" in err


def test_check_only_fails_when_index_is_missing_or_stale_and_does_not_write(project, capsys):
    make_interview(project)
    code, out, _ = run(capsys, "--check-only", INTERVIEW)
    assert code == 1  # 7.5
    assert not files.exists(index_path(project))
    assert "--check-only" in out

    # 一覧を作った後に質問が変わると、一覧は古くなる。
    assert run(capsys, INTERVIEW)[0] == 0
    write(project, "Q-01.yaml", question_data(title="変えた件名", version=2))
    before = files.read_bytes(index_path(project))
    age(index_path(project))
    code, out, _ = run(capsys, "--check-only", INTERVIEW)
    assert code == 1
    assert files.read_bytes(index_path(project)) == before
    assert files.stat(index_path(project)).mtime_ns == 1_000_000_000
    assert qa_rel("index.yaml") in out


def test_check_only_succeeds_when_index_is_current(project, capsys):
    make_interview(project)
    assert run(capsys, INTERVIEW)[0] == 0
    age(index_path(project))
    code, _, _ = run(capsys, "--check-only")
    assert code == 0
    assert files.stat(index_path(project)).mtime_ns == 1_000_000_000


def test_check_only_fails_on_errors(project, capsys):
    make_interview(project)
    assert run(capsys, INTERVIEW)[0] == 0
    write(project, "Q-01.yaml", question_data(status="済み"))
    code, out, _ = run(capsys, "--check-only", INTERVIEW)
    assert code == 1
    assert f"{qa_rel('Q-01.yaml')}: status: " in out


def test_command_does_not_rewrite_question_or_interview_files(project, capsys):
    make_interview(project)
    write(project, "Q-02.yaml", "id: Q-02\n# 書き損じ\nstatus: [\n")
    before = {name: value for name, value in snapshot(project).items() if name != "index.yaml"}
    run(capsys, INTERVIEW)
    run(capsys)
    after = {name: value for name, value in snapshot(project).items() if name != "index.yaml"}
    assert after == before  # 5.15、6.9


def test_command_help_names_the_options(project, capsys):
    # 引数を読み違えずに面談を検査し、--help は使い方を出して 0 で終わる
    make_interview(project)
    assert run(capsys, INTERVIEW)[0] == 0
    assert files.is_file(index_path(project))
    with pytest.raises(SystemExit) as stopped:
        qa_check.main(["--help"])
    assert stopped.value.code == 0
    out = capsys.readouterr().out
    assert "--check-only" in out and "面談" in out


# --- 一覧のファイルの結論の形(Requirement 12) ------------------------------------------------

MULTI_LINE = "A にする。\nB は後で考える。\n"


def settled_data(qid: str, conclusion: str) -> dict[str, Any]:
    return question_data(
        qid, status="確定", answer={"selected": ["A"], "text": ""}, conclusion=conclusion
    )


def make_settled_interview(project: Path) -> None:
    # 質問のファイルの結論は `|` で書かれて末尾に改行を持つ(1 行の文も 2 行になる)。
    write(project, "interview.yaml", interview_data())
    write(project, "Q-01.yaml", settled_data("Q-01", "A にする。\n"))
    write(project, "Q-02.yaml", settled_data("Q-02", MULTI_LINE))
    write(project, "Q-03.yaml", question_data("Q-03"))


def old_index_text() -> str:
    # 変更の前のコードが書いた形。1 行の結論も末尾の改行を持ち、`conclusion: |` の 2 行になる。
    entries = [
        {"id": "Q-01", "title": "Q-01 の件名", "status": "確定", "conclusion": "A にする。\n"},
        {"id": "Q-02", "title": "Q-02 の件名", "status": "確定", "conclusion": MULTI_LINE},
        {"id": "Q-03", "title": "Q-03 の件名", "status": "未回答", "conclusion": ""},
    ]
    counts = {"未回答": 1, "回答済": 0, "回答済(変更)": 0, "確定": 2, "取り下げ": 0}
    data = {"interview": INTERVIEW, "counts": counts, "questions": entries}
    return qa_yaml.dump(data, header=qa_store.INDEX_HEADER)


def test_index_writes_single_line_conclusion_on_the_key_line(project, capsys):
    make_settled_interview(project)
    code, _, _ = run(capsys, INTERVIEW)
    assert code == 0
    text = files.read_text(index_path(project))
    lines = text.splitlines()
    assert "  conclusion: A にする。" in lines  # 12.1: 項目の名前と同じ行
    assert "  conclusion: |" in lines  # 12.2: 複数行は改行を残す書き方のまま
    assert lines.count("  conclusion: |") == 1
    assert "  conclusion: ''" in lines  # 空は空のまま
    # 12.3: 読み戻した値は、末尾の改行の有無を除いて質問のファイルの結論と同じ。
    loaded = qa_yaml.load(text)
    conclusions = [entry["conclusion"] for entry in loaded["questions"]]
    assert conclusions == ["A にする。", MULTI_LINE, ""]
    for qid, value in zip(["Q-01", "Q-02", "Q-03"], conclusions, strict=True):
        source = qa_yaml.load(files.read_text(project / qa_rel(f"{qid}.yaml")))
        assert value.rstrip("\n") == source["conclusion"].rstrip("\n")


def test_question_file_dump_is_unchanged() -> None:
    # 12.4: 質問のファイルの書き出しの決まりは変えない。変更の前に書き出した文字列と同じ。
    expected = (
        "id: Q-01\ninterview: sample-feature\ntitle: Q-01 の件名\nstatus: 確定\n"
        "select: 1 つだけ\nbackground: |\n  背景の文章。\n  2 行目。\n"
        "question: どちらにしますか。\nwhy: 作り方が変わるためです。\n"
        "choices:\n- id: A\n  recommended: true\n  text: A にする。\n"
        "- id: B\n  recommended: false\n  text: B にする。\n"
        "recommendation: A。\n"
        "answer:\n  selected:\n  - A\n  text: ''\n"
        "conclusion: |\n  A にする。\nhistory: []\nversion: 1\n"
    )
    assert qa_yaml.dump(settled_data("Q-01", "A にする。\n")) == expected


def test_command_rebuilds_old_form_index_then_reports_current(project, capsys):
    # 12.5: 旧い形(1 行の結論が 2 行)の一覧は、検査で作り直され、次の検査では最新になる。
    make_settled_interview(project)
    old = old_index_text()
    assert "  conclusion: |\n    A にする。\n" in old
    files.write_text_atomic(index_path(project), old)
    questions_before = {
        name: content for name, content in snapshot(project).items() if name != "index.yaml"
    }
    assert not FileQaStore(project).index_is_current(INTERVIEW)

    code, out, _ = run(capsys, INTERVIEW)
    assert code == 0
    assert "一覧のファイルを作り直しました" in out, out
    assert files.read_text(index_path(project)) != old
    assert "  conclusion: A にする。\n" in files.read_text(index_path(project))

    code, out, _ = run(capsys, INTERVIEW)
    assert code == 0
    assert "一覧のファイルは最新です" in out, out
    assert FileQaStore(project).index_is_current(INTERVIEW)
    # 質問と面談のファイルは書き換えない(12.4)。
    after = {name: content for name, content in snapshot(project).items() if name != "index.yaml"}
    assert after == questions_before


# --- フックの入口 -----------------------------------------------------------------------------


def hook_input(
    project: Path,
    rel: str,
    *,
    tool_name: str = "Write",
    original: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """1.4 で実測した PostToolUse の入力の形。file_path は絶対パス。"""
    file_path = str(project / rel)
    if tool_name == "Write":
        tool_input: dict[str, Any] = {"file_path": file_path, "content": "…"}
        tool_response: dict[str, Any] = {
            "type": "create" if original is None else "update",
            "filePath": file_path,
            "content": "…",
            "originalFile": original,
        }
    else:
        tool_input = {"file_path": file_path, "old_string": "a", "new_string": "b"}
        tool_response = {"filePath": file_path, "originalFile": original}
    return {
        "session_id": "00000000-0000-0000-0000-000000000001",
        "transcript_path": "/tmp/transcript.jsonl",
        "cwd": str(project),
        "prompt_id": "p",
        "permission_mode": "default",
        "effort": "medium",
        "hook_event_name": "PostToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": tool_response,
        "tool_use_id": "toolu_1",
        "duration_ms": 3,
        **extra,
    }


def run_hook(
    payload: dict[str, Any] | str, project_dir: Path | None = None
) -> tuple[int, str, str]:
    """フックの入口(qa-check hook)が標準入力と環境から呼ぶ run_hook を、同じ入力で呼ぶ。

    標準入力を読み、例外を飲み込んで 0 にする外側は、test_kiro_boundary_bin_qa_check.py が
    本物のプロセスで確かめる。
    """
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    environ = {} if project_dir is None else {"CLAUDE_PROJECT_DIR": str(project_dir)}
    result = qa_check.run_hook(text, environ)
    return result.code, result.stdout, result.stderr


def test_hook_ignores_files_that_are_not_qa_records(project):
    make_interview(project)
    for rel in [
        "README.md",
        ".kiro/specs/sample-feature/requirements.md",
        ".kiro/specs/sample-feature/qa.md",
        ".kiro/specs/sample-feature/qa/notes.yaml",
        ".kiro/specs/sample-feature/qa/sub/Q-01.yaml",
        "app/.kiro/specs/sample-feature/qa/Q-01.yaml",
    ]:
        code, out, err = run_hook(hook_input(project, rel), project)
        assert (code, out, err) == (0, "", ""), rel  # 6.4
    assert not files.exists(index_path(project))


def test_hook_ignores_paths_outside_the_project(project, mem_dir):
    elsewhere = mem_dir / "elsewhere"
    make_interview(elsewhere)
    payload = hook_input(elsewhere, qa_rel("Q-01.yaml"))
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")
    assert not files.exists(index_path(elsewhere))


def test_hook_reports_errors_on_stderr_with_exit_2_and_keeps_index(project):
    make_interview(project)
    assert FileQaStore(project).rebuild_index(INTERVIEW) == "written"
    age(index_path(project))
    index_before = files.read_bytes(index_path(project))
    write(project, "Q-01.yaml", question_data(status="済み", title="変えた件名", version=2))
    write(project, "Q-02.yaml", question_data("Q-02", choices=[]))
    code, out, err = run_hook(hook_input(project, qa_rel("Q-01.yaml")))
    assert code == 2  # 6.2
    assert out == ""
    lines = err.splitlines()
    # 先頭に、利用者に知らせる前に直すことを述べる(11.5)。
    assert "直して" in lines[0]
    assert any(line.startswith(f"{qa_rel('Q-01.yaml')}: status: ") for line in lines), err
    assert any(line.startswith(f"{qa_rel('Q-02.yaml')}: ") for line in lines), err
    # 誤りがあるときは一覧を作り直さない(3.8)。
    assert files.read_bytes(index_path(project)) == index_before
    assert files.stat(index_path(project)).mtime_ns == 1_000_000_000


def test_hook_with_notices_only_rebuilds_index_and_passes_context(project):
    make_interview(project)
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["B"], "text": ""}))
    code, out, err = run_hook(hook_input(project, qa_rel("Q-02.yaml")), project)
    assert code == 0
    assert err == ""
    output = json.loads(out)
    assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    context = output["hookSpecificOutput"]["additionalContext"]
    assert f"{qa_rel('Q-02.yaml')}: answer: " in context
    assert "回答済" in context
    assert FileQaStore(project).index_is_current(INTERVIEW)  # 6.3


def test_hook_without_problems_rebuilds_index_silently(project):
    make_interview(project)
    code, out, err = run_hook(hook_input(project, qa_rel("Q-01.yaml")), project)
    assert (code, out, err) == (0, "", "")
    assert FileQaStore(project).index_is_current(INTERVIEW)  # 6.1、6.3


def test_hook_checks_interview_when_interview_file_is_written(project):
    make_interview(project)
    write(project, "Q-02.yaml", question_data("Q-02", status="済み"))
    code, _, err = run_hook(hook_input(project, qa_rel("interview.yaml")), project)
    assert code == 2
    assert qa_rel("Q-02.yaml") in err


def test_hook_rebuilds_hand_written_index_and_exits_2(project):
    make_interview(project)
    write(project, "index.yaml", "interview: sample-feature\nquestions: []\n")
    code, out, err = run_hook(hook_input(project, qa_rel("index.yaml")), project)
    assert code == 2  # 11.3
    assert out == ""
    assert "一覧" in err and "機械" in err and "作り直しました" in err
    assert FileQaStore(project).index_is_current(INTERVIEW)


def test_hook_on_hand_written_index_with_errors_lists_them(project):
    make_interview(project)
    write(project, "Q-01.yaml", question_data(status="済み"))
    hand = "interview: sample-feature\nquestions: []\n"
    write(project, "index.yaml", hand)
    code, _, err = run_hook(hook_input(project, qa_rel("index.yaml")), project)
    assert code == 2
    assert "機械" in err
    assert f"{qa_rel('Q-01.yaml')}: status: " in err
    # 誤りがあるので作り直せない。
    assert files.read_text(index_path(project)) == hand


def test_hook_reports_missing_version_bump(project):
    make_interview(project)
    original = files.read_text(project / qa_rel("Q-01.yaml"))
    write(project, "Q-01.yaml", question_data(status="回答済", answer={"selected": ["A"]}))
    payload = hook_input(project, qa_rel("Q-01.yaml"), tool_name="Edit", original=original)
    code, out, err = run_hook(payload, project)
    assert code == 2  # 11.8
    assert out == ""
    assert f"{qa_rel('Q-01.yaml')}: version: " in err
    assert "2" in err  # 増やした後の番号を示す
    # 誤りとして扱うので一覧は作り直さない。
    assert not files.exists(index_path(project))


def test_hook_reports_missing_version_bump_on_interview_file(project):
    make_interview(project)
    original = files.read_text(project / qa_rel("interview.yaml"))
    write(project, "interview.yaml", interview_data(purpose="変えた目的。"))
    payload = hook_input(project, qa_rel("interview.yaml"), tool_name="Edit", original=original)
    code, _, err = run_hook(payload, project)
    assert code == 2
    assert f"{qa_rel('interview.yaml')}: version: " in err


def test_hook_accepts_bumped_version(project):
    make_interview(project)
    original = files.read_text(project / qa_rel("Q-01.yaml"))
    write(
        project,
        "Q-01.yaml",
        question_data(status="回答済", answer={"selected": ["A"]}, version=2),
    )
    payload = hook_input(project, qa_rel("Q-01.yaml"), tool_name="Edit", original=original)
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")
    assert FileQaStore(project).index_is_current(INTERVIEW)


def test_hook_accepts_overwrite_without_content_change(project):
    make_interview(project)
    original = files.read_text(project / qa_rel("Q-01.yaml"))
    payload = hook_input(project, qa_rel("Q-01.yaml"), original=original)  # Write の上書き
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")


def test_hook_accepts_comment_only_change_without_version_bump(project):
    # 値が同じで書き方だけが違う(コメントを足した)元の内容なら、版を増やさなくても誤りにしない
    make_interview(project)
    current = files.read_text(project / qa_rel("Q-01.yaml"))
    original = "# 元はコメントがあった\n" + current
    payload = hook_input(project, qa_rel("Q-01.yaml"), tool_name="Edit", original=original)
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")


def test_hook_skips_version_check_on_create(project):
    make_interview(project)
    payload = hook_input(project, qa_rel("Q-02.yaml"), original=None)  # Write の新規
    assert payload["tool_response"]["originalFile"] is None
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")


def test_hook_skips_version_check_when_original_is_unreadable(project):
    make_interview(project)
    payload = hook_input(project, qa_rel("Q-01.yaml"), tool_name="Edit", original="id: [\n")
    code, out, err = run_hook(payload, project)
    assert (code, out, err) == (0, "", "")


@pytest.mark.parametrize(
    "stdin",
    [
        "",
        "not json",
        "[1, 2]",
        "{}",
        '{"tool_input": "x"}',
        '{"tool_input": {"file_path": 3}}',
        '{"tool_input": {}}',
    ],
    ids=[
        "empty",
        "not-json",
        "json-list",
        "empty-object",
        "tool-input-not-object",
        "file-path-not-string",
        "no-file-path",
    ],
)
def test_hook_ignores_unreadable_input(project, stdin):
    make_interview(project)
    code, out, err = run_hook(stdin, project)
    assert (code, out, err) == (0, "", "")


def test_hook_uses_input_cwd_and_relative_paths(project, mem_dir, monkeypatch):
    # CLAUDE_PROJECT_DIR が無ければ、入力の cwd をプロジェクトにする。
    make_interview(project)
    files.FILES.chdir(mem_dir)
    payload = hook_input(project, qa_rel("Q-01.yaml"))
    payload["tool_input"]["file_path"] = qa_rel("Q-01.yaml")
    write(project, "Q-01.yaml", question_data(status="済み"))
    code, _, err = run_hook(payload)
    assert code == 2
    assert qa_rel("Q-01.yaml") in err


def test_hook_handles_subagent_writes(project):
    # サブエージェントの書き込みも同じ入力で来る(6.6)。項目が増えても同じに扱う。
    make_interview(project)
    write(project, "Q-01.yaml", question_data(status="済み"))
    payload = hook_input(
        project, qa_rel("Q-01.yaml"), agent_id="agent-1", agent_type="general-purpose"
    )
    code, _, err = run_hook(payload, project)
    assert code == 2
    assert qa_rel("Q-01.yaml") in err


def test_hook_does_not_rewrite_question_or_interview_files(project):
    make_interview(project)
    write(project, "Q-02.yaml", "id: Q-02\n# 書き損じ\nstatus: [\n")
    before = snapshot(project)
    for name in ["Q-01.yaml", "Q-02.yaml", "interview.yaml"]:
        run_hook(hook_input(project, qa_rel(name)), project)
    assert snapshot(project) == before  # 6.9


# --- lint の入口(3.1〜3.3) -----------------------------------------------------------------

LINT_BACKGROUND = "決めたいこと: どちらにするかを決めます。\n\n今の状態:\n- まだ決めていません。\n"


def test_lint_without_findings_exits_zero(project, capsys):
    path = write(project, "Q-01.yaml", question_data(background=LINT_BACKGROUND))
    code, out, _ = run(capsys, "lint", str(path))
    assert code == 0, out


def test_lint_with_findings_exits_one(project, capsys):
    path = write(project, "Q-01.yaml", question_data())  # 背景に見出しが無い
    code, out, _ = run(capsys, "lint", str(path))
    assert code == 1
    assert "Q-01.yaml: background: 見出し: " in out


def test_lint_is_read_before_interview_names(project, capsys):
    # `lint` という名前の面談があっても、先頭の `lint` は lint の入口として読む。
    make_interview(project, "lint")
    path = write(project, "Q-01.yaml", question_data(background=LINT_BACKGROUND))
    code, out, _ = run(capsys, "lint", str(path))
    assert code == 0, out
    assert not files.exists(index_path(project, "lint"))  # 面談の検査は走らない


def test_lint_does_not_rewrite_files(project, capsys):
    make_interview(project)
    before = snapshot(project)
    run(capsys, "lint", str(project / qa_rel("Q-01.yaml")))
    assert snapshot(project) == before


def test_help_mentions_lint(project, capsys):
    with pytest.raises(SystemExit):
        qa_check.main(["--help"])
    assert "qa-check lint" in capsys.readouterr().out


# --- コマンドの出す文の全体 --------------------------------------------------------------------

BAD_STATUS = (
    "`status` の値 '済み' は決められた値ではありません。"
    "「未回答」「回答済」「回答済(変更)」「確定」「取り下げ」のどれかにしてください。"
)
BAD_STATUS_LINE = f"{qa_rel('Q-01.yaml')}: status: {BAD_STATUS}"
NOTICE_LINE = (
    f"[知らせ] {qa_rel('Q-02.yaml')}: answer: "
    "状況が「未回答」ですが、選択または自由入力があります。"
    "回答として受け取り、状況を「回答済」にしてください。"
)

HELP = f"""\
usage: qa-check [-h] [--check-only] [面談の名前 ...]

QA の記録(.kiro/specs/<面談の名前>/qa/)を検査し、\
誤りが無ければ一覧のファイル(index.yaml)を質問のファイルから\
作り直します。カレントディレクトリをプロジェクトの場所として扱います。

positional arguments:
  面談の名前{" " * 9}検査する面談の名前(スペックの名前)。省くと、QA の記録のあるすべての面談

options:
  -h, --help    show this help message and exit
  --check-only  確かめるだけ。一覧のファイルを書かず、\
一覧が質問のファイルと合っていなければ失敗にする

終了コード: 0 = 誤りなし、1 = 誤りがある(--check-only では一覧が古いときも)。\
`qa-check hook` は Claude Code の PostToolUse フックから呼ぶ入口です\
(標準入力にフックの JSON を受けます)。\
`qa-check lint <質問のファイル>…` は、質問の書き方(背景の見出し・長さ・使わない語)の点を挙げます\
(.kiro/settings/rules/qa-style.yaml、無ければプラグインの設定を読む。\
終了コード: 0 = 点なし、1 = 点あり、2 = ファイルや設定を読めない)。
"""


def write_while_waiting_for_the_lock(monkeypatch: pytest.MonkeyPatch, write_bad) -> None:
    """検査の後、一覧を作り直す錠を待つ間に、ほかのプロセスが書いたことにする(ファイルの口の偽物)。"""

    def lock(path: Path):
        write_bad()
        return nullcontext()

    monkeypatch.setattr(files.FILES, "lock", lock)


def test_help_text(project, capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "1000")  # 行を折り返さない
    with pytest.raises(SystemExit) as stopped:
        qa_check.main(["--help"])
    assert stopped.value.code == 0
    assert capsys.readouterr().out == HELP


def test_command_reads_the_process_arguments_by_default(project, capsys, monkeypatch):
    make_interview(project)
    make_interview(project, OTHER)
    monkeypatch.setattr(sys, "argv", ["qa-check", INTERVIEW])
    assert qa_check.main() == 0
    assert capsys.readouterr().out == (
        f"{INTERVIEW}: 誤りはありません。一覧のファイルを作り直しました。\n"
    )


def test_hook_argument_reads_the_payload_from_stdin(project, capsys, monkeypatch):
    make_interview(project)
    write(project, "Q-01.yaml", question_data(status="済み"))
    text = json.dumps(hook_input(project, qa_rel("Q-01.yaml")))
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    # hook の後に引数があっても、面談の名前とは読まない
    assert run(capsys, "hook", INTERVIEW) == (
        2,
        "",
        f"{qa_check.ERRORS_HEADER}\n{BAD_STATUS_LINE}\n",
    )


def test_command_without_any_interview(project, capsys):
    assert run(capsys) == (
        0,
        "QA の記録のある面談がありません(.kiro/specs/<面談の名前>/qa/)。\n",
        "",
    )


def test_command_explains_an_unknown_interview(project, capsys):
    assert run(capsys, "no-such") == (
        1,
        "",
        "面談 `no-such` の QA の記録が見つかりません(.kiro/specs/no-such/qa/)。"
        "名前を確かめてください。\n",
    )


def test_command_prints_errors_with_their_count(project, capsys):
    make_interview(project)
    write(project, "Q-01.yaml", question_data(status="済み"))
    summary = f"{INTERVIEW}: 誤りが 1 件あります。直してから、もう一度走らせてください。"
    assert run(capsys, INTERVIEW) == (1, f"{BAD_STATUS_LINE}\n{summary}\n", "")


def test_command_checks_the_interviews_after_a_failed_one(project, capsys):
    make_interview(project)
    code, out, _ = run(capsys, "no-such", INTERVIEW)
    assert (code, out) == (1, f"{INTERVIEW}: 誤りはありません。一覧のファイルを作り直しました。\n")


def test_command_keeps_a_problem_with_line_breaks_on_one_line(project, capsys):
    make_interview(project)
    write(project, "Q-01.yaml", question_data("Q-01\nの続き"))
    _, out, _ = run(capsys, INTERVIEW)
    first, *_ = out.splitlines()
    assert first == (
        f"{qa_rel('Q-01.yaml')}: id: 番号 `Q-01 の続き` がファイル名の番号 `Q-01` と合いません。"
        "`Q-01` にしてください。"
    )


def test_command_says_the_index_is_current(project, capsys):
    make_interview(project)
    run(capsys, INTERVIEW)
    line = f"{INTERVIEW}: 誤りはありません。一覧のファイルは最新です。\n"
    assert run(capsys, INTERVIEW) == (0, line, "")
    assert run(capsys, "--check-only", INTERVIEW) == (0, line, "")


def test_command_fails_when_the_index_cannot_be_written(project, capsys):
    make_interview(project)
    files.chmod(project / qa_rel(""), 0o500)
    assert run(capsys, INTERVIEW) == (
        1,
        f"{qa_rel('index.yaml')}: 一覧のファイルを書けませんでした(Permission denied)。\n",
        "",
    )


def test_command_fails_when_another_writer_breaks_a_file_meanwhile(project, capsys, monkeypatch):
    make_interview(project)
    write_while_waiting_for_the_lock(
        monkeypatch, lambda: write(project, "Q-01.yaml", question_data(status="済み"))
    )
    assert run(capsys, INTERVIEW) == (
        1,
        f"{INTERVIEW}: 検査の途中でファイルが変わり、誤りがあるので一覧を作り直せませんでした。\n",
        "",
    )


# --- フックの出す文の全体 ----------------------------------------------------------------------


def test_hook_reports_errors_written_by_another_writer_meanwhile(project, monkeypatch):
    make_interview(project)
    write_while_waiting_for_the_lock(
        monkeypatch, lambda: write(project, "Q-01.yaml", question_data(status="済み"))
    )
    assert run_hook(hook_input(project, qa_rel("Q-02.yaml")), project) == (
        2,
        "",
        f"{qa_check.ERRORS_HEADER}\n{BAD_STATUS_LINE}\n",
    )


def test_hook_passes_notices_as_readable_json(project):
    make_interview(project)
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["B"], "text": ""}))
    code, out, err = run_hook(hook_input(project, qa_rel("Q-02.yaml")), project)
    context = f"QA の記録の知らせ(誤りではありません):\\n{NOTICE_LINE}"  # 改行は JSON の \\n
    assert (code, err) == (0, "")
    assert out == (
        '{"hookSpecificOutput": {"hookEventName": "PostToolUse", '
        f'"additionalContext": "{context}"}}}}\n'
    )


INDEX_HEADER = (
    "一覧のファイル(index.yaml)は、質問のファイルから機械が作る写しです。手で書かないでください。"
)


def test_hook_explains_what_happened_to_a_hand_written_index(project):
    make_interview(project)
    payload = hook_input(project, qa_rel("index.yaml"))
    write(project, "index.yaml", "questions: []\n")
    assert run_hook(payload, project) == (
        2,
        "",
        f"{INDEX_HEADER}\n質問のファイルから一覧を作り直しました(書いた内容は上書きしました)。\n",
    )
    # 作り直した後と同じ内容を書いた
    assert run_hook(payload, project) == (
        2,
        "",
        f"{INDEX_HEADER}\n"
        "書いた内容は、質問のファイルから作った物と同じだったので、そのままです。\n",
    )
    write(project, "Q-01.yaml", question_data(status="済み"))
    assert run_hook(payload, project) == (
        2,
        "",
        f"{INDEX_HEADER}\n"
        "誤りのあるファイルがあるので、一覧を作り直せませんでした。次の誤りを直すと、"
        f"自動で作り直されます。\n{BAD_STATUS_LINE}\n",
    )


NOT_BUMPED = (
    f"{qa_check.ERRORS_HEADER}\n{qa_rel('Q-01.yaml')}: version: "
    "内容を書き換えましたが、版の番号が増えていません(書き換える前は 1、今は 1)。"
    "書き換えるたびに version を 1 つ増やして 2 にしてください"
    "(増やさないと、画面からの回答の保存がこの変更を上書きするおそれがあります)。\n"
)


def test_hook_explains_the_missing_version_bump_up_to_the_size_limit(project):
    make_interview(project)
    text = qa_yaml.dump(question_data(title="変えた件名")) + "#"
    # 読める大きさの上限(256 KiB)ちょうどのファイルでも、版を比べる
    write(project, "Q-01.yaml", text + "x" * (256 * 1024 - len(text.encode())))
    payload = hook_input(
        project, qa_rel("Q-01.yaml"), tool_name="Edit", original=qa_yaml.dump(question_data())
    )
    assert run_hook(payload, project) == (2, "", NOT_BUMPED)


@pytest.mark.parametrize(
    ("content", "field"),
    [
        pytest.param(b"\xff", "1 行", id="not-utf8"),
        pytest.param(qa_yaml.dump(question_data(version="2")).encode(), "version", id="text"),
    ],
)
def test_hook_leaves_versions_it_cannot_compare_to_the_check(project, content, field):
    # 版を比べられないときは、比べずに、検査の誤りだけを伝える
    make_interview(project)
    files.write_atomic(project / qa_rel("Q-01.yaml"), content)
    payload = hook_input(
        project, qa_rel("Q-01.yaml"), tool_name="Edit", original=qa_yaml.dump(question_data())
    )
    code, _, err = run_hook(payload, project)
    assert code == 2
    header, *lines = err.splitlines()
    assert header == qa_check.ERRORS_HEADER
    assert [line.split(": ")[:2] for line in lines] == [[qa_rel("Q-01.yaml"), field]]


def test_hook_uses_the_working_directory_when_the_input_cwd_is_unusable(project):
    make_interview(project)
    payload = hook_input(project, qa_rel("Q-01.yaml"), cwd=5)
    assert run_hook(payload) == (0, "", "")
    assert FileQaStore(project).index_is_current(INTERVIEW)


def test_hook_recognizes_a_file_through_a_linked_project(project, mem_dir):
    make_interview(project)
    link = mem_dir / "link"
    files.make_symlink(link, project)
    # プロジェクトの場所はリンク、書いたファイルは実体のパスで渡る
    assert run_hook(hook_input(project, qa_rel("Q-01.yaml")), link) == (0, "", "")
    assert FileQaStore(project).index_is_current(INTERVIEW)


def test_hook_command_writes_the_notices_on_stdout_only(project, monkeypatch, capsys):
    make_interview(project)
    write(project, "Q-02.yaml", question_data("Q-02", answer={"selected": ["B"], "text": ""}))
    text = json.dumps(hook_input(project, qa_rel("Q-02.yaml")), ensure_ascii=False)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    assert qa_check.main(["hook"]) == 0
    context = f"QA の記録の知らせ(誤りではありません):\\n{NOTICE_LINE}"  # 改行は JSON の \\n
    assert capsys.readouterr() == (
        '{"hookSpecificOutput": {"hookEventName": "PostToolUse", '
        f'"additionalContext": "{context}"}}}}\n',
        "",
    )


def test_hook_command_lets_the_writer_go_on_when_the_input_is_not_text(monkeypatch, capsys):
    broken = io.TextIOWrapper(io.BytesIO(b"\xff"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", broken)
    assert qa_check.main(["hook"]) == 0
    assert capsys.readouterr() == ("", "")
