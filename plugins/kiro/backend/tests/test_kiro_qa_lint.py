"""質問のファイルの書き方の点(見出し・長さ・問いの数・使わない語)を、検査のコマンドの入口
`qa-check lint <質問のファイル> …`(kiro_spec.qa_check.main)から確かめる。

- 見出し(3.1): 見出しで区切った背景は点なし。決めたいこと・今の状態の欠け、順の違い、見出しの下が
  箇条でない、はそれぞれ点。英語のスペックでは英語の見出しで調べる
- 長さ(3.2): 目安ちょうどは点なし、1 字超えると点。1 文・背景・問い・影響・選択肢・推奨
- 問いの数: 問いの欄に問いの文が 2 つあると点
- 使わない語(3.3): 言い換えを添えた点
- 取り下げた質問は調べない。点の有無で 0 と 1、ファイルや設定を読めなければ 2
"""

import json
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa_check, qa_yaml

SPEC = "sample-feature"
STYLE = ".kiro/settings/rules/qa-style.yaml"
ORIGINAL_STYLE = Path(__file__).resolve().parents[2] / "rules/qa-style.yaml"

GOOD_BACKGROUND = (
    "決めたいこと: 保存の前に確かめるかを決めます。\n"
    "\n"
    "今の状態:\n"
    "- 保存は確かめずに行います。\n"
    "- 誤りは後で分かります。\n"
)


def question(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "Q-01",
        "interview": SPEC,
        "title": "保存の前に確かめるか",
        "status": "未回答",
        "select": "1 つだけ",
        "background": GOOD_BACKGROUND,
        "question": "保存の前に確かめますか。\n",
        "why": "誤りに気づく時が変わります。\n",
        "choices": [
            {"id": "A", "recommended": True, "text": "確かめる。誤りにすぐ気づく。\n"},
            {"id": "B", "recommended": False, "text": "確かめない。保存が速い。\n"},
        ],
        "recommendation": "A。誤りを早く直せるからです。\n",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


@pytest.fixture
def project(mem_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = mem_dir / "project"
    rules = root / ".kiro/settings/rules"
    files.make_dir(rules)
    files.copy_file(ORIGINAL_STYLE, rules / "qa-style.yaml")
    files.FILES.chdir(root)
    return root


def write(
    project: Path, data: dict[str, Any], name: str = "Q-01.yaml", language: str | None = None
):
    spec = project / ".kiro/specs" / SPEC
    path = spec / "qa" / name
    files.make_dir(path.parent)
    files.write_text_atomic(path, qa_yaml.dump(data))
    if language is not None:
        files.write_text_atomic(spec / "spec.json", json.dumps({"language": language}))
    return path


def run(capsys: pytest.CaptureFixture[str], *paths: str) -> tuple[int, str, str]:
    code = qa_check.main(["lint", *paths])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def lint(capsys: pytest.CaptureFixture[str], project: Path, data: dict[str, Any], **kwargs: Any):
    """質問を書き、`qa-check lint` の点の行を返す(点が無ければ空)。最後の行は件数のまとめ。"""
    path = write(project, data, **kwargs)
    code, out, err = run(capsys, str(path))
    assert code in (0, 1), err
    *findings, summary = out.splitlines()
    assert summary.startswith("点が" if findings else "点はありません"), summary
    return findings


def kinds(lines: list[str]) -> list[tuple[str, str]]:
    return [tuple(line.split(": ")[1:3]) for line in lines]  # type: ignore[misc]


# --- 見出し(3.1) -------------------------------------------------------------------------------


def test_good_question_has_no_findings(project, capsys):
    assert lint(capsys, project, question()) == []


def test_open_heading_with_bullets_is_accepted(project, capsys):
    background = GOOD_BACKGROUND + "\nまだ決まっていないこと:\n- 確かめる時期。\n"
    assert lint(capsys, project, question(background=background)) == []


def test_numbered_list_counts_as_bullets(project, capsys):
    background = "決めたいこと: 順を決めます。\n\n今の状態:\n1. 書く。\n2. 出す。\n"
    assert lint(capsys, project, question(background=background)) == []


def test_missing_decide_heading_is_a_finding(project, capsys):
    background = "今の状態:\n- 保存は確かめずに行います。\n"
    lines = lint(capsys, project, question(background=background))
    assert ("background", "見出し") in kinds(lines), lines
    assert any("決めたいこと:" in line for line in lines)


def test_decide_heading_must_be_the_first_line(project, capsys):
    background = "前置きの文。\n" + GOOD_BACKGROUND
    lines = lint(capsys, project, question(background=background))
    assert ("background", "見出し") in kinds(lines), lines


def test_missing_now_heading_is_a_finding(project, capsys):
    background = "決めたいこと: 保存の前に確かめるかを決めます。\n"
    lines = lint(capsys, project, question(background=background))
    assert ("background", "見出し") in kinds(lines), lines
    assert any("今の状態:" in line for line in lines)


def test_headings_out_of_order_is_a_finding(project, capsys):
    background = (
        "決めたいこと: 確かめるかを決めます。\n\nまだ決まっていないこと:\n- 時期。\n\n"
        "今の状態:\n- 確かめません。\n"
    )
    lines = lint(capsys, project, question(background=background))
    assert any("順" in line for line in lines), lines


def test_text_under_heading_that_is_not_a_bullet_is_a_finding(project, capsys):
    background = "決めたいこと: 確かめるかを決めます。\n\n今の状態:\n保存は確かめずに行います。\n"
    lines = lint(capsys, project, question(background=background))
    assert ("background", "見出し") in kinds(lines), lines
    assert any("箇条" in line for line in lines)


def test_english_spec_uses_english_headings(project, capsys):
    background = "To decide: whether to check.\n\nNow:\n- Saves are not checked.\n"
    assert lint(capsys, project, question(background=background), language="en") == []
    lines = lint(capsys, project, question(), language="en")
    assert any("To decide:" in line for line in lines), lines


# --- 長さ(3.2) ---------------------------------------------------------------------------------


def limits(project: Path) -> dict[str, int]:
    """プロジェクトの書き方の決まり(qa-style.yaml)の、項目ごとの字数の目安。"""
    style = qa_yaml.load(files.read_text(project / ".kiro/settings/rules/qa-style.yaml"))
    return style["limits"]


@pytest.mark.parametrize("field", ["question", "why", "recommendation"])
def test_field_at_limit_passes_and_one_over_fails(project, capsys, field):
    limit = limits(project)[field]
    # 1 文の目安を超えないよう、句点で短く区切った文を並べて目安ちょうどにする。
    exact = sentences(limit)
    assert len(exact) - exact.count("\n") == limit
    assert not [
        line for line in lint(capsys, project, question(**{field: exact})) if ": 長さ:" in line
    ]
    over = lint(capsys, project, question(**{field: exact + "あ"}))
    assert (field, "長さ") in kinds(over), over


def sentences(count: int, unit: int = 20) -> str:
    """句点で終わる文を並べて、空白と改行を除いた字数をちょうど count にする。"""
    parts = []
    while count > 0:
        size = min(unit, count)
        parts.append("あ" * (size - 1) + "。")
        count -= size
    return "\n".join(parts)


def test_choice_length(project, capsys):
    limit = limits(project)["choice"]
    exact = sentences(limit)
    choices = [
        {"id": "A", "recommended": True, "text": exact},
        {"id": "B", "recommended": False, "text": exact + "い"},
    ]
    lines = lint(capsys, project, question(choices=choices))
    assert ("choices[B]", "長さ") in kinds(lines), lines
    assert ("choices[A]", "長さ") not in kinds(lines)


def test_background_length(project, capsys):
    limit = limits(project)["background"]
    head = "決めたいこと: 決めます。\n\n今の状態:\n"
    used = len("".join(head.split()))
    body = ""
    rest = limit - used
    while rest > 0:
        size = min(20, rest)
        body += "- " + "あ" * (size - 2) + "。\n"  # `-` と句点を含めて size 字
        rest -= size
    exact = head + body
    assert len("".join(exact.split())) == limit
    assert not [
        line for line in lint(capsys, project, question(background=exact)) if ": 長さ:" in line
    ]
    over = lint(capsys, project, question(background=exact + "- い。\n"))
    assert ("background", "長さ") in kinds(over), over


def test_sentence_length_ignores_spaces(project, capsys):
    limit = limits(project)["sentence"]
    exact = "あ " * (limit - 1) + "。"
    assert not [line for line in lint(capsys, project, question(why=exact)) if "1 文" in line]
    over = lint(capsys, project, question(why="あ" * limit + "。"))
    assert any(": why: 長さ:" in line and "1 文" in line for line in over), over


# --- 問いの数 ----------------------------------------------------------------------------------


def test_two_questions_in_question_field_is_a_finding(project, capsys):
    lines = lint(capsys, project, question(question="確かめますか。いつ確かめますか。"))
    assert ("question", "問いの数") in kinds(lines), lines


def test_question_mark_counts_as_a_question(project, capsys):
    lines = lint(capsys, project, question(question="確かめますか? いつですか?"))
    assert ("question", "問いの数") in kinds(lines), lines


# --- 使わない語(3.3) ---------------------------------------------------------------------------


def test_avoided_word_is_reported_with_its_replacement(project, capsys):
    choices = [
        {"id": "A", "recommended": True, "text": "入り切りできる。\n"},
        {"id": "B", "recommended": False, "text": "できない。\n"},
    ]
    lines = lint(capsys, project, question(choices=choices))
    found = [line for line in lines if ": 使わない語:" in line]
    assert len(found) == 1, lines
    assert found[0].startswith("Q-01.yaml: choices[A]: 使わない語: ")
    assert "入り切り" in found[0] and "有効・無効" in found[0]


def test_avoided_word_in_title_is_reported(project, capsys):
    lines = lint(capsys, project, question(title="名札を付けるか"))
    assert ("title", "使わない語") in kinds(lines), lines


# --- 取り下げ・出力・終了コード ------------------------------------------------------------------


def test_withdrawn_question_is_not_checked(project, capsys):
    assert lint(capsys, project, question(status="取り下げ", background="前置き。")) == []


def test_finding_line_format(project, capsys):
    lines = lint(capsys, project, question(question="確かめますか。いつですか。"))
    assert lines
    for line in lines:
        file, field, kind, message = line.split(": ", 3)
        assert file == "Q-01.yaml" and field and kind and message


def test_exit_code_zero_without_findings(project, capsys):
    path = write(project, question())
    code, out, _ = run(capsys, str(path))
    assert code == 0, out


def test_exit_code_one_with_findings(project, capsys):
    path = write(project, question(background="前置き。"))
    code, out, _ = run(capsys, str(path))
    assert code == 1
    assert "Q-01.yaml: background: 見出し: " in out


def test_a_project_without_style_uses_the_one_of_the_plugin(project, capsys):
    good = write(project, question())
    bad = write(project, question(background="どちらにしますか。\n"), name="Q-02.yaml")
    files.remove(project / STYLE)
    assert run(capsys, str(good))[0] == 0
    code, out, _ = run(capsys, str(bad))
    assert code == 1
    assert "Q-02.yaml: background: 見出し: " in out


def test_the_style_of_the_project_comes_first(project, capsys):
    path = write(project, question())
    text = files.read_text(project / STYLE)
    word = "- word: 速い\n  instead: 早い\n  why: 試験のため\n"
    files.write_text_atomic(project / STYLE, text.replace("words:\n", f"words:\n{word}"))
    code, out, _ = run(capsys, str(path))
    assert (code, "使わない語" in out, "早い" in out) == (1, True, True)


def test_exit_code_two_for_unreadable_file(project, capsys):
    good = write(project, question())
    code, _, err = run(capsys, str(good), str(project / "missing.yaml"))
    assert code == 2
    assert "missing.yaml" in err


@pytest.mark.parametrize("broken", ["shape", "folder", "link"])
def test_exit_code_two_for_broken_style(project, capsys, broken):
    path = write(project, question())
    if broken == "shape":
        files.write_text_atomic(project / STYLE, "version: 1\nlimits: {}\n")
    else:
        files.remove(project / STYLE)
        if broken == "folder":
            files.make_dir(project / STYLE)
        else:
            files.make_symlink(project / STYLE, Path("nowhere.yaml"))
    code, _, err = run(capsys, str(path))
    assert code == 2
    assert "qa-style.yaml" in err


def test_no_arguments_is_an_error(project, capsys):
    code, _, err = run(capsys)
    assert code == 2
    assert err


def test_half_width_question_mark_before_japanese_splits_sentences(project, capsys):
    lines = lint(capsys, project, question(question="確かめますか?いつ確かめますか?"))
    assert ("question", "問いの数") in kinds(lines), lines


# --- 見出しの点の文と、字下げした書き方 ----------------------------------------------------------

HEADING = "Q-01.yaml: background: 見出し: "
START_WITH_DECIDE = HEADING + "背景は「決めたいこと:」の行で始めます(何を決めるかを 1 文で書く)"
DECIDE_IS_EMPTY = HEADING + "「決めたいこと:」の後に、何を決めるかを 1 文で書きます"
NOW_IS_MISSING = HEADING + "「今の状態:」の見出しと、その下の箇条がありません"
WRONG_ORDER = (
    HEADING + "見出しの順が違います。"
    "「決めたいこと:」→「今の状態:」→「まだ決まっていないこと:」の順に書きます"
)
NOW_NEEDS_BULLETS = HEADING + "「今の状態:」の下は、改行して箇条(- で始まる行)で書きます"
OPEN_NEEDS_BULLETS = (
    HEADING + "「まだ決まっていないこと:」の下は、改行して箇条(- で始まる行)で書きます"
)
DECIDE = "決めたいこと: 時期を決めます。\n"
NOW = "今の状態:\n- 未定です。\n"


@pytest.mark.parametrize(
    ("background", "expected"),
    [
        pytest.param("", [START_WITH_DECIDE, NOW_IS_MISSING], id="empty"),
        pytest.param("前置き。\n" + DECIDE + NOW, [START_WITH_DECIDE], id="text-before-decide"),
        pytest.param("決めたいこと:\n" + NOW, [DECIDE_IS_EMPTY], id="decide-without-text"),
        pytest.param("  決めたいこと:\n" + NOW, [DECIDE_IS_EMPTY], id="indented-empty-decide"),
        pytest.param(DECIDE, [NOW_IS_MISSING], id="no-now"),
        pytest.param(
            DECIDE + "まだ決まっていないこと:\n- 時期。\n" + NOW, [WRONG_ORDER], id="wrong-order"
        ),
        pytest.param(DECIDE + "今の状態:\n未定です。\n", [NOW_NEEDS_BULLETS], id="now-not-bullets"),
        pytest.param(DECIDE + "今の状態:\n", [NOW_NEEDS_BULLETS], id="now-without-body"),
        pytest.param(
            DECIDE + "今の状態: 未定\n- 未定です。\n", [NOW_NEEDS_BULLETS], id="text-on-now-line"
        ),
        pytest.param(
            DECIDE + NOW + "まだ決まっていないこと:\n時期。\n",
            [OPEN_NEEDS_BULLETS],
            id="open-not-bullets",
        ),
        # 字下げした見出しと箇条、箇条の続きの行(空白・タブ・全角の空白)は点にしない
        pytest.param("  " + DECIDE + "  今の状態:\n  - 未定です。\n", [], id="indented-headings"),
        pytest.param(DECIDE + NOW + " 続きです。\n", [], id="continued-with-space"),
        pytest.param(DECIDE + NOW + "\t続きです。\n", [], id="continued-with-tab"),
        pytest.param(DECIDE + NOW + "　続きです。\n", [], id="continued-with-wide-space"),
        pytest.param(DECIDE + "今の状態:\n\u00a0- 未定です。\n", [], id="bullet-after-nbsp"),
    ],
)
def test_heading_findings(project, capsys, background, expected):
    assert lint(capsys, project, question(background=background)) == expected


# --- 設定を替えて、点の文の全体を確かめる ---------------------------------------------------------


def restyle(project: Path, **changes: Any) -> None:
    """書き方の決まりの項目を置き換える(None なら項目を消す)。"""
    path = project / ".kiro/settings/rules/qa-style.yaml"
    style = {**qa_yaml.load(files.read_text(path)), **changes}
    kept = {key: value for key, value in style.items() if value is not None}
    files.write_text_atomic(path, qa_yaml.dump(kept))


def test_length_findings_name_the_field_and_the_limit(project, capsys):
    restyle(project, limits={**limits(project), "background": 20, "question": 5, "why": 1})
    lines = lint(
        capsys, project, question(background=DECIDE + NOW, question="どうしますか。", why="例")
    )
    # 目安は 1 字から書ける(「例」は 1 字なので点にならない)
    assert lines == [
        "Q-01.yaml: background: 長さ: 本文が 26 字です(目安 20 字まで)",
        "Q-01.yaml: question: 長さ: 文が 7 字です(目安 5 字まで)",
    ]


def test_long_sentence_is_shown_up_to_twenty_characters(project, capsys):
    restyle(project, limits={**limits(project), "sentence": 18})
    lines = lint(
        capsys,
        project,
        question(background=DECIDE + NOW, why="あ" * 19 + "。\n" + "い" * 20 + "。\n"),
    )
    assert lines == [
        f"Q-01.yaml: why: 長さ: 1 文が 20 字です(目安 18 字まで): {'あ' * 19}。",
        f"Q-01.yaml: why: 長さ: 1 文が 21 字です(目安 18 字まで): {'い' * 20}…",
    ]


def test_title_length_is_not_checked(project, capsys):
    assert lint(capsys, project, question(title="あ" * (limits(project)["sentence"] + 1))) == []


def test_two_questions_finding_text(project, capsys):
    assert lint(capsys, project, question(question="確かめますか。いつですか。")) == [
        "Q-01.yaml: question: 問いの数: 問いの文が 2 つあります。"
        "1 つの質問では 1 つのことだけを尋ねます"
    ]


def test_avoided_word_finding_is_one_line_with_the_reason(project, capsys):
    words = [{"word": "名札", "instead": "タグ", "why": "造語なので\n伝わらない"}]
    restyle(project, words=words)
    assert lint(capsys, project, question(title="名札を付けるか")) == [
        "Q-01.yaml: title: 使わない語: "
        "「名札」は使いません。「タグ」に言い換えます(造語なので 伝わらない)"
    ]


def test_style_without_words_checks_no_words(project, capsys):
    restyle(project, words=None)
    assert lint(capsys, project, question(title="名札を付けるか")) == []


# --- 形の崩れた質問 ----------------------------------------------------------------------------


def test_fields_that_are_not_text_are_skipped(project, capsys):
    # 値の種類の誤りは記録の検査が伝えるので、書き方の検査では飛ばして残りを調べる
    choices = [
        "名札",
        {"id": "B", "text": 5},
        {"id": 7, "text": "名札を付ける。"},
        {"id": "D", "text": "名札を付けない。"},
    ]
    data = question(title=1, background=2, question=3, why=4, choices=choices, recommendation=6)
    lines = lint(capsys, project, data)
    assert [line.split(": ")[1:3] for line in lines] == [
        ["choices[3]", "使わない語"],
        ["choices[D]", "使わない語"],
    ]


@pytest.mark.parametrize("spec_json", ['["en"]', '{"language": ["en"]}', "{}", "{"])
def test_unusable_spec_language_falls_back_to_japanese(project, capsys, spec_json):
    path = write(project, question())
    files.write_text_atomic(path.parent.parent / "spec.json", spec_json)
    assert run(capsys, str(path)) == (0, "点はありません(1 ファイル)。\n", "")


# --- 読めないとき(終了コード 2)の文 --------------------------------------------------------------

STYLE = ".kiro/settings/rules/qa-style.yaml"
JA = {"decide": "決める:", "now": "今:", "open": "未定:"}
LIMITS = {
    "sentence": 80,
    "background": 250,
    "question": 60,
    "why": 80,
    "choice": 60,
    "recommendation": 120,
}
WORD = {"word": "名札", "instead": "タグ", "why": "造語"}
NO_JA = "headings に ja の見出しがありません"
NO_HEADING_WORDS = "headings.ja に decide・now・open の語がありません"
NOT_POSITIVE = "limits.sentence が正の整数ではありません"
SECOND_WORD = "words の 2 件目に word・instead・why がありません"


@pytest.mark.parametrize(
    ("changes", "detail"),
    [
        ({"headings": None}, NO_JA),
        ({"headings": {"en": JA}}, NO_JA),
        ({"headings": {"ja": "決める:"}}, NO_HEADING_WORDS),
        ({"headings": {"ja": {"decide": "決める:", "now": "今:"}}}, NO_HEADING_WORDS),
        ({"headings": {"ja": {**JA, "now": ""}}}, NO_HEADING_WORDS),
        ({"headings": {"ja": {**JA, "now": 3}}}, NO_HEADING_WORDS),
        ({"limits": None}, "limits がありません"),
        ({"limits": [80]}, "limits がありません"),
        ({"limits": {**LIMITS, "sentence": 0}}, NOT_POSITIVE),
        ({"limits": {**LIMITS, "sentence": "80"}}, NOT_POSITIVE),
        ({"words": "名札"}, "words が一覧ではありません"),
        ({"words": [WORD, "名札"]}, SECOND_WORD),
        ({"words": [WORD, {"word": "名札", "instead": "タグ"}]}, SECOND_WORD),
        ({"words": [WORD, {**WORD, "why": ""}]}, SECOND_WORD),
        ({"words": [WORD, {**WORD, "why": 3}]}, SECOND_WORD),
    ],
)
def test_broken_style_is_explained(project, capsys, changes, detail):
    restyle(project, **changes)
    path = write(project, question())
    assert run(capsys, str(path)) == (2, "", f"{STYLE}: 設定の形が違います({detail})。\n")


def make_missing(path: Path) -> None:
    files.remove(path)
    # 行き先の無いリンク(ファイルそのものが無ければ、プラグインの設定を読む)
    files.make_symlink(path, Path("nowhere.yaml"))


def make_not_utf8(path: Path) -> None:
    files.write_atomic(path, b"\xff\xfe")


def make_unreadable(path: Path) -> None:
    files.chmod(path, 0o000)


def make_empty(path: Path) -> None:
    files.write_text_atomic(path, "")


NO_CONTENT = "中身がありません。「名前: 値」の形で項目を書いてください。"
UNREADABLE = [
    (make_missing, "を読めません(ファイルがありません)。"),
    (make_not_utf8, "を読めません(UTF-8 ではありません)。"),
    (make_unreadable, "を読めません(Permission denied)。"),
]


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [*UNREADABLE, (make_empty, f"を YAML として読めません({NO_CONTENT})。")],
)
def test_unreadable_style_is_explained(project, capsys, spoil, reason):
    path = write(project, question())
    spoil(project / STYLE)
    assert run(capsys, str(path)) == (2, "", f"{STYLE}: 設定{reason}\n")


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [
        *((spoil, f"質問のファイル{reason}") for spoil, reason in UNREADABLE),
        (make_empty, f"YAML として読めません({NO_CONTENT})。"),
    ],
)
def test_unreadable_question_is_explained_and_the_rest_is_checked(project, capsys, spoil, reason):
    bad = write(project, question())
    good = write(project, question(title="名札を付けるか"), "Q-02.yaml")
    spoil(bad)
    code, out, err = run(capsys, str(bad), str(good))
    assert (code, err) == (2, f"{bad}: {reason}\n")
    # 読めないファイルがあっても、残りのファイルの点は出す(件数のまとめは出さない)
    assert [line.split(": ")[:3] for line in out.splitlines()] == [
        ["Q-02.yaml", "title", "使わない語"]
    ]


def test_usage_without_paths(project, capsys):
    assert run(capsys) == (2, "", "使い方: qa-check lint <質問のファイル>…\n")


def test_summary_counts_the_findings_of_every_file(project, capsys):
    first = write(project, question(title="名札を付けるか", question="名札ですか。"))
    second = write(project, question(title="名札を付けるか"), "Q-02.yaml")
    code, out, err = run(capsys, str(first), str(second))
    assert (code, err) == (1, "")
    assert out.splitlines()[3:] == ["点が 3 件あります。誤検知でなければ直してください。"]
