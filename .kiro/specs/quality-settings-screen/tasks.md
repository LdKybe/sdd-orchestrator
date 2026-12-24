# Implementation Plan

前提: このスペックは `quality-gate` の実装(`kiro_spec/quality/settings.py`・`model.py`)のあとに実装する。

- [x] 1. 品質の設定を書く処理
- [x] 1.1 9 つの値を、設定のファイルに書けるようにする
  - 始める前に、`quality-gate` の読む処理(設定を読む入口、文字列を検査する入口、既定の値)と、品質の確かめのコマンドがこのブランチにあることを確かめる。無ければ、実装を始めずに報告する
  - 書く処理の入口を通す試験を先に書く: ファイルが無いプロジェクト、塊が一部だけ無いファイル、`{ }` の形で塊が書かれたファイル、書く先の途中にシンボリックリンクがあるプロジェクト
  - ファイルを最上位のキーごとの区切り(前置きと本体)に分け、画面が扱う 3 つの塊の本体だけを往復の読み書きで書き直し、無い塊は設計の決めた場所に差し込む。ファイルが無いときは版の番号も書く
  - 書く先がプロジェクトの内側で、途中にシンボリックリンクが無いことを確かめ、一時ファイルに書いて置き換える
  - 終わったとき: 上の 3 つの場合で、保存のあとに `quality-gate` の読む処理が 9 つの値を問題なしで返し、ほかの中身(`rules`・`targets`・知らないキー)が読んだ値として元と同じである。シンボリックリンクの先には書かない
  - _Boundary: app/plugins/kiro/backend/kiro_spec/quality/writer.py, app/plugins/kiro/backend/tests/test_kiro_quality_writer.py_
  - _Requirements: 2.1, 2.2, 2.3_
  - _Reviewed: 

- [x] 1.2 手書きの部分を、文字として 1 文字も変えずに残す
  - 試験を先に書く: コメント・流れの書き方・引用符・字下げの幅が違う塊を持つファイル、塊のすぐ後ろ(`targets` のすぐ上)にコメントと空行があるファイル、改行が CRLF のファイル、末尾に改行の無いファイル、空のファイル、コメントだけのファイル、値が空の塊
  - 塊の後ろの空行と行頭のコメントを次の区切りの前置きとして扱い、書き直した本体の改行を元のファイルに合わせ、つなぐ先に改行が無ければ補う。中身の無いファイルは、あった文字を残し、版の番号も書く
  - 性質の試験(Hypothesis)を書く: 手書きの部分と 9 つの値をいろいろに作り、保存のあとに「9 つの値は渡した値、ほかの中身は元のまま」が成り立つ
  - 終わったとき: 上のどのファイルでも、3 つの塊の本体のほかが文字として保存の前と同じで、塊の中の行末のコメントと 9 つのほかのキーが残り、改行の種類が変わらない
  - _Boundary: app/plugins/kiro/backend/kiro_spec/quality/writer.py, app/plugins/kiro/backend/tests/test_kiro_quality_writer.py_
  - _Requirements: 2.3, 2.4_
  - _Reviewed: 

- [x] 1.3 書き方が壊れたファイルへの保存を断る
  - 試験を先に書く: YAML として読めないファイル、最上位が対応表でないファイル、塊が対応表でも空でもないファイル(`coverage: 3`)
  - 壊れたファイルは、利用者に見せる日本語の理由を付けて断る。書く直前に、できた文字列を読み直して「元の中身の 9 つの値を差し替えた物」と等しいことを確かめ、合わなければ同じに断る
  - 9 つの値がおかしいだけのファイル(`threshold: 150`)と、`rules`・`targets` の中がおかしいだけのファイルには保存できることも試験する
  - YAML の読み書きのモジュールの頭の説明(ruamel.yaml を import する場所の決まり)を、QA の記録に限る書き方に直す
  - 終わったとき: 壊れたファイルへの保存は断られ、ファイルは 1 バイトも変わらない。値がおかしいだけのファイルは、保存で直る
  - _Boundary: app/plugins/kiro/backend/kiro_spec/quality/writer.py, app/plugins/kiro/backend/tests/test_kiro_quality_writer.py, app/plugins/kiro/backend/kiro_spec/qa_yaml.py_
  - _Requirements: 2.4_
  - _Reviewed: 

- [x] 2. 読み書きの API
- [x] 2.1 今の設定を読む API を足す
  - API を通す試験を先に書く: ファイルが無い、一部だけ書いてある、手で書き換えたあと、おかしな値がある、`targets` の中がおかしい、書き方が壊れている、空のファイル、実装のスキルが無いプロジェクト
  - 9 つの項目を、いま効いている値・出どころ(ファイルか既定)・既定の値で返す。実装のスキルがあるかも返す。応答はキャッシュさせず、無いプロジェクトは 404(試験に入れる)
  - ファイルの誤りを、項目のキーか「ファイルの全体」を添えて返す。項目ごとの誤りは、ファイルに書かれた値を 1 つずつ `quality-gate` の検査に通して作り、同じ文を二重に返さない
  - 終わったとき: 上の試験が通る。ファイルが無いプロジェクトでは 9 つの既定の値(カバレッジは差分・全体、ミューテーションテストはなし・差分、90、10・50・5・5)が返り、おかしな値の項目には、その項目のキーの付いた誤りが返る。どの場合も例外にならない
  - _Boundary: app/plugins/kiro/backend/routes.py, app/plugins/kiro/backend/tests/test_kiro_quality_settings_api.py_
  - _Requirements: 1.1, 1.2, 1.4, 1.5, 1.6, 2.5, 3.1_

- [x] 2.2 設定を保存する API を足す
  - API を通す試験を先に書く: 保存のあとにファイルと応答と次の読み出しが同じ値になる、`quality-gate` の読む処理が同じ値を返す、範囲の外の値(基準 150、上限 0、知らない範囲)、形の誤り(小数、真偽、空、キーの不足、余分なキー)、書き方が壊れたファイル、空のファイル(保存が通る)、実装のスキルが無いプロジェクト、無いプロジェクト(404)、書けないとき。応答がキャッシュされないことも見る
  - 本体の形を確かめ、9 つの値を `quality-gate` の検査に通し、誤りがあれば保存せずに理由の文を返す。誤りの `detail` は 1 つの文字列にする
  - 書く処理を呼び、断られたとき・書けなかったときを、設計の決めた応答(409・500)に写す。保存できたら、書いたあとに読み直した物を返す
  - 終わったとき: 上の試験が通る。断られたどの場合も、ファイルが変わらない。おかしな値のあるファイルへの保存は通り、誤りが消える
  - _Boundary: app/plugins/kiro/backend/routes.py, app/plugins/kiro/backend/tests/test_kiro_quality_settings_api.py_
  - _Requirements: 1.1, 2.1, 2.2, 2.4, 2.6, 2.7, 3.1_

- [x] 3. 設定の画面の「品質の基準」の欄
- [x] 3.1 (P) 9 つの項目を表示して選べる部品を作る
  - API の型と呼び出しを足す(設計の API の約束のとおり)
  - 部品の試験を先に書く: 4 つの範囲と 5 つの数値が応答の値で出る、範囲の選択肢が「全体」「差分」「なし」の 3 つ、応答の既定の値の選択肢に「(既定)」が付く(ファイルに別の値が書かれているときも)、項目の誤りがその項目の所に出る、ファイルの全体の誤りが欄の頭に出る、実装のスキルが無いときは何も描かない
  - 見出し・説明・項目の名前は、設計の「画面の文言」の表のとおりにする。範囲は選択の欄、数値は数字のキーボードが出る入力欄にする。どれが既定かは応答の既定の値から取り、画面に既定の値や範囲を持たない。数値の欄の横には既定の値を出す
  - 終わったとき: 上の試験が通り、値を選び直すと画面の値が変わる(保存は次のタスク)
  - _Boundary: app/plugins/kiro/frontend/api.ts, app/plugins/kiro/frontend/components/quality-settings.tsx, app/plugins/kiro/frontend/components/quality-settings.test.tsx_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 3.1, 4.2_
  - _Reviewed: 33b16f55_

- [x] 3.2 保存と、その結果の表示を足す
  - 試験を先に書く: 値を変えて保存すると 9 つの値が送られ「保存しました」が出る、保存が失敗すると理由の文が出て選んだ値が残る、数値の欄が空か整数でないと送らずに理由が出る、サーバーが断った理由(基準 150 など)がそのまま出て入れた値が残る
  - 保存のあとは、応答の値(書いたあとのファイルの値)で画面を更新する。値を選び直したら「保存しました」を消す
  - 終わったとき: 上の試験が通る
  - _Boundary: app/plugins/kiro/frontend/components/quality-settings.tsx, app/plugins/kiro/frontend/components/quality-settings.test.tsx_
  - _Requirements: 2.1, 2.6, 2.7_
  - _Reviewed: 33b16f55_

- [x] 3.3 欄を、プロジェクトの設定の画面につなぐ
  - スロットの試験を先に書く: 開くと今の値を読んで部品に渡す、プロジェクトが変わると読み直す、読めなかったときは何も出さない
  - プラグインの宣言に、設定の画面の欄を「実装の進め方」のすぐ後ろに足し、プラグインの画面のコードの欄の一覧に登録する
  - 終わったとき: 上の試験が通り、プラグインの宣言と登録の整合を見る今ある試験が通る。設定の画面で「実装の進め方」の下に「品質の基準」が出る
  - _Boundary: app/plugins/kiro/frontend/slots/quality-section.tsx, app/plugins/kiro/frontend/slots/quality-section.test.tsx, app/plugins/kiro/frontend/index.tsx, app/plugins/kiro/plugin.json_
  - _Requirements: 1.1, 2.5_
  - _Reviewed: 33b16f55_

- [x] 4. 全体の確かめ
- [x] 4.1 全体の回帰と、プラグインの説明の書き足し
  - バックエンドの試験と lint、フロントエンドの試験・ビルド・lint を全部走らせ、落ちた物を直す
  - プラグインの説明に、設定の画面の「品質の基準」の欄と、読み書きの API を書き足す
  - 終わったとき: どの検査も通る。「実装の進め方」の欄の今ある試験が、変えずに通る
  - _Boundary: app/plugins/kiro/README.md_
  - _Requirements: 1.1, 2.1_
  - _Reviewed: 

- [x] 4.2 実物での確かめ(スマホの幅)
  - このワークツリーで本物のサーバーとビルドした画面を立て、画面なしのブラウザ(390x844)でプロジェクトの設定の画面を開き、「品質の基準」が横にはみ出さずに出て、値を変えて保存でき、ファイルに書かれていることを確かめる
  - 文言を画面で読み、不自然な所があれば言葉だけを直す(項目と値は変えない)
  - 保存したあとに、そのプロジェクトのフォルダで品質の確かめのコマンドを走らせ、結果が保存した値で判定していることを確かめる
  - 終わったとき: 画面の写しと、コマンドの結果が、実装の記録に残っている
  - _Boundary: app/plugins/kiro/frontend/components/quality-settings.tsx, app/plugins/kiro/frontend/components/quality-settings.test.tsx_
  - _Depends: 2.2, 3.3_
  - _Requirements: 1.1, 2.1, 2.2, 4.1, 4.2_
  - _Reviewed: 

## Implementation Notes
- 4.2(2026-12-18、手元の実物): 一時の作業場のプロジェクト(`pkg/calc.py` に関数を足したコミット、カバレッジ 1/4 行)で、本物のサーバー(uvicorn、`CLAUDE_CONFIG_DIR` は一時フォルダ)とビルドした画面を立て、画面なしの Chromium(Pixel 7 の UA、390x844)で設定の画面を開いた。欄は「実装の進め方」と「Lean による証明」の間に出て、文書の横幅 390 = 表示域 390、欄の中に横にはみ出す要素なし、コンソールの誤りなし。合格の基準を 20 にして保存すると「保存しました」が出て、ファイルは `version` の後ろに 3 つの塊が入り、手書きのコメント・空行・`targets` は文字のまま残った。画面の写しは `evidence/4.2-mobile-before.png`・`evidence/4.2-mobile-after.png`。文言は画面で読んで直す所はなかった
- 4.2 の `kiro-quality check --phase task --base <足す前のコミット>`: 保存の前は基準 90 で `reasons: [coverage_below, mutation_tool_missing]`(coverage は threshold 90、1/4 行)。保存のあとは `reasons: [mutation_tool_missing]`、coverage の threshold 20、要約に「基準を緩めた変更: coverage.threshold 90 → 20」。保存した値で判定している(mutation_tool_missing は、確かめ用のプロジェクトにミューテーションテストの設定を書かなかったため)
