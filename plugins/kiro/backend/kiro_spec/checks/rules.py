"""検査の記録の決まり。値だけを受け取って、値を返す。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Unknown:
    """入力の中身や置き場が分からない理由。"""

    detail: str
