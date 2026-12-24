"""検査の記録の決まり。値だけを受け取って、値を返す。"""

import hashlib
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Unknown:
    """入力の中身や置き場が分からない理由。"""

    detail: str


def digest(value: object) -> str:
    """値のハッシュ。キーの順をそろえた JSON から作る。"""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
