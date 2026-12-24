"""qa_yaml.load の読み取りの部品(C 版)の試験。

既定の読み込み(字句の走査はピュア版、読み込みは C 版)が、ピュア版だけで読んだとき
(`pure_only=True`)と同じ値・同じ誤りを返すことを、実在の QA の記録と、それをわざと崩した
文字列で比べる。比べ方と崩し方は research.md の実測に合わせている。
"""

import random
from pathlib import Path

import pytest
from kiro_spec.qa_yaml import C_DEPTH_LIMIT, MAX_BYTES, YamlProblem, load, reader_in_use

REPO = Path(__file__).resolve().parents[5]
QA_FILES = sorted(REPO.glob(".kiro/specs/*/qa/*.yaml"))


def outcome(text: str, *, pure_only: bool) -> tuple[object, ...]:
    """読み取りの結果を比べられる形にする。値は repr(型の違いも比べる)、誤りは文言・行・列。"""
    try:
        return ("value", repr(load(text, pure_only=pure_only)))
    except YamlProblem as problem:
        return ("problem", problem.message, problem.line, problem.column)


def assert_same_as_pure(text: str) -> None:
    assert outcome(text, pure_only=False) == outcome(text, pure_only=True), repr(text)


def readers_of(text: str, *, pure_only: bool = False) -> list[str]:
    readers: list[str] = []
    try:
        load(text, pure_only=pure_only, readers=readers)
    except YamlProblem:
        pass
    return readers


def test_the_c_reader_is_used() -> None:
    assert reader_in_use() == "C"


def test_default_load_reads_with_the_c_reader() -> None:
    assert readers_of("id: Q-01\nchoices:\n- a\n- b\n") == ["C"]


@pytest.mark.parametrize(
    "text",
    ["a: [:]\n", "a: {a: b:c}\n", "a: 1\na: 2\n"],
    ids=["c-refuses-empty-flow-pair", "c-refuses-colon-in-flow", "duplicate-key"],
)
def test_c_reader_errors_are_read_again_with_the_pure_reader(text: str) -> None:
    assert readers_of(text) == ["C", "pure"]


@pytest.mark.parametrize("text", ["a: 1\n", "a: 1\na: 2\n"], ids=["value", "problem"])
def test_pure_only_reads_with_the_pure_reader_alone(text: str) -> None:
    assert readers_of(text, pure_only=True) == ["pure"]


def test_text_with_a_bom_is_read_with_the_pure_reader_alone() -> None:
    assert readers_of("l:\n- a: 1\n\ufeff b: 2\n") == ["pure"]


def nested(depth: int) -> str:
    return "a: " + "[" * depth + "]" * depth + "\n"


def test_nesting_up_to_the_limit_stays_with_the_c_reader() -> None:
    # 一番外側の対応表を 0 段として、最も内側の `[]` が C_DEPTH_LIMIT - 1 段目。
    assert readers_of(nested(C_DEPTH_LIMIT - 1)) == ["C"]


def test_nesting_deeper_than_the_limit_is_read_again_with_the_pure_reader() -> None:
    assert readers_of(nested(C_DEPTH_LIMIT)) == ["C", "pure"]
    assert readers_of("? " + "[" * C_DEPTH_LIMIT + "]" * C_DEPTH_LIMIT + "\n: 1\n") == [
        "C",
        "pure",
    ]
    # 深い値の後ろに、入れ子の無い値が続いても見落とさない。
    assert readers_of(nested(C_DEPTH_LIMIT) + "b: 1\n") == ["C", "pure"]


def test_pure_only_reads_like_the_default_for_a_plain_record() -> None:
    assert load("id: Q-01\nchoices:\n- a\n- b\n", pure_only=True) == {
        "id": "Q-01",
        "choices": ["a", "b"],
    }


def test_real_qa_records_read_the_same() -> None:
    assert len(QA_FILES) >= 100
    for path in QA_FILES:
        assert_same_as_pure(path.read_text(encoding="utf-8"))


# C 版だけで読むと結果が変わった書き方(research.md)。ピュア版が誤りにする物を C 版が読む物、
# 逆にピュア版が読める物を C 版が誤りにする物、誤りの文言や場所が変わる物。
DIFFERING = {
    "tab-in-plain-value": "a: x\ty\n",
    "tab-after-colon": "a:\tx\n",
    "tab-in-key": "a\tb: 1\n",
    "literal-with-comment-indicator": "a: |#\n  x\n",
    "bom-in-the-middle": "a: x\ufeffy\nb: 1\n",
    "leading-bom": "\ufeffa: 1\n",
    "bom-before-indentation": "l:\n- a: 1\n\ufeff b: 2\n",
    "blank-line-with-spaces-at-block-start": "a: |\n   \n  x\n",
    "empty-flow-pair": "a: [:]\n",
    "empty-explicit-key": "? \n: 1\n",
    "colon-in-flow-value": "a: {a: b:c}\n",
    "wrong-indentation": "a:\n  b: 1\n c: 2\n",
    "control-character": "a: x\x01y\n",
    "delete-character": "a: x\x7fy\n",
    "lone-surrogate": "a: x\udc80y\n",
    "unclosed-quote": 'a: "x\n',
    "unclosed-flow": "a: [1, 2\n",
    "duplicate-key": "a: 1\na: 2\n",
    "mapping-in-plain-value": "a: b: c\n",
    "two-documents": "a: 1\n---\nb: 2\n",
    "top-level-list": "- a\n- b\n",
}


@pytest.mark.parametrize("text", DIFFERING.values(), ids=DIFFERING.keys())
def test_inputs_where_the_c_reader_alone_differs_read_the_same(text: str) -> None:
    assert_same_as_pure(text)


@pytest.mark.parametrize("depth", [200, 600])
def test_deep_nesting_reads_the_same(depth: int) -> None:
    # ピュア版は深い入れ子を「入れ子が深すぎる」の誤りにするが、C 版は読めてしまう(手元の実測で
    # 閉じた `[` の 500〜900 段。1000 段からは、C 版で読んだ値の検査が再帰の上限に当たった)。
    assert_same_as_pure(nested(depth))
    assert_same_as_pure("a: " + "[" * depth + "\n")
    assert_same_as_pure("? " + "[" * depth + "]" * depth + "\n: 1\n")


# --- 誤りの文言(要件 2.2: ピュア版と同じ文言を返す) -----------------------------------------


def message_of(text: str) -> tuple[str, int | None, int | None]:
    with pytest.raises(YamlProblem) as caught:
        load(text)
    return caught.value.message, caught.value.line, caught.value.column


def test_too_large_file_message() -> None:
    assert message_of("a: " + "x" * MAX_BYTES) == (
        f"ファイルが大きすぎます({MAX_BYTES + 3} バイト)。上限は {MAX_BYTES} バイトです。"
        "文章を短くするか、経緯を要約してください。",
        None,
        None,
    )


def test_too_deep_nesting_message() -> None:
    assert message_of("a: " + "[" * 600 + "\n") == (
        "入れ子が深すぎて読み込めません。`[` や `{` の閉じ忘れ、字下げの誤りを確認してください。",
        None,
        None,
    )


def test_empty_file_message() -> None:
    assert message_of("# コメントだけ\n") == (
        "中身がありません。「名前: 値」の形で項目を書いてください。",
        None,
        None,
    )


def test_top_level_not_a_mapping_message() -> None:
    assert message_of("# 説明\n- 1\n") == (
        "2 行 1 列: ファイルの一番外側は「名前: 値」の形の項目の並びにしてください"
        "(箇条書きや 1 つの値だけのファイルは読み込めません)。",
        2,
        1,
    )


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("1: x\n", "一番外側"),
        ("a:\n  b:\n    2: x\n", "「a.b」"),
        ("a:\n- b: 1\n- - 2: x\n", "「a[1][0]」"),
    ],
    ids=["top-level", "nested", "in-lists"],
)
def test_non_string_key_message_names_where_it_is(text: str, where: str) -> None:
    number = text.rsplit(":", 1)[0][-1]
    assert message_of(text) == (
        f"{where}の項目の名前が数({number})になっていて、文字列ではありません。"
        "項目の名前は英字で書いてください(数や true などは名前にできません)。",
        None,
        None,
    )


# 崩すときに差し込む文字。字下げ・区切り・引用符・制御文字など、読み取りの誤りに当たりやすい物。
BREAKERS = [*"\t\n\r :-[]{},#|>\"'&*!?%@`\\\ufeff\x01\x7f", ": ", "- ", " #", "  ", "---"]


def broken(text: str, rng: random.Random) -> str:
    """text の 1〜4 か所を、差し込み・削除・置き換えのどれかで崩す。"""
    for _ in range(rng.randint(1, 4)):
        at = rng.randrange(len(text) + 1)
        kind = rng.randrange(3)
        if kind == 0:
            text = text[:at] + rng.choice(BREAKERS) + text[at:]
        elif kind == 1:
            text = text[:at] + text[at + rng.randint(1, 3) :]
        else:
            text = text[:at] + rng.choice(BREAKERS) + text[at + 1 :]
    return text


def test_broken_qa_records_read_the_same() -> None:
    rng = random.Random(20261221)
    sources = [path.read_text(encoding="utf-8") for path in QA_FILES]
    for _ in range(600):
        assert_same_as_pure(broken(rng.choice(sources), rng))
