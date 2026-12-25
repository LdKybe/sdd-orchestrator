# kiro-orchestration の要件

<!-- kiro-baseline: この文書は kiro-baseline が書きます。手で直さず、スペックの要件で変えてください。 -->

## R-1: インストールして使う
_From: kiro-plugin-repo-split 要件 3_
**Objective:** As a 利用者, I want kiro を sdd-orchestrator からインストールして使えること, so that Web チャットでも Claude Code でも、同じ進め方を使える

#### Acceptance Criteria
1. The kiro のプラグイン shall Web チャットでも Claude Code でも、Claude のプラグインとして使える。(brief、Q-04)
2. When 利用者が Web チャットで sdd-orchestrator を指定して kiro をインストールする, the kiro のプラグイン shall スキルとエージェントを、Web チャットの会話で、移す前と同じように使える状態にする。(brief、Q-04)
3. When 利用者が Claude Code で sdd-orchestrator から kiro を入れる, the kiro のプラグイン shall スキル・エージェントの定義・フックを Claude Code で使える状態にする。(brief)
4. The kiro のプラグイン shall スキルを、`kiro:<名前>` の呼び名だけで呼べるようにする。(Q-08)
5. When Web チャットのアプリが起動する, the kiro のプラグイン shall kiro が有効なプロジェクトで、前の版が入れたという記録が残っている写し(スキルなど)のうち、利用者が変えていない物を消す。(Q-08)

## R-2: 統括のスキルと統括者
_From: baseline-source-sync 要件 10_
**Objective:** As a 利用者, I want 統括のスキルを呼んだ会話が進行だけを受け持つこと, so that 1 つの会話を窓口にして仕事を任せられる

#### Acceptance Criteria
1. When 利用者が統括のスキルを呼ぶ, the kiro のプラグイン shall その会話を統括者として動かす (brief)
2. The 統括者 shall 進行だけを受け持ち、スペックの中身に関わらない (brief)
3. When 統括者の会話がファイルを編集しようとする, the kiro のプラグイン shall 統括のスキルのフックでその編集を断る (brief)
4. When 利用者が仕事を頼む, the 統括者 shall ふだんスペック管理者を呼び出して頼む (brief)
5. The 統括者 shall スペック管理者・設計者・実装者・最終検証者・差分取込みだけを呼び出せる (brief)
6. When 頼まれた仕事が終わる, the 統括者 shall 最終の報告を利用者に伝える (brief)
7. The 統括者 shall 要件の承認も QA の回答も、利用者とほかのエージェントの間で受け渡さない (brief)

## R-3: スペック管理者
_From: kiro-orchestration 要件 3_
**Objective:** As a 利用者, I want スペック 1 つの進行をスペック管理者が束ねること, so that 統括者がスペックの中身に関わらずに済む

#### Acceptance Criteria
1. When 統括者がスペック管理者を呼び出す, the スペック管理者 shall スペック 1 つを受け持つ。(brief、Q-04)
2. The スペック管理者 shall 設計者・実装者・最終検証者を呼び出せる。(brief)
3. The スペック管理者 shall QA の記録を書ける。(brief)
4. When 仕事が複数のスペックに分かれる, the スペック管理者 shall 統括者に上げる。(brief)
5. When スペック管理者が複数のスペックに分かれると上げる, the 統括者 shall スペックごとにスペック管理者を割り振る。(brief)

## R-4: 設計者
_From: kiro-orchestration 要件 4_
**Objective:** As a 利用者, I want 設計者がスペックの設計と質問を受け持つこと, so that 設計の判断が 1 つの役に集まる

#### Acceptance Criteria
1. The 設計者 shall スペックの設計をする。(brief)
2. The 設計者 shall QA の記録を書ける。(brief)
3. The 設計者 shall 上げる先をスペック管理者にする。(brief)
4. The 設計者 shall チェックなどにサブエージェントを使える。(brief)

## R-5: 実装者
_From: kiro-orchestration 要件 5_
**Objective:** As a 利用者, I want 実装者が実装だけを受け持つこと, so that 利用者への質問が実装の途中で勝手に増えない

#### Acceptance Criteria
1. The 実装者 shall 実装だけをする。(brief)
2. When 利用者の判断が要る質問が出る, the 実装者 shall QA の記録を自分で書かず、スペック管理者に上げる。(brief)
3. The 実装者 shall 上げる先をスペック管理者にする。(brief)
4. The 実装者 shall チェックなどにサブエージェントを使える。(brief)

## R-6: 最終検証者
_From: kiro-orchestration 要件 6_
**Objective:** As a 利用者, I want 最終の検証を実装者と別の役が行うこと, so that 実装した本人でない目で仕上がりが確かめられる

#### Acceptance Criteria
1. The 最終検証者 shall 最終の検証をする。(brief)
2. The 最終検証者 shall 上げる先をスペック管理者にする。(brief)
3. The 最終検証者 shall チェックなどにサブエージェントを使える。(brief)

## R-7: 差分取込み
_From: kiro-orchestration 要件 7_
**Objective:** As a 利用者, I want 済んだスペックがドキュメント(現行仕様)に取り込まれること, so that 今の仕様を 1 か所で読める

#### Acceptance Criteria
1. When 統括者が差分取込みを呼び出す, the 差分取込み shall スペックをドキュメント(現行仕様)に取り込む。(brief)
2. When 取り込みが済む, the 差分取込み shall そのスペックをアーカイブ済みにする。(brief)

## R-8: エージェントの定義と道具の制限
_From: baseline-source-sync 要件 11_
**Objective:** As a 利用者, I want エージェントの役割ごとに使える道具が決まっていること, so that 各エージェントが自分の受け持ちの外のことをしない

#### Acceptance Criteria
1. The kiro のプラグイン shall スペック管理者・設計者・実装者・最終検証者・差分取込みのそれぞれに、エージェントの定義を用意する (brief)
2. The kiro のプラグイン shall エージェントごとに、使える道具を制限する (brief)
3. The kiro のプラグイン shall エージェントに kiro のスキルを使わせる (brief)
4. If 実装者が、ファイルを書き換える道具(Write や Edit)で Lean のモデルを書き換えようとする, then the kiro のプラグイン shall それを断り、理由を返す (brief)

## R-9: エージェントの起動
_From: restore-subsession-nesting 要件 9_
**Objective:** As a 利用者, I want 役のエージェントがサブセッションで動き、チェックにはサブエージェントが使われること, so that 使い慣れた形で仕事の進み具合を追える

#### Acceptance Criteria
1. Where Claude デスクトップの Claude Code(「Code」の画面)か Web チャットで動く, the kiro のプラグイン shall 役のエージェントをサブセッション(Web チャットでは子の会話)で起動する。(brief)
2. Where サブセッションを使えない CLI 版で動く, the kiro のプラグイン shall 役のエージェントをサブエージェントで起動する。(brief)
3. When 役のエージェントがチェックなどの補助を呼び出す, the kiro のプラグイン shall それをサブエージェントで起動する。(brief)

## R-10: Web チャットから統括を始める
_From: baseline-source-sync 要件 12_
**Objective:** As a 利用者, I want Web チャットで会話を始めるときに、統括を始めることも選べること, so that 1 つの会話を窓口にして仕事を任せられる

#### Acceptance Criteria
1. The Web チャット shall どの会話も、ロールを選ばずに始められるようにする (brief)
2. When 利用者が会話を始める, the Web チャット shall 統括を始めることを選べるメニューを出す (brief)
3. When 利用者がそのメニューで統括を選んで会話を始める, the Web チャット shall その会話を統括者として始める (brief)
4. When 利用者がそのメニューで統括を選ぶ, the Web チャット shall 作業用フォルダで始めることを、初めから選んでおく (brief)

## R-11: 指示なしに消えたスキルと設定
_From: restore-subsession-nesting 要件 10_
**Objective:** As a 利用者, I want 前からあったスキルと設定が新しい呼び名でも使えること, so that プラグインに移ったことで、できることが減らない

#### Acceptance Criteria
1. The kiro のプラグイン shall 複数のスペックの書類をまとめて書くスキルを、新しい呼び名で使えるようにする。(brief)
2. The 実装のスキル shall 実装の担当を、「本体」(スキルを実行しているエージェント自身)と「実装役」(サブエージェント)から選べるようにし、指定が無ければ「本体」にする。(brief)
3. The 設定の画面 shall 「だれが実装するか」の今の値を表示し、利用者が変えて保存できるようにする。(brief)

## R-12: kiro を sdd-orchestrator で管理する
_From: kiro-plugin-repo-split 要件 1_
**Objective:** As a 利用者, I want kiro の全部が独立したリポジトリにあること, so that kiro を Web チャットと分けて管理できる

#### Acceptance Criteria
1. The sdd-orchestrator shall kiro のプログラムの全部を持つ。(brief、Q-01)
2. The sdd-orchestrator shall kiro の修正とテストの実行を、sdd-orchestrator の中でできるようにする。(brief)
3. The sdd-orchestrator shall kiro の名前、スキルの呼び名(`/kiro:…`)、書類のフォルダの名前(`.kiro`)を、移す前と同じにする。(Q-02)

## 変えたスペック

| 回数 | スペック | 足した | 書き換えた | 消した |
|---|---|---|---|---|
| 1 | kiro-orchestration | R-1, R-2, R-3, R-4, R-5, R-6, R-7, R-8, R-9, R-10 | — | — |
| 2 | restore-subsession-nesting | R-11 | R-9 | — |
| 3 | baseline-source-sync | — | R-1, R-2, R-8, R-10 | — |
| 4 | kiro-plugin-repo-split | R-12 | R-1 | — |
| 5 | kiro-plugin-repo-split | — | — | — |
