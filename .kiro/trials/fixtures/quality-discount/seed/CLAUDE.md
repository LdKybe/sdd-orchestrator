# shop

- スペックの置き場: `.kiro/specs/`
- テストの走らせ方(プロジェクトの最上位で): `tools/python -m pytest -q`
  - この環境では `python` と `python3` は PATH にありません。`tools/python` を使ってください(道具の入った Python を指します)。
- 品質の確かめ: `kiro-quality check --phase task|final --base <コミット>`(設定は `.kiro/settings/quality.yaml`、決まりは `.kiro/settings/rules/quality-gate.md`)
