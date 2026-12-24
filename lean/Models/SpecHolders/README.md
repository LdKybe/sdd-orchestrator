# スペックを進めている会話のモデル

スペックごとに進めている会話を記録し、引き継ぎを決め、スペック一覧の行を決める規則と、仕事の記録の担当を一度だけ移す規則を Lean で書き、守るべき条件を証明したもの。実装は `app/plugins/kiro/backend/kiro_spec/holders.py` と、それを呼ぶ `app/plugins/kiro/backend/spec_holders.py`・`owner_migration.py`。 実装との一致は、差分テスト(`app/plugins/kiro/backend/tests/test_kiro_spec_holders_lean.py`)で確かめる。

| ファイル | 中身 |
|---|---|
| `Defs.lean` | 記録・会話・スペック・行の型、進めている会話の引き当て(`leader`)、引き継ぎ(`take`)、会話が進めているスペック(`ledBy`)、移し替えの前の決まり(`oldLeader`)と移し替え(`adopt`)、一覧の行(`rows`) |
| `Statements.lean` | 守るべき条件の文(本体は `sorry`) |
| `Proofs.lean` | 同じ名前・同じ文の定理と、その証明 |
| `Oracle.lean` | 差分テストから呼ぶ実行ファイル(`spec_holders_oracle`)の入口 |

検査は `cd lean && ./check`(`lean/README.md`)。

## 条件

守るべき条件の文と、条件ごとの日本語の説明(意味と式の読み方)は `Statements.lean` にある。説明は各定理の直前の説明のコメントだけに書き、ここには書かない。

証明できなかった条件はない(`unproved.txt` は置いていない)。

## 仮定

- 時刻は比べられる整数とする。実装は時刻の文字列を時刻に直して比べる。
- 並びの順(更新の新しい順、名前の順)、ファイルの読み方、アーカイブ済みのスペックの扱いは持たない。
- 会話の中のサブエージェントが書いたファイルは、その会話が書いた物とみなす。
- 移し替えの前の担当 `owners` は、スペックごとに最後の担当の出来事 1 つにした物を受け取る。
- 移し替えの前の、進めている会話の記録には、終了した会話は無い(ロールなしの会話を終了する操作が無かったため)。
- 統括の印を付ける規則は `Models/OrchestrationGuard` の側にある。
