"""kiro のサーバーのテストに、web のテスト用の共通コードを使わせる。

共通コード(保存先を一時フォルダにする、本物の CLI を起動しない など)は、
`scripts/host setup` が `.host/` に取得した web の `app/plugins/conftest.py` にある。
それをそのまま読み込み、同じ名前で出す。
"""

import runpy
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[1] / ".host/app/plugins/conftest.py"
if not _SHARED.is_file():
    raise RuntimeError(f"{_SHARED} がありません。scripts/host setup を走らせてください")

globals().update({k: v for k, v in runpy.run_path(str(_SHARED)).items() if not k.startswith("__")})
