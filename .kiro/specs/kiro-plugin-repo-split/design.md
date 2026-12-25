# Design Document: kiro-plugin-repo-split

## Overview

**Purpose**: kiro を、Web チャットのリポジトリ(agent-web-developer)から sdd-orchestrator に移し、kiro を直してテストする場所を 1 か所にする。
**Users**: kiro を Web チャットと Claude Code で使い、kiro を直す利用者。
**Impact**: Web チャットのコンテナイメージから、kiro と、kiro だけが使う物(Lean、bubblewrap、YAML の Python パッケージ)がなくなる。利用者がインストールした kiro を使い、kiro だけが使う物は、必要になったときに kiro がインストールする。使い方、名前、保存されているデータは変わらない。

この書類では、Web チャットのリポジトリを **web**、sdd-orchestrator を **sdd** と略す。「組み込みの kiro」「インストールした kiro」などの呼び方は、要件の文書と同じである。

### Goals
- sdd だけで、kiro の修正とテストができる。
- 切り替えのどの時点でも、Web チャットで要件の承認と質問への回答ができ、問題があれば前の状態に戻せる。
- web に kiro のプログラムが残らない。コンテナイメージに、kiro だけが使う物が残らない。

### Non-Goals
- インストールの機能(`plugin-git-install`)
- 名前の変更、kiro の機能の追加や変更(無ければインストールする動きを除く)、過去のスペックの移動、単独で動く画面、imozuru の移動
- kiro のコマンドを、会話の外の端末から名前だけで呼べるようにすること
- push のたびにテストを自動で実行する仕組み(web にも無い)

## Boundary Commitments

### This Spec Owns
- sdd のフォルダの構成、開発の道具(`scripts/host`)、テストの設定、品質検査の設定、説明の文書
- kiro のプログラムの置き場所と、そこから web を参照している箇所の書き換え
- web のテスト用の共通コードのうち、web のリポジトリの外にあるプラグイン(以下、外のプラグイン)のテストが使う登録の関数
- web に残る Lean のモデルを、インストールした kiro の道具で検査する方法
- kiro だけが使う物(Lean、bubblewrap、YAML のパッケージ)のインストールと、コンテナイメージからの削除
- kiro の今の仕様の分割と移動
- 本番での切り替えの順番と、戻し方

### Out of Boundary
- インストール・更新・前の版に戻す操作・アンインストールと、同じ名前のプラグインの優先順位(`plugin-git-install`)
- kiro のスキル・決まり・画面・サーバーの動き。場所を示す文、版の番号、無ければインストールする動きのほかは変えない
- Web チャット本体のモジュールの動き
- 隔離した環境を作る権限の設定(web の `infra/seccomp`。変えずに残す)

### Allowed Dependencies
- sdd → web: sdd は、固定したコミットの web を開発とテストのためだけに取得する。kiro のサーバーのコードは `app.*`、画面のコードは `@/components/*`(`plugin-` で始まる物を除く)・`@/lib/*`・`@/plugin-host/types` だけを使う(web の `app/plugins/README.md`)
- web → sdd: web のコードは、sdd のファイルを読み込まない。web の Lean のテストだけが、`PATH` にある `kiro-lean` コマンドを呼ぶ
- kiro → 外部のサイト: インストールのときだけ、GitHub(elan と Lean)、snapshot.debian.org(bubblewrap)、PyPI(YAML のパッケージ)から取得する
- kiro の中の依存の向きは今のまま: `kiro_spec`(本体を読み込まない)→ `backend/` 直下のモジュール → 本体の `app.*`
- テスト用の共通コード: kiro の `conftest.py` → web の `tests.conftest`。web の共通コードには、kiro の名前を書かない

### Revalidation Triggers
- web の `app/plugins/README.md` にある、プラグインが使ってよい部品やパッケージが変わるとき: sdd の `host.json` を新しいコミットに変え、テストを通す
- web のテスト用の共通コード(`tests.conftest`、`tests.lean_oracle`、`src/test/`)の形が変わるとき: 同上
- `OracleLib.lean` のやり取りの形、`kiro-lean init` が置くファイルが変わるとき: web の Lean のテストを通す
- `kiro-lean` コマンドの `init`・`run` の呼び方が変わるとき: web のテスト用のコードを直す
- インストールの記録の形、または優先順位の規則が変わるとき: 切り替えの手順を見直す

## Architecture

### Existing Architecture Analysis
- kiro は `app/plugins/kiro/` に 1 つのフォルダでまとまっていて、web の本体のコードは kiro の名前を使って読み込まない。
- 逆向きのつながりは、web のテスト用の共通コード(`tests/conftest.py`)が `kiro_spec.files` を読み込む 1 か所と、それを使うテスト、kiro の片づけの処理(`retire`)を呼ぶテスト(`test_plugin_install_retire.py`)だけである。
- kiro のテストは、web のテスト用の共通コード(一時的な作業場、メモリ上のファイル、偽の SDK)の上で走る。
- Lean の道具は web の `lean/` が原本で、kiro の `lean-tools/` に写しがある。

### Architecture Pattern & Boundary Map

```mermaid
graph LR
    subgraph sdd
        Plugin[plugins kiro]
        Host[scripts host]
        Models[kiro lean models]
        Baseline[kiro baselines]
    end
    subgraph web
        App[web chat app]
        Base[test base]
        WebModels[web lean models]
    end
    Host -->|fetch pinned commit| web
    Plugin -->|tests run on| Base
    Plugin -->|install by user| Installed[installed kiro]
    Installed --> App
    Installed -->|kiro lean init| WebModels
    Plugin -->|marketplace| ClaudeCode[Claude Code]
```

- sdd の開発では、固定したコミットの web を `.host/` に取得し、その `app/plugins/kiro` を sdd の `plugins/kiro` へのリンクにする。今のテストを、ほとんどそのまま走らせられる(試して確かめた。`research.md`)。
- 本番では、sdd の `plugins/kiro` だけが Web チャットに入る。`.host/`、モデル、書類は入らない。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Frontend | web の `package-lock.json` と同じ | kiro の画面のテストとビルド | sdd 独自の依存パッケージは無い |
| Backend | web の `uv.lock` と同じ(Python 3.12) | kiro のサーバーのテスト | 同上 |
| 開発の道具 | Python の標準ライブラリ、git | `scripts/host` | 新しいパッケージは無い |
| Lean | 各リポジトリの `lean/lean-toolchain` の版 | モデルの検査 | 無ければ kiro がインストールする |
| 隔離 | bubblewrap 0.8.0(Debian 12 のパッケージ) | 証明の検査 | 同上 |
| YAML | ruamel.yaml 0.19.1、ruamel.yaml.clib 0.2.15(今と同じ版) | 質問と回答の記録 | 同上 |

## Design Decisions

### 2 つのリポジトリの間は、web のコミットを固定してつなぐ(変更の大きさを large とした理由になった判断)
- **Decision**: sdd の `host.json` に、web のリポジトリの名前とコミットの SHA を書く。sdd の開発とテストは、そのコミットの web の上で走らせる。web の側の取り決めは、`app/plugins/README.md` にある「プラグインが使ってよい物」とする。
- **Why**: kiro のサーバーと画面は、本体のモジュールを約 20 個使う。本物の本体と一緒に走らせれば、使い方の食い違いがテストで見つかる(1.2)。コミットを固定すれば、web の変更で sdd のテストが突然落ちることがない。
- **Not chosen**: 本体の代わりをするテスト用のコードを sdd に置く方法(本体が変わっても気づけず、多くのテストを書き直す)。本体の部品をパッケージとして配布する方法(配布の仕組みを新しく作ることになり、今の範囲を超える)。

### kiro を `plugins/kiro/` に置き、リポジトリの最上位には置かない
- **Decision**: sdd の `plugins/kiro/` に今のフォルダをそのまま置き、最上位の `.claude-plugin/marketplace.json` で `./plugins/kiro` を指す。プラグインの一覧の名前は `sdd-orchestrator`、プラグインの名前は `kiro` のままにする。
- **Why**: Web チャットのインストールも Claude Code も、このファイルから kiro を見つけられる(3.2、3.3)。最上位に置くと、モデルや書類までインストールされる。後で作る単独の画面を、隣に置ける。
- **Not chosen**: 最上位に `plugin.json` を置く方法。

### git の履歴は移さない
- **Decision**: sdd には、web の中身を変えずに写したコミットだけを置く `web-import` ブランチを作る。最初の取り込みと、2 回目の取り込み(下の「移すあいだは、kiro の変更を sdd だけで受け付ける」)を、それぞれ 1 つのコミットにし、写した web のコミットの SHA をコミットの文と README に書く。`main` は最初の取り込みのコミットから始め、sdd 向けの直しは `main` だけで行う。
- **Why**: これまでの変更の経緯は、web の履歴と過去のスペックで読める(2.2)。kiro のコミットの多くは web のほかのファイルと一緒に変わっていて、kiro の分だけを切り出すと、テストの通らない途中の状態が並ぶ。
- **Not chosen**: フォルダの履歴だけを切り出す方法。

### それぞれのリポジトリの作業は、そのプロジェクトの会話で行う
- **Decision**: sdd の作業は sdd のプロジェクトの会話で、web の作業は web のプロジェクトの会話で行う。sdd の会話は、web のファイルが要るときは `.host/` に取得した物を読む。2 つの会話の受け渡しは、`cutover.md` に結果とコミットの SHA を書いて main に push し、相手が GitHub から読む形で行う。利用者には中継を頼まない。
- **Why**: 会話のエージェントは、作業場にある別のプロジェクトのフォルダを読み書きできない。GitHub から取得した写しは、自分のプロジェクトの中にあるので使える。
- **スペックの書類**: 原本は web に置く。sdd の会話は、始めるときにこのスペックのフォルダを sdd の `.kiro/specs/` に写し、sdd の分のタスクに完了のチェックを付ける。web の会話は、GitHub の sdd の main から写しを読み、結果と SHA を原本の `cutover.md` に写して、原本のタスクにチェックを付ける。sdd の写しは、最後に消す(2.2)。
- **Not chosen**: web の会話から sdd に直接 push する方法。2 つの会話が同じリポジトリに書き込むと、食い違いが起きやすい。

### web のテスト用の共通コードに、外のプラグインが自分を登録する関数を置く
- **Decision**: `tests.conftest` に `use_plugin_files(module, *read_only)` を加える。プラグインの `conftest.py` が、ファイルを読み書きする自分のモジュールと、テストが読んでよい自分のフォルダを登録する。web の共通コードからは `kiro_spec` の読み込みを消す。
- **Why**: web に kiro の名前を残さず(5.1)、リンクした kiro のテストを通すために要る。登録しないと、ファイルをメモリ上で扱うテスト用のコードが、リンク先のフォルダの読み込みをエラーにする(試して確かめた)。
- **Not chosen**: テストのたびに kiro を `.host/` に写す方法。カバレッジの報告に写しのファイルの場所が記録され、品質検査で sdd のファイルと対応づけられない。

### Lean の道具は、リポジトリに入れず、使うときに `kiro-lean init` で置く
- **Decision**: 原本は sdd の `plugins/kiro/lean-tools/` だけにする。web でも sdd でも、`lean/check`・`lean/formulas`・`lean/OracleLib.lean`・`lean/.gitignore` を git の管理から外し、`kiro-lean init` が置いた物を使う。テストの補助(`tests/lean_oracle.py` と `src/test/lean-oracle.ts`)は、`OracleLib.lean` が無ければ `kiro-lean init` を呼び、コマンドも無ければ理由を示して失敗する。
- **Why**: web に道具を残さず(5.1)、web のモデルと、それを使うテストを今と同じコマンドで走らせられる。`kiro-lean init` は、無いファイルだけを置く今の動きのままでよい。
- **更新**: kiro の版を変えたら、4 つのファイルを消してから `kiro-lean init` を走らせる。手順は `lean/README.md` に書く。sdd では、`scripts/host test` が毎回この置き直しをする。直した道具の代わりに、古い写しでテストするのを防ぐためである。
- **テストの補助を管理する場所**: 言語ごとの補助は、それぞれのプロジェクトが、テストのコードの一部として管理する(kiro の決まり `lean-model.md` と同じ)。web は、今ある補助を引き続き管理し、kiro のテストは `.host/` の物に sdd の `lean/` の場所を渡して使う。
- **Not chosen**: 道具の写しを web で管理する方法(5.1 に反する)。`lake` の外部の依存として sdd を取得する方法(ビルドのたびに通信と認証が要る)。

### kiro だけが使う物は、使う直前に、管理者の権限を使わずにインストールする
- **Decision**: Lean と bubblewrap は、`kiro-lean run` を通して使い、足りなければそこでインストールする。YAML のパッケージは、kiro が初めて YAML を読み書きするときに確かめ、無ければインストールする。サーバーのコードを読み込むときには行わない。どれも利用者には尋ねず、何をインストールするかと、終わったことを標準エラー出力に書く。すでに使える物があれば(利用者が入れた Lean など)、それを使う。
- **場所**: `<CLAUDE_CONFIG_DIR。無ければ ~/.claude>/kiro/tools/`。コンテナを作り直しても消えないので、反映のたびに 3.1 GB を取得し直さずに済む。取得したプラグインの版のフォルダには置かない。`plugin-git-install` が、そのフォルダを書き換えないと決めているためである。
- **版と確認**: Lean は、プロジェクトの `lean/lean-toolchain` が指定する版にする。elan・bubblewrap・YAML のパッケージの版と SHA-256 は kiro のコードに書き、合わなければインストールしない。版は今のイメージと同じにする。
- **失敗したとき**: インストールできなかった物と理由を示し、検査やテストを失敗にする。飛ばして合格にはしない。Lean と bubblewrap が無くても、質問への回答と要件の承認はできる。
- **Why**: 要件 7.1 と 5.2 を満たす。3 つとも、管理者の権限なしで入れられることを試して確かめた(`research.md`)。
- **Not chosen**: プラグインのインストールのときに 3 つとも入れる方法(Lean を使わない利用者にも 3.1 GB が入る)。`plugin-git-install` に、パッケージを追加する機能を加える方法(その機能の対象外で、kiro のほかに使う物が無い)。
- **YAML のパッケージを、サーバーのコードを読み込むときにインストールしない理由**: 起動のときに通信が一時的に失敗しただけで、`plugin-git-install` がその版を読み込みの対象から外し、利用者が操作するまで kiro が使えなくなる。使うときに入れれば、失敗しても次に使うときにやり直せる。
- **承知のうえで残すリスク**: 今の Lean は、エージェントが書き換えられない場所にある。インストールした Lean は、エージェントと同じ OS のユーザーが所有する。証明の検査が防ぐのは証明の誤りやごまかしで、Lean の本体をわざと入れ替えることまでは防がない。

### web の開発で使うコマンドの前提: 検査は会話の中で走らせる
- **Decision**: web の開発で使う `kiro-quality`・`kiro-lean`・`kiro-wording` などは、Web チャットの会話か、kiro を入れた Claude Code の会話の中で走らせる。web の GitHub Actions と、イメージの動作確認からは呼ばない。端末から手で走らせるときの方法(インストールした kiro の `bin/` のパスで呼ぶ)を、web の `workflow.md` に書く。
- **Why**: インストールしたプラグインのコマンドは、会話の `PATH` にだけ入る(`plugin-git-install`)。今も、検査を走らせるのは会話のエージェントで、GitHub Actions はイメージのビルドにだけ使っている。
- **Not chosen**: コンテナの `PATH` にリンクを張る方法。`plugin-git-install` が対象外と決めている。

### 移すあいだは、kiro の変更を sdd だけで受け付ける
- **Decision**: 元の SHA(タスク 1.5 で記録する web のコミット)より後は、web にある、移す範囲(「web と sdd の置き場所の対応」の表にある物)を、表の下の「web で変えてよい物」を除いて変えない。急いで直す必要が出たら sdd で直し、インストールした kiro を更新する。インストールする最初の版を作るときに kiro の版を 1 つ上げ、組み込みの kiro と見分けられるようにする。
- **例外(2 回目の取り込み)**: kiro のプログラムの変更では、`keep-existing-behavior` の 1 件だけを、元の SHA より後に web に入れてよい。そのスペックが今の仕様への反映とアーカイブまで済んだ web のコミット(以下、2 回目の SHA)から、タスク 4 の前に 1 回だけ、必ず sdd に写す。
- **例外の理由**: `keep-existing-behavior` が終わるのを待たずに、取り込みと、無ければインストールする動きの実装を始めるためである。
- **2 回目の取り込みの形**: `web-import` で移す範囲を丸ごと置き換え、`main` にマージコミットで取り込む。写し漏れは `web-import` で web と比べて見つけ、sdd の直しとの重なりは git のマージで見つける。
- **Why**: 2 か所で直すと、片方の直しが失われる。
- **Not chosen**: 取り込みのあとも web の変更を写し続ける方法。変更の差分だけを `main` に当てる方法(写し漏れを確かめにくい)。

### 今の仕様は、取り込みのときに写し、反映したあとに仕上げる
- **Decision**: 取り込みのときに、web の今の仕様のうち kiro の 5 つを、そのまま sdd に写す。このスペックを web の今の仕様に反映したあとで、要件の文書(`requirements.md` と `baseline.json`)を最終の形に置き換える。置き換えと、web からの削除は、kiro の読み書きの関数を使う 1 回だけのスクリプト(`move/split_baseline.py`)で行い、`kiro-baseline check` で確かめる。
- **Why**: 反映のコマンドは 1 つのリポジトリの中でしか動かず、要件 3 と要件 7 は、今の要件(`kiro-orchestration` の R-1 と `lean-model` の R-1)を書き換える。先に web から消すと反映できない。要件の文書は手で書き換えない決まりなので、同じ関数で書く。
- **設計の文書の扱い**: web から kiro のモデルを消すと、web の設計の文書にある式の写しが検査に落ち、反映も止まる(試して確かめた)。そのため、モデルを消すのと同じコミットで、web の 4 つの設計の文書(`kiro-orchestration`・`spec-workflow`・`spec-viewer`・`lean-model`)から kiro のモデルの式の写しを外し、「sdd-orchestrator に移した」と書く。式の写しのある文書は、取り込みのときに写した sdd の物を使い続ける。
- **Not chosen**: 移してから sdd で反映する方法(スペックの原本が web にあるので、反映の記録が分かれる)。

### sdd の品質検査は、取り込みのコミットを起点にする
- **Decision**: sdd で `kiro-quality` に渡す比較の起点は、`web-import` の最新のコミットか、それより後にする。2 回目の取り込みの前は最初の取り込みのコミット、そのあとは 2 回目の取り込みのコミットになる。取り込みそのものは、テストの数と、web のコミットとの差分で確かめる。
- **Why**: 取り込みより前を起点にすると、kiro の全部の関数が「変えた関数」になり、今ある大きな関数(`save_answer` など 3 つ以上)で不合格になる(試して確かめた)。移すときに関数を分けると、変えずに移したことを確かめられなくなる。
- **Not chosen**: 上限を緩める方法。

### 一度だけの移行の処理も、変えずに移す
- **Decision**: `retire.py`(古い写しの片づけ)と `owner_migration.py`(担当の記録の移し替え)は、そのまま移す。
- **Why**: 消すのは機能の変更に当たる。何度実行しても害が無い。
- **Not chosen**: 移すときに消す方法。

## File Structure Plan

### sdd(新しいリポジトリ)
```
sdd-orchestrator/
├── .claude-plugin/marketplace.json   # プラグイン一覧。kiro の場所を指す(3.1、3.2、3.3)
├── plugins/
│   ├── conftest.py                   # .host の web のテスト用の共通コードを読み込み、kiro のテストに使わせる(1.2)
│   └── kiro/                         # 今の app/plugins/kiro の全部(1.1、1.3、3.1、4.1)
│       └── lean-tools/               # Lean の道具の原本(1.1)
├── lean/                             # kiro の規則のモデル全部と、その lake の設定(1.1)
│   ├── Models/  lakefile.toml  lean-toolchain  lake-manifest.json  README.md
│   └── tests/                        # 道具(check・formulas)のテスト(1.1、1.2)
├── scripts/
│   ├── host                          # web を取得し、テストを走らせる道具(1.2)
│   ├── vitest.config.ts              # web の設定に、リンクをリンク先のパスに置き換えない指定を加えた設定(1.2)
│   ├── oxlintrc.json                 # web の lint の設定に、kiro だけの決まりを加えた設定(1.2)
│   └── tests/test_host.py            # scripts/host のテスト(1.2)
├── host.json                         # 使う web のリポジトリとコミット(1.2)
├── .gitignore                        # .host/、node_modules、置いた Lean の道具など(1.1)
├── .kiro/
│   ├── baseline/                     # kiro の今の仕様 5 つ(2.1)
│   ├── steering/                     # product・tech・structure・workflow・roadmap(1.2)
│   ├── settings/                     # quality.yaml・wording.yaml・behavior.yaml(1.2)
│   └── trials/                       # スキルの動きを試すための道具(1.1)
├── CLAUDE.md                         # sdd での開発の決まり(1.2)
└── README.md                         # 入れ方、開発の始め方、元の web のコミット(1.2、3.2、3.3)
```

kiro の規則のモデルと、モデルと比べる差分テストの数は、元の SHA ではどちらも 7 個、2 回目の SHA では、モデル `BehaviorKeep` と `test_kiro_behavior_lean.py` が加わって 8 個になる。

#### web と sdd の置き場所の対応

2 回の取り込みで、同じ表を使う。写すのは、web の git が管理しているファイルのうち、表にある物だけで、その全部である。中身と実行権限は変えない。

| web の場所 | sdd の場所 | 写す物 |
|---|---|---|
| `app/plugins/kiro/` | `plugins/kiro/` | 全部 |
| `lean/Models/<名前>/` | 同じ | `BaselineReflect`・`MutationScope`・`OrchestrationGuard`・`QaAnswer`・`QualityGate`・`SpecAttention`・`SpecHolders` と、2 回目の取り込みで加わる `BehaviorKeep` の全部 |
| `lean/lakefile.toml`・`lean/lean-toolchain`・`lean/lake-manifest.json`・`lean/README.md` | 同じ | この 4 つ |
| `lean/tests/` | 同じ | 全部 |
| `.kiro/trials/` | 同じ | 全部 |
| `.kiro/baseline/<機能>/` | 同じ | `kiro-orchestration`・`spec-workflow`・`spec-viewer`・`project-settings`・`lean-model` の全部 |

- `lean/check`・`lean/formulas`・`lean/OracleLib.lean` は写さない。同じ中身の原本が `app/plugins/kiro/lean-tools/` にあり、sdd では `kiro-lean init` が置く。web では、この 3 つも移す範囲として扱い、原本と一緒にしか変えない。
- 取り込みのコミットは、`web-import` と web のコミットのファイルの一覧(`git ls-tree -r`)を表のとおりに対応させ、両方向に比べて確かめる。ファイルの有無、中身、実行権限の差が 0 になること。`main` には sdd 向けの直しがあるので、`main` では比べない。
- **web で変えてよい物**(元の SHA より後): 2 回目の取り込みは、2 回目の SHA の中身を丸ごと写すので、それまでに入った変更に写し漏れは出ない。次の表に当てはまらない変更を見つけたら、作業を止めて報告する。

| 移す範囲の中の物 | web で変えてよい場合 |
|---|---|
| `app/plugins/kiro/`、kiro のモデル、`lean/check`・`lean/formulas`・`lean/OracleLib.lean`・`lean/tests/`・`lean/lean-toolchain`・`lean/lake-manifest.json`、`.kiro/trials/` | `keep-existing-behavior` の変更だけ。2 回目の SHA まで |
| `lean/lakefile.toml`・`lean/README.md` | `keep-existing-behavior` の変更は、2 回目の SHA まで。web のモデルについての行の追加と変更は、どのスペックの物でもよく、2 回目の SHA のあとでもよい(sdd には要らない行のため)。ほかのスペックが kiro のモデルの行を変えていたら報告する |
| 移す 5 つの機能の今の仕様(`.kiro/baseline/<機能>/`) | どのスペックの反映による変更でも、2 回目の SHA までならよい。変えたスペックの名前を `cutover.md` に書く |

- `lakefile.toml` を kiro のモデルだけにするなどの直しは、`web-import` ではなく `main` で行う。

kiro のフォルダの中で変えるのは、次の物だけである。
- `plugin.json`・`.claude-plugin/plugin.json` — 版を 1 つ上げる(3.2)
- `README.md`、`rules/`、`templates/`、`bin/`、`libexec/`、`lean-tools/` の、web の中の場所を書いた文 — sdd の場所に直す(1.1)
- `bin/kiro-lean`・`backend/kiro_spec/lean_tools.py` — `install` と `run` を加える(7.1)
- `backend/kiro_spec/lean_install.py`(新しいファイル) — Lean と bubblewrap を探し、無ければインストールする(7.1)
- `backend/kiro_spec/yaml_packages.py`(新しいファイル)・`backend/kiro_spec/yaml-requirements.txt`(新しいファイル) — YAML のパッケージを探し、無ければインストールする。版とハッシュを書いた一覧を持つ(7.1)
- `backend/kiro_spec/qa_yaml.py` — 今の公開の関数を残した入口にする。初めて呼ばれたときに、上の関数でパッケージを用意してから、下のファイルを読み込む(7.1)
- `backend/kiro_spec/yaml_engine.py`(新しいファイル) — 今の `qa_yaml.py` の中身。`ruamel` を読み込むのは、このファイルだけにする(7.1)
- `backend/routes.py` — パッケージを用意できないときに、理由を返す(7.1)
- `lean-tools/check` — 自分を `kiro-lean run` の中で走らせ直す(7.1)
- `rules/lean-model.md`・`skills/spec-design/SKILL.md`・`lean-tools/README.md` — `lake` を `kiro-lean run lake` で呼ぶことと、初めはインストールに時間がかかることを書く(7.1)
- `frontend/e2e/*.cjs` — 本体の補助のコード(`harness.cjs`)を `.host/` から読む(1.2)
- `backend/tests/conftest.py` — 自分のモジュールとフォルダを登録する(1.2)
- `backend/tests/test_*_lean.py`(モデルと比べる差分テストの全部) — 隣の `kiro_places.py` に書いた `lean/` の場所(`from kiro_places import LEAN_DIR`)を、`session_oracle` の `lean_dir` に渡す。渡さないと、`.host/` にある web のモデルと比べてしまう(1.2)
- `backend/setup.cfg` — ミューテーションテストが読む `conftest.py` の場所(1.2)
- 置き場所に頼るテスト(13 件のうち、下の「消すテスト」を除く物)— sdd の場所か、見本のファイルを使うように直す(1.2)
- `scripts/sync-installed` とそのテスト — 原本が 1 つになるので消す(1.1)

`.kiro/trials/` の `check-skills`・`skill-size`・`collect`・`README.md` にある kiro の場所も、sdd の場所に直す。直さないと、`skill-size` は 0 個を数えて成功と返す。`collect` が記録するのは、アプリのコミットではなく、sdd のコミットにする(1.1)。

### web で変えるファイル(準備。組み込みの kiro がある間に行う)
- `app/backend/tests/conftest.py`・`app/plugins/conftest.py` — 登録の関数を加え、`kiro_spec` の読み込みを消す(1.2、5.1)
- `app/plugins/kiro/backend/tests/kiro_places.py`(新しいファイル) — kiro のテストが使う場所(kiro のフォルダ、リポジトリの最上位、`lean/`)を持つ。`conftest.py` に書かないのは、pytest が複数の `conftest.py` を同じ名前で読み込むので、テストから `conftest` という名前で import すると、別のフォルダの `conftest.py` が読み込まれることがあるためである。sdd にも、kiro のフォルダと一緒に移す(1.2)
- `app/backend/tests/kiro_files.py`(新しいファイル。一時的な補助) — `kiro_spec.files` をまだ確かめている web のテスト 3 ファイルのために、kiro を読み込んで登録する。タスク 6.1 で消す(1.2、5.1)
- `app/plugins/kiro/backend/tests/conftest.py`・`test_*_lean.py`(モデルと比べる差分テストの全部) — 登録の関数を使い、`kiro_places.py` にある `lean/` の場所を渡す。`keep-existing-behavior` で加わる差分テストは、2 回目の取り込みのときに、同じ形になっているかを確かめる(1.2)
- `app/backend/tests/lean_oracle.py`・`app/frontend/src/test/lean-oracle.ts` — 道具が無いときは `kiro-lean init` を呼び、`lake` が無いときは `kiro-lean run lake` でビルドする(5.1、5.3)

### web で変えるファイル(kiro を外すとき)
- 消す: `app/plugins/kiro/`、`.claude-plugin/marketplace.json`、`.kiro/trials/`、`lean/check`・`lean/formulas`・`lean/OracleLib.lean`・`lean/tests/`、`lean/Models/` のうち kiro のモデル全部(5.1、5.2)
- `Dockerfile` — Lean と bubblewrap を入れる手順、`ELAN_HOME`、`ruamel.yaml.clib` の確認を消す。空のフォルダ `/run/user` を作る手順は残す(5.2)
- `healthcheck.sh` — `lean` と `bwrap` の確認を消し、代わりに、`node` ユーザーが隔離した環境を作れることを `unshare` で確かめる(5.2)
- `.dockerignore` — `lean/lean-toolchain` の行を消す(5.2)
- `app/backend/pyproject.toml`・`uv.lock` — `ruamel.yaml` と `ruamel.yaml.clib` を消す(5.2)
- `infra/seccomp/README.md`・`compose.yaml` のコメント — 権限の設定を残す理由を、「インストールした kiro の検査のため」に直す。設定そのものは変えない(5.2)
- `lean/lakefile.toml`・`lean/README.md`・`.gitignore` — kiro のモデルを除き、道具の置き方を書き、置いた道具を管理から外す(5.1、5.3)
- `.kiro/settings/quality.yaml` — 対象 `kiro-spec` と、カバレッジの `kiro_spec` の指定を消す(5.1)
- `app/backend/tests/` — `test_chats.py`(組み込みのプラグインが kiro であることを確かめる 1 件を、見本のプラグインで確かめる)・`files_contract.py`・`fakes/files.py`・`test_files_fixtures.py`・`test_files_memory.py`・`boundary/conftest.py`・`boundary/test_files.py` から `kiro_spec` を除き、一時的な補助ファイル `kiro_files.py` を消す。`boundary/test_http_frontend.py` は、kiro の API の代わりに見本のプラグインを使う。`test_plugin_install_retire.py` は、kiro の `retire` の代わりに、確かめている本体の関数を直接呼ぶ(5.1)
- `app/frontend/.oxlintrc.json` — kiro だけの決まりを消す(先に sdd の設定に移す)(5.1)
- `app/backend/pyproject.toml`・`app/backend/app/files.py`・`.kiro/settings/wording.yaml`・`.claude/skills/grilling/UPSTREAM.md` のコメントや説明 — kiro の場所を書いた文を直す(5.1)
- `.kiro/baseline/` — 4 つの設計の文書から、kiro のモデルの式の写しを外す。`project-tests`・`agent-role-tools`・`child-sessions` の設計の文書にある kiro の場所を直す(5.1)
- `README.md`・`app/README.md`・`app/plugins/README.md`・`CLAUDE.md`・`.kiro/steering/` — インストールした kiro を使う説明に直す(5.3)

### このスペックのフォルダに置く物
- `move/split_baseline.py`・`move/test_split_baseline.py` — 今の仕様の仕上げと、web からの削除(2.1)
- `cutover.md` — 切り替えの確認の記録(4.1、6.1、6.2)

## System Flows

### 切り替え

```mermaid
flowchart TB
    Ready[role unit removal and plugin git install in production] --> Prep[Prepare web test base]
    Prep --> Import[Import kiro into sdd]
    Import --> TestSdd[Run all tests in sdd]
    TestSdd --> Follow[Import keep existing behavior once]
    Follow --> Preview[Install in preview with builtin kiro]
    Preview --> Prod[User installs in production]
    Prod --> Check{Installed kiro works}
    Check -->|no| Undo[Uninstall and fix in sdd]
    Undo --> Preview
    Check -->|yes| Remove[Remove kiro from web]
    Remove --> Preview2[Preview without builtin kiro]
    Preview2 --> Promote[Promote]
    Promote --> Validate[Final validation and reflection]
    Validate --> Split[Split and move baselines]
```

- 「使えることを確かめた」とするのは、本番で「確認する物」(下の Testing Strategy)の全部が通ったときである。通るまで、web から kiro を外すコミットを main に入れない(6.2)。
- 本番でのインストールと再起動は、利用者が行う。本番への反映は、利用者の指示を受けてから始める。再起動と反映は、作業中の会話を中断する。
- 組み込みの kiro を外すのと同じ反映で、Lean・bubblewrap・YAML のパッケージもイメージから外す。それまでは、インストールした kiro も、イメージにある物を見つけて使う。無いときの動きは、それらの無いイメージのプレビューで確かめてから、本番に反映する。
- どの段階でも、組み込みの kiro かインストールした kiro のどちらかが動いていて、承認と回答の画面を使える(6.1)。

### 戻し方

| 段階 | 起きること | 戻し方 |
|---|---|---|
| 本番でインストールしたあと | インストールした kiro が動かない | 自動で組み込みの kiro を使う。アンインストールすれば、組み込みの kiro に戻る |
| kiro を外した web を本番に反映したあと | インストールした kiro が動かない | 設定の画面で、kiro を前の版に戻す。それでも動かなければ `scripts/deploy rollback` で、組み込みの kiro と Lean などを持つイメージに戻す |
| kiro を更新したあと | 新しい版に問題がある | 設定の画面で、kiro を前の版に戻す |

外したあとは、インストールした kiro が読み込めないとき、代わりに使える組み込みの kiro が無い。そのため、kiro を外した web を本番に反映する前に、kiro を一度更新して、前の版がある状態にしておく。前の版も、無ければインストールする動きを持つ版にする。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | sdd が全部を持つ | sdd のフォルダ構成、Lean の道具の原本 | — | 切り替え(取り込み) |
| 1.2 | sdd で修正とテスト | scripts/host、テスト用の共通コードへの登録 | `host.main`、`use_plugin_files` | 切り替え(テスト) |
| 1.3 | 名前を変えない | plugins/kiro | — | — |
| 2.1 | 今の仕様を持つ | split_baseline | `split_baseline.main` | 切り替え(最後) |
| 2.2 | 過去のスペックを残す | スペックの書類の扱い | — | — |
| 3.1 | Claude のプラグイン | plugins/kiro、marketplace.json | — | — |
| 3.2 | Web チャットで使う | marketplace.json、版 | — | 切り替え(インストール) |
| 3.3 | Claude Code で使う | marketplace.json | — | — |
| 4.1 | 画面 | plugins/kiro の画面とサーバー | — | 切り替え(インストール) |
| 5.1 | リポジトリに残さない | web から消す物、Lean の道具の置き方 | `lean_oracle.LeanOracle`、`buildModels` | 切り替え(外す) |
| 5.2 | イメージに含まない | web から消す物(`Dockerfile` など) | — | 切り替え(外す) |
| 5.3 | 開発で使い続ける | コマンドの前提、Lean の道具の置き方 | `lean_oracle.LeanOracle`、`buildModels` | 切り替え(外す) |
| 6.1 | 承認と回答を続ける | 切り替えの順番、戻し方 | — | 切り替え、戻し方 |
| 6.2 | 確かめてから外す | cutover.md | — | 切り替え |
| 7.1 | 無ければインストールする | lean_install、yaml_packages | `lean_tools.main`、`yaml_packages.ensure` | 切り替え(外す) |

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies (P0/P1) | Contracts |
|-----------|--------------|--------|--------------|--------------------------|-----------|
| scripts/host | sdd の道具 | 決めたコミットの web を用意し、テストを走らせる | 1.2 | git・uv・npm(P0) | Batch |
| plugins/kiro | プラグイン | kiro の全部 | 1.1、1.3、3.1、3.2、3.3、4.1 | web の `app.*`(P0) | 今のまま |
| テスト用の共通コードへの登録 | web のテスト | 外のプラグインのテストを受け入れる | 1.2、5.1 | — | Service |
| Lean の道具の置き方 | web と sdd のテスト | 道具が無ければ置く | 5.1、5.3 | `kiro-lean`(P0) | Service |
| lean_install | kiro のコマンド | Lean と bubblewrap を、無ければインストールして使わせる | 7.1 | GitHub、snapshot.debian.org(P0) | Batch |
| yaml_packages | kiro のパッケージ | YAML のパッケージを、無ければインストールする | 7.1 | uv、PyPI(P0) | Service |
| split_baseline | 1 回だけの移行 | 今の仕様を 2 つに分ける | 2.1 | `kiro_spec.baseline_doc`(P0) | Batch |

### sdd

#### scripts/host

```python
def main(argv: list[str], *, root: Path, run: Callable[..., subprocess.CompletedProcess[str]]) -> int: ...
```

| 呼び方 | すること |
|---|---|
| `scripts/host setup` | `host.json` のコミットの web を `.host/` に用意し、kiro をリンクし、依存パッケージをインストールする |
| `scripts/host test [部分 …]` | 用意した web の上でテストを走らせる。部分は `backend`・`frontend`・`lean`・`trials`・`scripts`・`lint`。省くと全部 |

- **setup の順番**: `.host/` が無ければ clone する。あれば、指定のコミットだけを取得する。次に、そのコミットに切り替え、`.host/app/plugins/kiro` を `plugins/kiro` へのリンクに置き換え、`uv sync --frozen`、YAML のパッケージのインストール、`npm ci` をこの順に走らせ、最上位の `node_modules` を `.host/app/frontend/node_modules` へのリンクにする。何度走らせても同じ結果になる。
- **YAML のパッケージ**: `plugins/kiro/backend/kiro_spec/yaml-requirements.txt` のパッケージを、`uv pip install --require-hashes` で、ハッシュを確かめて web の仮想環境に入れる。kiro のテストは `ruamel` を読み込むが、kiro を外した web の依存には `ruamel` が無いためである。`uv sync` はロックファイルに無い物を消すので、そのあとに入れる。
- `.host/` は使い捨てで、中を直さない。取得のたびに、中の変更は捨てる(`git checkout -f`。リンクの先の kiro のファイルは変わらない)。README にそう書く。
- **test の実行**: `plugins/kiro/bin` を `PATH` の先頭に加える。`backend` は `.host/app/backend` で pytest、`frontend` は `scripts/vitest.config.ts` を使って vitest、`lean` は道具を置き直してから `lean/check` と `lean/tests`(テストの対象は `lean-tools/` の原本)、`trials` と `scripts` は標準の `unittest`、`lint` は ruff、oxlint、画面の文の検査(`lint/ui-wording.ts`)、画面の型の検査(`tsc -b`)を走らせる。
- **lint の対象**: ruff と画面の文の検査は、リンクの先をたどらず、kiro のファイルを 1 つも見ないまま成功する(試して確かめた)。そのため、`plugins/kiro` の場所を直接渡す。対象のファイルが 0 個なら失敗にする。
- **ブラウザのテスト**(`frontend/e2e/`): 今と同じく、開発用のサーバーを動かして手で走らせる。`scripts/host test` には入れない。
- **終了コード**: 0 は全部成功、1 は走らせた物の失敗、2 は使い方の誤りか、用意ができていない(`setup` を走らせるように伝える)。
- git の認証は、今ある設定(利用者の PAT)を使う。認証に失敗したら、PAT の対象に web が入っているかを確かめるように伝える。

#### host.json
```json
{ "repo": "LdKybe/agent-web-developer", "sha": "<40 桁>" }
```
はじめの値は元の SHA にし、2 回目の取り込みのときに 2 回目の SHA に変える。

#### scripts/vitest.config.ts
web の `vite.config.ts` を読み込み、`resolve.preserveSymlinks: true` を加え、web の Lean のモデルのビルド(`globalSetup`)を外す。vitest の基準のフォルダ(`root`)は `.host/app/frontend` にする。リンクをリンク先のパスに置き換えない指定が無いと、vitest がテストのファイルを見つけられない(試して確かめた)。

#### 品質検査の設定(sdd の `.kiro/settings/quality.yaml`)
| 対象 | カバレッジ | ミューテーションテスト | 関数の大きさ |
|---|---|---|---|
| `plugins/kiro/backend/kiro_spec` | `.host/app/backend` で pytest を走らせ、`--cov=../plugins/kiro/backend/kiro_spec` ではかる。基準は今と同じ 90 | 今の web の設定と同じ形で、`plugins/kiro/backend` で mutmut を走らせる。道具は `.host/app/backend` の環境の物を使う | ruff |

- 対象は、今の web の設定にある kiro の対象と同じにする。kiro のサーバーの API と画面は、今も対象に入っていない(ミューテーションテストの道具が作るコードの写しの中では、テストが走らないため)。
- ミューテーションテストがこの形で動くことは、1 つのファイルで試して確かめた。
- 比較の起点は、`web-import` の最新のコミットか、それより後にする。README と `CLAUDE.md` にも書き、2 回目の取り込みのときに書き換える。

### web

#### テスト用の共通コードへの登録(`tests.conftest`)
```python
def use_plugin_files(module: str, *read_only: Path) -> tuple[str, ...]: ...  # 登録済みのモジュール名を返す
```
- `module` は、`FILES` と `OsFiles` を持つモジュールの名前(kiro では `kiro_spec.files`)。テスト 1 件ごとに、本体の `app.files` と同じ実装に入れ替わる。
- `read_only` は、ファイルをメモリ上で扱うテストの中でも、実際のディスクから読めるフォルダ。書き込みはできない。
- 同じ名前を 2 回登録しても 1 つとして扱う。登録が無ければ、本体のモジュールだけを入れ替える。

#### Lean の道具の置き方
```python
class LeanOracle:  # 今の引数のまま
    def __init__(self, model: str, *, lean_dir: Path = LEAN_DIR, timeout: float = 60.0, build_timeout: float = 1800.0) -> None: ...
```
- モデルのビルドの前に、`lean_dir` に `OracleLib.lean` があるかを見る。無ければ、`lean_dir` の 1 つ上のフォルダで `kiro-lean init` を走らせる。
- `lake` が `PATH` にあれば、今と同じように使う。無ければ、`kiro-lean run lake build …` でビルドする。Lean が無ければ、そこでインストールされる。どちらも、今と同じロックの中で行う。
- サーバーのテスト用の共通コードは、読み込まれたときに `CLAUDE_CONFIG_DIR` を空の一時フォルダに替える。そのままでは、`kiro-lean` がテストのたびに一時フォルダへ Lean をインストールし、終わると消えてしまう。`kiro-lean` を起動するときだけ、替える前の値を渡す。替える前に値が無かったときは、変数を渡さない。
- `kiro-lean` も無ければ、「kiro をインストールした Web チャットの会話の中で走らせてください」と伝えて失敗する。飛ばして合格にはしない。
- 画面の側の `buildModels` も同じ動きにする。

### kiro に加える動き

#### lean_install(`kiro-lean` コマンド)
```python
# kiro_spec.lean_tools(kiro-lean の入口)
def main(argv: list[str] | None = None) -> int: ...
# kiro_spec.lean_install
def ensure(toolchain: str, *, run: Run = subprocess.run) -> dict[str, str]: ...  # 使う環境変数(PATH と ELAN_HOME)。入れられなければ InstallError
```

| 呼び方 | すること |
|---|---|
| `kiro-lean init` | 今のまま |
| `kiro-lean install` | Lean と bubblewrap がそろっているかを確かめ、足りない物をインストールする |
| `kiro-lean run <コマンド> …` | 上と同じことをしてから、Lean と bubblewrap を `PATH` に加えて、コマンドを走らせる。終了コードは、そのコマンドの物を返す |

- **Lean を探す順番**: 環境変数 `ELAN_HOME` の場所、`~/.elan`、`<tools>/elan`。プロジェクトが指定する Lean の版(`lean/lean-toolchain` に書いた版。無ければ `lean-tools/` の `lean-toolchain` に書いた版)が入っている最初の場所を使う。どこにも無ければ、`<tools>/elan` に elan を置き、その版をインストールする。別の版が入っていても消さない。
- **bubblewrap**: `PATH` に `bwrap` があれば使う。無ければ、Debian のパッケージを snapshot.debian.org から取得し、`dpkg-deb -x` で中の `bwrap` だけを `<tools>/bwrap-<版>/` に取り出す。
- **同時に呼ばれたとき**: `<tools>/install.lock` のロックを取り、待ったあとでもう一度探す。インストールが途中で止まったときに、不完全なファイルを使わないように、一時フォルダに取り出し終えてから、フォルダの名前を正式な名前に変える。Lean は、インストールのあとに `lean --version` で版を確かめる。
- **自動で入れられる環境**: x86_64 の Linux だけとする。ほかの環境では、elan の公式の入れ方を示し、終了コード 1 を返す。bubblewrap を入れられないときは警告だけを出して続ける。その場合、`lean/check` は今と同じ終了コード 2(検査できなかった)になり、合格にはならない。
- **`lean/check`**: 環境変数 `KIRO_LEAN_RUN` が無く、`kiro-lean` が `PATH` にあれば、`kiro-lean run` の中で自分を走らせ直す。`kiro-lean` が無い環境では、今のままの動きになる。

#### yaml_packages
```python
class PackagesUnavailable(Exception): ...  # インストールできなかった物の名前と、その理由。YAML の誤り(YamlProblem)とは別にする
def ensure(*, run: Run = subprocess.run) -> None: ...  # 用意できなければ PackagesUnavailable
```
- `qa_yaml` の `load` と `dump` が、初めて呼ばれたときに使う。サーバー、コマンド、フック、テストのどれから YAML を読み書きしても、この 2 つの関数を使うので、同じようにパッケージが用意される。
- 今の Python で `ruamel.yaml` を読み込めれば、何もしない。読み込めなければ、`<tools>/python/<Python の版>-<一覧のハッシュ>/` を読み込む場所の先頭に加える。そのフォルダも無ければ、`uv pip install --require-hashes --target` で一時フォルダに入れてから名前を変える。同じプロセスの中では、ロックで 1 つずつ行う。
- インストールは 15 秒で打ち切り、起動した子プロセスも含めて止める。失敗したことは記録せず、次に使うときにインストールをやり直す。
- サーバーの API は、503 と理由を返す。YAML を読まない画面は、そのまま使える。コマンドとフックは、終了コード 2 と「検査できませんでした」を返す。
- C で書かれた読み取り用の拡張モジュール(`ruamel.yaml.clib`)を読み込めることも確かめる。今のイメージのビルドが確かめていることを、ここに移す。
- Claude Code では、今も `run-python` が uv を使ってパッケージを追加して実行する。この動きは変えない。

### 移行

#### split_baseline.py
```python
def main(argv: list[str]) -> int: ...
```

| 呼び方 | すること | 走らせる場所 |
|---|---|---|
| `split_baseline.py finish --web <web のフォルダ> --sdd <sdd のフォルダ>` | sdd に写してある 5 つの要件の文書を、最終の形に書き換える | sdd の会話(web のフォルダは `.host/`) |
| `split_baseline.py remove --web <web のフォルダ>` | R-34 と R-53 を `project-tests` に加え、`lean-model` は R-8 だけにし、ほかの 4 つの機能のフォルダを消す | web の会話 |

- `finish` は、`lean-model` の R-2〜R-7 を、取り込みのときに sdd に写した文書から取る。反映すると、web の文書からは消えるためである。ほかの要件は、反映したあとの web から取る。`lean-model` の R-8 と、`spec-workflow` の R-34・R-53 は除く。
- 読み書きの関数は、環境変数 `PYTHONPATH` で渡した kiro の `backend/` から読み込む。sdd では `plugins/kiro/backend`、web では、インストールした kiro の場所(`kiro-root` が出す)の下を渡す。
- どちらも、変更の記録(`changes`)に、スペックの名前 `kiro-plugin-repo-split` で 1 件を加える。番号は変えず、`project-tests` に加える 2 つだけに新しい番号を付ける。
- どちらも、書く前に、このスペックが web の今の仕様に反映されているかを、変更の記録で確かめる。反映されていなければ、何も書かずに、理由を示して終了コード 1 を返す。
- `remove` は、`project-tests` の変更の記録にこのスペックがあるときと、消すはずのフォルダがもう無いときも、何も書かずに終了コード 1 を返す。途中で止まったあとにやり直しても、残す要件を二重に加えないためである。ただし、`lean-model` を書いてから `project-tests` を書くまでの間に止まったときは、やり直してもエラーにならず、`lean-model` の変更の記録が 1 件余分に増える。そのため、途中で止まったときは、必ず git で元に戻してから走らせ直す。
- 設計の文書は、担当のエージェントが、残った要件に合わせて直す。最後に、両方のリポジトリで `kiro-baseline check` が終了コード 0 になることを確かめる。

## Data Models

新しく保存するデータは無い。次のデータは、kiro の置き場所が変わっても同じ場所にあり、続けて使える。

| データ | 場所 | 続けて使える理由 |
|---|---|---|
| スペックを進めている会話の記録 | 本体の `store` を通した、Web チャットのデータの置き場 | 本体が場所を決めている |
| プロジェクトごとの有効・無効 | `plugins.json` | プラグインの名前 `kiro` で記録している |
| 承認・質問への回答・修正の依頼 | 各プロジェクトの `.kiro/specs/` | プロジェクトのファイルである |

## Error Handling

### Error Strategy
開発の道具は、理由を 1 つと、次にすることを 1 つ出して止まる。飛ばして合格にはしない。本番の問題は、直すより先に、前の状態へ戻す。

### Error Categories and Responses

| 起きること | 扱い |
|---|---|
| `scripts/host` で web を取得できない | 終了コード 2。git のエラーの内容と、PAT の対象を確かめる案内を出す |
| 用意する前に `test` を走らせたとき、または `host.json` と `.host/` のコミットが違うとき | 終了コード 2。`setup` を走らせるように伝える |
| Lean の道具を置けない | Lean のテストが、理由を示して失敗する |
| Lean か bubblewrap をインストールできない(通信、ハッシュの違い、容量、対応していない環境) | インストールの途中でできたファイルを消し、インストールできなかった物の名前と、その理由を出す。Lean が無ければ終了コード 1。使うテストと検査は失敗になる |
| YAML のパッケージをインストールできない | kiro は読み込まれたままになる。YAML を使う API は 503 と理由を返し、次に使うときにやり直す。コマンドとフックは「検査できませんでした」と理由を返す |
| 今の仕様の分割で、番号が見つからない | 何も書かずに、終了コード 1 と理由を返す |
| 本番で、インストールした kiro が動かない | 上の「戻し方」 |

### Monitoring
新しい監視は作らない。どの kiro が動いているかと、読み込めなかった理由は、設定の画面のプラグインの欄に出る(`plugin-git-install`)。

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `host.main`(sdd の `scripts/host`) | 上の「scripts/host」 | New | 終了コード 97 と、標準出力の `SKELETON` | — | 1.2 |
| `tests.conftest.use_plugin_files`(web。テスト用の共通コード) | 上の「テスト用の共通コードへの登録」 | New | `("SKELETON",)` | — | 1.2、5.1 |
| `lean_tools.main`(`kiro-lean`) | 上の「lean_install」 | Extended | `install` と `run` のときだけ、終了コード 97 と、標準出力の `SKELETON` | — | 7.1 |
| `yaml_packages.ensure` | 上の「yaml_packages」 | New | `ruamel` を読み込めないときだけ、`PackagesUnavailable("SKELETON")` を出す | — | 7.1 |
| `tests.lean_oracle.LeanOracle`(web。テスト用の共通コード) | 上の「Lean の道具の置き方」 | Extended | 道具が足りないときだけ、`LeanOracleError("SKELETON")` を出す | — | 5.1、5.3 |
| `buildModels`(web の `src/test/lean-oracle.ts`) | 同じ | Extended | 道具が足りないときだけ、`"SKELETON"` を返す | — | 5.1、5.3 |
| `split_baseline.main` | 上の「split_baseline.py」 | New | 終了コード 97 と、標準出力の `SKELETON` | — | 2.1 |
| kiro の今のテストが呼び出す関数や部品(サーバーの API の関数、コマンドの `main`、画面の部品) | 今のまま。動きも変えない | Existing | — | — | 1.1、1.2、1.3、3.1、4.1 |
| web の今のテストが呼び出す関数(`plugin_startup.start`、`conversations.send` など) | 今のまま | Existing | — | — | 5.1、5.3 |

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| git・uv・npm・pytest などの起動(`host.main` の `run`) | `test_host.py`: 手元に作った小さなリポジトリから取得し、リンクを張る 1 件 | 呼ばれたコマンドを記録し、決めた終了コードを返す | 1.2 |
| ファイル(`scripts/host`) | 同じテスト | 一時フォルダ | 1.2 |
| `kiro-lean` と `lake` の起動(`LeanOracle`・`buildModels`) | web の Lean の差分テストが、道具を置いてから実際に走る | テスト用の偽の `kiro-lean` を `PATH` に置く(今あるテストが `lake` でしているのと同じ) | 5.1、5.3 |
| elan・`dpkg-deb` の起動と取得(`lean_install.ensure` の `run`) | なし。取得が約 3.1 GB になるため、kiro を外したイメージのプレビューで確かめる | 呼ばれたコマンドを記録し、あるはずのファイルを一時フォルダに置く | 7.1 |
| `uv` の起動(`yaml_packages.ensure` の `run`) | `test_kiro_boundary_yaml_packages.py`: `ruamel` の無い空の環境で、実際に入れて読み込む 1 件 | 同上 | 7.1 |
| ファイルとロック(`<tools>`) | 専用のテストは無い。上の 2 行の確認(プレビューと `test_kiro_boundary_yaml_packages.py`)の中で、一緒に確かめる | 一時フォルダ | 7.1 |
| ファイル(`split_baseline.py`) | `test_split_baseline.py`: 一時フォルダに作った小さな 2 つのフォルダで 1 回ずつ | なし。1 回だけのスクリプトなので、実際の物で確かめる | 2.1 |
| kiro にすでにある、外部との境界 | 今の `boundary` のテスト | 今のまま | 1.2、4.1 |

### Items

**sdd の道具(`host.main`)**
- `lint` が kiro のファイルを実際に見る。対象が 0 個なら 1 を返す(1.2)
- `setup` が、`host.json` のコミットを取得し、kiro のリンクと依存を用意する。もう一度走らせても同じ結果になる(1.2)
- `test` が、選んだ部分だけを決めたコマンドで走らせ、1 つでも失敗すれば 1 を返す(1.2)
- 用意ができていないとき、コミットが違うとき、取得に失敗したときは、2 と直し方を返す(1.2)

**kiro の今のテスト(sdd で走らせる)**
- サーバー、画面、Lean、スキルの動きを試すための道具(`trials`)の各テストと lint が、`scripts/host test` で全部通る。テストの数は、写した web のコミットで数えた数に、sdd で加えた数を足し、消した数を引いた数と同じになる。元の SHA には、行の長さの lint の誤りが 2 件ある(`backend/kiro_spec/attention.py` の 1 行目、`backend/tests/test_kiro_conversation.py` の 235 行目)。sdd では直さず、2 回目の取り込みの前は、この 2 件だけを既知の誤りとする。2 回目の取り込みのあとは、誤りを 0 件にする(1.1、1.2、4.1)
- kiro の名前、スキルの呼び名、プラグインの形を確かめる今のテストが、変えずに通る。一覧のファイルのテストは、sdd の場所を見るように直す(1.3、3.1、3.3)

**消すテスト**: `test_kiro_boundary_sync_installed.py`(写しが無くなる)と、`test_kiro_boundary_image_step.py`(web のイメージに入れる手順が無くなる)。

**web のテスト用の共通コード(`use_plugin_files`)**
- 登録したモジュールが、テストごとに本体と同じメモリ上の実装に替わり、終わると元に戻る(1.2)
- 登録したフォルダは読めて、書けない。登録が無ければ、本体のモジュールだけが替わる(1.2、5.1)

**Lean の道具(`LeanOracle`・`buildModels`)**
- 道具が無いと `kiro-lean init` を 1 回だけ呼び、続けてビルドする。そろっていれば呼ばない(5.3)
- `kiro-lean` が無いと、理由を示して失敗する(5.1、5.3)

**無ければインストールする動き(`lean_tools.main`・`yaml_packages.ensure`)**
- 使える版の Lean と `bwrap` があれば、何も取得せずに、その場所を `PATH` に加えてコマンドを走らせる(7.1)
- 無ければ、プロジェクトが指定する版の Lean を取得してからコマンドを走らせる。2 回目は取得しない(7.1)
- ハッシュが違う、取得に失敗した、対応していない環境のときは、インストールできなかった物の名前と、その理由を出して失敗し、インストールの途中でできたファイルを残さない(7.1)
- 同時に 2 つ呼んでも、取得は 1 回だけになる(7.1)
- YAML のパッケージを入れられなくても、サーバーのコードは読み込める。YAML を使う API は 503 と理由を返し、入れられるようになると、再起動なしで使える(7.1)
- `ruamel` があれば何もせず、無ければ入れてから、C で書かれた読み取り用の拡張モジュールも読み込める(7.1)

**今の仕様の分割(`split_baseline.main`)**
- `finish` の結果に、移す要件の全部が元の番号と本文のまま入り、残す要件が入らない。書き換えた R-1 は、反映したあとの文になる(2.1)
- このスペックが反映される前は、`finish` も `remove` も、何も書かずに 1 を返す。`remove` は、要件を書き終えてフォルダを消す途中で止まったあとのやり直しも、エラーにする(2.1)
- `remove` のあと、web には残す要件だけがあり、4 つのフォルダが無い。どちらの結果も `kiro-baseline check` に通る(2.1)

**web から外したあとの確認**
- web のサーバーと画面のテスト、lint、Lean の検査、`kiro-quality check --phase final` が、インストールした kiro のコマンドで通る。kiro のテストが無くなって web のカバレッジが基準を下回ったら、基準を下げずにテストを足す(5.1、5.3)
- `git ls-files` に、消すと決めた物が無い。次の物を除いて、`app/plugins/kiro` や `kiro_spec` を指す文が残っていない: 過去のスペックとこのスペックのフォルダ、調査の記録、ロードマップ、5 つの機能の今の仕様(最後の検証のあとに、4 つは web から消し、`lean-model` は一部の要件だけを残す)。過去のスペックのフォルダは、外す前と同じだけある(2.2、5.1)
- できたイメージに、`/opt/app/plugins/kiro`、`/usr/local/bin` の kiro のコマンド、`/opt/elan`、`lean`・`lake`・`bwrap` のコマンド、`ruamel` のパッケージが無い(5.2)

**プレビューと本番で確認する物**(結果を `cutover.md` に書く)
- 設定の画面で sdd-orchestrator を指定してインストールし、再起動すると、「動いている物」がインストールした kiro の版になる(3.2)
- 新しい会話で `/kiro:spec-status` が動き、`kiro-root` がインストールした場所を出す。統括のスキルから、役割ごとのエージェントを 1 つ呼べる。QA の記録に誤りのある質問を書くと、フックが知らせる(3.2)
- スペックの一覧、書類、QA、ドキュメント、設定の画面を、PC と 390x844 の幅で開ける(4.1)
- 試しのスペックで、画面から質問に答え、要件を承認でき、ファイルに記録される。外す前と外したあとの両方で行う(4.1、6.1)
- 切り替えの前からある「スペックを進めている会話」の表示が残っている(4.1、6.1)
- Claude Code で `/plugin marketplace add LdKybe/sdd-orchestrator` と `/plugin install kiro@sdd-orchestrator` を行うと、スキルとエージェントが一覧に出る(3.3)
- kiro と、kiro だけが使う物の無いイメージのプレビューで、kiro をインストールして質問に答えると、記録に書かれる。web の `lean/check` を走らせると、Lean と bubblewrap がインストールされ、終了コード 0 になる。2 回目と、再起動のあとは、取得せずに走る(5.3、7.1)
- `cutover.md` に本番の結果がそろってから、外すコミットが main に入っている(6.2)

## Security Considerations
- kiro がインストールする物は、取得した内容を SHA-256 で確かめる。Lean の本体は elan が取得する。elan は中身のハッシュを確かめないので、GitHub との HTTPS の通信を信頼する(今のイメージのビルドと同じ)。
- sdd は非公開のリポジトリにする。取得には利用者の PAT を使い、`host.json` や記録に認証情報を書かない。
- web には、README にある環境の説明が入っている。sdd の `.host/` は git の管理から外し、sdd に web の中身を誤ってコミットしない。
- 取り込むコミットを push する前に、鍵や個人の情報が入っていないかを確かめる。

## Performance & Scalability
- `scripts/host setup` は、2 回目からは、`host.json` で指定したコミットだけを取得する。依存パッケージは、`uv` と `npm` のキャッシュにある物を使う。
- Lean のインストールは約 40 秒で、約 3.1 GB を使う。初めて使うときの 1 回だけで、Lean の版を変えると、新しい版のインストールがもう 1 回必要になり、使う容量もその分増える。古い版の消し方は `lean-tools/README.md` に書く。
- サーバーと画面のテストは、部分を分けて並列に走らせられる。試したときは、どちらも 30 秒ほどで終わった。

## Migration Strategy

始める条件は、次の 4 つである。条件ごとに、いつまでに要るかが違う。今の状態と確かめ方は `HANDOFF.md` に書く。
1. (タスク 1.5 の前。済み)今の仕様を今のソースに合わせる `baseline-source-sync` が main に入っている。移す 5 つの機能と、web に残る `agent-role-tools`・`agent-worktrees`・`work-records` のすべてで、`kiro-baseline check` が終了コード 0 になる。
2. (準備のタスクの前。済み)`plugin-git-install` が本番に反映され、今の仕様への反映も済んでいる。
3. (タスク 2 の前)利用者が GitHub に空の非公開リポジトリ `sdd-orchestrator` を作り、PAT の対象(Contents の読み書き)に加えている。
4. (タスク 2 の前)Web チャットに `sdd-orchestrator` のプロジェクトを追加してあり(利用者が「プロジェクト」の「追加」から行う)、そのプロジェクトで kiro のプラグインが有効になっている。

`keep-existing-behavior` は待たずに始め、タスク 4 の前に、2 回目の取り込み(タスク 1.6 と 3.5)で 1 回だけ写す。`quality-check-speed` は、kiro を移したあとに sdd で行う。

順番は「System Flows」の切り替えのとおりである。最終の検証が `GO` になったあとに、次のことを行う。検証の対象にはならない作業なので、タスクには入れず、ここと `HANDOFF.md` に書く。
1. web で、このスペックを今の仕様に反映する(`/kiro:reflect`)。先に反映されたスペックがあるためにエラーになったら、kiro の決まり `rules/baseline.md` のとおりに、差分を読み直してから `baseline_acknowledged` を書き、もう一度走らせる。
2. sdd の会話で、`host.json` のコミットを、手順 1 の反映が済んだあとの web のコミットに変え、`split_baseline.py finish` を走らせる。それまで、sdd の今の仕様を変えるスペックを反映しない。
3. web の会話で、sdd に入ったことを確かめてから、`split_baseline.py remove` を走らせる。
4. 両方で `kiro-baseline check` を通し、コミットする。sdd にあるこのスペックの写しを消す。
