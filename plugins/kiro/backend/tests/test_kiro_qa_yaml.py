"""qa_yaml.py の単体テスト。YAML の安全な読み込み(断る物)と、読みやすい書き出し(往復)を確かめる。

ruamel.yaml 0.19.1 の挙動は、調査(research.md の Viability Check)で実測したものに合わせている。
"""

import re

import pytest
from kiro_spec import qa_model, qa_yaml
from kiro_spec.qa_yaml import YamlProblem, clean_text, dump, load

# 英語の文面(ruamel.yaml の誤りの文)がそのまま出ていないことを見る目印。
ENGLISH_WORDS = re.compile(r"\b(while|found|expected|could not|mapping|scalar|document)\b")
JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龠]")


def problem_of(text: str) -> YamlProblem:
    with pytest.raises(YamlProblem) as caught:
        load(text)
    problem = caught.value
    assert JAPANESE.search(problem.message), problem.message
    assert not ENGLISH_WORDS.search(problem.message), problem.message
    assert str(problem) == problem.message
    return problem


def assert_location(problem: YamlProblem, line: int, column: int) -> None:
    assert (problem.line, problem.column) == (line, column)
    assert f"{line} 行" in problem.message
    assert f"{column} 列" in problem.message


# --- 往復 -------------------------------------------------------------------------------------

MULTILINE = [
    "行末に空白がある行  \n次の行\n",
    "タブ\tを含む\n\tタブで始まる行\n",
    "# 見出しのような行\n値の中の # 記号\n",
    "名前: 値 の形の行\nkey: value\n",
    "---\n区切りのような行\n...\n",
    "絵文字 😀 と全角の空白\u3000\n二行目\u3000\n",
    " 空白で始まる 1 行目\n二行目\n",
    "\n空行で始まる\n",
    "末尾の改行なし\n二行目",
    "末尾の改行が 1 つ\n二行目\n",
    "末尾の改行が 2 つ\n二行目\n\n",
    "- 箇条書きの\n- ような行\n",
    "空白だけの行を挟む\n   \n終わり",
    "\n",
]
MULTILINE_IDS = [
    "trailing-spaces",
    "tabs",
    "hash-like-heading",
    "key-value-like-lines",
    "document-markers",
    "emoji-and-U+3000",
    "leading-space",
    "leading-empty-line",
    "no-final-newline",
    "one-final-newline",
    "two-final-newlines",
    "list-like-lines",
    "blank-only-line-inside",
    "only-newline",
]


@pytest.mark.parametrize("value", MULTILINE, ids=MULTILINE_IDS)
def test_multiline_japanese_round_trips_as_literal_block(value: str) -> None:
    data = {"id": "Q-01", "text": value, "after": "後ろの項目"}
    out = dump(data)
    assert load(out) == data
    # 改行を残す書き方(| と、それに続く字下げの指示・末尾の改行の扱い)で書かれている。
    assert re.search(r"^text: \|[0-9]?[-+]?$", out, re.MULTILINE), out


@pytest.mark.parametrize("value", MULTILINE, ids=MULTILINE_IDS)
def test_multiline_round_trips_inside_lists_and_nested_mappings(value: str) -> None:
    data = {"choices": [{"id": "A", "text": value}, {"id": "B", "text": "一行"}]}
    assert load(dump(data)) == data


IMPLICIT = [
    "no", "yes", "on", "off", "y", "N", "12:30", "2026-12-04", "1.0", "0123", "null", "~",
    "true", "False", "", ".inf", "0x1F", "1_000", "<<",
]  # fmt: skip


@pytest.mark.parametrize("value", IMPLICIT)
def test_strings_that_look_like_other_types_stay_strings_with_quotes(value: str) -> None:
    out = dump({"k": value})
    assert load(out) == {"k": value}
    assert isinstance(load(out)["k"], str)
    # YAML 1.1 の読み手(PyYAML など)でも文字列として読めるよう、引用符を付ける。
    assert out == f"k: '{value}'\n"


@pytest.mark.parametrize(
    "value",
    ["回答済(変更)", "1 つだけ", "推奨どおり", "A", "Q-03"],
    ids=["status-with-parentheses", "select-one", "as-recommended", "A", "Q-03"],
)
def test_plain_japanese_and_labels_are_written_without_quotes(value: str) -> None:
    out = dump({"k": value})
    assert out == f"k: {value}\n"
    assert load(out) == {"k": value}


def test_non_string_values_round_trip() -> None:
    data = {"version": 3, "recommended": True, "other": False, "empty": None, "n": 0}
    assert load(dump(data)) == data


def test_design_example_is_written_in_the_documented_form() -> None:
    data = {
        "id": "Q-03",
        "interview": "qa-structured-store",
        "title": "一覧をファイルとして置くか",
        "status": "確定",
        "select": "1 つだけ",
        "background": "1 問 1 ファイルにすると、全体を見渡すための一覧が要ります。\n",
        "question": "一覧を、ファイルとしても置きますか。",
        "choices": [
            {"id": "A", "recommended": False, "text": "一覧のファイルは置きません。"},
            {
                "id": "B",
                "recommended": True,
                "text": "一覧のファイルを置き、機械が 1 問ごとのファイルから作り直します。\n",
            },
        ],
        "answer": {"selected": ["B"], "text": ""},
        "history": [{"date": "2026-12-04", "note": "B で確定。"}],
        "version": 3,
    }
    expected = """\
id: Q-03
interview: qa-structured-store
title: 一覧をファイルとして置くか
status: 確定
select: 1 つだけ
background: |
  1 問 1 ファイルにすると、全体を見渡すための一覧が要ります。
question: 一覧を、ファイルとしても置きますか。
choices:
- id: A
  recommended: false
  text: 一覧のファイルは置きません。
- id: B
  recommended: true
  text: |
    一覧のファイルを置き、機械が 1 問ごとのファイルから作り直します。
answer:
  selected:
  - B
  text: ''
history:
- date: '2026-12-04'
  note: B で確定。
version: 3
"""
    assert dump(data) == expected
    assert load(expected) == data


def test_key_order_is_kept_including_nested_mappings() -> None:
    data = {
        "zeta": 1,
        "alpha": {"z": 1, "b": 2, "a": 3},
        "mid": [{"y": 1, "x": 2}],
        "beta": 2,
    }
    loaded = load(dump(data))
    assert list(loaded) == ["zeta", "alpha", "mid", "beta"]
    assert list(loaded["alpha"]) == ["z", "b", "a"]
    assert list(loaded["mid"][0]) == ["y", "x"]


def test_lists_and_mappings_use_block_style() -> None:
    out = dump({"selected": ["A", "C"], "counts": {"未回答": 0, "確定": 2}})
    assert out == "selected:\n- A\n- C\ncounts:\n  未回答: 0\n  確定: 2\n"


def test_tuples_are_written_as_lists() -> None:
    assert load(dump({"selected": ("A", "C")})) == {"selected": ["A", "C"]}


def test_same_input_dumps_the_same_text() -> None:
    data = {"b": "二行の\n文章\n", "a": ["x", {"d": 1, "c": "no"}], "z": None}
    first = dump(data)
    second = dump({"b": "二行の\n文章\n", "a": ["x", {"d": 1, "c": "no"}], "z": None})
    assert first == second
    assert dump(data) == first


def test_long_single_line_japanese_is_not_folded() -> None:
    value = "長い日本語の 1 行 " * 30  # 空白を含む 300 文字を超える 1 行(幅 80 では折り返された)
    assert len(value) >= 300
    out = dump({"conclusion": value.strip()})
    assert out.count("\n") == 1
    assert load(out) == {"conclusion": value.strip()}


def test_output_ends_with_exactly_one_newline() -> None:
    for data in ({"a": "x"}, {"a": "x\n"}, {"a": ["x"]}, {"a": {"b": "c\nd"}}):
        out = dump(data)
        assert out.endswith("\n")
        assert not out.endswith("\n\n")


def test_header_is_written_as_comment_lines_and_ignored_when_loading() -> None:
    header = (
        "この一覧は機械が作ります。手で書き換えないでください。\n\n"
        "作り直すときは qa-check を走らせます。"
    )
    out = dump({"interview": "sample"}, header=header)
    assert out == (
        "# この一覧は機械が作ります。手で書き換えないでください。\n"
        "#\n"
        "# 作り直すときは qa-check を走らせます。\n"
        "interview: sample\n"
    )
    assert load(out) == {"interview": "sample"}


def test_header_with_unwritable_characters_is_refused() -> None:
    with pytest.raises(ValueError) as caught:
        dump({"a": 1}, header="見出し\u2028")
    assert str(caught.value) == (
        "「先頭の説明」に、保存できない文字(U+2028)があります。"
        "その文字を削除してから保存してください。"
    )


def test_header_drops_only_the_final_newline() -> None:
    assert dump({"a": 1}, header="\n一行目\n二行目\n") == "#\n# 一行目\n# 二行目\na: 1\n"


# --- 改行と書けない文字 --------------------------------------------------------------------------


def test_dump_normalises_crlf_and_cr_everywhere() -> None:
    data = {
        "text": "一行目\r\n二行目\r三行目\r\n",
        "list": ["a\r\nb"],
        "nested": {"k": "x\ry"},
    }
    assert load(dump(data)) == {
        "text": "一行目\n二行目\n三行目\n",
        "list": ["a\nb"],
        "nested": {"k": "x\ny"},
    }
    assert "\r" not in dump(data)


def test_clean_text_normalises_line_breaks() -> None:
    assert clean_text("a\r\nb\rc\nd") == "a\nb\nc\nd"
    assert clean_text("改行なし") == "改行なし"
    assert clean_text("\r\n\r\n") == "\n\n"


@pytest.mark.parametrize(
    "char",
    [
        "\u2028",
        "\u2029",
        "\u0085",
        "\x07",
        "\x00",
        "\x1b",
        "\x0b",
        "\x0c",
        "\x7f",
        "\ud800",
    ],
    ids=lambda char: f"U+{ord(char):04X}",
)
def test_dump_refuses_characters_that_do_not_round_trip(char: str) -> None:
    with pytest.raises(ValueError) as caught:
        dump({"choices": [{"id": "A", "text": f"前{char}後"}]})
    message = str(caught.value)
    assert JAPANESE.search(message)
    # どの項目の、どの文字かが分かる。
    assert "choices[0].text" in message
    assert f"U+{ord(char):04X}" in message


def test_dump_refuses_unwritable_characters_in_keys() -> None:
    with pytest.raises(ValueError) as caught:
        dump({"a\u2028b": 1})
    assert str(caught.value) == (
        "一番外側の項目の名前に、保存できない文字(U+2028)があります。"
        "その文字を削除してから保存してください。"
    )


def test_dump_allows_tab_and_newline() -> None:
    data = {"text": "\tタブ\n改行\n"}
    assert load(dump(data)) == data


# --- 読み込みで断る物 ------------------------------------------------------------------------


def test_duplicate_key_is_a_problem_with_location() -> None:
    problem = problem_of("id: Q-01\ntitle: 件名\nid: Q-02\n")
    assert_location(problem, 3, 1)
    assert "id" in problem.message


def test_duplicate_key_in_nested_mapping_is_a_problem() -> None:
    problem = problem_of("answer:\n  text: a\n  text: b\n")
    assert_location(problem, 3, 3)


def test_anchor_is_a_problem() -> None:
    assert_location(problem_of("a: &x 1\nb: 2\n"), 1, 4)


def test_alias_is_a_problem() -> None:
    assert_location(problem_of("a: 1\nb: *x\n"), 2, 4)


def test_anchor_and_alias_bomb_is_refused() -> None:
    text = 'a: &a ["x","x"]\nb: &b [*a,*a]\nc: &c [*b,*b]\n'
    assert_location(problem_of(text), 1, 4)


@pytest.mark.parametrize(
    "text",
    [
        "a: !!binary aGVsbG8=\n",
        "a: !!set {x: null}\n",
        "a: !!python/object:os.system {}\n",
        "a: !!str 1\n",
        "a: !local x\n",
    ],
    ids=["binary", "set", "python-object", "str", "local-tag"],
)
def test_tags_are_a_problem(text: str) -> None:
    assert_location(problem_of(text), 1, 4)


def test_merge_key_is_a_problem() -> None:
    problem = problem_of("a: 1\n<<: {b: 2}\n")
    assert_location(problem, 2, 1)


def test_quoted_merge_like_key_is_an_ordinary_key() -> None:
    assert load("'<<': 1\n") == {"<<": 1}


def test_yaml_directive_is_a_problem() -> None:
    # %YAML 1.1 は `no` を真偽値に変える。値の種類を変える記法として断る。
    assert_location(problem_of("%YAML 1.1\n---\na: no\n"), 1, 1)


def test_block_scalar_containing_anchor_like_text_is_fine() -> None:
    text = "a: |\n  &a *a !!str <<: x\n  # コメントではない\nb: 本文の &a と *a\n"
    assert load(text) == {"a": "&a *a !!str <<: x\n# コメントではない\n", "b": "本文の &a と *a"}


def test_size_over_limit_is_a_problem() -> None:
    problem = problem_of("a: " + "x" * qa_yaml.MAX_BYTES)
    assert str(qa_yaml.MAX_BYTES) in problem.message


def test_size_is_counted_in_utf8_bytes() -> None:
    # 文字の数では上限の内でも、UTF-8 のバイト数(1 文字 3 バイト)で上限を超える。
    text = "a: " + "あ" * (qa_yaml.MAX_BYTES // 3 + 1)
    assert len(text) < qa_yaml.MAX_BYTES
    problem_of(text)


def test_size_at_limit_is_fine() -> None:
    text = "a: " + "x" * (qa_yaml.MAX_BYTES - len("a: \n")) + "\n"
    assert len(text.encode("utf-8")) == qa_yaml.MAX_BYTES
    assert load(text)["a"] == "x" * (qa_yaml.MAX_BYTES - 4)


def test_deep_nesting_is_a_problem() -> None:
    problem = problem_of("a: " + "[" * 5000)
    assert "入れ子" in problem.message


NOT_A_MAPPING = ["- 1\n- 2\n", "ただの文字列\n", "3\n", "[a, b]\n"]
NOT_A_MAPPING_IDS = ["block-list", "plain-string", "number", "flow-list"]


@pytest.mark.parametrize("text", NOT_A_MAPPING, ids=NOT_A_MAPPING_IDS)
def test_top_level_must_be_a_mapping(text: str) -> None:
    problem_of(text)


@pytest.mark.parametrize(
    "text",
    ["", "\n\n", "# コメントだけ\n", "---\n"],
    ids=["empty", "newlines-only", "comment-only", "document-start-only"],
)
def test_empty_document_is_a_problem(text: str) -> None:
    problem_of(text)


def test_multiple_documents_are_a_problem() -> None:
    assert_location(problem_of("a: 1\n---\nb: 2\n"), 2, 1)


def test_syntax_error_has_location() -> None:
    assert_location(problem_of("a: b: c\n"), 1, 5)


def test_tab_indentation_has_location() -> None:
    assert_location(problem_of("a:\n\t- x\n"), 2, 1)


def test_unclosed_quote_is_a_problem() -> None:
    problem_of("a: 'x\n")


def test_raw_control_character_is_a_problem_with_location() -> None:
    assert_location(problem_of("a: 1\nb: x\x07y\n"), 2, 5)


@pytest.mark.parametrize(
    "escape",
    ["\\u2028", "\\u2029", "\\x85", "\\x07", "\\ud800"],
    ids=["U+2028", "U+2029", "U+0085", "U+0007", "U+D800"],
)
def test_escaped_unwritable_character_is_a_problem(escape: str) -> None:
    # 引用符の中の \u2028 などは読めてしまうが、書き戻せない文字なので誤りにする(5.12)。
    problem = problem_of(f'a:\n  b: "x{escape}y"\n')
    assert "a.b" in problem.message


def test_raw_line_separator_is_a_problem() -> None:
    problem_of("a: x\u2028y\n")


# ruamel は U+0085 / U+2028 / U+2029 を改行として扱い、値を黙って変えた(`a: x\x85y` が `x y` に、
# `k\u2029: 1` が `k` に)。ファイルにそのまま書かれていれば、
# どこにあっても場所付きの誤りにする(5.12)。
RAW_LINE_BREAK_PLACES = [
    pytest.param("a: 1\nb: x{c}y\n", 2, 5, id="plain-middle"),
    pytest.param('a: "x{c}y"\n', 1, 6, id="double-quoted"),
    pytest.param("a: 'x{c}y'\n", 1, 6, id="single-quoted"),
    pytest.param("a: |\n  p\n  x{c}y\n", 3, 4, id="literal-block"),
    pytest.param("a: x{c}\nb: 1\n", 1, 5, id="value-end"),
    pytest.param("a: x {c}\nb: 1\n", 1, 6, id="value-end-after-space"),
    pytest.param("k{c}: 1\n", 1, 2, id="key"),
    pytest.param("a:\n  k{c}: 1\n", 2, 4, id="nested-key"),
]


@pytest.mark.parametrize("char", ["\x85", "\u2028", "\u2029"], ids=["U+0085", "U+2028", "U+2029"])
@pytest.mark.parametrize(("template", "line", "column"), RAW_LINE_BREAK_PLACES)
def test_raw_unicode_line_break_is_a_problem_with_location(
    char: str, template: str, line: int, column: int
) -> None:
    problem = problem_of(template.format(c=char))
    assert_location(problem, line, column)
    assert f"U+{ord(char):04X}" in problem.message
    assert "字下げ" not in problem.message


@pytest.mark.parametrize("text", NOT_A_MAPPING, ids=NOT_A_MAPPING_IDS)
def test_top_level_not_a_mapping_points_at_the_start(text: str) -> None:
    assert_location(problem_of(text), 1, 1)


def test_top_level_not_a_mapping_points_at_the_first_value_after_comments() -> None:
    assert_location(problem_of("# 説明\n\n- 1\n"), 3, 1)


def test_non_string_top_level_key_is_a_problem() -> None:
    problem_of("1: x\n")


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("1: x\n", "数"),
        ("1.5: x\n", "数"),
        ("true: x\n", "真偽値"),
        ("null: x\n", "空の値"),
        ("2026-12-04: x\n", "日付"),
        ("? [a]\n: x\n", "[ ]"),
        ("a:\n  2: x\n", "数"),
    ],
    ids=["int", "float", "bool", "null", "date", "flow-sequence", "nested-int"],
)
def test_non_string_key_is_described_in_japanese(text: str, kind: str) -> None:
    problem = problem_of(text)
    assert kind in problem.message
    # Python の repr(`('a',)`、`None`、`True`、`datetime.date(...)`)を出さない。
    for python_repr in ("('", "None", "True", "datetime"):
        assert python_repr not in problem.message, problem.message


def test_crlf_file_is_read() -> None:
    assert load("a: 1\r\nb: |\r\n  p\r\n  q\r\n") == {"a": 1, "b": "p\nq\n"}


def test_plain_scalars_follow_yaml_1_2() -> None:
    # 手で書いた引用符の無い値の解釈(research.md の実測)。型の検査は qa_model が受け持つ。
    loaded = load("a: no\nb: 12:30\nc: 1.0\nd: null\ne: true\n")
    assert loaded == {"a": "no", "b": "12:30", "c": 1.0, "d": None, "e": True}


def test_yaml_problem_is_an_exception_with_message() -> None:
    problem = YamlProblem("読めません。", line=2, column=3)
    assert isinstance(problem, Exception)
    assert problem.message == "読めません。"
    assert (problem.line, problem.column) == (2, 3)
    assert YamlProblem("読めません。").line is None


def test_max_bytes_equals_the_record_limit() -> None:
    assert qa_yaml.MAX_BYTES == qa_model.MAX_RECORD_BYTES
