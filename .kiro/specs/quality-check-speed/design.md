# Design Document: quality-check-speed

## Overview

**Purpose**: この変更は、kiro のスキルでスペックを進める利用者の、品質検査(カバレッジ、ミューテーションテスト、関数の大きさ)の待ち時間を短くする。品質の基準と、はかる範囲は変えない。

**Users**: 実装者、レビューをする役、最終検証者が、`kiro-quality check` を起動するときに使う。利用者は、報告に載る計測ごとの時間で、短くなったかを確かめられる。

**Impact**: いまの `kiro-quality check` は、起動のたびに全部の計測をはかる。変更のあとは、入力が前と同じ計測に、保存した結果を使う。生き残り(ミューテーションテストで、試験が気づかなかった書き換え)を直している間は、指定 `--fail-fast` を付ければ、生き残りがまだあることが早く分かる。実装のスキルは、最終の検証に渡す前に、同じ品質検査を自分で通す。

### Goals
- 入力が同じ計測を、やり直さない。途中で止まったあとも、済んだ計測をやり直さない。
- 生き残りが残っていることを、全部の計測を待たずに返せる。
- 生き残りを、最終の検証の前に、実装者が見つけて直す。
- 計測ごとの時間と、保存した結果を使ったかどうかが、結果と報告で分かる。
- このリポジトリ(以下 sdd)の `kiro-spec` のカバレッジを、いまの 7 割以下の時間ではかる。

### Non-Goals
- 基準とはかる範囲を変えること。変わった試験に関わる関数だけをはかり直すこと。
- 途中で止まったミューテーションテストを、続きからはかること。
- 対象ごとの計測を同時に走らせること。
- web(agent-web-developer)の設定を変えること。web で書く設定の書き方だけを、この文書に残す。

## Boundary Commitments

### This Spec Owns
- `kiro-quality check` の中の、計測ごとの結果の使い回し。鍵(同じ計測かどうかを見分け、保存した結果を探すための値)に何を入れるか、保存する結果の形、使ってよい結果の選び方
- `kiro-quality check` の新しい指定 `--fresh` と `--fail-fast`、結果の JSON の `measurements`
- `.kiro/settings/quality.yaml` の対象のキー `inputs` と `versions`
- 品質検査の道具が残した物の片付け
- 引き渡しの前の品質検査の手順(実装のスキルと `rules/quality-gate.md`)
- 見逃しうる物の一覧(`rules/quality-gate.md`)
- sdd の `quality.yaml` と、その対象が使う入力の範囲(`checks.yaml` の `kiro-backend`)
- Lean のモデル `MeasureReuse`

### Out of Boundary
- 入力の範囲の中身を数える方法、範囲の設定 `checks.yaml` の形、記録の置き場と片付け(verification-record が持つ)
- 品質検査 1 回の全体の結果の使い回しと、同じ検査を 2 つ起動したときの順番待ち(verification-record の `kiro-check` が持つ)
- 変えた関数の選び方(`scope.py`、モデル `MutationScope`)と、合否の規則(`gate.py`、モデル `QualityGate`)
- 品質の設定の画面(quality-settings-screen が持つ)
- web の `quality.yaml` と `checks.yaml`

### Allowed Dependencies
- 依存の向きは `model → settings → adapters → inputs → reuse → runner → result → cli` である。左の物だけを import する。いまある `diff`・`functions`・`scope`・`gate`・`exclusions` の向きは変えない。
- verification-record の部品は、`kiro_spec.checks.parts` だけを使う。`checks/` のほかのモジュールは import しない。記録のフォルダを直接読み書きしない。
- `parts` を import するのは `inputs` と `reuse` だけにする。
- 新しいパッケージは足さない。

### Revalidation Triggers
- `parts` の関数の形や、`fingerprint` が何を数えるかが変わったとき → 使い回しの条件を確かめ直す
- `quality.yaml` の対象のキーの形を変えたとき → web の設定と、quality-settings-screen が手書きの部分を残すことを確かめ直す
- `measurements` の形を変えたとき → review と validate-impl の報告を確かめ直す
- mutmut か StrykerJS の版を上げて、作るフォルダの形が変わったとき → 片付けを確かめ直す
- 結果に関わる処理を、パッケージ `kiro_spec` の外に置いたとき → 「コマンド自身のコード」の数え方を直す

## Architecture

### Existing Architecture Analysis
- `cli.main` が引数を読み、`runner.check` が対象ごとに、カバレッジ、ミューテーションテスト、関数の大きさの順ではかる。合否は `gate.judge_all` が決める。この形は残す。
- `_Run.once` が、同じ起動の仕方の道具を、コマンド 1 回の中で 1 度だけ走らせている。2 つの対象が 1 回の道具の実行を共用する場合(web のバックエンド)があるので、残す。
- 道具の起動は、どれも `adapters.base.spawn_tool` を通る。ファイルの読み書きは `kiro_spec.files` を通る。テストは、この 2 つを偽物に替えている。同じ所を使う。
- mutmut のアダプターは、結果のフォルダに `mutmut-stats.json` があるときだけ、そのフォルダを消す。mutmut はこのファイルを、準備の終わり近くに書く。準備の途中で止まると、次からは消せず、「確かめられなかった」(道具の結果を読み取れず、合否を判定できない)という結果が続く。

### Architecture Pattern & Boundary Map

```mermaid
graph TB
    Cli[cli] --> Runner[runner]
    Runner --> Gate[gate]
    Runner --> Scope[scope and functions]
    Runner --> Reuse[reuse]
    Reuse --> Inputs[inputs]
    Inputs --> Adapters[adapters]
    Runner --> Adapters
    Reuse --> Parts[checks parts]
    Inputs --> Parts
    Adapters --> Tools[test tools]
```

- **形**: はかる順番と数え方は `runner` に、入力を集めることは `inputs` に、結果を選んで保存することは `reuse` に置く。
- **verification-record との境**: `parts` だけである。`parts` は保存する中身を解釈せず、こちらは置き場の形に頼る処理を入れない。
- **steering との関係**: `kiro_spec` は本体を読み込まない純粋なパッケージのままである。直す場所は `plugins/kiro/` と、sdd の設定だけである。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| CLI | Python 3.11 以上(プラグインの Python) | `kiro-quality` | 新しい依存は無い |
| 計測の道具 | coverage.py 7.18、mutmut 3.10、StrykerJS 10.1 | はかる | coverage.py は `COVERAGE_CORE=sysmon` で走らせる(sdd) |
| 保存 | verification-record の `parts` | 結果と、直前の生き残りを残す | 置き場は git の共有のフォルダの下 |

## Design Decisions

### 保存するのは、道具の結果を読み取った物にする
- **Decision**: 保存するのは、合否でも数えた数でもなく、道具の結果を、道具によらない共通の形に直した物(ファイルごとの通った行と通っていない行、書き換えごとの状態、関数の大きさの違反)である。数えることと合否は、保存した結果を使うときも、毎回いまのコードで行う(1.1、1.8)。
- **Why**: 基準や数え方が、はかったときと使うときでずれない。
- **Not chosen**: 合否を保存する方法。基準を変えたときに、古い基準の合否が返る。

### 計測の鍵には、結果を変えうる物を全部入れる
- **Decision**: 鍵に入れる物は、「Data Models」の表のとおりである。1 つでも違えば、別の計測とみなし、はかる範囲の全部をはかり直す(1.2、1.3、1.4)。
- **Why**: 試験だけが変わったときも、変わっていないファイルの試験の動きが変わることがある。関わる関数だけのはかり直しでは、それを見逃す。
- **ソースは、`inputs` に書かれていなくても鍵に入れる**: 対象のソースは、`inputs` の範囲に入っているかどうかによらず、必ず鍵に入れる。`inputs` にソースの範囲を書き忘れても、直したソースに古い結果が返らないようにするためである。
- **Not chosen**: カバレッジの基準(`threshold`)を鍵に入れる方法。基準は結果を変えず、合否は毎回出し直すので要らない。

### はかる範囲は、いまの決め方で求めた結果をそのまま鍵に入れる
- **Decision**: 比較の起点にするコミットと、比較先のコミット(`--head`)は、SHA ではなく、そこから求めたはかる範囲(ファイル、関数の名前と行)として鍵に入れる。変えた関数を選ぶ処理は、保存した結果を使うときも毎回行う。TypeScript で関数の位置を調べる oxlint の起動も、この処理に含む(1.3)。
- **Why**: 書類だけのコミットを足しても、計測の結果は変わらない。frontend-mutation-scope が決め方を変えても、範囲が変われば鍵が変わる。

### 道具の版は、確認のコマンドと `versions` の出力で見分ける
- **Decision**: 道具があるかを確かめるコマンド(`probe`。省けば `command` に `--version` を付けた物)の標準出力と、対象に書いた `versions` のコマンドの標準出力を、鍵に入れる。どちらも空なら、版が分からないものとし、保存した結果を使わず、保存もしない。`versions` のコマンドが失敗したときも同じである(1.3)。
- **Why**: `parts` には、版を受け取る引数が無い。版は使う側が鍵に入れる決まりである。mutmut、StrykerJS、ruff、oxlint、vitest は、いまの確認のコマンドで版が出る。`pytest` を使うカバレッジの確認は何も出さないので、版を出す形に書き直すか、`versions` を書く。
- **Not chosen**: 版が分からないまま使い回す方法。道具を入れ替えても古い結果が返る。`uv.lock` などのファイルだけで見分ける方法。インストールをし忘れて、実際に入っている道具の版がファイルの記載と違っていても、気づけない。

### git が無視する物の違いは、`versions` の出力で見分ける
- **Decision**: sdd の対象 `kiro-spec` の `versions` に、`.host/` のコミット、`uv` と `node` の版、`.host/` の Python の版を出すコマンドを書く。Lean の道具の写し(`lean/OracleLib.lean` など)のハッシュを出すコマンドも書く(7.2)。
- **Why**: `.host/` は git の管理に入らないので、入力の範囲には数えられない。`host.json` は範囲に入れるが、それだけでは、`host.json` を変えて `scripts/host setup` を忘れたことが分からない。Lean の道具の写しも、git が無視するが、差分テストのプログラムの一部になる。

### コマンド自身のコードは、パッケージ `kiro_spec` の全部とする
- **Decision**: いま動いている `kiro_spec` のフォルダにある `.py` の全部の中身と、コマンドを動かしている Python の版を、鍵に入れる(1.3)。中身は、コマンドの起動の初めに 1 回だけ読む。結果を保存する直前にもう一度読み、違えば保存しない。
- **Why**: 品質検査は、`quality/` の外(`files.py`、`checks/` など)も使う。使う物だけを並べると、並べ忘れたときに古い結果が返る。初めに読んだ値を使うのは、計測の間にコードを直したとき、古いコードで読み取った結果を、新しいコードの物として残さないためである。
- **Not chosen**: プラグインの `version`。開発の途中では変わらない。

### はかる前とあとで、入力を取り直して比べる
- **Decision**: 道具を起動する直前と、結果を読み取った直後に、入力を集める。違えば、その計測の結果は合否には使うが、保存しない(1.5)。止まった計測が残した StrykerJS の作業用のフォルダは、全部の対象の分を、初めの入力を集める前に片付ける。2 つの対象が 1 回の道具の実行を共用するときは、その 1 回の実行の前とあとで、両方の対象の入力を集める。実行が終わったら、両方の対象の結果をすぐに保存する。
- **Why**: あとの対象が自分の番になってから、はかる前の入力を集めると、もう終わった実行の間の変更に気づけない。保存を自分の番まで待つと、その間に止まったとき、済んだ計測をやり直すことになる。

### 試験が失敗したときのカバレッジの結果は、保存しない
- **Decision**: カバレッジの道具が 0 以外の終了コードで終わったときは、報告が読めれば、いまと同じように合否に使う。ただし「終わりまではかれた」とはみなさず、保存しない。`note` に理由を載せる(1.1、1.6)。
- **Why**: 落ちた試験があると、カバレッジの数字は低く出る。それを保存すると、道具のインストール忘れのような、入力に数えない原因を直したあとも、低い数字が返り続ける。
- **Not chosen**: 確かめられなかったとして、不合格にする方法。いまは合否に使っているので、合否の基準が変わる。

### 1 つの作業フォルダでは、計測を 1 つずつ行う
- **Decision**: カバレッジかミューテーションテストをはかる実行は、初めに、作業フォルダの最上位のフォルダのロック(`files.lock_polling`)を取り、終わるまで持つ。取れなければ、待っていることを標準エラーに 1 行で出し、取れるまで待つ。道具の子プロセスには、ロックを引き継がせる。関数の大きさだけをはかる実行(既定のタスクの検証)は、ロックを取らない(1.5、3.3)。
- **Why**: 2 つの実行が重なると、道具のフォルダと報告を取り合い、混ざった結果になる。いまは、その 1 回の結果が違うだけで済む。保存するようになると、混ざった結果が使われ続ける。`kiro-quality` だけが強制終了して、道具が走り続けている場合もあるので、子プロセスにもロックを持たせる。
- **順番**: コマンド自身のコードを読む、設定を読む、ロックを取る、コミットの解決と設定の読み取りをやり直す、残った物を片付ける、入力を集める、の順に行う。待っている間に設定やコミットが変わっても、古い物で合否を出さないためである。
- **ロックと片付け**: StrykerJS の作業用のフォルダを片付けるのは、ロックを取れた実行だけである。関数の大きさだけをはかる実行と、ロックを取る操作に失敗した実行は、消さない。走っている計測のフォルダを消さないためである。mutmut の結果のフォルダは、ロックを取れたかどうかによらず、いまと同じように、mutmut を起動する直前に片付ける。片付けないと、前の結果を読むおそれがあるためである。
- **道具の止め方**: 道具は、新しいプロセスグループで起動する。時間切れのときと、`kiro-quality` が終了させるシグナル(SIGINT・SIGTERM・SIGHUP)を受けたときは、グループの全部を止め、終わるのを待つ。直接の子は `uv` や `npx` なので、それだけを止めると、本体が走り続けて、次の計測に混ざる。
- **終わるとき**: `runner` は、受け取ったロックのファイル記述子を、`flock` の `LOCK_UN` で解除してから閉じる。試験が裏に残したプロセスがあっても、次の実行は待たされない。ファイル記述子が無い(メモリの中のロックの)ときは、解除も引き継ぎもしない。
- **Cost**: `kiro-quality` が強制終了し、残った道具が終わらないときは、次の実行が待ち続ける。待っていることを知らせる行に、残ったプロセスを止めれば進むと書く。どの計測でも保存した結果を使える実行も、先の実行が終わるまで待つ。使えるかどうかは、入力を集めるまで分からないためである。
- **Not chosen**: ロックのファイルを作る方法。フォルダそのもののロックで足りるので、置き場も片付けも要らない。取れないときに、保存せずにはかる方法。先に走っている実行が、混ざった結果を保存する。

### 使えないときは、理由を載せてはかる
- **Decision**: 入力を集められないとき(範囲の名前が `checks.yaml` に無い、設定が誤っている、版が分からない、など)は、はかって合否を出し、`measurements` の `note` に理由を載せる。不合格にはしない(1.6、1.10)。
- **Why**: 使い回しは速くするための物で、合否の条件ではない。理由を載せないと、設定の書き間違いで使われていないことに、だれも気づかない。

### 不合格を早く返すために、生き残りのあった関数だけを先にはかる
- **Decision**: `--fail-fast` のとき、対象の順に、直前の計測で生き残りのあった関数のうち、いまのはかる範囲に入る物だけを先にはかる。生き残りが残っていれば、そこで止まる。残っていなければ、残りの計測を続け、ミューテーションテストは、はかる範囲の全部をはかる(2.1、2.2、2.4)。先にはかった範囲がはかる範囲と同じなら、2 度はからず、その結果を使う。
- **Why**: 生き残りを直しきれていないことが、いちばん短い時間で分かる。残っていないときに範囲の全部をはかるのは、直したことで、別の関数の生き残りが出ることがあるためである。
- **Cost**: 直しきれていたときは、ミューテーションテストの準備の時間(sdd で約 3 分)が 1 回増える。
- **Not chosen**: 先にはかった分と残りの分を、別々にはかって合わせる方法と、道具のフォルダを残して準備を省く方法。どちらも速くなるが、道具が残した物を合否に使わないという決まり(3.3)を、確かめにくくする。

### 直前の生き残りは、作業フォルダと対象ごとに、`parts` で残す
- **Decision**: ミューテーションテストの確かめられた結果が出るたびに、生き残りのあった関数の、名前と、その関数があるファイルのパスを保存する。鍵は、作業フォルダの絶対パスと対象の名前である。生き残りが無かったことも保存する。確かめられなかった計測では、書き換えない(2.1)。
- **Why**: `parts` の記録は、作業フォルダの間で共有される。鍵に作業フォルダを入れないと、別の仕事の生き残りを先にはかる。関数を行でなく名前で覚えるのは、直すと行がずれるためである。同じ名前の関数が 1 つのファイルに 2 つあれば、どちらもはかる。
- **Not chosen**: 作業フォルダの中にファイルを作る方法。プロジェクトの `.gitignore` を変えてもらうことになる。

### 道具のフォルダには、起動の前に、`kiro-quality` が作ったことを示す目印のファイルを置く
- **Decision**: mutmut を起動する前に、結果のフォルダの中身を次の順で片付ける(3.4、3.5)。
  1. フォルダが無ければ作る。空なら、そのまま使う。
  2. 中身があるのに、目印のファイル `.kiro-quality` も `mutmut-stats.json` も無ければ、これまでどおり何も消さず、理由を返す。
  3. 目印のファイルを置く。そのあとで、目印のほかの中身を全部消す。消せない物が残れば、mutmut を起動せず、理由を返す。
- **Why**: 準備のどの段階で止まっても、片付けの途中で止まっても、目印が残るので、自分が作ったフォルダだと分かる。mutmut は、すでにあるフォルダにも書き込める。消し残しを見逃さないのは、mutmut が、残っていた前の結果を読み込むことがあるためである。
- **StrykerJS**: 作業用のフォルダ `.stryker-tmp` の下の、`sandbox-` に英数字 6 文字が続く名前のフォルダだけを消す。StrykerJS がこの形の名前で作るためである。途中で止まると残り、次のカバレッジの試験に混ざることがあるので、どの道具よりも先に、全部の対象の分を消す。消すのは、道具の `cwd` の下の `.stryker-tmp` だけである。`backup-` で始まるフォルダは、直す前のソースの写しなので消さない。設定で別の作業用のフォルダを使うプロジェクトでは、自分が作った物か確かめられないので、何もしない。
- **報告のファイル**: カバレッジと StrykerJS の報告は、いまも起動の前に消している。壊れたファイルが残っていても、読まれることは無い。
- **Not chosen**: mutmut の作るファイルの名前から見分ける方法。どの段階で止まったかによって、残っているファイルが違う。

### 途中で止まった計測は、保存しないことで見分ける
- **Decision**: 結果は、計測が 1 つ終わるたびに、すぐ保存する。始まりの記録は残さない。止まった計測は、結果が無いので、次の起動で最初からはかる(3.1、3.2、3.3)。

### 計測ごとの時間は、新しい一覧 `measurements` に載せる
- **Decision**: 結果の JSON の最上位に、計測ごとの 1 行を並べた `measurements` を足す。対象ごとの欄の、いまあるキーは変えない。不合格を早く返したときだけ、対象の欄の `status` に、新しい値 `partial` と `not_run` が出る(2.3、5.1、5.2)。
- **Why**: 報告は、この一覧を写すだけで済む。いまの欄を読んでいる物に影響しない。

### 引き渡しの前の品質検査は、既存の動作の確認(`kiro-behavior`)より先に行う
- **Decision**: 実装のスキルは、全部のタスクを終えたあと、品質検査、`kiro-behavior` の順に行う。`kiro-behavior` でソースか試験を直したら、品質検査をもう一度走らせる(4.1、4.6)。
- **Why**: `kiro-behavior` の記録は、ソースが変わると取り直しになる。生き残りの直しでは、試験もソースも変わる。

### 保存した結果を書くのは、コマンドだけにする
- **Decision**: `rules/quality-gate.md` に、エージェントが保存した結果のファイルを書いたり、書き換えたりしてはいけないと書く。使ったことは `measurements` に必ず出し、報告に載せる。
- **Why**: 置き場は、エージェントも書ける場所である。書けないようにする方法は、同じ権限で動くコマンドには無い。
- **Not chosen**: 最終の検証で必ず `--fresh` を付ける方法。実装者がはかった結果を使えず、短くする効果がほとんど無くなる。

### sdd の `kiro-spec` の入力には、画面を除いた範囲を、新しい名前で定義して使う
- **Decision**: sdd の `checks.yaml` に、範囲 `kiro-backend`(`plugins/**` と `.claude-plugin/**`。`plugins/kiro/frontend/**` は除く)を足す。対象 `kiro-spec` の `inputs` は、`runner`、`kiro-backend`、`lean` とする(7.2、7.3)。verification-record の範囲 `quality` には、`.kiro/settings/checks.yaml` を足す。検査 `quality` の `inputs` には、`kiro-backend` も足す。
- **Why**: verification-record の範囲 `plugin` は、画面も含む。それを使うと、画面だけの変更でカバレッジをはかり直すことになる。`checks.yaml` を検査 `quality` の入力に数えるのは、計測の範囲を直したときに、`kiro-check` が前の全体の結果を返さないようにするためである。検査 `quality` から `kiro-backend` を指すのは、この範囲を狭めた変更を、`kiro-check narrowed` に出すためである。中身は `plugin` に含まれるので、検査 `quality` の入力は増えない。
- **確かめたこと**: 画面のフォルダを外して `plugins/kiro` のテストを全部走らせ、結果が変わらないことを見た(`research.md`)。実装では、範囲の外を全部消した写しで、もう一度確かめる。

### 変更の大きさを large に上げる
- **Decision**: 変更の大きさを `standard` から `large` に上げる。
- **Why**: `quality.yaml` の新しいキー `inputs` と `versions` は、別のリポジトリの web が自分の設定に書き、quality-settings-screen が編集するファイルにも入る。こちらだけでは変えられない形で、`change-size.md` の「外との約束」と「機能をまたぐ」に当たるか迷う。迷うときは `large` とする決まりである。
- **Not chosen**: `standard` のまま進める方法。要件の段階では、この 2 つのキーが web の設定に入ることを考えに入れていなかった。

## File Structure Plan

### Directory Structure
```
plugins/kiro/backend/
├── kiro_spec/quality/
│   ├── inputs.py                          # 計測の入力を集める。範囲の中身、版、コマンド自身のコード (1.3, 1.5, 1.9, 1.10)
│   └── reuse.py                           # 使ってよい結果を選ぶ、保存する、直前の生き残りを覚える、先にはかる関数を選ぶ (1.1, 1.2, 1.4〜1.7, 2.1, 3.1, 3.2)
└── tests/
    ├── test_kiro_quality_reuse.py         # 使い回し、途中で止まったあと、時間 (1.1〜1.10, 3.1〜3.3, 5.1, 5.2)
    ├── test_kiro_quality_fail_fast.py     # 不合格を早く返す指定 (2.1〜2.6)
    ├── test_kiro_measure_reuse_lean.py    # モデルとの差分テスト (1.1〜1.7, 2.1〜2.6, 3.1〜3.3)
    └── test_kiro_boundary_quality_reuse.py  # 本物の git・道具の代わりをするスクリプト・ファイル (1.1, 1.2, 3.4)
lean/Models/MeasureReuse/                  # モデル。設計で書いた (1.1〜1.8, 2.1〜2.6, 3.1〜3.3)
```

### Modified Files
- `plugins/kiro/backend/kiro_spec/quality/cli.py` — 指定 `--fresh`・`--fail-fast` と、`deps`(時計、git、コードの場所)を受ける(1.7、2.1、5.1)
- `plugins/kiro/backend/kiro_spec/quality/runner.py` — はかる順番、不合格を早く返すこと、`measurements` を作ること。計測は `reuse` を通す。作業フォルダのロックを持つ(1.2、1.8、2.1〜2.6、3.1、3.2、5.1、5.2)
- `plugins/kiro/backend/kiro_spec/quality/result.py` — 結果の JSON と、人が読む要約に、計測ごとの時間、保存した結果を使ったこと、行わなかった計測を足す(2.3、5.1、5.2)
- `plugins/kiro/backend/kiro_spec/quality/model.py`・`settings.py` — 対象の `inputs` と `versions` を読み、形を検査する。`inputs` を狭めた変更を見つける(1.9、1.10)
- `plugins/kiro/backend/kiro_spec/quality/adapters/base.py` — 確認のコマンドの標準出力も返す。道具より先に片付けを行う関数、子プロセスへのロックの引き継ぎ、プロセスグループでの起動と止め方を足す(1.3、3.3、3.4)
- `plugins/kiro/backend/kiro_spec/quality/adapters/` の `coverage_json.py`・`lcov.py`・`ruff.py`・`oxlint.py` — 確認の返り値の形を合わせる。カバレッジの道具の終了コードも返す(1.3、1.6)
- `plugins/kiro/backend/kiro_spec/quality/adapters/mutmut.py`・`stryker.py` — 止まった計測が残した物の片付け(3.3、3.4、3.5)
- `plugins/kiro/backend/tests/quality_project.py` — 途中で止まる道具、進められる時計、verification-record の偽の git を使えるようにする
- `plugins/kiro/backend/tests/` のいまある品質検査のテスト — `measurements` が増えた分を直す(5.1、5.2)
- `plugins/kiro/backend/setup.cfg` — 本物のプロセスを使う新しいテストが、mutmut の写しの中で動かないときだけ、そのテストを外す(4.1)
- `plugins/kiro/skills/impl/SKILL.md` — 引き渡しの前の品質検査。Final Validation の前と、引き渡しの報告に書く内容(4.1、4.2、4.3、4.5、4.6)
- `plugins/kiro/agents/implementer.md` — 報告に書く内容に、引き渡しの前の品質検査の結果を足す。最終の検証の NO-GO を直したあとにも行うことを書く(4.1、4.3)
- `plugins/kiro/skills/review/SKILL.md` — 6.5 と報告の `QUALITY_MEASUREMENTS`(5.3)
- `plugins/kiro/skills/validate-impl/SKILL.md` — D.7 と報告の `QUALITY_MEASUREMENTS`。実装者の報告した合否を使わないこと(4.4、5.3)
- `plugins/kiro/rules/quality-gate.md` — 新しい指定、`inputs` と `versions`、結果の読み方、保存した結果を使う条件、見逃しうる物の一覧、引き渡しの前の手順、片付けとロックの説明、道具の実行を共用する条件の誤りの直し(3.4、3.5、4.1〜4.6、6.1、6.2)
- `plugins/kiro/templates/settings/quality.yaml` — 見本に `inputs` と `versions` を足し、版を出す確認のコマンドにする(1.9、1.10)
- `plugins/kiro/README.md` — `kiro-quality` の説明に、新しい指定を足す(1.7、2.1)
- `.kiro/settings/quality.yaml`(sdd) — カバレッジのはかり方、`inputs`、`versions`、版を出す確認のコマンド(7.1、7.2)
- `.kiro/settings/checks.yaml`(sdd。verification-record が作る) — 範囲 `kiro-backend` を足し、範囲 `quality` に `checks.yaml` を足す(7.2、7.3)
- `CLAUDE.md`(sdd) — 「途中で止めたあとは、フォルダを消してから走らせる」という文を直す(3.4)
- `lean/lakefile.toml`・`lean/README.md` — モデルの登録(設計で済んだ)

**`main` に入れるときに変える物**: `plugin.json` の 2 つの `version` は、このブランチでは上げない。`main` に入れるときに上げる。

## System Flows

### 計測 1 つの流れ

```mermaid
flowchart TD
    A[計測を始める] --> B{fresh の指定}
    B -->|ある| R[入力を集めて道具を走らせる]
    B -->|無い| C[入力を集めて鍵を作る]
    C --> D{同じ鍵の使える結果}
    D -->|ある| U[保存した結果を使う]
    D -->|無い| R
    R --> E{確かめられたか}
    E -->|いいえ| N[保存しない]
    E -->|はい| F{入力が始まりと同じか}
    F -->|違う| N
    F -->|同じ| S[保存する]
    U --> G[数えて合否に渡す]
    N --> G
    S --> G
```

- 道具があるかどうかの確認と、はかる範囲を決める処理は、いまと同じく、この流れの前に毎回行う。範囲に何も無ければ、道具を走らせず、保存もしない。
- 鍵を作れないときは「同じ鍵の使える結果」が無いものとして進み、保存もしない。

### 不合格を早く返す指定を付けた 1 回

```mermaid
flowchart TD
    A[対象ごとに直前の生き残りを読む] --> B{いまの範囲に入る物}
    B -->|無い| D[次の対象へ]
    B -->|ある| C[その関数だけを先にはかる]
    C --> E{生き残りが残ったか}
    E -->|残った| F[行わなかった計測を載せて不合格]
    E -->|残っていない| D
    D --> G[全部の対象を見たら 残りを全部はかる]
```

- 先にはかる計測も、「計測 1 つの流れ」を通る。同じ中身でもう一度起動すれば、保存した結果で不合格が返る。
- 先にはかる計測が確かめられなかったときは、止まらずに次へ進む。残りの計測で、同じ理由が結果に出る。別の対象の生き残りで止まったときは、確かめられなかった方の対象の、ミューテーションテストの `status` を `unreadable`、`how` を `partial` とし、理由 `mutation_unreadable` も載せる。
- 不合格を早く返すときも、除外コメントと、基準を緩めた変更は調べる。どちらも道具を使わず、すぐ終わる。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 結果を入力と結び付けて保存 | reuse, inputs | `measurements` | 計測 1 つ |
| 1.2 | 同じなら保存した結果を使う | reuse, runner | `measurements` | 計測 1 つ |
| 1.3 | 入力に数える物 | inputs | 鍵の表 | 計測 1 つ |
| 1.4 | 1 つでも変われば全部やり直す | reuse | 鍵の表 | 計測 1 つ |
| 1.5 | 途中で変わったら保存しない | inputs, reuse | `note` | 計測 1 つ |
| 1.6 | 読めない結果を使わない | reuse | `note` | 計測 1 つ |
| 1.7 | 使わない指定 | cli, runner | `--fresh` | 計測 1 つ |
| 1.8 | 同じ基準 | runner, gate | — | 計測 1 つ |
| 1.9, 1.10 | 範囲の名前、書かないとき | settings, inputs | `inputs` | — |
| 2.1〜2.4 | 先にはかる、不合格を早く返す、続ける | runner, reuse | `--fail-fast` | 早く返す |
| 2.5, 2.6 | 指定が無いとき、合格の条件 | runner, gate | — | 両方 |
| 3.1〜3.3 | 止まったあと | runner, reuse | — | 計測 1 つ |
| 3.4, 3.5 | 残った物の片付け | adapters | — | — |
| 4.1〜4.3, 4.5, 4.6 | 引き渡しの前の検査 | impl, quality-gate | 手順の表 | — |
| 4.4 | 自分で起動して決める | validate-impl | — | — |
| 5.1, 5.2 | 時間と、使ったかどうか | runner, result | `measurements` | — |
| 5.3 | 報告に載せる | review, validate-impl | `QUALITY_MEASUREMENTS` | — |
| 6.1, 6.2 | 条件と一覧 | quality-gate | — | — |
| 7.1〜7.3 | sdd の設定 | quality.yaml, checks.yaml | sdd の設定の表 | — |

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies (P0/P1) | Contracts |
|-----------|--------------|--------|--------------|--------------------------|-----------|
| cli | コマンド | 引数、終了コード | 1.7, 2.1 | runner (P0) | API |
| runner | コマンド | はかる順番、`measurements` | 1.2, 1.8, 2.1〜2.6, 5.1, 5.2 | reuse, adapters (P0) | — |
| inputs | 入力 | 鍵に入れる物を集める | 1.3, 1.5, 1.9, 1.10 | parts (P0) | Service |
| reuse | 保存 | 選ぶ、保存する、生き残りを覚える | 1.1, 1.2, 1.4〜1.7, 2.1, 3.1, 3.2 | parts (P0) | State |
| adapters | 道具 | 版の読み取り、片付け | 1.3, 3.3〜3.5 | 道具 (P0) | — |
| settings | 設定 | `inputs` と `versions` | 1.9, 1.10 | — | — |
| スキルと決まり | 文書 | 引き渡しの前の検査、報告、条件と一覧 | 4.1〜4.6, 5.3, 6.1, 6.2 | cli (P0) | — |

### コマンド

#### kiro-quality check

```
kiro-quality check --phase task|final --base <コミット> [--head <コミット>] [--fresh] [--fail-fast]
```

| 指定 | 意味 |
|---|---|
| `--fresh` | 保存した結果を使わず、全部の計測を行う。終わった計測の結果は保存する(1.7) |
| `--fail-fast` | 直前の計測で生き残りのあった関数を先にはかり、残っていれば、残りの計測を行わずに不合格を返す。直前の生き残りが無いか、読めなければ、付けないときと同じ(2.1〜2.4) |

- 2 つを同時に付けてよい。先にはかる分も、保存した結果を使わずにはかる。
- 終了コードの意味は変えない。早く返した不合格も 1 である。
- 実行のしかたは、verification-record の決まり(`rules/check-records.md`)に従う。`kiro-check run --role <役> --spec <スペック> quality -- --phase final --base <起点>` のように、`--` のあとに書く。
- `kiro-check` は、引数が違えば別の検査とみなすので、早く返した不合格が、`--fail-fast` の無い起動に返ることは無い。`kiro-check` の `--fresh` は、`kiro-quality` には伝わらない。両方をやり直すときは、`kiro-check run --fresh … quality -- --phase final --base <起点> --fresh` と書く。

`main(argv, deps)` の `deps` は、テストが差し替える部品を持つ。省くと、本物を使う。`Deps` は `reuse` に置き、`cli` はそれを import する。

```python
class Clock(Protocol):
    def now(self) -> datetime: ...        # UTC のいまの時刻
    def elapsed(self) -> float: ...       # 増え続ける秒。差で時間をはかる
    def pause(self) -> None: ...          # ロックを待つ間の、短い待機

@dataclass(frozen=True)
class Deps:
    clock: Clock = SYSTEM_CLOCK
    git: Git | None = None                # None なら open_parts の既定を使う
    code: Path = PACKAGE                  # コマンド自身のコードのフォルダ。省くと、いま動いている kiro_spec
```

### 結果の JSON

最上位に `measurements` を足す。`version` は 1 のままにする。

```json
"measurements": [
  {"target": "kiro-spec", "measure": "coverage", "how": "saved", "seconds": 0.4,
   "saved": {"at": "2026-12-24T10:00:00Z", "seconds": 160.2}, "note": null},
  {"target": "kiro-spec", "measure": "mutation", "how": "run", "seconds": 402.7, "saved": null, "note": null}
]
```

| キー | 中身 |
|---|---|
| `target`・`measure` | 対象の名前と、`coverage`・`mutation`・`function_size` |
| `how` | `run`(行った)、`saved`(保存した結果を使った)、`partial`(先にはかる分だけの結果がある。はかったか、保存した結果を使ったかは `saved` で分かる)、`not_run`(不合格を早く返したので行わなかった) |
| `seconds` | この実行でかかった秒数。小数 1 桁。範囲を決める時間も含む。`not_run` なら 0 |
| `saved` | 保存した結果を使ったときの、はかり始めた時刻(UTC)と、そのときかかった秒数。使わなければ null。`partial` でも、先にはかる分に保存した結果を使ったなら、ここに載る |
| `note` | 保存した結果を使えなかったか、保存しなかった理由。2 つ以上あれば、1 つの文につなぐ。無ければ null |

- 並ぶのは、対象の順に、カバレッジ、ミューテーションテスト、関数の大きさである。
- その検証で行わない計測(`status` が `unused`・`skipped`・`empty`・`tool_missing`)は並べない。不合格を早く返すときは、道具があるかを確かめていない計測も `not_run` として並べる。
- 2 つの対象が 1 回の道具の実行を共用したときは、先の対象に時間を載せ、あとの対象は秒数が 0 に近くなる。どちらも `run` である。
- `--fail-fast` を付けて、先にはかる分のあとに残りの計測も行ったとき、ミューテーションテストの秒数は、先にはかった分との合計である。`how` と `saved` は、範囲の全部をはかった方の物である。
- 不合格を早く返したとき、対象の欄の `status` は、先にはかった対象のミューテーションテストが `partial`、ほかの行わなかった計測が `not_run` になる。先にはかった関数がはかる範囲の全部だったときは、`partial` でなく `measured`、`how` は `run` か `saved` になる。`not_run` の計測は、不合格の理由(`reasons`)を増やさない。道具があるかを確かめていなくても、`*_tool_missing` は出さない。`partial` の欄の `killed`・`survived`・`survivors`・`range` は、先にはかった関数だけの物である。
- 要約(標準エラー)には、計測ごとの秒数と、保存した結果を使ったこと、行わなかった計測、`note` を 1 行ずつ足す。合格のときも出す。

### inputs と reuse

| Field | Detail |
|-------|--------|
| Intent | 鍵を作り、使ってよい結果を選び、終わった計測の結果を残す |
| Requirements | 1.1〜1.7, 1.9, 1.10, 2.1, 3.1, 3.2 |

**Responsibilities & Constraints**
- `inputs` は、対象と計測について「Data Models」の鍵の値を集める。集められなければ、理由を返す。
- `reuse` は、`parts` の `area` に `measures` を使う。
- 使ってよいのは、鍵が同じで、決まった形で読める、いちばん新しい記録である。確かめられなかった結果は保存しないので、記録には無い(1.6)。
- ミューテーションテストで、範囲の書き換えに結果の付いていない物があって、確かめられなかったと数えたときも保存しない。カバレッジの報告に、範囲のファイルが載っていないときも同じである。

**Dependencies**
- Outbound: `kiro_spec.checks.parts` — 中身のハッシュ、鍵、保存、読み出し (P0)

**Contracts**: Service [x] / API [ ] / Event [ ] / Batch [ ] / State [x]

##### Service Interface
```python
@dataclass(frozen=True)
class Unavailable:
    """使い回しができない理由。"""
    detail: str

class Reuse:
    def before(self, targets: Sequence[Target]) -> Snapshot: ...
        # 道具の起動の直前と直後に呼ぶ。対象ごとの入力の値か、Unavailable を持つ
    def find(self, job: Job, snapshot: Snapshot) -> Found | None: ...
        # --fresh なら、いつも None
    def keep(self, job: Job, first: Snapshot, last: Snapshot, measured: Measured) -> str | None: ...
        # 保存しなかった理由。保存したら None
    def left(self, target: str) -> Sequence[FunctionRef]: ...       # 直前の生き残りの関数
    def remember(self, target: str, left: Sequence[FunctionRef]) -> None: ...
```
- `Job` は、対象、計測の種類、道具の設定、はかる範囲、関数の大きさの上限を持つ。
- `runner` は、確かめられた結果だけを `keep` に渡す。
- 上の形は、2 つのファイルの分担を示す物である。外から見える動きが同じなら、実装で変えてよい。

### 品質の設定(quality.yaml)

対象に、省けるキーを 2 つ足す。

```yaml
targets:
- name: backend
  root: app/backend
  include: ['app/**/*.py']
  inputs: [server, plugins]           # checks.yaml の inputs に書いた範囲の名前。1 つ以上
  versions: [[uv, --version]]         # 版を出すコマンドの並び。最上位で走る。1 つ以上
```

| 書き方 | 扱い |
|---|---|
| `inputs` が無い | リポジトリの、git が無視しない全部のファイルを入力に数える(1.10) |
| `inputs` に、`checks.yaml` に無い名前がある | はかる。使い回さず、`note` に理由を載せる |
| `inputs`・`versions` が空の並びか、違う形 | 設定の誤り。`settings_invalid` で不合格(いまのほかのキーと同じ) |
| `versions` のどれかが終了コード 0 で終わらない | はかる。使い回さず、`note` に理由を載せる |

- 確認のコマンド(`probe`)には、道具そのものの版を出す物を書く。`versions` だけを書いても結果は保存されるが、`probe` が何も出さないと、道具を入れ替えたことに気づけない。`rules/quality-gate.md` にも書く。
- `versions` のコマンドは、リポジトリの最上位のフォルダで実行する。環境変数は `kiro-quality` と同じ物を渡し、時間の上限は 1 つにつき 60 秒とする。
- 比較の起点にするコミットと比べて、`inputs` を初めて書いたか、範囲の名前を減らしたときは、結果の `loosened` に `targets.<名前>.inputs` を載せる。`versions` のコマンドを減らしたときも、`targets.<名前>.versions` を載せる。合否は変えない。基準を緩めた変更と同じ扱いで、入力の範囲を狭めたことが報告に残る。
- `include` と `exclude` は「何をはかるか」、`inputs` は「何が変わったらはかり直すか」を表す。`inputs` を変えても、はかる範囲は変わらない。
- 古い版の kiro は、知らないキーを読み飛ばす。先に設定を書いても、これまでどおり動く。

#### sdd の設定

| 場所 | 書く物 |
|---|---|
| `quality.yaml` の `kiro-spec` の `coverage` | `env: {COVERAGE_CORE: sysmon}` を足す。`probe` を、`coverage` と `pytest` の版を出すコマンドに変える(7.1) |
| 同じ対象 | `inputs: [runner, kiro-backend, lean]`(7.2) |
| 同じ対象 | `versions`: `git -C .host rev-parse HEAD`、`uv --version`、`node --version`、`.host/app/backend/.venv/bin/python --version`、`sha256sum lean/OracleLib.lean lean/check lean/formulas` |
| `checks.yaml` の `inputs` | `kiro-backend`: `include` は `plugins/**` と `.claude-plugin/**`、`exclude` は `plugins/kiro/frontend/**`(7.3) |
| `checks.yaml` の `inputs.quality` | `.kiro/settings/checks.yaml` を足す |
| `checks.yaml` の検査 `quality` の `inputs` | `kiro-backend` を足す |

`quality.yaml` そのものは、`kiro-spec` の入力の範囲に入れない。計測の結果を変える値(道具の設定、はかる範囲、関数の大きさの上限)は、鍵に直接入る。

### web に渡す設定の書き方

この節は、web(agent-web-developer)で設定を書く人が、ここだけを読んで作業できるように書く。web の設定そのものを書くことは、このスペックの範囲の外である。

**始める条件**: この変更の入った kiro を、web にインストールしたあとに始める。`kiro-quality check --help` に `--fail-fast` が出れば、入っている。先に、`.kiro/settings/checks.yaml` に入力の範囲を書いておく。書き方は、verification-record の設計の「web に渡す設定の書き方」にある。

**書く場所**: web のリポジトリの最上位の `.kiro/settings/quality.yaml`。コミットする。

**書く物**:

| 対象 | キー | 書く値 | 書かないとき(既定) |
|---|---|---|---|
| `backend` | `coverage.env` | `{COVERAGE_CORE: sysmon}` | 環境変数を足さない。いまの時間のまま |
| `backend` | `coverage.probe` | `[uv, run, python, -c, 'import coverage, pytest_cov; print(coverage.__version__, pytest_cov.__version__)']` | いまの確認は版を出さないので、`versions` も無ければ、カバレッジの結果が保存されない |
| `backend` | `versions` | `[[uv, --version], [app/backend/.venv/bin/python, --version]]` | 確認のコマンドの出力だけを版とみなす |
| `backend` | `inputs` | バックエンドの試験の結果を変えうる範囲の名前 | リポジトリの全部のファイルを数える。書類を 1 つ変えても、はかり直す |
| `frontend` | `versions` | `[[node, --version]]` | 同じ |
| `frontend` | `inputs` | 画面の試験の結果を変えうる範囲の名前 | 同じ |

- カバレッジのはかり方を `COVERAGE_CORE: sysmon` に変えると、試験の全件にかかる時間が、489 秒から 273 秒に縮んだ(kiro が web にあったときの実測)。Python 3.12 以上で、行だけをはかるときに使える。分岐もはかる設定では、Python 3.14 より前は警告が出て、元のはかり方に戻る。カバレッジの数字が誤ることはない。
- web から対象 `kiro-spec` がまだ消えていなければ、`backend` と同じ `env` と `probe` を書く。2 つの対象は、`coverage` に書いたキー(`timeout_seconds` も含む)の値が全部同じときだけ、試験の全件の実行を 1 回で済ませて共用する。片方だけに書くと、2 回走って遅くなる。
- `inputs` に書く範囲は、試験のコードを読んで決める。kiro が web にあったときに調べた例では、バックエンドの試験は、`app/backend/` のほかに `app/plugins/`、`lean/`、`.kiro/specs/*/qa/*.yaml` を読んでいた。画面の試験は、`app/frontend/` のほかに `lean/` と `app/backend/tests/golden/` を読んでいた。`uv.lock` と `package-lock.json` も範囲に入れる。迷うファイルは入れる。入れすぎても、余分にはかるだけで済む。
- `checks.yaml` で品質検査に範囲を書いているときは、その範囲に、上の `inputs` の全部と `.kiro/settings/checks.yaml` を含める。範囲を狭めた変更が、`kiro-check narrowed` に出るようになる。
- `coverage.json`、`mutants/`、`.stryker-tmp/` のような、道具が作る物は、`.gitignore` に入れておく。git が無視しないと、はかるたびに入力が変わったことになり、結果が保存されない。

**確かめ方**:
1. 変える前に 1 回、`kiro-quality check --phase final --base <起点>` を走らせ、カバレッジの時間と、通った行と数えられる行の数を控える。古い版の kiro では、時間は `time` ではかる。
2. 設定を書いてコミットし、同じ起点で `--fresh` を付けて走らせる。`measurements` のカバレッジの `seconds` が短くなり、行の数が同じで、`note` がどれも null ならよい。
3. もう一度、`--fresh` を付けずに走らせる。どの計測も `how` が `saved` になればよい。`note` に理由が出たら、それを直す。
4. 画面のファイルを 1 つ変えてコミットし、走らせる。`backend` のカバレッジが `saved`、`frontend` のカバレッジが `run` になればよい。変更は元に戻す。
5. 範囲の漏れを、verification-record の設計の「正しいかの確かめ方」の 4 番の方法で確かめる。

### スキルと決まり

**引き渡しの前の品質検査**(`rules/quality-gate.md` に手順を書き、実装のスキルはそれを指す):

| 段階 | すること | Requirements |
|---|---|---|
| 始めるとき | いまの「Final Validation」に進む条件と同じ。スペックの全部のタスク(small では 1 つの項目)が `[x]` で、途中のレビューも終わり、`_Conditions pending:_` が残っていない。タスクの番号を指定して実装のスキルを走らせたときも、それで全部のタスクが済んだなら行う | 4.1, 4.6 |
| 1 回目 | 最終の検証と同じ起点と `--phase final` で走らせる。`--fail-fast` は付けない。直す物を全部見るためである | 4.1 |
| 不合格 | 理由を全部見て直し、直しの対象のタスクの `fix(...)` としてコミットする。直し方は、いまの「When the gate fails」に従う。基準と範囲は変えない | 4.2 |
| 2 回目から | 前の回に生き残りがあれば、`--fail-fast` を付ける。早く返った不合格も、直しの 1 回に数える | 4.2, 4.5 |
| 3 回直しても不合格 | まだ残っている不合格の理由と、それを直せなかった事情を、引き渡しの報告に書いて渡す。`kiro-behavior` の確認は、いまと同じように、渡す前に行う | 4.3 |
| 終了コード 2 | 走らせられなかった理由を、報告に書いて渡す。合格とは書かない。`kiro-behavior` の確認は行う | 4.3 |
| 最終の検証が NO-GO だったとき | 挙がった所の直しで、ソースか試験を変えたら、もう一度引き渡す前に、同じ手順で行う。初めから `--fail-fast` を付ける。直しの回数(上限 3 回)は、引き渡しごとに数え直す | 4.1, 4.2, 4.5 |
| 合格 | `kiro-behavior` の確認に進む。そこでソースか試験を直したら、品質検査をもう一度走らせる | 4.1 |

- `note` に試験の失敗が出たときは、原因を直したあと、`kiro-check run --fresh` で走らせる。`kiro-check` は、入力が同じなら、前の不合格を返すためである。
- `--fail-fast` を付けて合格したときも、全部の計測の結果がそろっているので、もう一度走らせる必要は無い(2.6)。
- 引き渡す相手は、`kiro:implementer` の役なら呼んだ側、役割を分担せずに進める会話なら、続けて起動する `/kiro:validate-impl` である。
- 最終の検証(D.7)は、これまでどおり自分でコマンドを起動し、終了コードを写す。実装者が「合格した」と書いていても、それを根拠にしない。`--fail-fast` は付けない(4.4)。
- review と validate-impl の報告に `QUALITY_MEASUREMENTS` を足す。`measurements` を、計測ごとに `<対象> <計測>: <how>, <秒> 秒` の形で写し、`saved` なら、はかった時刻とそのときの秒、`note` があればその理由も写す。`kiro-check` が記録の結果を返したときは、その記録の `measurements` を写し、記録の結果であることを添える(5.3)。

## Data Models

### 計測の結果の鍵

`parts.key` に渡す値。1 つでも違えば、別の計測である(1.3)。

| 物 | 値 |
|---|---|
| 記録の種類と、保存する形の版 | `measure`、1 |
| 対象と計測 | 対象の名前、計測の種類 |
| 起動の仕方 | 道具の設定の全部(`tool`・`command`・`cwd`・`env`・`report`・`probe`・`timeout_seconds`) |
| はかる範囲 | カバレッジは、範囲の決め方(全体か差分か)とファイル、差分なら数える行。ミューテーションテストは、全体ならファイル、差分なら関数のファイル・名前・行。関数の大きさは、変えたファイルと 4 つの上限 |
| 対象のソースの中身 | 対象のファイル(`root`・`include`・`exclude` に合う物の全部)の、作業フォルダでの中身のハッシュ。無いファイルは、無いことを入れる |
| 入力の範囲の中身 | `parts.fingerprint(対象の inputs)`。試験、試験が読むファイル、設定のファイルがここに入る |
| 道具の版 | 確認のコマンドと、`versions` の標準出力 |
| コマンド自身と、走らせた環境 | `kiro_spec` の `.py` のハッシュ、Python の版、OS と CPU の種類 |

- 作業フォルダの場所は入れない。別の作業フォルダで中身が同じなら、同じ計測である。保存する結果のパスは、最上位からの相対にする。
- `fingerprint` に渡す `commits` は使わない。コミットから決まる物は、はかる範囲として入るためである。

### 保存する物

どちらも `area` は `measures` で、置き場と共通の形は `parts` が決める。

| 種類 | 鍵 | 中身 |
|---|---|---|
| 計測の結果 | 上の表 | はかり始めた時刻(UTC)、かかった秒数、比較先のコミットの SHA(人が読むため)、道具の結果を共通の形に直した物。範囲に入る分だけ |
| 直前の生き残り | `survivors`、形の版 1、作業フォルダの絶対パス、対象の名前 | 生き残りのあった関数の、名前と、その関数があるファイルのパスの並び(無ければ空) |

- 中身が決まった形でなければ、無い物として扱う。前の版の形を読み替える処理は作らない。読めなければ、はかり直すだけで済む。
- 範囲が「差分」のときは、書き換えに付いている範囲の単位を、そのまま覚える。TypeScript の、関数の外の分(`(module)`)も 1 つの単位である。「全体」のときは、書き換えの行を含む関数を、同じ単位の表から探す。表を作れない対象と、関数の外の書き換えは覚えない。覚えていなければ、先にはかる分が無いだけである。
- TypeScript の名前の無い関数は、どれも `(anonymous)` になるので、1 つに生き残りがあれば、同じファイルの名前の無い関数を全部先にはかる。合否は変わらない。
- 古い物は、`kiro-check prune` が消す。

## Error Handling

### Error Strategy
使い回しに関わる失敗では、いつもはかる側を選ぶ。計測の結果と合否は、使い回しの失敗に左右されない。

### Error Categories and Responses

| 起きたこと | 動き |
|---|---|
| 作業フォルダが git の最上位でない、範囲の名前が無い、`checks.yaml` が誤っている、版が分からない | はかる。使い回さず、保存しない。`note` に理由を載せる |
| 保存した結果が壊れている、形が違う | 無い物として、はかる(1.6) |
| 保存に失敗した | 結果は合否に使う。`note` に理由を載せる |
| はかっている間に入力が変わった | 結果は合否に使う。保存しない。`note` に理由を載せる(1.5) |
| 道具が失敗した、時間切れ、報告が読めない | いまと同じ `*_unreadable`。保存しない(1.6)。時間切れでは、道具のプロセスグループの全部を止める |
| 直前の生き残りを読めない、保存できない | `--fail-fast` でも、全部の計測を行う |
| mutmut の結果のフォルダが、自分の作った物か確かめられない | 消さない。いまと同じ `mutation_unreadable` と理由を返す(3.5) |
| 目印のファイルを置けない、結果のフォルダの中身を消しきれない | mutmut を起動せず、`mutation_unreadable` と理由を返す |
| 作業フォルダのロックを、ほかの実行が持っている | 待っていることを標準エラーに出し、終わるのを待つ |
| 作業フォルダのロックを取る操作が失敗した | はかる。使い回さず、保存しない。StrykerJS の作業用のフォルダも消さない。`note` に理由を載せる |
| 試験が失敗し、カバレッジの報告は読める | 結果は合否に使う。保存しない。`note` に理由を載せる |
| StrykerJS の作業用のフォルダを消せない | 続けてはかる。StrykerJS は、毎回新しいフォルダを作る |

### Monitoring
計測ごとの時間は、結果の `measurements` と、review・validate-impl の報告に残る。`kiro-check list` は、品質検査 1 回の時間と回数を出す。仕事 1 件あたり 47 分以下という目標は、この 2 つから、あとの仕事で確かめる。

## Lean Model

モデルは `lean/Models/MeasureReuse/` である。条件は 15 個で、全部証明した。

| Condition | Requirements |
|---|---|
| `reuse_same_inputs` | 1.2, 1.3, 1.6 |
| `changed_input_measures_again` | 1.4 |
| `fresh_measures_all` | 1.7 |
| `unknown_inputs_measure` | 1.3, 1.6 |
| `unfinished_leaves_nothing` | 1.5, 1.6, 3.3 |
| `finished_is_not_repeated` | 1.1, 1.2, 3.1, 3.2 |
| `reuse_has_real_run` | 1.1, 1.2, 3.3 |
| `pass_needs_every_result` | 2.6 |
| `without_early_everything_is_measured` | 2.5 |
| `first_is_left_in_range` | 2.1 |
| `skipping_needs_survivors` | 2.4, 2.5 |
| `survivors_stop_the_rest` | 2.2 |
| `every_job_is_listed` | 2.3 |
| `same_verdict_as_measuring_all` | 1.8, 2.6 |
| `latest_survivors_are_remembered` | 2.1 |

式で書けるのに、対応する Lean の条件を書いていない受け入れ条件:
- 1.9 と 1.10: 範囲の名前からファイルを選ぶ規則は、モデル `VerificationRecord` の `unscoped_counts_every_file` などが受け持つ。ここでは、名前をそのまま渡すだけである。
- 3.4 と 3.5: 消してよいのは「目印のファイル `.kiro-quality` か `mutmut-stats.json` があるとき」という定義そのもので、言い換えのほかに書ける条件が無い。テストで確かめる。
- 4.2 と 4.3: 実装者が従う手順で、コマンドの規則ではない。

<!-- lean-formulas:begin model=MeasureReuse -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/MeasureReuse/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Inputs`

計測の入力のうち、はかる範囲のほかの物。`files` は入力の範囲のファイルの中身、`launch` は道具の起動の仕方と計測の設定、
`versions` は道具の版、`code` は品質検査のコマンド自身のコード。

```lean
structure Inputs where
  files : String
  launch : String
  versions : String
  code : String
deriving DecidableEq, Repr
```

#### `Job`

計測 1 つ。`target` は対象の名前、`mutation` はミューテーションテストか、`range` ははかる範囲(ファイルか関数の名前)、
`inputs` は入力の中身(読み取れなければ `none`)。

```lean
structure Job where
  target : String
  mutation : Bool
  range : List String
  inputs : Option Inputs
deriving DecidableEq, Repr
```

#### `Result`

計測の結果。`readable` は確かめられたか、`left` は生き残りのあった関数、`good` は、生き残りが無いこと以外の基準を満たすか。

```lean
structure Result where
  readable : Bool
  left : List String
  good : Bool
deriving DecidableEq, Repr
```

#### `Saved`

保存した結果。`id` は保存した物の番号、`job` ははかったときの計測とその入力。

```lean
structure Saved where
  id : Nat
  job : Job
  result : Result
deriving DecidableEq, Repr
```

#### `Event`

計測の間に起きること。`finished` は道具が終わった(始まりと終わりの入力、結果)、`killed` は途中で止まった。

```lean
inductive Event where
  | finished (id : Nat) (before after : Job) (result : Result)
  | killed (job : Job)
deriving Repr
```

#### `How`

結果をどこから得たか。`saved` は保存した結果を使った(その番号)、`ran` ははかった。

```lean
inductive How where
  | saved (id : Nat)
  | ran
deriving DecidableEq, Repr
```

#### `Row`

検査の結果の 1 行。計測、結果をどこから得たか、その結果。

```lean
structure Row where
  job : Job
  how : How
  result : Result
deriving DecidableEq, Repr
```

#### `Left`

作業フォルダごとに覚えておく、対象の直前の計測に残っていた生き残りの関数。

```lean
structure Left where
  target : String
  units : List String
deriving DecidableEq, Repr
```

#### `Report`

検査 1 回の結果。`passed` は合否、`first` は先にはかった分、`rows` はそのあとの計測、`skipped` は行わなかった計測。

```lean
structure Report where
  passed : Bool
  first : List Row
  rows : List Row
  skipped : List Job
deriving Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `usable` | 保存した結果を使ってよいか。入力が読み取れていて、計測と入力が全部同じで、確かめられた結果である。 |
| `obtain1` | 計測 1 つの結果を得る。使ってよい保存した結果のうち、いちばん新しい物を使い、無ければはかる(`go`)。`fresh` は保存した結果を使わない指定。 |
| `keep` | 起きたことを、保存した結果に写す。終わりまではかり、入力が始まりと終わりで同じで、確かめられた結果のときだけ、1 件足す。 |
| `replay` | 起きたことの並びから、残っている保存した結果を作る。 |
| `ok` | 合格にしてよい結果か。確かめられて、生き残りが無く、ほかの基準も満たす。 |
| `leftOf` | 対象の直前の計測に残っていた関数。 |
| `again` | 先にはかる分。直前の計測で生き残りのあった関数のうち、いまのはかる範囲に入る物だけに、範囲を絞った計測。無ければ `none`。 |
| `remains` | 確かめられた結果に、生き残りが残っているか。 |
| `tryFirst` | 先にはかる分を順にはかり、生き残りが残っている物が出たら、そこで止まる。 |
| `rest` | 同じ起動の中で先にはかった計測と同じ物なら、その結果を使い、違えば結果を得る。 |
| `tried` | 早く返す指定があるときに、先にはかる分の行。指定が無ければ空。 |
| `check` | 検査 1 回。`early` は早く返す指定、`last` は直前の計測の生き残り、`jobs` は合格に要る計測の全部。 |
| `remember1` | ミューテーションテストの確かめられた結果が出るたびに、その対象の生き残りの関数を書き換える。 |
| `remember` | 検査 1 回のあとに覚えている生き残り。はかった順に書き換える。 |

### 条件

#### `reuse_same_inputs`(証明済み)

**保存した結果を使うのは、入力とはかる範囲が全部同じで、確かめられた結果があるときだけである。**

`obtain1` が番号 `i` の保存した結果を使ったなら、`fresh` は偽で、その番号の `s` が残っていて、`s.job` は今の計測と等しい。

```lean
theorem reuse_same_inputs (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh saved go j).how = .saved i) :
    fresh = false ∧ j.inputs.isSome = true ∧
      ∃ s ∈ saved, s.id = i ∧ s.job = j ∧ s.result.readable = true ∧ (obtain1 fresh saved go j).result = s.result
```

#### `changed_input_measures_again`(証明済み)

**ファイルの中身、起動の仕方、道具の版、コマンドのコード、はかる範囲のどれか 1 つでも違えば、範囲の全部をはかり直す。**

残っているどの `s` も、入力か範囲が今の `j` と違えば、`obtain1` は `j` をそのまま(範囲を減らさずに)はかる。

```lean
theorem changed_input_measures_again (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job)
    (h : ∀ s ∈ saved, s.job.inputs ≠ j.inputs ∨ s.job.range ≠ j.range) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j }
```

#### `fresh_measures_all`(証明済み)

**保存した結果を使わない指定なら、何が残っていても、全部の計測をはかる。**

`fresh` が真の `check` の結果のどの行も、`how` が `ran` で、結果は `go` の物。

```lean
theorem fresh_measures_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check true early last saved go jobs).first ++ (check true early last saved go jobs).rows) :
    r.how = .ran ∧ r.result = go r.job
```

#### `unknown_inputs_measure`(証明済み)

**入力を読み取れないときは、保存した結果を使わずにはかり、その結果も保存しない。**

`inputs` が `none` なら、`obtain1` ははかり、`keep` は並びを変えない。

```lean
theorem unknown_inputs_measure (fresh : Bool) (saved : List Saved) (go : Job → Result) (j a : Job) (id : Nat) (r : Result)
    (h : j.inputs = none) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } ∧ keep saved (.finished id j a r) = saved
```

#### `unfinished_leaves_nothing`(証明済み)

**はかっている間に入力が変わった計測、確かめられなかった計測、途中で止まった計測は、何も残さない。**

始まりと終わりの入力が違うか、`readable` が偽なら `keep` は並びを変えない。`killed` もいつも変えない。

```lean
theorem unfinished_leaves_nothing (saved : List Saved) (b a j : Job) (id : Nat) (r : Result)
    (h : a ≠ b ∨ r.readable = false) :
    keep saved (.finished id b a r) = saved ∧ keep saved (.killed j) = saved
```

#### `finished_is_not_repeated`(証明済み)

**終わりまではかった計測は、そのあとで何が起きても(ほかの計測が途中で止まっても)、同じ入力ならはかり直さない。**

`finished` のあとにどんな `later` が続いても、`obtain1` は残っている `s` を使う。

```lean
theorem finished_is_not_repeated (earlier later : List Event) (go : Job → Result) (j : Job) (id : Nat) (r : Result)
    (hi : j.inputs.isSome = true) (hr : r.readable = true) :
    ∃ s : Saved, obtain1 false (replay (earlier ++ .finished id j j r :: later)) go j = { job := j, how := .saved s.id, result := s.result } ∧
      s.job = j
```

#### `reuse_has_real_run`(証明済み)

**使った結果は、いまと同じ入力と範囲に対して、実際に終わりまではかった物である。途中で止まった計測の結果は使われない。**

`obtain1` が番号 `i` の結果を使ったなら、始まりも終わりも `j` で、確かめられた、その番号の `finished` が `events` にある。

```lean
theorem reuse_has_real_run (events : List Event) (fresh : Bool) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh (replay events) go j).how = .saved i) :
    ∃ r, Event.finished i j j r ∈ events ∧ r.readable = true ∧ (obtain1 fresh (replay events) go j).result = r
```

#### `pass_needs_every_result`(証明済み)

**合格になるのは、合格に要る計測の全部に、確かめられて基準を満たす結果があり、行わなかった計測が無いときだけである。**

`passed` が真なら、`rows` の計測は `jobs` と同じ並びで、どの結果も `ok`、`skipped` は空。

```lean
theorem pass_needs_every_result (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).passed = true) :
    (check fresh early last saved go jobs).rows.map Row.job = jobs ∧
      (∀ r ∈ (check fresh early last saved go jobs).rows, ok r.result = true) ∧
      (check fresh early last saved go jobs).skipped = []
```

#### `without_early_everything_is_measured`(証明済み)

**早く返す指定が無ければ、不合格でも、全部の計測の結果がそろう。**

`early` が偽なら、`first` と `skipped` は空で、`rows` の計測は `jobs` と同じ並び。

```lean
theorem without_early_everything_is_measured (fresh : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) :
    (check fresh false last saved go jobs).first = [] ∧
      (check fresh false last saved go jobs).rows.map Row.job = jobs ∧
      (check fresh false last saved go jobs).skipped = []
```

#### `first_is_left_in_range`(証明済み)

**先にはかるのは、直前の計測で生き残りのあった関数のうち、いまのはかる範囲に入る物の全部で、ほかの物は入らない。**

`again` が `k` を返すなら、`k` の範囲に入ることと、今の範囲に入り直前に残っていたことは同じ。返さないなら、そういう関数は無い。

```lean
theorem first_is_left_in_range (last : List Left) (j : Job) (h : j.mutation = true) :
    (∀ k, again last j = some k → k.target = j.target ∧ k.inputs = j.inputs ∧
      ∀ u, u ∈ k.range ↔ u ∈ j.range ∧ u ∈ leftOf last j.target) ∧
    (again last j = none → ∀ u ∈ j.range, u ∉ leftOf last j.target)
```

#### `skipping_needs_survivors`(証明済み)

**残りの計測を行わないのは、早く返す指定があって、先にはかった関数に生き残りが残っているときだけで、必ず不合格になる。**

`skipped` が空でなければ、`early` は真、`passed` は偽で、`first` に `remains` の行がある。

```lean
theorem skipping_needs_survivors (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).skipped ≠ []) :
    early = true ∧ (check fresh early last saved go jobs).passed = false ∧
      ∃ r ∈ (check fresh early last saved go jobs).first, remains r = true
```

#### `survivors_stop_the_rest`(証明済み)

**先にはかった関数に生き残りが残っていれば、残りの計測は行わない。**

`first` に `remains` の行があれば、`rows` は空。

```lean
theorem survivors_stop_the_rest (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check fresh early last saved go jobs).first) (hr : remains r = true) :
    (check fresh early last saved go jobs).rows = [] ∧ (check fresh early last saved go jobs).passed = false
```

#### `every_job_is_listed`(証明済み)

**合格に要る計測は、行ったか、行わなかったかのどちらかで、必ず結果に載る。**

`jobs` のどの `j` も、`first` か `rows` に行があるか、`skipped` に入っている。

```lean
theorem every_job_is_listed (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (j : Job)
    (h : j ∈ jobs) :
    (∃ r ∈ (check fresh early last saved go jobs).first ++ (check fresh early last saved go jobs).rows, r.job = j) ∨
      j ∈ (check fresh early last saved go jobs).skipped
```

#### `same_verdict_as_measuring_all`(証明済み)

**保存した結果を使っても、早く返しても、合否は、何も使わずに全部をはかったときと同じである。**

残っている結果がはかり直した結果と同じで(`hs`)、範囲を絞ってはかって出る生き残りが、範囲の全部をはかっても出るなら(`hc`)、`passed` は等しい。

```lean
theorem same_verdict_as_measuring_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (hs : ∀ s ∈ saved, s.result = go s.job)
    (hc : ∀ j ∈ jobs, ∀ k, again last j = some k → (go k).readable = true → (go k).left ≠ [] → ok (go j) = false) :
    (check false early last saved go jobs).passed = (check true false last [] go jobs).passed
```

#### `latest_survivors_are_remembered`(証明済み)

**覚えている生き残りは、その対象の、いちばん新しい確かめられたミューテーションテストの物である。ほかの計測では変わらない。**

最後の行 `r` が確かめられたミューテーションテストなら、その対象の関数は `r` の生き残り。そうでなければ、どの対象も前のまま。

```lean
theorem latest_survivors_are_remembered (last : List Left) (rows : List Row) (r : Row) :
    if r.job.mutation = true ∧ r.result.readable = true then
      leftOf (remember last (rows ++ [r])) r.job.target = r.result.left
    else remember last (rows ++ [r]) = remember last rows
```

### 証明できなかった条件

ありません。

### 仮定

- 入力の範囲のファイルの中身が同じかどうかは、モデル `VerificationRecord` の部品が決める。このモデルは、中身を 1 つの文字列で表した物(実装ではハッシュ)を受け取る。違う中身が同じ文字列になることは無いとみなす。
- 入力のどれか 1 つでも読み取れなければ、`inputs` は `none` になる。何を読み取れないとみなすかは、モデルの外で決める。
- 計測の種類は、ミューテーションテストか、そうでないかだけを区別する。カバレッジと関数の大きさの違いは、`launch` に入っているとみなす。
- はかる範囲の決め方(変えた関数の選び方)は、モデル `MutationScope` が受け持つ。結果の数字から不合格の理由を決める規則は、モデル `QualityGate` が受け持つ。このモデルは、結果を「確かめられたか」「生き残りのあった関数」「ほかの基準を満たすか」にまとめて受け取る。
- `jobs` には、その検証で合格に要る計測の全部を渡す。設定で「なし」にした計測、範囲に何も無い計測、道具が無い計測は、モデルに渡す前に扱う。
- 保存した結果を使っても合否が変わらないこと(`same_verdict_as_measuring_all`)は、同じ入力でもう一度はかれば同じ結果が出る、という前提の上で成り立つ。はかるたびに結果が変わるテストがあれば、成り立たない。
- 直前の計測の生き残りは、作業フォルダごとに覚える。別の作業フォルダの物が混ざらないことは、実装のふつうのテストで確かめる。
- はかる前とあとで入力が同じなら、はかっている間も同じだったとみなす。途中で変わって元に戻ったことは扱わない。
- 保存した結果を書くのは、品質検査のコマンドだけとする。エージェントが自分で書いたり書き換えたりすることは扱わない。
- 保存できなかった(書き込みの失敗)、古い結果を消した、壊れていて読めない、は「残っていない」のと同じで、はかり直すだけである。
- 2 つの対象が、道具の 1 回の実行を共用することは扱わない。どちらの対象の結果も、その実行の物として扱う。
- はかる範囲が「全体」の対象では、範囲のファイルにある関数の全部を `range` として渡す。差分テストは、範囲が「差分」の設定だけで行う。「全体」は、ふつうのテストで確かめる。
- 試験が失敗したときのカバレッジの結果は、合否には使うが保存しない。この扱いはモデルに入れず、ふつうのテストで確かめる。
- 1 つの作業フォルダでは、計測は重ならない。実装では、ロックで 1 つずつにする。

<!-- lean-formulas:end -->

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `quality.cli.main` | `main(argv, deps) -> int`。引数、標準出力の JSON、標準エラーの要約、終了コード。「コマンド」と「結果の JSON」の節のとおり | Extended | `--fresh` か `--fail-fast` を付けたときだけ、終了コード 97 と、標準エラーの `kiro-quality: SKELETON` | `checks.parts.open_parts` | 1.1〜1.10, 2.1〜2.6, 3.1〜3.5, 5.1, 5.2 |
| `checks.parts.open_parts` | verification-record の設計の「共有の部品」のとおり。このスペックでは変えず、直接のテストも足さない | Existing | — | — | 1.1, 1.2, 1.10 |

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| プロセスの起動: 道具、確認、`versions`(`adapters.base.spawn_tool`) | 道具の代わりをするスクリプトを子プロセスで起動して、`kiro-quality` を 2 回走らせ、2 回目は道具が起動しないこと。終了させるシグナルを送ると、スクリプトが起動した子のプロセスも終わること。いまある `test_kiro_boundary_quality_tools.py` も残す | `quality_project.Fake`。決めたファイルと出力を返す。走っている間にファイルを変えることと、途中で止まることを表せるようにする | 1.1〜1.10, 2.1〜2.6, 3.1〜3.5 |
| プロセスの起動: git(`diff.Repo` と `deps.git`) | 上と同じテストで、本物のリポジトリを使う | いまの `FakeRepo` と、verification-record のテストの補助にある偽の git。どちらも、同じ内容のファイルの一覧を返す | 1.1〜1.4, 1.10 |
| ファイルの書き込み: 保存する結果、目印のファイル、片付け(`kiro_spec.files`) | 上と同じテストで、本物のフォルダに保存し、準備の途中で止まった形の結果のフォルダが、次の起動で消えること | テスト用の共通コードにある、メモリの中のファイル | 1.1, 1.6, 3.1, 3.4, 3.5 |
| ファイルの書き込み: 作業フォルダのロック(`files.lock_polling`) | 道具の代わりをするスクリプトを走らせている `kiro-quality` だけを強制終了しても、スクリプトが終わるまでは次の実行が待ち、終わると進むこと。スクリプトは、標準入力が閉じるまで終わらない物にする。待っている側が待機に入ったことを合図に、スクリプトを終わらせる。スクリプトが裏にプロセスを残してふつうに終わったときは、次の実行が待たないこと | テスト用の共通コードにある、メモリの中のロック | 1.5, 3.3 |
| 時計(`deps.clock`) | none(本物は、時刻と秒数と、待つ間の待機の処理を渡すだけ) | テストが進めた分だけ進む時計。偽の道具が、走っている間に進める。待機の処理は、時間を置かずにすぐ終わる | 5.1 |

どのテストも、実時間がたつのを待たない。

### `quality.cli.main`: 使い回し
- 同じ中身で 2 回走らせると、2 回目は道具が起動せず、合否、理由、対象の欄が 1 回目と同じになる。合格でも不合格でも同じ(1.1、1.2、1.8)
- 次の物を 1 つずつ変えると、その計測の道具が、はかる範囲の全部を渡されて起動する: ソース(`inputs` の範囲に書き忘れた物も)、試験だけ、設定のファイル、道具の `command` と `env`、確認のコマンドの出力、`versions` の出力、`kiro_spec` のコード、はかる範囲、関数の大きさの上限(1.3、1.4)
- カバレッジの基準だけを上げると、道具は起動せず、新しい基準で不合格になる(1.8)
- はかっている間に入力のファイルが変わると、`note` に理由が出て、次の起動ではかり直す。2 つの対象が 1 回の実行を共用するときは、あとの対象も保存されない。コマンド自身のコードが変わったときも同じ(1.5)
- 確かめられなかった計測と、結果の付いていない書き換えのある計測は、次の起動ではかり直す。保存した結果のファイルを壊しても、はかり直す。試験が失敗したときのカバレッジの結果は、合否に使われ、保存されない(1.6)
- `--fresh` を付けると、全部の道具が起動する。その結果は、次の `--fresh` の無い起動で使われる(1.7)
- `inputs` を書くと、範囲の外の変更では、はかり直さない。書かなければ、どのファイルの変更でもはかり直す。空の並びと、違う形は `settings_invalid` になる。`inputs` を初めて書いたか、名前か `versions` を減らした変更は、`loosened` に載る(1.9、1.10)
- 範囲の名前が無い、版が分からない、`versions` が失敗する、保存できない、のそれぞれで、はかって合否を出し、`note` に理由が出る(1.3、1.6)

### `quality.cli.main`: 不合格を早く返す指定
- 直前に生き残りがあり、直していなければ、その関数だけを渡して道具が起動し、不合格が返る。カバレッジの道具は起動しない。行わなかった計測が `not_run` と `partial` で並び、不合格の理由に、確かめていない道具のことは出ない。同じ中身でもう一度起動すると、道具は起動せず、`partial` の行の `saved` に時刻と秒数が出る(2.1、2.2、2.3、5.2)
- 直していれば、残りの計測が全部行われ、合格になる。別の関数に新しい生き残りが出ていれば、不合格になる(2.4、2.6)
- 直前の生き残りが、いまの範囲に入っていないか、別の作業フォルダの物なら、先にはからない(2.1)
- 対象が 2 つあるとき、2 つ目の対象の生き残りも、1 つ目の対象のカバレッジより先にはかる(2.1)
- 範囲が「全体」の設定でも、TypeScript の対象でも、同じように先にはかる。行がずれても、名前で見分ける(2.1)
- 指定を付けずに起動すると、生き残りがあっても全部の計測が行われ、理由が全部並ぶ(2.5)

### `quality.cli.main`: 途中で止まったあと
- 2 つ目の計測の途中で止まると、次の起動では 1 つ目の計測の道具が起動せず、2 つ目が最初からはかられる。2 つの対象が共用した実行のあとで止まったときは、どちらの対象の結果も残っている(3.1、3.2)
- 道具が途中まで書いた結果と、壊れた報告が残っていても、次の結果に出ない(3.3、3.4)
- 目印のファイルがあるフォルダは、目印のほかの中身を消してはかる。片付けの途中で止まっても、次の起動で片付く。空のフォルダは、そのまま使う。中身を消しきれなければ `mutation_unreadable` になる。中身があるのに、目印も `mutmut-stats.json` も無いフォルダは、消えずに `mutation_unreadable` になる(3.4、3.5)
- StrykerJS の `sandbox-` のフォルダは、どの道具が起動するより前に、全部の対象の分が消える。`backup-` のフォルダと、名前の形が違うフォルダは残る(3.4、3.5)

### `quality.cli.main`: ロックと時間
- ロックをほかの実行が持っているときは、待っていることが標準エラーに出て、ロックが解放されると進む。待っている間に設定とコミットが変われば、新しい方ではかる。関数の大きさだけをはかる実行は、待たず、StrykerJS のフォルダも消さない(1.5、3.4)
- ロックを取る操作が失敗すると、はかって合否を出し、保存せず、`note` に理由が出る(1.5)
- 時計を進める偽の道具で、計測ごとの `seconds` が出る。保存した結果を使った計測には、はかったときの時刻と秒数も出る。要約にも出る(5.1、5.2)

### Lean のモデルとの差分テスト
どれも `quality.cli.main` を通す。範囲が「差分」の設定で、対象、起きたことの並び(終わった、途中で入力が変わった、確かめられなかった、止まった)、指定、直前の生き残り、道具の答えを Hypothesis で作り、同じ入力をモデルに渡して比べる。Lean が無ければ失敗する。
- `check`: 合否、先にはかった関数、計測ごとに保存した結果を使ったか(どの結果か)、行わなかった計測、あとに覚えている生き残り(1.2〜1.8、2.1〜2.6、3.3)。どの種類の結果も、作った入力に現れることを確かめる
- `replay`: 起きたことの並びのあとに、使える結果が残っている計測(1.1、1.5、1.6、3.1、3.2)
- モデルの `skipped` には、先にはかる分だけを行った計測も入る。結果の `not_run` と `partial` を合わせた物と比べる。コマンド自身のコードの違いは、`deps.code` のフォルダの中身で作る

### 文書と設定の確認
- スキルと決まりの文は、テストで固定しない。レビューで、4.1〜4.6、5.3、6.1、6.2 の 1 つずつを、変えた文と照らし合わせる。このスペック自身の引き渡しと最終の検証を、新しい手順で行い、報告に `QUALITY_MEASUREMENTS` が出ることを見る(4.1、4.2、4.3、4.4、4.5、4.6、5.3、6.1、6.2)
- sdd の `kiro-spec` の範囲が足りていることは、範囲の外のファイルを消した写しで、同じ数のテストが通ることで確かめる。結果は `research.md` に残す(7.2)
- sdd で最終の検証と同じ品質検査を走らせたあと、画面のファイルだけを変えたコミットを足してもう一度走らせ、`kiro-spec` のカバレッジが `saved` になることを、手で 1 回見る。足したコミットは、使い捨ての作業フォルダに置く(7.3)

### Performance
- `kiro-spec` のカバレッジを、いまの設定と新しい設定で 1 回ずつ、負荷の低いときにはかる。新しいほうが 7 割以下で、通った行と数えられる行の数が同じになること(7.1)。設計の前の実測は、280 秒と 160 秒(57%)だった。
- どの計測でも保存した結果を使ったときの、コマンド 1 回の時間をはかり、`research.md` に残す。

## Optional Sections

### 見逃しうる物

`rules/quality-gate.md` に載せる一覧である(6.2)。迷う所は品質を優先し、許すのは 4 つだけにした。どれも、`--fresh` を付ければ確かめ直せる。

| 見逃しうる物 | 頻度 | 重要度 | 手当て |
|---|---|---|---|
| 入力に数え漏れた物が変わったのに、古い結果を使う(範囲に書き忘れたファイル、git が無視するファイル、環境変数) | 低い | 中 | `inputs` を書かなければ全部のファイルを数える。版が分からなければ使わない。範囲を狭めるときは、範囲の外を消した写しで確かめる |
| はかるたびに結果が変わる計測で、たまたま合格した結果を使い続ける。負荷での時間切れや、メモリ不足での強制終了で、試験が「気づいた」と数えられた書き換えも含む | 低い | 低 | いまも、1 回はかった結果で合否を決めている。たまたま不合格になったと思うときも、`--fresh` を付ける |
| はかっている間に入力が変わって、元に戻った | ごく低い | 中 | 前とあとの 2 回だけを比べる |
| 手で起動した mutmut や StrykerJS が、同じ作業フォルダで同時に走って、混ざった結果が保存される | 低い | 中 | 品質検査どうしは、ロックで 1 つずつにする。手で起動した道具はロックを取らないので、`rules/quality-gate.md` で、同時に走らせることを禁じる |

許さないと決めた物(行わない): 試験だけが変わったときに、関わる関数だけをはかり直すこと。変えた関数を呼び出している関数を、はからずに済ませること。道具の差分実行の結果を使うこと。

### Security Considerations
- 保存する結果に、試験の出力や環境変数の値そのものは入れない。鍵は、`parts` がハッシュにする。`env` に秘密を書いても、記録からは読めない。

### 残る制限
- 手で起動した StrykerJS が走っている間に品質検査を始めると、その作業用のフォルダも消える。`rules/quality-gate.md` に、同時に走らせないと書く。
- 作業フォルダのロックは、作業フォルダを別の場所から見ている環境(ネットワーク越しのフォルダなど)の実行までは止められない。

### 進め方
- 実装は、このブランチ(`agent/quality-check-speed`)で、設計とタスクができしだい始める。
- `parts` が要らないタスク(設計で書いた Lean のモデルの確認、カバレッジのはかり方、片付け、時間、設定のキー)を先に行う。`parts` を使うタスクは、verification-record の大項目 3(共有の部品)がレビューまで済んだあとに、ブランチ `agent/verification-record` を取り込んでから行う。同じ文書や設定を変えるタスクは、verification-record の実装が全部済んだあとに、もう一度取り込んでから行う。両方のスペックが直した文を、こちらで 1 つにまとめるためである。
- kiro-plugin-repo-split のタスク 7 が済むまで、`main` には入れない。`main` に入れる順は、pending-approval-notice、verification-record、quality-check-speed、quality-settings-screen、real-time-test-removal である。
- `.kiro/steering/roadmap.md`、`plugin.json` の `version`、`.kiro/baseline/`、`web-import` は、このブランチでは変えない。

### ほかの仕事と重なるファイル

競合は、上の順で、あとから `main` に入る側が解消する。

| ファイル | 重なる仕事 | 重なる所 |
|---|---|---|
| `skills/impl/SKILL.md`、`skills/review/SKILL.md`、`skills/validate-impl/SKILL.md`、`agents/implementer.md`、`rules/quality-gate.md`、`plugins/kiro/README.md` | verification-record | 検査の走らせ方と報告。先に取り込んでから、このスペックの文を足す |
| `CLAUDE.md`、`.kiro/settings/checks.yaml`、`backend/setup.cfg` | verification-record | 同じ |
| `lean/README.md`、`lean/lakefile.toml` | verification-record | 表の行とライブラリの並び。取り込むときに、両方を残す |
| `.kiro/settings/wording.yaml` | verification-record | 末尾に足した語。手で両方を残す |
| `rules/quality-gate.md`、`quality.yaml` のひな形 | quality-settings-screen | 向こうは設定の画面の説明。このスペックは対象のキー |
| `skills/review/SKILL.md`、`skills/validate-impl/SKILL.md` | real-time-test-removal | 向こうが直すのは 5.6 と G.7 で、このスペックが直す節とは重ならない |
