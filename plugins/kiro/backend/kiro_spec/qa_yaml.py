"""QA の記録の YAML を読み書きする入口。

読み書きの中身は yaml_engine にあり、ruamel.yaml を使う。kiro は ruamel.yaml の無い環境でも
読み込めるように、初めて読み書きするときに yaml_packages でパッケージを用意し、そのあとで
yaml_engine を読み込む。パッケージを用意できないときは、yaml_packages.PackagesUnavailable を出す
(YAML の誤りの YamlProblem とは別)。
"""

import importlib
import sys
from collections.abc import Mapping
from types import ModuleType

from kiro_spec import yaml_packages

_ENGINE = "kiro_spec.yaml_engine"

# 1 つのファイルの大きさの上限(UTF-8 のバイト数)。qa_model.MAX_RECORD_BYTES と同じ値でなければ
# ならない。並行して作れるよう qa_model を import せず自分の定数として持ち、同じ値であることは
# test_qa_yaml.py の test_max_bytes_equals_the_record_limit が確かめる。
MAX_BYTES = 256 * 1024

# C 版で読んだ値の入れ子がこれより深いと、ピュア版で読み直す。ピュア版は入れ子を再帰で読むので、
# 深い入れ子(手元では閉じた `[` の 500 段)を「入れ子が深すぎる」の誤りにするが、C 版は読めて
# しまう(1000 段では、読んだ後の検査が RecursionError で止まった)。どこで誤りにするかはピュア版に
# 決めさせる。QA の記録の入れ子は数段なので、読み直しが起きるのは崩れたファイルだけ。
C_DEPTH_LIMIT = 100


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


def _engine() -> ModuleType:
    if _ENGINE not in sys.modules:
        yaml_packages.ensure()
    return importlib.import_module(_ENGINE)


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
    """YAML の文字列を、最上位が対応表の dict にする。受け取れないときは YamlProblem。"""
    return _engine().load(text, pure_only=pure_only, readers=readers)


def dump(data: Mapping[str, object], *, header: str | None = None) -> str:
    """dict を、読みやすく決まった形の YAML にする。書き戻せない文字があれば ValueError。"""
    return _engine().dump(data, header=header)
