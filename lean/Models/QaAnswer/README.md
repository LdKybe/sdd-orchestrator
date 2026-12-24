# QA の回答の保存のモデル

QA の記録(`.kiro/specs/<名前>/qa/Q-NN.yaml`)の 1 問に、画面から回答を保存するときの規則を Lean で書き、守るべき条件を証明したもの。今の実装は `plugins/kiro/backend/kiro_spec/qa.py` の `save_answer` と、`plugins/kiro/backend/kiro_spec/qa_store.py` の `FileQaStore.put`。実装との一致は、差分テスト(`plugins/kiro/backend/tests/test_kiro_qa_lean.py`)で確かめる。

| ファイル | 中身 |
|---|---|
| `Defs.lean` | 状況・質問・送信・断りの型と、操作(`save`・`put`・`step`・`run`)。分岐の順は実装と同じ |
| `Statements.lean` | 守るべき条件の文(本体は `sorry`)。利用者が承認する対象 |
| `Proofs.lean` | 同じ名前・同じ文の定理と、その証明 |
| `Oracle.lean` | テストから呼ぶ入口(実行ファイル `qa_answer_oracle`)。やり取りの形はファイルの頭の説明 |

検査は `cd lean && ./check`(`lean/README.md`)。

## 条件

守るべき条件の文と、条件ごとの日本語の説明(意味と式の読み方)は `Statements.lean` にある。説明は各定理の直前の説明のコメントだけに書き、ここには書かない。

証明できなかった条件はない(`unproved.txt` は置いていない)。

## 仮定

- 文章は、改行と前後の空行をそろえたあとの値を受け取る(実装の `_clean`)。保存されている文章も、そろえたあとの値とする。
- 壊れた質問のファイル、質問が無い場合、書けない文字、一覧の作り直し、ファイルの読み書きの失敗は扱わない。
- 1 回の保存は、分けられない 1 手とする。同時に行われる保存は扱わない(実装はロックで守る。`plugins/kiro/backend/tests/test_kiro_boundary_qa_store_files.py` が確かめる)。そのため `save` の中の `put` は、版の不一致では断られない。
- 経緯は件数だけを持つ(1 件の日付と文面は持たない)。
- 選択肢の無い質問(`select` が無い)は、1 つだけ選ぶ質問と同じに扱う(実装も「複数可」以外を同じに扱う)。
