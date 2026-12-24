"""kiro のテストが使う、リポジトリの場所。

kiro を置くリポジトリの最上位は、Lean のモデル(lean/lakefile.toml)のあるフォルダとして、自分の実体の
場所から上へ探す。conftest.py の外に置くのは、pytest がほかの conftest.py も同じ名前 `conftest` で
読み込み、テストから名前で読むと別の物に当たるため。
"""

from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
REPO = next(p for p in PLUGIN.parents if (p / "lean" / "lakefile.toml").is_file())
LEAN_DIR = REPO / "lean"
