"""QA の記録の YAML を、落とし穴を止めて読み書きする唯一の場所。

ruamel.yaml を import するのはこのモジュールだけ。記録の型(qa_model)は import しない(型の検査は
qa_model が受け持ち、ここは文字列と素の dict の変換だけを行う)。

- 読み込み(load): 大きさの上限 → 改行として読まれる U+0085・U+2028・U+2029 を断る
  → トークンを走査してアンカー・別名・タグ・マージキー・%YAML の
  指示を断る → `typ='safe'` で読む(重複キーは断る)→ 最上位が対応表であることと、書き戻せない
  文字が無いことを確かめる。どんな誤りも、行と列を含む日本語の YamlProblem にする。
- 書き出し(dump): 改行をそろえ、書き戻せない文字を断り、複数行は `|`、1 行は普通の書き方(読み違え
  られる値には引用符)で、項目の順序を保ったブロックの形に書く。同じ入力から同じ文字列を出す。

ruamel.yaml 0.19.1 の挙動は research.md の Viability Check で実測したものに合わせている。
"""

import datetime
import io
import re
from collections.abc import Iterator, Mapping
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.composer import ComposerError
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import MarkedYAMLError
from ruamel.yaml.nodes import ScalarNode
from ruamel.yaml.parser import Parser as PureParser
from ruamel.yaml.reader import ReaderError
from ruamel.yaml.representer import SafeRepresenter
from ruamel.yaml.resolver import VersionedResolver
from ruamel.yaml.tokens import (
    AliasToken,
    AnchorToken,
    DirectiveToken,
    DocumentStartToken,
    ScalarToken,
    StreamStartToken,
    TagToken,
)

# 1 つのファイルの大きさの上限(UTF-8 のバイト数)。qa_model.MAX_RECORD_BYTES と同じ値でなければ
# ならない。並行して作れるよう qa_model を import せず自分の定数として持ち、同じ値であることは
# test_qa_yaml.py の test_max_bytes_equals_the_record_limit が確かめる。
MAX_BYTES = 256 * 1024

# 書き出しの行の幅。既定の 80 では、空白を含む長い日本語の 1 行が折り返された(実測)。折り返すと
# 開いた人には別の行に見え、手で直したときに改行の意味が変わりやすいので、実質折り返さない幅にする。
WIDTH = 4096

# 書き戻せない文字: `\n` と `\t` を除く C0 制御文字、DEL、U+0085、U+2028、U+2029(実測で往復が
# 壊れるか、読み込みで誤りになる)。サロゲートの片割れは UTF-8 のファイルに書けないので加える。
# `\r` は書き出しの前に `\n` にそろえるのでここには入れない(読み込みでも改行として扱われる)。
UNWRITABLE = re.compile("[\x00-\x08\x0b-\x1f\x7f\x85\u2028\u2029\ud800-\udfff]")

# ruamel の読み取りが改行として扱う、`\n` と `\r` 以外の文字。ファイルにそのまま書かれていると
# 値が黙って変わるので、読み込みの最初に断る(ほかの制御文字は ruamel が場所付きで断る)。
_UNICODE_LINE_BREAK = re.compile("[\x85\u2028\u2029]")

STR_TAG = "tag:yaml.org,2002:str"
# YAML 1.1 の読み手(PyYAML など)は `no` を真偽値、`12:30` を 60 進の数として読む。ruamel は
# YAML 1.2 なので `no` や `12:30` を引用符なしで書く(実測)。ファイルを開いた人や別の道具が
# 読み違えないよう、YAML 1.1 で文字列以外になる値にも引用符を付ける(design.md のテストの記述)。
_YAML_1_1 = VersionedResolver(version=(1, 1))


class YamlProblem(Exception):
    """YAML として受け取れない理由。message は行と列(分かるとき、1 から数える)を含む日本語。"""

    def __init__(self, message: str, *, line: int | None = None, column: int | None = None):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column


def clean_text(value: str) -> str:
    """改行を `\\n` にそろえる。サーバーが利用者の入力を保存する前に使う。

    `\\r\\n` と単独の `\\r` は、YAML に書いて読み戻すと `\\n` に変わる(実測)。先にそろえておけば、
    保存した値と読み戻した値が一致する。
    """
    return value.replace("\r\n", "\n").replace("\r", "\n")


# --- 読み込み ---------------------------------------------------------------------------------


def reader_in_use() -> str:
    """load の既定の読み込みが使う読み取り。C の拡張なら "C"、拡張が無く Python で読むなら "pure"。

    ruamel.yaml は C の拡張が入っていないと、黙って Python の読み取りで動く。動いている環境で C 版が
    実際に使われていることを確かめるための口。既定の load で空の記録を読み、読んだ読み取りを返す。
    """
    readers: list[str] = []
    load("{}", readers=readers)
    return readers[0]


def load(
    text: str, *, pure_only: bool = False, readers: list[str] | None = None
) -> dict[str, object]:
    """YAML の文字列を、最上位が対応表の dict にする。受け取れないときは YamlProblem。

    字句の走査は Python の読み取り(ピュア版)で行い、崩れが無ければ C の拡張(C 版)で読み込む。
    U+FEFF を含む文字列は、初めからピュア版で読み込む。
    C 版が誤りにしたとき、または入れ子が C_DEPTH_LIMIT より深いときは、ピュア版で読み直して、その
    値か誤りを返す。`pure_only=True` は、読み込みもピュア版で行う(C 版を使う前と同じ読み取り。試験で
    結果を比べるための口)。readers を渡すと、読み込みに使った読み取りの名前("C" か "pure")を
    使った順に足す(C 版が実際に使われたかを確かめるための口)。
    """
    size = len(text.encode("utf-8", "surrogatepass"))
    if size > MAX_BYTES:
        raise YamlProblem(
            f"ファイルが大きすぎます({size} バイト)。上限は {MAX_BYTES} バイトです。"
            "文章を短くするか、経緯を要約してください。"
        )
    _refuse_unicode_line_breaks(text)
    try:
        start = _refuse_unsafe_tokens(text)
        data = _read(text, pure_only=pure_only, readers=[] if readers is None else readers)
    except YamlProblem:
        raise
    except RecursionError:
        # `[` の 5000 段の入れ子は YAMLError でなく RecursionError になった(実測)。
        raise YamlProblem(
            "入れ子が深すぎて読み込めません。"
            "`[` や `{` の閉じ忘れ、字下げの誤りを確認してください。"
        ) from None
    except Exception as error:  # どんな誤りも YamlProblem にして返す(5.1)
        raise _problem_from(error, text) from None
    if data is None:
        raise YamlProblem("中身がありません。「名前: 値」の形で項目を書いてください。")
    if not isinstance(data, dict):
        raise _located(
            "ファイルの一番外側は「名前: 値」の形の項目の並びにしてください"
            "(箇条書きや 1 つの値だけのファイルは読み込めません)。",
            *start,
        )
    for path, value in _walk(data):
        _check_loaded(path, value, text)
    return data


# C 版で読んだ値の入れ子がこれより深いと、ピュア版で読み直す。ピュア版は入れ子を再帰で読むので、
# 深い入れ子(手元では閉じた `[` の 500 段)を「入れ子が深すぎる」の誤りにするが、C 版は読めて
# しまう(1000 段では、読んだ後の検査が RecursionError で止まった)。どこで誤りにするかはピュア版に
# 決めさせる。QA の記録の入れ子は数段なので、読み直しが起きるのは崩れたファイルだけ。
C_DEPTH_LIMIT = 100


def _read(text: str, *, pure_only: bool, readers: list[str]) -> object:
    """字句の走査を済ませた文字列を読み込む。C 版の誤りは、ピュア版で読み直して同じ誤りにする。

    C 版(libyaml)だけで読むと、崩れた書き方で誤りの文言・場所がピュア版と変わり、ピュア版が読める
    `[:]` や `{a: b:c}` を誤りにした(research.md の実測)。字句の走査をピュア版で先に済ませ、C 版の
    誤りはピュア版で読み直すと、崩したファイル 1 万 6 千件で結果の違いは 0 件だった。誤りの入力では
    両方の読み込みの時間がかかる(深い入れ子の誤りは C 版の分だけ延びる)。

    U+FEFF を含む文字列は、初めからピュア版で読む。行の頭にあると、C 版は字下げに数えず、ピュア版は
    項目の名前の一部として読むので、どちらも誤りにならないまま値が変わった(実測)。
    """
    reader = _new_yaml(pure=pure_only or "\ufeff" in text)
    readers.append(_reader_name(reader))
    if readers[-1] == "pure":
        return reader.load(text)
    try:
        data = reader.load(text)
        if not _deeper_than(data, C_DEPTH_LIMIT):
            return data
    except Exception:  # どの誤りも、ピュア版の読み直しで値か誤りを決める
        pass
    again = _new_yaml()
    readers.append(_reader_name(again))
    return again.load(text)


def _reader_name(yaml: YAML) -> str:
    return "pure" if yaml.Parser is PureParser else "C"


def _deeper_than(value: object, limit: int) -> bool:
    """値の入れ子(対応表・列・項目の名前の組)が limit 段より深いか。深い値でも再帰せずに数える。"""
    pending: list[tuple[object, int]] = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, dict):
            children: list[object] = [*item.keys(), *item.values()]
        elif isinstance(item, list | tuple):
            children = list(item)
        else:
            continue
        if depth >= limit:
            return True
        pending.extend((child, depth + 1) for child in children)
    return False


def _new_yaml(*, pure: bool = True) -> YAML:
    # YAML の物は読み書きの途中の状態を持つので、サーバーのスレッドどうしで共有しないよう、
    # 呼び出しごとに作る。既定はピュア版で、字句の走査・ピュア版の読み込み・書き出しに使う
    # (C 版の書き出しは、タブや行末の空白を含む複数行の値を `|` でなく引用符の 1 行で書き、
    # 形が変わる)。
    return YAML(typ="safe", pure=pure)


def _refuse_unicode_line_breaks(text: str) -> None:
    """ファイルにそのまま書かれた U+0085 / U+2028 / U+2029 を、場所付きで断る(5.12)。

    ruamel の読み取りはこれらを改行として扱い、値を黙って変えた(`a: x\\x85y` が `x y` に、
    `a: x\\u2028` の後ろの空白が消え、`k\\u2029: 1` が `k` に。実測)。`|` の中では字下げの誤りに
    見えた。どこにあっても値が変わりうるので、読む前に元の文字列から探す。
    """
    found = _UNICODE_LINE_BREAK.search(text)
    if found is None:
        return
    line, column = _line_column(text, found.start())
    raise _located(
        f"使えない文字(U+{ord(found.group()):04X})があります。その文字を削除するか、改行にしてください。",
        line,
        column,
    )


def _refuse_unsafe_tokens(text: str) -> tuple[int | None, int | None]:
    """アンカー・別名・タグ・マージキー・%YAML の指示を、読み込む前にトークンで断る(5.11)。

    ruamel は別名の展開に上限を設けない(7 段で 478 万個の葉になった。実測)。読み込む前に
    トークンを走査すれば 1 ms ほどで断れる。トークンで見るので、`|` の中の `&a *a` は断らない。
    戻り値は、文書の中身の最初の行と列(一番外側が対応表でないときの誤りの場所に使う)。
    """
    start: tuple[int | None, int | None] = (None, None)
    for token in _new_yaml().scan(text):
        if start == (None, None) and not isinstance(
            token, StreamStartToken | DocumentStartToken | DirectiveToken
        ):
            start = (token.start_mark.line + 1, token.start_mark.column + 1)
        if isinstance(token, AnchorToken):
            raise _token_problem(
                token,
                "アンカー(`&名前`)は使えません。同じ内容でも、それぞれの場所に値を書いてください。",
            )
        if isinstance(token, AliasToken):
            raise _token_problem(
                token,
                "別名(`*名前`)は使えません。指している内容を、その場所にそのまま書いてください。",
            )
        if isinstance(token, TagToken):
            raise _token_problem(
                token,
                "値の種類の指定(`!!str`、`!!binary` など、`!` で始まる記法)は使えません。"
                "`!` を値の先頭に書くときは、値を引用符で囲んでください。",
            )
        if isinstance(token, DirectiveToken):
            # `%YAML 1.1` は `no` を真偽値にするなど、値の種類の読み方を変える。
            raise _token_problem(
                token,
                "`%` で始まる指示の行(`%YAML` など)は使えません。その行を削除してください。",
            )
        if isinstance(token, ScalarToken) and token.plain and token.value == "<<":
            # 引用符の無い `<<` はマージキーとして、ほかの対応表の項目を黙って取り込んだ(実測)。
            raise _token_problem(
                token,
                "`<<`(ほかの項目を読み込む記法)は使えません。項目を 1 つずつ書いてください。",
            )
    return start


def _token_problem(token: Any, reason: str) -> YamlProblem:
    mark = token.start_mark
    return _located(reason, mark.line + 1, mark.column + 1)


def _located(reason: str, line: int | None, column: int | None) -> YamlProblem:
    if line is None or column is None:
        return YamlProblem(reason)
    return YamlProblem(f"{line} 行 {column} 列: {reason}", line=line, column=column)


# ruamel の誤りの文(英語)のうち、よくある物の直し方。文はそのまま出さず、ここで日本語にする。
_SYNTAX_HINTS: tuple[tuple[str, str], ...] = (
    (
        "mapping values are not allowed",
        "値の中に「: 」があります。値を引用符で囲むか、複数行なら `|` の書き方にしてください。",
    ),
    (
        "cannot start any token",
        "字下げや値の先頭にタブがあります。字下げは空白(半角スペース)にしてください。",
    ),
    (
        "quoted scalar",
        "引用符が閉じていません。値の終わりに同じ引用符を書いてください。",
    ),
    (
        "could not find expected ':'",
        "「名前: 値」の `:` が見つかりません。項目の名前の後に「: 」を書いてください。",
    ),
    (
        "block end",
        "字下げがそろっていません。同じ深さの項目は同じ数の空白で字下げしてください。",
    ),
)


def _problem_from(error: Exception, text: str) -> YamlProblem:
    """ruamel の誤りを、行と列を含む日本語の YamlProblem に読み替える。"""
    if isinstance(error, ReaderError):
        # 制御文字などは読み取りの段階で断られる。位置は文字の番号で返ってくる(実測)。
        line, column = _line_column(text, error.position)
        return _located(
            f"使えない文字(U+{error.character:04X})があります。その文字を削除してください。",
            line,
            column,
        )
    line, column = _mark_of(error)
    if isinstance(error, DuplicateKeyError):
        found = re.search(r'found duplicate key "(.*?)" with value', str(error.problem))
        name = f"「{found.group(1)}」" if found else ""
        return _located(
            f"同じ項目の名前{name}が 2 回書かれています。1 つにまとめてください。", line, column
        )
    if isinstance(error, ComposerError) and "single document" in str(error.context or ""):
        return _located(
            "1 つのファイルに書ける文書は 1 つだけです。"
            "`---` の行と、その後ろの文書を削除してください。",
            line,
            column,
        )
    parts = (getattr(error, "context", None), getattr(error, "problem", None))
    detail = " ".join(str(part) for part in parts if part)
    for needle, hint in _SYNTAX_HINTS:
        if needle in detail:
            return _located(f"YAML として読み込めません。{hint}", line, column)
    return _located(
        "YAML として読み込めません。"
        "字下げ、「名前: 値」の `: `、引用符の閉じ忘れを確認してください。",
        line,
        column,
    )


def _mark_of(error: Exception) -> tuple[int | None, int | None]:
    if not isinstance(error, MarkedYAMLError):
        return None, None
    mark = error.problem_mark or error.context_mark
    if mark is None:
        return None, None
    return mark.line + 1, mark.column + 1


def _line_column(text: str, position: int | None) -> tuple[int | None, int | None]:
    if position is None or not 0 <= position <= len(text):
        return None, None
    line_start = text.rfind("\n", 0, position) + 1
    return text.count("\n", 0, position) + 1, position - line_start + 1


def _walk(value: object, path: str = "") -> Iterator[tuple[str, object]]:
    """読み込んだ値の、すべての項目の名前と値を、場所(`choices[0].text` の形)と一緒に返す。"""
    yield path, value
    if isinstance(value, dict):
        for key, item in value.items():
            yield path, key
            yield from _walk(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{path}[{index}]")


def _check_loaded(path: str, value: object, text: str) -> None:
    where = f"「{path}」" if path else "一番外側"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise YamlProblem(
                    f"{where}の項目の名前が{_describe_key(key)}になっていて、文字列ではありません。"
                    "項目の名前は英字で書いてください(数や true などは名前にできません)。"
                )
        return
    if not isinstance(value, str):
        return
    bad = UNWRITABLE.search(value)
    if bad is None:
        return
    # 引用符の中の `\u2028` などのエスケープは読めてしまうが、書き戻せない(5.12)。
    # ファイルにその文字がそのまま書かれていれば、場所を示す。
    reason = (
        f"{where}に、正しく読み戻せない文字(U+{ord(bad.group()):04X})があります。"
        "その文字を削除するか、改行にしてください。"
    )
    line, column = _line_column(text, text.find(bad.group()) if bad.group() in text else None)
    raise _located(reason, line, column)


def _describe_key(key: object) -> str:
    """文字列でない項目の名前を、Python の書き方(repr)を出さずに日本語で言う。"""
    if isinstance(key, bool):
        return f"真偽値({'true' if key else 'false'})"
    if isinstance(key, int | float):
        return f"数({key})"
    if key is None:
        return "空の値(null)"
    if isinstance(key, datetime.date):  # datetime.datetime も含む
        return f"日付({key.isoformat()})"
    return "`[ ]` や `{ }` の形の値"


# --- 書き出し ---------------------------------------------------------------------------------


def dump(data: Mapping[str, object], *, header: str | None = None) -> str:
    """dict を、読みやすく決まった形の YAML にする。書き戻せない文字があれば ValueError。

    header を渡すと、その各行を `# ` で始まるコメントとして先頭に置く(一覧のファイルの
    「機械が作る写しで、手で書き換えない」の説明。3.5)。読み込みでは無視される。
    """
    cleaned = _clean(data, "")
    stream = io.StringIO()
    _new_dumper().dump(cleaned, stream)
    body = stream.getvalue()
    if header is None:
        return body
    lines = _checked(clean_text(header), "先頭の説明").removesuffix("\n").split("\n")
    comment = "".join(f"# {line}\n" if line else "#\n" for line in lines)
    return comment + body


def _new_dumper() -> YAML:
    yaml = _new_yaml()
    # 並べ替えの無効化とブロックの形は、representer に触れる前に設定しないと効かなかった(実測)。
    # `typ='safe'` は既定で項目を名前の順に並べ替え、`{a: 1}` の形で出す。
    yaml.sort_base_mapping_type_on_output = False
    yaml.default_flow_style = False
    yaml.width = WIDTH
    yaml.allow_unicode = True
    yaml.representer.add_representer(str, _represent_str)
    return yaml


def _represent_str(representer: SafeRepresenter, value: str) -> ScalarNode:
    if "\n" in value:
        # 改行を残す `|` の書き方。末尾の改行に応じて `|` / `|-` / `|+` を、先頭が空行や空白の
        # ときは `|2` を ruamel が選ぶ(実測。どれも往復は一致する)。
        return representer.represent_scalar(STR_TAG, value, style="|")
    if _YAML_1_1.resolve(ScalarNode, value, (True, False)) != STR_TAG:
        return representer.represent_scalar(STR_TAG, value, style="'")
    # それ以外は普通の書き方。YAML 1.2 で別の種類に読める値(`2026-12-04` など)には ruamel が
    # 自動で引用符を付ける(実測)。
    return representer.represent_scalar(STR_TAG, value)


def _clean(value: object, path: str) -> object:
    """書き出す値の改行をそろえ、書き戻せない文字を断る。

    Mapping は素の dict に、tuple は list にする。dict 以外の Mapping は、safe の representer が
    書けない(MappingProxyType)か、`!!omap` のタグ付きで書いた(OrderedDict。実測)。
    """
    if isinstance(value, str):
        return _checked(clean_text(value), path)
    if isinstance(value, Mapping):
        cleaned: dict[object, object] = {}
        for key, item in value.items():
            name = _checked(clean_text(key), path) if isinstance(key, str) else key
            cleaned[name] = _clean(item, f"{path}.{name}" if path else str(name))
        return cleaned
    if isinstance(value, list | tuple):
        return [_clean(item, f"{path}[{index}]") for index, item in enumerate(value)]
    return value


def _checked(value: str, path: str) -> str:
    bad = UNWRITABLE.search(value)
    if bad is not None:
        where = "一番外側の項目の名前" if path == "" else f"「{path}」"
        raise ValueError(
            f"{where}に、保存できない文字(U+{ord(bad.group()):04X})があります。"
            "その文字を削除してから保存してください。"
        )
    return value
