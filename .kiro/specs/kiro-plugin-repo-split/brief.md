# Brief: kiro-plugin-repo-split

## Problem

スペックで開発を進めるプラグイン(kiro)は、この Web チャットのリポジトリの中にあり、Web チャットの一部として直し、直した内容を本番の Web チャットに反映している。利用者は、kiro を独立した物として別のリポジトリで管理し、Web チャットのリポジトリには残したくない。

## Current State

- kiro は `app/plugins/kiro/` にあり、スキル・役割ごとのエージェント・フック・決まり・ひな形・コマンド・Lean の道具・画面・サーバーを持つ。ファイルは約 340 個ある。
- kiro の画面とサーバーは、Web チャット本体の部品とモジュールを直接使う。kiro のテストも、本体のテスト用の共通コードを使う。
- 本体のコードには、kiro の名前を指定して読み込む箇所は無いが、本体のテストの一部と、品質検査の設定が kiro のフォルダを指している。
- kiro に関わる物は、`app/plugins/kiro/` の外にもある。規則の Lean のモデル、スキルを試す道具(`.kiro/trials/`)、Claude Code に kiro をインストールするときに使うプラグイン一覧(`.claude-plugin/marketplace.json`)、README や steering の説明などである。
- 最近の kiro のコミットのうち約 17% は、本体のコードも同時に変えていた。

## Desired Outcome

- kiro の全部が、新しいリポジトリ sdd-orchestrator にあり、そこで直し、試験できる。
- 利用者は、Web チャットに sdd-orchestrator を指定して kiro をインストールし、スキル・エージェント・画面を今と同じように使える。
- Claude Code でも、sdd-orchestrator から kiro を入れられる。
- Web チャットのリポジトリに、kiro のプログラムが残っていない。

## Approach

`plugin-git-install` が作るインストールの機能で、kiro を外のリポジトリから取り込む(Q-04、Q-06)。先に sdd-orchestrator に kiro を置き、本番でインストールして使えることを確かめてから、Web チャットのリポジトリから外す。

## Scope
- **In**:
  - kiro のプラグインの全部を、新しいリポジトリ sdd-orchestrator に移すこと(依頼、Q-01)
  - kiro の機能ごとの今の仕様を、sdd-orchestrator に移すこと(Q-03)
  - Web チャットで、sdd-orchestrator からインストールした kiro を使うこと(Q-04)
  - インストールした kiro の画面を、Web チャットで開けること(Q-07)
  - Web チャットのリポジトリに、kiro のプログラムを残さないこと(依頼)
- **Out**:
  - git リポジトリを指定してインストールする機能(Q-06。`plugin-git-install`)
  - 名前を kiro から sdd に変えること。書類のフォルダ(.kiro)の名前も変えない(Q-02)
  - 過去のスペックの書類を移すこと。Web チャットのリポジトリに残す(Q-03)
  - Web チャットが無くても単独で動く画面。後で sdd-orchestrator に作る(Q-01)

## 要件の承認のあとに届いた指示(2026-12-23)
コンテナイメージに Lean が残ることを伝えたところ、利用者から次の指示が届いた(原文のまま)。
- 「うーん、kiro切離すん、だからlean入れっぱなしは不味いのでは？」
- 「そもそも無ければインストールさせる動きにしましょう。」
- 「他のモジュールも同様の対応が必要」

この指示により、次の 2 つを範囲に加える。
- kiro だけが使う物(Lean など)を、コンテナイメージに入れない。
- kiro が、必要になったときに、無ければインストールする。

## Boundary Candidates
- 新しいリポジトリの形: フォルダの構成、試験、版の上げ方、Claude Code に kiro をインストールするときに使うプラグイン一覧
- 移す書類: kiro の機能ごとの今の仕様と、それに要る steering
- Web チャットの側の片づけ: プラグイン、試験、設定、説明の文書
- 本番での切り替えの順番と、戻し方

## Out of Boundary
- kiro の機能を増やしたり変えたりすること(上の指示で加えた、無ければインストールする動きを除く)
- 調べ物のプラグイン(imozuru)の移動

## Upstream / Downstream
- **Upstream**: `plugin-git-install`(インストールの機能と、プラグインのリポジトリの形)、`role-unit-removal`(実装はこれが main に入ってから)
- **Downstream**: sdd-standalone-screens(Web チャットが無くても単独で動く画面)、名前を sdd に変える仕事

## Existing Spec Touchpoints
- **Adjacent**: `kiro-plugin`・`kiro-orchestration`・`spec-side-menu`(kiro の今の形)、`backend-file-fake`(本体と kiro が共通で使うテスト用のコード)、`quality-gate`(kiro のフォルダを指す設定)

## Baseline
- **Changes**: 次の機能の今の仕様を sdd-orchestrator に移す。どれも `.kiro/baseline/<機能>/` に文書がある。正確な一覧と、Web チャットに残す要件との分け方は、要件で決める。
  - `kiro-orchestration`
  - `spec-workflow`
  - `spec-viewer`
  - `project-settings`(kiro の設定の部分)
  - `lean-model`(Lean の道具の部分)
- **New features**: なし

## Constraints
- 移す途中でも、Web チャットでスペックの承認と質問への回答ができる状態を保つ。
- 会話のエージェントは、別のプロジェクトのファイルを読み書きできない。2 つのリポジトリにまたがる作業の進め方を、設計で決める。
- リポジトリ sdd-orchestrator は利用者が用意し、PAT の対象に加える。2026-12-23 の時点では、まだ見つからない。
- Web チャットのリポジトリの開発でも、kiro のスキルを使い続ける。外したあとは、インストールした kiro を使う。

## Change Size
- **Size**: large
- **Reason**: Web チャットに kiro を組み込む方法が変わり、本番に反映する仕組みに関わる。kiro が使う Web チャットの部品とモジュールについて、2 つのリポジトリの間で使い方の取り決めが必要になる。

## Lean
- **Target**: no
- **Reason**: 置き場所を移すだけで、式で書ける規則を加えたり変えたりしない。kiro の今のモデルは、中身を変えずに移す。

## QA
- Interview record: `.kiro/specs/kiro-plugin-repo-split/qa/`
