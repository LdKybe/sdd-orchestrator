"""品質の確かめ(コマンド kiro-quality)。

カバレッジ・ミューテーションテスト・関数の大きさを道具ではかり、プロジェクトごとの設定
(.kiro/settings/quality.yaml)と比べて、合否を機械的に出す。

向き: cli → runner → adapters・diff・exclusions・settings → gate・model。
本体(app.*)と、kiro_spec のほかのモジュール(qa_yaml を除く)は読み込まない。
"""
