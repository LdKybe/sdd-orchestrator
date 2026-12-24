# タスクの下書き: quality-settings-screen

> **Q-15 の回答待ち。A を仮に置いた下書き。承認されていない。**
> このファイルには、Q-15 の答えで変わらない所だけを書く。A を仮に置いて足す所は `q15-a.md` にある。要件が承認されたら、2 つを合わせて `tasks.md` にする。

始める前に、先に `main` に入った仕事を取り込み、`porting.md` の表と今のコードが合っているかを確かめ直す。`_Boundary:_` のパスは、`plugins/kiro/` より下を書く。

- [ ] 1. 固定の値を返す API と欄を、画面までつなぐ
  - `GET` と `PUT` を足し、どちらも 9 つの既定の値と空の誤りの一覧を返す。ファイルは読み書きしない
  - 欄の部品とスロットを足し、返った値を表示する。保存の処理はまだ作らない
  - 欄を「Lean による証明」のすぐ後ろに登録する。並びを確かめる今あるテスト 2 つの、期待する値を直す
  - `behavior.md` に、並びのテストを変えた理由として要件 1.1 を書く
  - 完了の条件: 設定の画面を開くと「品質の基準」の欄に 9 つの既定の値が出る。並びのテスト 2 つが通る
  - _Boundary: backend/routes.py, frontend/api.ts, frontend/index.tsx, frontend/components/quality-settings.tsx, frontend/slots/quality-section.tsx, plugin.json, backend/tests/test_kiro_plugin.py, frontend/gate.test.tsx_
  - _Interfaces: QualitySection, QualitySettings, routes.get_quality_settings, routes.put_quality_settings_
  - _Requirements: 1.1_

- [ ] 2. 読み書きの API
- [ ] 2.1 今の設定を読む
  - テストを先に書く: ファイルが無い、空、一部だけ書かれている、手で書き換えた、値がおかしい、`targets` がおかしい、書き方が壊れている、プロジェクトが無い、kiro が無効
  - いま効いている値と既定の値を返す。ファイルの誤りには、項目のキーか `file` を添える
  - 完了の条件: 上のテストが通り、ファイルがどの状態でも 200 と 9 つの値が返る。プロジェクトが無いときと kiro が無効のときは 404
  - _Boundary: backend/kiro_spec/quality/screen.py, backend/routes.py, backend/tests/test_kiro_quality_settings_api.py_
  - _Interfaces: routes.get_quality_settings_
  - _Requirements: 1.2, 1.4, 1.5, 1.6, 2.5, 3.1_

- [ ] 2.2 送られた値を確かめ、ファイルに書く
  - テストを先に書く: ファイルが無い、空、コメントだけ、ブロックの一部が無い、1 行の書き方、空のブロック、範囲の外の値、形の誤り
  - 値を品質検査と同じ検査に通し、誤りがあれば書かずに理由を返す
  - 3 つのブロックだけを書き直し、書く直前に読み直して確かめる。YAML の書き換えは、今ある YAML の処理の側に足す
  - HTTP を通すテストを 1 つ足し、`boundary` の印を付ける
  - 完了の条件: 保存のあと、応答と次の `GET` と品質検査の読む処理が、同じ 9 つの値を返す。断ったときは、ファイルが変わらない
  - _Boundary: backend/kiro_spec/quality/writer.py, backend/kiro_spec/quality/screen.py, backend/kiro_spec/yaml_engine.py, backend/kiro_spec/qa_yaml.py, backend/routes.py, backend/tests/test_kiro_quality_saving.py, backend/tests/test_kiro_quality_settings_api.py, backend/tests/test_kiro_boundary_http_routes.py_
  - _Interfaces: routes.put_quality_settings_
  - _Requirements: 2.1, 2.3, 2.7_

- [ ] 2.3 手書きの部分と未知の項目を残し、書けないときは断る
  - テストを先に書く: コメント、空行、引用符、字下げ、CRLF、終わりの改行の有無、入力をいろいろに作るテスト
  - 未知の項目のテスト 1: 最上位に未知のブロックがあるファイルに保存しても、そのブロックが 1 文字も変わらない
  - 未知の項目のテスト 2: 3 つのブロックのそれぞれに未知のキーがあるファイルに保存しても、そのキーと値が残る。`mutation: {task: none, extra: 1}` のような 1 行の書き方でも確かめる
  - 断る場面のテスト: 書き方が壊れている、大きすぎる、UTF-8 でない、行き先がリンクかフォルダ、確かめている間に行き先がリンクに替わる
  - 完了の条件: 上のテストが通る。断ったときは、ファイルが変わらず、日本語の理由が返る。書く処理に、テストが通らない行が残っていない
  - _Boundary: backend/kiro_spec/quality/writer.py, backend/kiro_spec/yaml_engine.py, backend/routes.py, backend/tests/test_kiro_quality_saving.py_
  - _Interfaces: routes.put_quality_settings_
  - _Requirements: 2.4, 2.6_

- [ ] 3. 設定の画面の「品質の基準」の欄
- [ ] 3.1 (P) 9 つの項目を表示して選べるようにする
  - テストを先に書く: 9 つの値、3 つの選択肢、既定の印、項目の誤りとファイルの誤りの場所、プロジェクトが変わったときの読み直し、読めなかったとき
  - 画面の言葉は、設計の表のとおりにする。既定の値は応答から取り、画面には持たない
  - 完了の条件: 上のテストが通り、値を選び直すと画面の値が変わる
  - _Boundary: frontend/components/quality-settings.tsx, frontend/components/quality-settings.test.tsx, frontend/slots/quality-section.tsx, frontend/slots/quality-section.test.tsx_
  - _Interfaces: QualitySettings, QualitySection_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.5, 3.1, 4.2_

- [ ] 3.2 保存と、結果の表示を足す
  - テストを先に書く: 9 つの値を送る、成功の表示、失敗の理由と入力の保持、整数でない値を送らない、選び直すと表示が消える
  - 通信は `@/test/msw` で答える。表示を待つ上限を、テストに個別に書かない
  - 完了の条件: 上のテストが通る
  - _Boundary: frontend/components/quality-settings.tsx, frontend/components/quality-settings.test.tsx, frontend/api.ts_
  - _Interfaces: QualitySettings_
  - _Requirements: 2.1, 2.6, 2.7_

- [ ] 4. 全体の確認
- [ ] 4.1 説明を直し、全部の検査を通す
  - `README.md` に、欄と API の説明を足す。`rules/project-settings.md` の、画面が書くファイルの数を直す
  - `scripts/host test` の全部と `kiro-quality check --phase final` を走らせ、落ちた物を直す。ミューテーションテストで見つかった不足は、テストを足して直す
  - `plugin.json` の版と `.kiro/steering/roadmap.md` は変えない
  - 完了の条件: どちらのコマンドも終了コード 0
  - _Boundary: README.md, rules/project-settings.md_
  - _Requirements: 1.1, 2.1_

- [ ] 4.2 実際の画面で確かめる
  - `.host/` の web を動かし、390x844 の幅で欄を開く。横にはみ出さず、値を変えて保存できることを見る
  - 画面の言葉を読み、不自然な所を直す
  - sdd の `quality.yaml` の写しがあるプロジェクトで保存し、9 つの値のほかが変わらないことを見る
  - 完了の条件: スクリーンショットと、保存の前後の差分が、実装の記録に残っている
  - _Boundary: frontend/components/quality-settings.tsx, frontend/components/quality-settings.test.tsx_
  - _Requirements: 1.1, 2.1, 2.4, 4.1, 4.2_

## 要件とタスクの対応

| 要件 | タスク |
|---|---|
| 1.1 | 1、3.1、4.1、4.2 |
| 1.2、1.4、1.5 | 2.1、3.1 |
| 1.3 | 3.1 |
| 1.6 | 2.1 |
| 2.1 | 2.2、3.2、4.1、4.2 |
| 2.2 | `q15-a.md` |
| 2.3 | 2.2 |
| 2.4 | 2.3、4.2 |
| 2.5 | 2.1、3.1 |
| 2.6 | 2.3、3.2 |
| 2.7 | 2.2、3.2 |
| 3.1 | 2.1、3.1 |
| 4.1 | 4.2 |
| 4.2 | 3.1、4.2 |
