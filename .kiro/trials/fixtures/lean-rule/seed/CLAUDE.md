# textstat

- スペックの置き場: `.kiro/specs/`
- テストの走らせ方(プロジェクトの最上位で): `uv run --no-project python -m unittest`
  - この環境では `python` と `python3` は PATH にありません。上のコマンドを使ってください。
- Lean のモデルの置き場と道具: `lean/`(説明は `lean/README.md`)。検査は `cd lean && ./check`。
  - Lean のモデルを動かすテストは、`tests/lean_oracle.py` の `LeanOracle` を `unittest` から使う(`lean/README.md` の `tests/lean_oracle.py` と `session_oracle` の説明は、このプロジェクトでは `LeanOracle` を `setUpClass` で起動して `tearDownClass` で閉じる形に読み替える)。
