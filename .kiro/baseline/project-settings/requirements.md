# project-settings の要件

<!-- kiro-baseline: この文書は kiro-baseline が書きます。手で直さず、スペックの要件で変えてください。 -->

## R-1: 設定の画面
_From: baseline-source-sync 要件 13_
**Objective:** As a Web チャットを使う利用者, I want 進め方の設定を、Web チャットの画面で見て変えたい, so that ファイルを開いたりエージェントに頼んだりせずに、いつもの進め方を切り替えられる

#### Acceptance Criteria
1. When 利用者が、kiro のプラグインが有効なプロジェクトの設定の画面を開いたとき, the 設定の画面 shall いま効いている「だれが実装するか」と「いつレビューするか」の値を表示する (brief)
2. The 設定の画面 shall それぞれの項目で選べる値を、何が起きるかが分かる日本語の説明と一緒に並べ、既定の値がどれかを示す (brief)
3. If 進め方の設定が無いか、ある項目が書かれていないとき, the 設定の画面 shall その項目を既定の値として表示する (brief)
4. When 利用者が値を選んで保存したとき, the 設定の画面 shall 進め方の設定を、選んだ値に書き換える (brief)
5. When 保存が終わったとき, the 設定の画面 shall 保存できたことを利用者に示す (brief)
6. When 利用者が設定の画面で保存したあとに実装のスキルを呼んだとき, the 実装のスキル shall 保存された値で進める (brief)
7. If 保存に失敗したとき, the 設定の画面 shall 失敗したことと理由を表示し、利用者が選んだ値を画面に残す (brief)
8. If 進め方の設定が読めないか、決まっていない値が書かれているとき, the 設定の画面 shall そのことを表示し、その項目を既定の値として表示して、保存し直せるようにする (brief)
9. When 利用者が進め方の設定を保存する, the Web チャット shall 進め方の設定の 2 つの項目だけを、決まった値にだけ書き換え、それ以外の値を断る (brief)
10. While 開いているプロジェクトで kiro のプラグインが無効である間, the 設定の画面 shall 進め方の項目を表示しない (brief)
11. The 設定の画面 shall コミットや push などの git の操作をしない (brief)
12. While 画面の幅がスマホ相当(390x844)の間, the 設定の画面 shall 進め方の項目を、横にはみ出さずに表示し、選んで保存できるようにする (brief)
13. If 設定の画面が開かれたあとに、進め方の設定がファイルの側で書き換えられていたとき, the 設定の画面 shall 読み込み直したときに、ファイルの今の値を表示する (brief)

## R-2: 本体の画面への差し込み
_From: kiro-plugin 要件 3_
**Objective:** As a 利用者, I want 本体の画面の kiro の部品がプラグインから出ること, so that 本体が kiro を知らなくても、今と同じ所で kiro の部品を使える

#### Acceptance Criteria
3. While kiro のプラグインがプロジェクトで有効になっている, the Web チャット shall プロジェクトの設定の画面に、実装の流れの設定の欄を出す (brief)

## R-3: 進み具合の記録と表示
_From: baseline-source-sync 要件 60_
**Objective:** As a 利用者, I want 小さな変更のスペックが、画面と進み具合の表示で、設計とタスクの承認待ちに見えないようにしたい, so that どこまで進んだかを取り違えない

#### Acceptance Criteria
1. The 設定の画面 shall 「いつレビューするか」の「小さなタスク(1.1、1.2 など)が終わるごと」と「大きなタスク(1、2 など)が終わるごと」の説明に、小さな変更では実装のあとに変更の全体を 1 回レビューすることが分かる文言を添える (brief)

## R-4: 設定の画面で Lean を使うかを選ぶ
_From: baseline-source-sync 要件 61_
**Objective:** As a 利用者, I want Lean を使うかを、Web チャットのプロジェクトの設定の画面で選べること, so that ファイルを直さずに、スマホからも変えられる

#### Acceptance Criteria
1. The プロジェクトの設定の画面 shall Lean を使うかを選ぶ項目を、進め方の設定と同じ画面に出す (brief)
2. When 利用者が設定の画面で Lean を使うかを選んで「保存」を押したとき, the Web チャット shall 選んだ値を、kiro のスキルが読むプロジェクトの設定に書く (brief)
3. The kiro のスキル shall 設定の画面を使わずに、プロジェクトの設定のファイルを直して指定した値でも、同じように動く (brief)

## 変えたスペック

| 回数 | スペック | 足した | 書き換えた | 消した |
|---|---|---|---|---|
| 1 | skill-wording-fixes | R-1, R-2, R-3, R-4 | — | — |
| 2 | baseline-source-sync | — | R-1, R-3, R-4 | — |
| 3 | kiro-plugin-repo-split | — | — | — |
