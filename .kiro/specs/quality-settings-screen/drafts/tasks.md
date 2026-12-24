# タスクの下書き: quality-settings-screen

> **承認されていない下書き。** 要件の承認のあと、これを材料に書類を書く。
> `tasks.md` にするときは、設計で作った Lean のモデルを取り込むタスクと、操作ごとに実装とモデルの結果を比べるテストのタスクを足す。

始める前に、先に `main` に入った仕事を取り込み、`porting.md` の表と今のコードが合っているかを確かめ直す。`_Boundary:_` のパスは、`plugins/kiro/` より下を書く。

- [ ] 1. 固定の値を返す API と欄を、画面までつなぐ
  - `GET` と `PUT` を足し、どちらも設計の表の「Fixed value」(仮の値と「仮の応答」)を返す。ファイルは読み書きしない
  - 欄の部品とスロットを足す。部品が出すのは、見出しと、応答の `problems` の文と、「保存」のボタンだけにする。ボタンは、決まった 9 つの値を `PUT` で送るところまでつなぐ
  - 欄を「Lean による証明」のすぐ後ろに登録する。並びを確かめる今あるテスト 2 つの、期待する値を直す
  - `behavior.md` に、並びのテストを変えた理由として要件 1.1 を書く
  - 完了の条件: 設定の画面を開くと「品質の基準」の見出しと「仮の応答」が出る。「保存」を押すと `PUT` が届く。並びのテスト 2 つが通る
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

- [ ] 2.2 送られた値を検査して断る
  - テストを先に書く: 範囲の外の値、形の誤り(キーの不足と余分、小数、真偽値、空、文字)、プロジェクトが無い、kiro が無効
  - 値を品質検査と同じ検査に通し、誤りがあれば、日本語の理由を 1 つの文字列で返す
  - 検査を通った値は、まだファイルに書かず、固定の値を返す。書く処理は 2.3 で作る
  - 完了の条件: 上のテストが通る。断ったときの状態は 422 か 404 で、ファイルは作られない
  - _Boundary: backend/kiro_spec/quality/screen.py, backend/routes.py, backend/tests/test_kiro_quality_settings_api.py_
  - _Interfaces: routes.put_quality_settings_
  - _Requirements: 2.7_

- [ ] 2.3 手書きの部分と未知の項目を残して、ファイルに書く
  - テストを先に書く: ファイルが無い、空、コメントだけ、ブロックの一部が無い、1 行の書き方、空のブロック、コメント、空行、引用符、字下げ、CRLF、終わりの改行の有無、ファイルの権限、入力をいろいろに作るテスト
  - 未知の項目のテスト 1: 最上位に未知のブロックがあるファイルに保存しても、そのブロックが 1 文字も変わらない
  - 未知の項目のテスト 2: 3 つのブロックのそれぞれに未知のキーがあるファイルに保存しても、そのキーと値が残る。`mutation: {task: none, extra: 1}` のような 1 行の書き方でも確かめる
  - 書き方が壊れたファイルに保存しようとしたら断るテストも、先に書く
  - 値の文字だけを差し替え、字下げと空白も元のまま残す。値が空のキーと、同じ値での 2 回目の保存も確かめる。書く直前に読み直して、9 つの値のほかが元と同じことを確かめる。YAML の書き換えは、今ある YAML の処理の側に足す
  - 完了の条件: 保存のあと、応答と次の `GET` と品質検査の読む処理が、同じ 9 つの値を返す。上のテストが通る
  - _Boundary: backend/kiro_spec/quality/writer.py, backend/kiro_spec/yaml_engine.py, backend/kiro_spec/qa_yaml.py, backend/routes.py, backend/tests/test_kiro_quality_saving.py, backend/tests/test_kiro_quality_settings_api.py_
  - _Interfaces: routes.put_quality_settings, routes.get_quality_settings, quality.settings.read_
  - _Requirements: 2.1, 2.3, 2.4_

- [ ] 2.4 ファイルに書けない場面で断り、HTTP を通して確かめる
  - テストを先に書く: 大きすぎるファイル、UTF-8 でないファイル、行き先がリンクかフォルダ、確かめている間に行き先がリンクに替わる
  - HTTP を通すテストを 1 つ足し、読む、保存する、形の誤りで断る、を確かめる。今ある 503 のテストに、足した `GET` の URL を加える
  - 完了の条件: 上のテストが通る。断ったときは、ファイルが変わらず、日本語の理由が返る。書く処理に、テストが通らない行が残っていない
  - _Boundary: backend/kiro_spec/quality/writer.py, backend/routes.py, backend/tests/test_kiro_quality_saving.py, backend/tests/test_kiro_boundary_http_routes.py_
  - _Interfaces: routes.put_quality_settings, routes.get_quality_settings_
  - _Requirements: 2.1, 2.6_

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

- [ ] 4. (P) 検証が使う設定を、プロジェクトのフォルダから読む
  - テストを先に書く: 2 つのフォルダで設定が違う、プロジェクトのフォルダにファイルが無い、`.kiro/` が無い、作業用フォルダではない場所、下のフォルダのプロジェクト、緩めた変更の一覧、作業用フォルダのファイルだけが壊れている
  - 設定を読む場所は、`check` の中の 1 か所にまとめる。先に `main` に入った quality-check-speed と verification-record が、同じ設定を判断に使うように直す
  - `rules/project-settings.md` と `rules/quality-gate.md` の、読む場所の説明を直す
  - 完了の条件: 上のテストが通る。画面で設定を変えたあとに、前の検査の結果が使い回されない
  - _Boundary: backend/kiro_spec/quality/runner.py, backend/kiro_spec/quality/diff.py, backend/tests/, rules/project-settings.md, rules/quality-gate.md_
  - _Interfaces: kiro-quality check_
  - _Requirements: 2.2, 5.1, 5.2, 5.3, 5.4, 5.5_

- [ ] 5. 全体の確認
- [ ] 5.1 実際の画面で確かめる
  - `.host/` の web を動かし、390x844 の幅で欄を開く。横にはみ出さず、値を変えて保存できることを見る
  - 画面の言葉を読み、不自然な所を直す
  - sdd の `quality.yaml` の写しがあるプロジェクトで保存し、9 つの値のほかが変わらないことを見る
  - 画面で保存し、コミットせずに、前からある作業用フォルダで `kiro-quality check` を走らせ、保存した基準が使われることを見る
  - 完了の条件: スクリーンショットと、保存の前後の差分が、実装の記録に残っている
  - _Boundary: frontend/components/quality-settings.tsx, frontend/components/quality-settings.test.tsx_
  - _Requirements: 1.1, 2.1, 2.2, 2.4, 4.1, 4.2_

- [ ] 5.2 説明を直し、全部の検査を通す
  - `README.md` に、欄と API の説明を足す
  - 変更をコミットしてから、`scripts/host test` の全部と `kiro-quality check --phase final --base <起点>` を走らせる。起点の決め方は `rules/quality-gate.md` の「Which commit is the base」、このリポジトリの kiro で検査するための環境変数は `CLAUDE.md` にある
  - 落ちた物は、このスペックのコードかテストを直す。ミューテーションテストの準備で新しいテストが落ちるなら、`backend/setup.cfg` の一覧も直す。画面を直したら、5.1 の確認もやり直す
  - `plugin.json` の版と `.kiro/steering/roadmap.md` は変えない
  - 完了の条件: 最後の変更のあとに走らせて、どちらのコマンドも終了コード 0
  - _Boundary: README.md, backend/setup.cfg と、設計の File Structure Plan にあるファイル_
  - _Requirements: 1.1, 2.1_

## 要件とタスクの対応

| 要件 | タスク |
|---|---|
| 1.1 | 1、3.1、5.1、5.2 |
| 1.2、1.4、1.5 | 2.1、3.1 |
| 1.3 | 3.1 |
| 1.6 | 2.1 |
| 2.1 | 2.3、2.4、3.2、5.1、5.2 |
| 2.2 | 4、5.1 |
| 2.3 | 2.3 |
| 2.4 | 2.3、5.1 |
| 2.5 | 2.1、3.1 |
| 2.6 | 2.4、3.2 |
| 2.7 | 2.2、3.2 |
| 3.1 | 2.1、3.1 |
| 4.1 | 5.1 |
| 4.2 | 3.1、5.1 |
| 5.1〜5.5 | 4 |
