"""YAML の誤りの文と場所(qa_yaml.load)と、文字列でない項目の名前の書き出し(qa_yaml.dump)。

画面とコマンドは、この文をそのまま利用者とエージェントに見せる。
"""

import pytest
from kiro_spec import qa_yaml


def problem(text: str) -> tuple[str, int | None, int | None]:
    with pytest.raises(qa_yaml.YamlProblem) as caught:
        qa_yaml.load(text)
    return caught.value.message, caught.value.line, caught.value.column


@pytest.mark.parametrize(
    ("text", "line", "column", "reason"),
    [
        (
            "a: &x 1\n",
            1,
            4,
            "アンカー(`&名前`)は使えません。同じ内容でも、それぞれの場所に値を書いてください。",
        ),
        (
            "a: 1\nb: *x\n",
            2,
            4,
            "別名(`*名前`)は使えません。指している内容を、その場所にそのまま書いてください。",
        ),
        (
            "a: !!str 1\n",
            1,
            4,
            "値の種類の指定(`!!str`、`!!binary` など、`!` で始まる記法)は使えません。"
            "`!` を値の先頭に書くときは、値を引用符で囲んでください。",
        ),
        (
            "%YAML 1.1\n---\na: 1\n",
            1,
            1,
            "`%` で始まる指示の行(`%YAML` など)は使えません。その行を削除してください。",
        ),
        (
            "a:\n  <<: 1\n",
            2,
            3,
            "`<<`(ほかの項目を読み込む記法)は使えません。項目を 1 つずつ書いてください。",
        ),
        (
            "a: 1\n---\nb: 2\n",
            2,
            1,
            "1 つのファイルに書ける文書は 1 つだけです。"
            "`---` の行と、その後ろの文書を削除してください。",
        ),
        (
            "a: 1\na: 2\n",
            2,
            1,
            "同じ項目の名前「a」が 2 回書かれています。1 つにまとめてください。",
        ),
        (
            # 改行を含む名前は、文に載せない
            '"a\\nb": 1\n"a\\nb": 2\n',
            2,
            1,
            "同じ項目の名前が 2 回書かれています。1 つにまとめてください。",
        ),
        (
            "a: b: c\n",
            1,
            5,
            "YAML として読み込めません。値の中に「: 」があります。"
            "値を引用符で囲むか、複数行なら `|` の書き方にしてください。",
        ),
        (
            'a: "x\n',
            2,
            1,
            "YAML として読み込めません。引用符が閉じていません。"
            "値の終わりに同じ引用符を書いてください。",
        ),
        (
            "a:\n  b: 1\n c: 2\n",
            3,
            2,
            "YAML として読み込めません。字下げがそろっていません。"
            "同じ深さの項目は同じ数の空白で字下げしてください。",
        ),
        (
            "a: 1\nb: x\x01y\n",
            2,
            5,
            "使えない文字(U+0001)があります。その文字を削除してください。",
        ),
        (
            "\x85a: 1\n",
            1,
            1,
            "使えない文字(U+0085)があります。その文字を削除するか、改行にしてください。",
        ),
        (
            "\na: \u2028\n",
            2,
            4,
            "使えない文字(U+2028)があります。その文字を削除するか、改行にしてください。",
        ),
    ],
)
def test_a_problem_says_where_it_is_and_how_to_fix_it(text, line, column, reason):
    assert problem(text) == (f"{line} 行 {column} 列: {reason}", line, column)


def test_an_escaped_character_that_cannot_be_written_names_the_item():
    assert problem('a: [1, "x\\x7fy"]\n') == (
        "「a[1]」に、正しく読み戻せない文字(U+007F)があります。"
        "その文字を削除するか、改行にしてください。",
        None,
        None,
    )


def test_an_escaped_return_in_a_file_with_crlf_is_shown_at_the_first_line_end():
    # 今の動き: エスケープで書いた U+000D の場所でなく、ファイルの最初の CRLF の場所を示す
    assert problem('a: 1\r\nk: "x\\ry"\r\n') == (
        "1 行 5 列: 「k」に、正しく読み戻せない文字(U+000D)があります。"
        "その文字を削除するか、改行にしてください。",
        1,
        5,
    )


@pytest.mark.parametrize(
    ("key", "kind"),
    [
        ("true", "真偽値(true)"),
        ("false", "真偽値(false)"),
        ("null", "空の値(null)"),
        ("[1, 2]", "`[ ]` や `{ }` の形の値"),
    ],
)
def test_the_kind_of_a_name_that_is_not_text(key, kind):
    message, line, column = problem(f"? {key}\n: 1\n")

    assert message == (
        f"一番外側の項目の名前が{kind}になっていて、文字列ではありません。"
        "項目の名前は英字で書いてください(数や true などは名前にできません)。"
    )
    assert (line, column) == (None, None)


def test_a_name_that_is_not_text_is_written_as_it_is():
    assert qa_yaml.dump({1: "a", "b": {2: "c"}}) == "1: a\nb:\n  2: c\n"
