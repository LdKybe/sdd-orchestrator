# Requirements Document

## Project Description (Input)
スペックで開発を進めるプラグイン(kiro)は、この Web チャットのリポジトリの中にあり、Web チャットの一部として直し、直した内容を本番の Web チャットに反映している。利用者は、kiro を独立した物として別のリポジトリで管理し、Web チャットのリポジトリには残したくない。そこで、kiro の全部を新しいリポジトリ sdd-orchestrator に移す。利用者は、そこから Web チャットに kiro をインストールして、今と同じように使う。Web チャットのリポジトリには、kiro のプログラムを残さない。Lean など、kiro だけが使う物もコンテナイメージから外し、必要になったときに kiro がインストールする。インストールの機能は、先に作る `plugin-git-install` が受け持つ。詳しくは同じフォルダの `brief.md`、決定の記録は `qa/` にある。

## Introduction
kiro を、Web チャットのリポジトリ(agent-web-developer)から新しいリポジトリ sdd-orchestrator に移す。移したあとは、kiro を sdd-orchestrator で直し、Web チャットと Claude Code には、そこからインストールして使う。使い方と名前は今のまま変えない。kiro だけが使う Lean などは、コンテナイメージに入れるのをやめ、無ければ kiro がインストールする。

この書類での呼び方:
- **kiro のプログラム**: スキル、役割ごとのエージェント、フック、決まり、ひな形、コマンド(品質検査の `kiro-quality` を含む)、Lean の道具、画面、サーバー。加えて、ここまでに挙げた物のテスト、スキルの動きを試すための道具、Claude Code に kiro をインストールするときに使うプラグイン一覧のファイル。
- **今の仕様**: 機能ごとに、今の要件と設計をまとめた文書(`.kiro/baseline/` にある)。
- **過去のスペック**: 変更ごとに作った、要件・設計・タスクなどの書類(`.kiro/specs/` にある)。
- **組み込みの kiro**: 今の、Web チャットのコンテナイメージに入っている kiro。
- **インストールした kiro**: 利用者が sdd-orchestrator を指定して、Web チャットにインストールした kiro。

## Boundary Context
- **In scope**: kiro のプログラムの全部を sdd-orchestrator に移すこと / kiro の今の仕様を sdd-orchestrator に移すこと / Web チャットと Claude Code で、sdd-orchestrator からインストールした kiro を使えること / Web チャットのリポジトリから kiro のプログラムをなくすこと / kiro だけが使う物をコンテナイメージから外し、無ければ kiro がインストールすること / 切り替えの間も、スペックの承認と質問への回答を続けられること
- **Out of scope**: git リポジトリを指定してプラグインをインストールする機能(`plugin-git-install` で作る) / 名前を kiro から sdd に変えることと、書類のフォルダ(`.kiro`)の名前を変えること / 過去のスペックを移すこと / Web チャットが無くても単独で動く kiro の画面 / kiro の機能を増やしたり変えたりすること(無ければインストールする動きを除く) / 調べ物のプラグイン(imozuru)を移すこと
- **Adjacent expectations**: インストール、版の指定、およびインストールしたプラグインのスキル・エージェント・画面を Web チャットで使えるようにすることは、`plugin-git-install` が受け持つ。ロールとユニット、古い呼び名のスキルは、`role-unit-removal` が先に消す。このスペックは、それらが消えたあとの kiro を移す。リポジトリ sdd-orchestrator は利用者が用意し、PAT の対象に加える。

今の仕様は、次の表のとおりに、移す物と残す物に分ける。

| 機能 | sdd-orchestrator に移す | Web チャットのリポジトリに残す |
|---|---|---|
| `kiro-orchestration` | 全部 | なし |
| `spec-workflow` | 右の 2 つを除く全部 | R-34 と R-53(Web チャットのコードを検査するために必要な設定。下の「品質検査の分け方」) |
| `spec-viewer` | 全部 | なし |
| `project-settings` | 全部(どれも kiro の設定) | なし |
| `lean-model` | R-1〜R-7(Lean のインストール、Lean の道具、kiro の規則のモデル) | R-8(Web チャットのテストでのモデルのビルド) |

Web チャットの規則を書いた Lean のモデルは kiro のプログラムではないので、Web チャットのリポジトリに残す。その検査には、kiro がインストールした Lean を使う。

品質検査の分け方は、次のとおりとする。
- **sdd-orchestrator に移す**: 品質検査そのもの。検査を実行して合否を決めるコマンド(`kiro-quality`)、検査の決まり、設定のひな形、それらの今の仕様は、すべて kiro の物である。
- **Web チャットのリポジトリに残す**: Web チャットのコードを検査するために必要な設定だけ。`kiro-quality` が呼び出す一般のツール(pytest-cov、mutmut、StrykerJS など)を開発用の依存に加える指定と、検査の対象や基準を書いた設定ファイル(`.kiro/settings/quality.yaml`)である。これらは、kiro を使うプロジェクトがそれぞれ自分のリポジトリに置く。

kiro が動くために必要で、今はコンテナイメージに入っている物を、次のとおりに分ける。

**イメージから外し、無ければ kiro がインストールする物**(kiro だけが使う物)

| 物 | kiro が使う場面 | 大きさ |
|---|---|---|
| Lean | 規則のモデルの証明と検査、モデルと実装を比べるテスト | 約 3.1 GB(インストールは約 40 秒) |
| bubblewrap(隔離した環境でコマンドを実行するツール) | Lean の証明の検査 | 1 MB 未満 |
| YAML を読み書きする Python のパッケージ(ruamel.yaml と ruamel.yaml.clib) | 質問と回答の記録の読み書き | 約 3 MB |

**イメージに残す物**

| 物 | 残す理由 |
|---|---|
| Python、uv、git、Node.js | Web チャット本体の実行か、ほかのプロジェクトの開発にも使う |
| 画面を確認するためのブラウザ(Chromium)と Playwright | kiro だけの物ではない。どのプロジェクトでも、エージェントが画面を確認するときに使う |
| React など、画面の部品とパッケージ | Web チャット本体の画面が使う。kiro の画面はそれを借りている |
| 隔離した環境を作る権限の設定と、そのときに使う空のフォルダ(`/run/user`) | コンテナを起動する側でしか設定できず、kiro があとからインストールできない |

品質検査が呼び出すツール(pytest-cov、mutmut、StrykerJS、ruff、oxlint など)は、今もイメージに入っていない。これまでどおり、プロジェクトごとの開発用の依存としてインストールする。

## Requirements

### Requirement 1: kiro を sdd-orchestrator で管理する
_Baseline: kiro-orchestration new_
**Objective:** As a 利用者, I want kiro の全部が独立したリポジトリにあること, so that kiro を Web チャットと分けて管理できる

#### Acceptance Criteria
1. The sdd-orchestrator shall kiro のプログラムの全部を持つ。(brief、Q-01)
2. The sdd-orchestrator shall kiro の修正とテストの実行を、sdd-orchestrator の中でできるようにする。(brief)
3. The sdd-orchestrator shall kiro の名前、スキルの呼び名(`/kiro:…`)、書類のフォルダの名前(`.kiro`)を、移す前と同じにする。(Q-02)

### Requirement 2: 今の仕様を移す
_Baseline: spec-workflow new_
**Objective:** As a 利用者, I want kiro の今の仕様が kiro と同じリポジトリにあること, so that これからの kiro の変更を、今の仕様を読みながら進められる

#### Acceptance Criteria
1. The sdd-orchestrator shall kiro の機能ごとの今の仕様を持つ。(brief、Q-03)
2. The Web チャットのリポジトリ shall kiro の過去のスペックを、移さずに残す。(brief、Q-03)

### Requirement 3: インストールして使う
_Baseline: kiro-orchestration R-1_
**Objective:** As a 利用者, I want kiro を sdd-orchestrator からインストールして使えること, so that Web チャットでも Claude Code でも、同じ進め方を使える

#### Acceptance Criteria
1. The kiro のプラグイン shall Web チャットでも Claude Code でも、Claude のプラグインとして使える。(brief、Q-04)
2. When 利用者が Web チャットで sdd-orchestrator を指定して kiro をインストールする, the kiro のプラグイン shall スキルとエージェントを、Web チャットの会話で、移す前と同じように使える状態にする。(brief、Q-04)
3. When 利用者が Claude Code で sdd-orchestrator から kiro を入れる, the kiro のプラグイン shall スキル・エージェントの定義・フックを Claude Code で使える状態にする。(brief)

### Requirement 4: インストールした kiro の画面
_Baseline: spec-viewer new_
**Objective:** As a 利用者, I want インストールした kiro の画面を Web チャットで開けること, so that スペックの承認と質問への回答を、今と同じ画面で続けられる

#### Acceptance Criteria
1. When 利用者が Web チャットで sdd-orchestrator を指定して kiro をインストールする, the kiro のプラグイン shall kiro の画面を、Web チャットで、移す前と同じように使える状態にする。(brief、Q-07)

### Requirement 5: Web チャットのリポジトリから kiro をなくす
_Baseline: plugins new_
**Objective:** As a 利用者, I want Web チャットのリポジトリに kiro のプログラムが残らないこと, so that kiro を直す場所が 1 か所になる

#### Acceptance Criteria
1. The Web チャットのリポジトリ shall kiro のプログラムを持たない。(brief)
2. The Web チャットのコンテナイメージ shall kiro と、「イメージから外し、無ければ kiro がインストールする物」の表にある物を含まない。(brief、Q-04)
3. The Web チャットのリポジトリでの開発 shall インストールした kiro のスキルで進められる。(brief)

### Requirement 6: 切り替え
_Baseline: plugins new_
**Objective:** As a 利用者, I want 切り替えの間も、スペックを使った開発を止めずに済むこと, so that kiro を移している間も、ほかの開発を続けられる

#### Acceptance Criteria
1. While kiro を移している間, the Web チャット shall スペックの承認と質問への回答ができる状態を保つ。(brief)
2. The 切り替えの作業 shall 本番の Web チャットで、インストールした kiro を使えることを確かめてから、組み込みの kiro を Web チャットのリポジトリから外す。(brief、Q-06)

### Requirement 7: 必要な物を、無ければインストールする
_Baseline: lean-model R-1_
**Objective:** As a 利用者, I want kiro だけが使う物を、必要になったときに kiro がインストールすること, so that kiro を使わない環境に、大きな物を入れたままにせずに済む

#### Acceptance Criteria
1. When kiro が「イメージから外し、無ければ kiro がインストールする物」の表にある物を必要とし、それが無い, the kiro のプラグイン shall それを自動でインストールしてから処理を続ける。(brief)

## Baseline Removals
- lean-model R-2: sdd-orchestrator の今の仕様に移す
- lean-model R-3: sdd-orchestrator の今の仕様に移す
- lean-model R-4: sdd-orchestrator の今の仕様に移す
- lean-model R-5: sdd-orchestrator の今の仕様に移す
- lean-model R-6: sdd-orchestrator の今の仕様に移す
- lean-model R-7: sdd-orchestrator の今の仕様に移す
