# Design Document: verification-record

## Overview

**Purpose**: 検査(テストの全件、ビルド、lint、Lean の検査、品質検査など)を走らせるコマンド `kiro-check` を作り、結果を記録に残す。入力の中身が前と同じ検査は、走らせずに記録の結果を返す。

**Users**: 実装者、点検役、最終検証者が、スキルの決まりに従って使う。合格を待つ利用者は、同じ検査の繰り返しを待たずに済む。

**Impact**: いまの「検査は必ず走らせ直す」という決まりを、「いまの中身に対する証拠だけを認める」に改める。検査のコマンドそのもの(`pytest`、`kiro-quality` など)の動きは変えない。

### Goals
- 役が替わっても、入力が同じ検査は 1 回で済む。2 回目からは、鍵(入力の中身のハッシュ、コマンド、版)を計算する時間だけで結果が返る。
- 記録の結果が、いまと違う中身の結果であることは無い。この性質を Lean で証明する。
- 入力の範囲を書き忘れたときは、記録で済ませずに検査を走らせることが多くなるだけで、古い結果を誤って使うことは無い。
- quality-check-speed が、同じ部品で、計測ごとの結果を保存できる。

### Non-Goals
- 品質の基準を下げること、関わるテストだけを選んで走らせること、検査そのものを速くすること
- 記録を画面に出すこと、別の機械と共有すること
- `kiro-behavior` の走らせ方を変えること
- web(agent-web-developer)の検査の入力の範囲を設定に書くこと。これは web に残る仕事で、このスペックの範囲の外である。

## Boundary Commitments

### This Spec Owns
- コマンド `kiro-check`(`run`・`list`・`prune`・`narrowed`)と、パッケージ `kiro_spec/checks/`
- 設定ファイル `.kiro/settings/checks.yaml` の形と、ひな形
- 記録の置き場 `<git の共有のフォルダ>/kiro/records/` と、そこに置くファイルの共通の形
- 「入力が同じ」の決め方。入力の範囲の名前、ファイルの集め方、中身のハッシュ、鍵の作り方
- どの役が、どの検査を、記録の結果で済ませてよいかの決まり(`rules/check-records.md`)
- sdd(sdd-orchestrator)の `.kiro/settings/checks.yaml`

### Out of Boundary
- `kiro-quality` の中の計測、その結果の使い回し、`.kiro/settings/quality.yaml` の新しいキー(quality-check-speed が持つ)
- テストの待ち時間の決まり(real-time-test-removal が持つ)
- 品質の設定の画面(quality-settings-screen が持つ)
- 品質の設定をどのフォルダから読むかを変えることと、それに合わせて記録の鍵を直すこと(quality-settings-screen が持つ)。いまの `kiro-quality` は、作業フォルダの `quality.yaml` を読む。`kiro-check` も同じファイルを入力に含めるので、前の設定での合格の結果が返ることは無い。品質の設定の画面がプロジェクトのフォルダに保存した値は、まだ検査に使われない。`kiro-quality` がプロジェクトのフォルダの設定を読むようになると、プロジェクトのフォルダの設定が変わっても、`kiro-check` はそれに気づけない
- `kiro-behavior` のコマンドと、その証拠の決まり(`rules/behavior.md`)
- 違う検査どうしが同時に走ることの調整

### Allowed Dependencies
- 依存の向きは `rules → settings → inputs・store・turns・process → parts → runner → cli`。左の物だけを import する。`kiro_spec/quality/` は `parts` だけを import できる。`checks/` から `quality/` は import しない。
- `kiro_spec` の既存の部品のうち、`files`(ファイルの読み書きとロック)、`qa_yaml`(YAML の読み取り)、`yaml_packages`(部品が無いときの例外)、`qa_store` のスペック名の形だけを使う。`app`(web の本体)は import しない。
- `files.lock_polling` を使う。kiro-plugin-repo-split で作った物で、`main` に入っている。
- 新しいパッケージは足さない。Python の標準ライブラリと git だけで作る。

### Revalidation Triggers
- `parts` の関数の形、または記録の共通の形を変えたとき → quality-check-speed を確かめ直す
- 鍵に含める物を変えたとき → 前の記録は使われなくなるだけで、壊れない。Lean のモデルと合わせて確かめ直す
- `checks.yaml` のキーの意味を変えたとき → プロジェクトの設定と `rules/check-records.md` を確かめ直す
- `kiro-quality check` のコミットの指定(`--base`・`--head`)の意味を変えたとき → 組み込みの決まり(下の「kiro-quality だけは、設定が無くてもコミットを読む検査として扱う」)を確かめ直す
- `kiro-quality` が、作業フォルダの外のファイルを読むようになったとき(quality-settings-screen がプロジェクトのフォルダの設定を読むようにする) → 同じ変更の中で、実際に使う設定の中身を鍵に含める。`checks.yaml` の無いプロジェクトでも、前の設定での合格の結果が返らないように、設定の `versions` だけに頼らず、コミットの指定と同じく、`kiro-quality` 用の決まりとして `kiro-check` に組み込む。ファイルが無いことも、中身の 1 つとして鍵に含める

## Architecture

### Existing Architecture Analysis
- `plugins/kiro/bin/` のコマンドは、`libexec/run-python` を通して `kiro_spec` のモジュールを動かす。`kiro-quality` は、道具に `PYTHONPATH` を引き継がないように `--clean-env` を付ける。`kiro-check` も同じ形にする。
- `kiro_spec` はファイルの読み書きを `files` に集めていて、テストはメモリの中の実装に差し替える。この形を守る。
- 作業フォルダ(git のワークツリー)どうしは、`git rev-parse --git-common-dir` のフォルダを共有する。

### Architecture Pattern & Boundary Map

```mermaid
graph TB
    Skill[skills and agents] --> Cli[checks cli]
    Cli --> Runner[checks runner]
    Runner --> Parts[checks parts]
    Runner --> Turns[checks turns]
    Runner --> Process[checks process]
    Quality[kiro quality] --> Parts
    Parts --> Inputs[checks inputs]
    Parts --> Store[checks store]
    Runner --> Rules[checks rules]
    Inputs --> Settings[checks settings]
    Store --> Records[records folder]
    Settings --> Yaml[checks yaml]
```

- **形**: 決まり(`rules`)は、値だけを受け取って値を返す。外とのやり取り(git、子プロセス、ロック、時刻、ファイル)は別のファイルに分け、`Deps` として渡す。
- **quality-check-speed との境**: `parts` だけが境である。`kiro-quality` は、記録のフォルダの形も、ハッシュの作り方も知らない。
- **守る形**: `kiro_spec` は web の本体を読まない。コマンドはカレントディレクトリをプロジェクトとして読む。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| CLI | bash のラッパーと Python(`libexec/run-python` が選ぶ版。3.11 以上) | `kiro-check` | 既存のコマンドと同じ |
| Data | JSON のファイルと flock | 記録とロック | 新しい部品は無い |
| 検証 | Lean 4(`lean/lean-toolchain` の版) | 規則のモデル | テストと検査だけが使う |

## Design Decisions

### 置き場は、git の共有のフォルダの下にする
- **Decision**: 記録は `<git rev-parse --path-format=absolute --git-common-dir>/kiro/records/` に置く(1.2)。
- **Why**: 作業フォルダどうしで共有でき、作業フォルダを消しても残る。プロジェクトのボリュームにあるので、コンテナを作り直しても残る。git の管理に入らないので、コミットにも入らない。
- **Not chosen**: 作業フォルダの中(作業フォルダと一緒に消える)。`/tmp`(再起動で消える)。`~/.claude` の下(プロジェクトとの対応を別に持つことになる)。

### 入力は、作業フォルダの実物から計算する
- **Decision**: 入力のファイルは `git ls-files --cached --others --exclude-standard` で集め、ファイルごとに、パス、種類(ファイル・実行できるファイル・シンボリックリンク)、中身の SHA-256 を、パスの順に並べて、全体をハッシュにする(1.3)。シンボリックリンクは、リンク先の文字列を中身とする。文字列をそのまま読むために、`kiro_spec.files` に `read_link` を足す。作業フォルダから消えているファイルは並べない。消したことをコミットする前とあとで、鍵が変わらないようにするためである。git の管理に入らない(無視している)ファイルは数えない。
- **Why**: 検査は作業フォルダに対して走る。コミットのハッシュで結び付けると、コミットしていない変更を見落とす。
- **Not chosen**: git のツリーのハッシュ(コミットしていない変更が入らない)。更新時刻(中身が同じでも変わる)。
- **残る穴**: 無視しているファイル(依存パッケージ、`.env`)の違いは、中身では比べない。設定の `versions` に、それを表すコマンドを書いて数える。

### コミットを読む検査では、コミットの SHA ではなく中身を数える
- **Decision**: 設定の `commits` に、コミットを渡すオプションの名前を書く。鍵を作るとき、そのオプションの値をコマンドの文字列から除き、代わりに、そのコミットのファイルのうち入力の範囲に入る物のパスと中身のハッシュを数える(3.3)。オプションが付いていないときの既定(`--head=HEAD` など)も書ける。 中身のハッシュには、git が持つオブジェクトの番号を使う。コミットの中身は、コミットの中身とだけ比べるので、作業フォルダのハッシュと作り方が違ってもよい。
- **Why**: SHA を数えると、書類だけのコミットを足すたびに、品質検査がやり直しになる。main を取り込んだときも、比べる元のコミットの SHA が必ず変わる。中身で比べれば、入力が変わったときだけ走る(6.5)。
- **Not chosen**: SHA を鍵に入れる(上のとおり)。
- **見落としを防ぐ決まり**: 値を抜き出せない書き方があれば、設定に `commits` を書いた検査でも、鍵を作れないものとする。縮めたオプション(`--bas`)、短いオプションに値をつなげた形(`-sX`)、シェルの文字列の中の指定である。見落とすと、比べるコミットが違うのに、同じ検査とみなすためである。
- **注意**: 記録の結果に入っている `base` と `head` の SHA は、記録を作ったときの物になる。範囲の中の中身は同じなので、合否は変わらない。報告には、いまの SHA と、記録を作った時刻を書く。

### kiro-quality だけは、設定が無くてもコミットを読む検査として扱う
- **Decision**: 設定に `commits` を書いていない検査でも、コマンドの名前が `kiro-quality` なら、`--base` と `--head=HEAD` をコミットの指定として扱う(3.3)。`env … kiro-quality check …` のように、コマンドの途中に `kiro-quality` が単独の引数としてあるときも同じ。`bash -c` の文字列の中など、単独の引数でない所に `kiro-quality` の文字があれば、鍵を作れないものとする。
- **Why**: 設定の無いプロジェクトでも、比べるコミットが違う品質検査の結果を使い回してはいけない。`kiro-quality` は kiro 自身のコマンドなので、読む物が分かっている。
- **Not chosen**: 設定が無いときは品質検査の記録を使わない(設定を書くまで、いちばん重い検査の繰り返しが減らない)。

### 道具と環境の版は、4 つを鍵に含める
- **Decision**: (1) OS と CPU の種類、(2) 起動するコマンドの実体のファイルのハッシュ、(3) kiro のプラグインの版、(4) 設定の `versions` に書いたコマンドの終了コードと出力(2.1)。(4) のどれかが終了コード 0 で終わらなければ、鍵を作れないものとして、記録を使わず残さずに走らせる。
- **Why**: (1)〜(3) は、設定が無くても取れる。言語や道具の版、git の管理に入らない物は、プロジェクトだけが知っているので、(4) で足す。
- **Not chosen**: 環境変数を全部数える(会話ごとに違う値が入り、記録がほとんど見つからない)。要る環境変数は、`versions` に `[printenv, 名前]` を書いて数えられる。

### 鍵が作れないときは、記録を使わず残さずに走らせる
- **Decision**: git のリポジトリでない、指定したコミットが無い、範囲の `include` に、どのファイルにも合わないパターンがある、範囲の中に、サブモジュールか、管理に入っていない別の git のリポジトリがある、`exclude` で除いたらファイルが 1 つも残らない、`versions` のコマンドが失敗した、のどれかなら、検査は走らせるが、記録は使わず、残さない。理由を標準エラーの終わりに 1 行で出す。ただし、設定ファイル `checks.yaml` が読めないか、知らないキーがあるときだけは、検査を走らせずに終了コード 2 で止める。`always` の書き間違いを見過ごすと、必ず走らせるはずの検査が記録で済んでしまうためである。
- **Why**: 入力が分からないまま使い回すと、見逃しになる。検査を止めると、記録のために仕事が進まなくなる。
- **Not chosen**: どの場合もエラーで止める。

### 合否の判定まで進んだかは、終了コードと出力で決める
- **Decision**: 判定まで進んだとみなすのは、終了コードが `verdicts`(既定は 0 と 1)にあり、出力のどの行も `no_verdict` の正規表現に合わないときである(2.2、2.3)。どちらも検査ごとに設定に書ける。当てはまらない検査の記録は残すが、使わない。シグナルで止まった検査は記録を残さない。
- **Why**: 終了コードだけでは足りない。`kiro-quality` は、道具が無い、計測の結果を読めない、設定が誤り、のときも、不合格と同じ 1 を返す。`lean/check` は、Lean の版の確認が通らないときも 1 を返す。どちらも、理由が出力に出る。
- **kiro-quality の既定**: `no_verdict` を書いていなければ、結果の JSON の `reasons` に出る `*_tool_missing`・`*_unreadable`・`settings_invalid` の名前に合う正規表現を使う。設定の無いプロジェクトでも、用意を直したあとに「確かめられなかった」が返り続けないようにするためである。
- **Not chosen**: 終了コード 0 の記録だけを使う(不合格の記録も使う、という要件 2 の 2 番に反する)。
- **残る穴**: 用意ができていないことが、終了コードにも出力にも出ない道具では、不合格の記録が残る。誤って合格になることは無く、`--fresh` で走らせ直せる(D-1)。

### 二重起動は、「決める間のロック」と「走っている間のロック」で見分ける
- **Decision**: ロックを 2 種類に分ける(4.1〜4.3)。
  - `gate.lock`: 作業フォルダごとに 1 つ。走らせるかどうかを決める短い間だけ持つ。
  - `run-<鍵>-<実行番号>.lock`: 検査 1 回ごとに 1 つ。「実行番号」は、検査 1 回ごとに付ける番号である。検査を走らせている間だけ持つ。ふつうの起動も、必ず走らせる起動も、同じように持つ。
  - どの起動も、`gate.lock` を持っている間に、自分の `run-*.lock` を作ってロックを取り、それから `gate.lock` を放して検査を走らせる。記録の結果を返すだけの起動は、`run-*.lock` を作らない。
  - ふつうの起動は、`gate.lock` を持って、同じ鍵の `run-*.lock` を見る。ほかのプロセスが持っている物があれば、`gate.lock` を放し、その検査が終わるのを待って、もう一度決め直す。必ず走らせる起動は、見ずに走らせる。
- **Why**: 「待った」と数えるのは、検査が実際に走っていたときだけにする必要がある。1 つのロックで済ませると、記録を返しているだけの起動と重なったときにも「待った」ことになり、記録があるのに走らせてしまう(2.1 に反する)。flock は、持っているプロセスが全部終われば必ず外れる(4.2)。
- **Not chosen**: プロセスの番号を書いたファイル(強制終了のあとに残り、次の起動が待ち続ける)。共有のロック(`LOCK_SH`。`files` のインターフェースに新しい操作を足すことになり、web のテスト用の実装も変えることになる)。
- **守ること**:
  - ロックのファイルは、`files.write_atomic(new=True)` で作る。`gate.lock` は、同じ名前があればそれを使い、消さない。置き換えて作ると、2 つの起動が別のファイルのロックを持つ。
  - `run-*.lock` は、検査が終わったら、持っていたプロセスが消す。`gate.lock` を持った起動は、同じ作業フォルダの、だれも持っていない `run-*.lock` を見つけたら、強制終了の残りなので消す。同じ名前は 2 度使わない。
  - 待つ相手のファイルが、開く前に消えていたら、終わった物とみなす。

### 走っている検査は、kiro-check が止まってもロックを持ち続ける
- **Decision**: 検査を起動するとき、ロックのファイルのファイル記述子を引き継がせる。検査は新しいプロセスグループで起動し、`kiro-check` が受けたシグナルは、プロセスグループの全部に渡す。検査が終わったら、`kiro-check` は `flock` の解除を呼んでから閉じる。
- **Why**: `kiro-check` だけが強制終了すると、検査の本体は走り続ける。ロックが外れていると、次の起動が、同じ検査を重ねて走らせる(4.1)。引き継いでおけば、本体が終わるまでロックが残る。本体が終わると、使える記録が無いので、待っていた起動が走らせる(4.2)。解除を呼ぶのは、検査が裏に残したプロセスが、ファイル記述子を持ったままになることがあるためである。
- **Not chosen**: ファイル記述子を引き継がない(上のとおり重なる)。検査を必ず道連れで止める(強制終了では、止める処理を動かせない)。
- **残る穴**:
  - 検査が、ファイル記述子を閉じて別のプロセスを起動し、その検査自身も強制終了したときは、残ったプロセスをロックで見つけられない。
  - `kiro-check` が強制終了したあとに、検査が裏に残したプロセスがファイル記述子を持ち続けると、次の起動が待ち続ける。待っていることを知らせる行に、ロックのフォルダの場所を出す。残ったプロセスを止めるか、`--fresh` で起動すれば進める。

### 走っている同じ検査があれば、使える記録があっても待つ
- **Decision**: 起動したときに同じ検査が走っていれば、前の記録があっても、終わるのを待つ。待ったあとは、先に走っていた検査が残した記録か、待ち始めたあとに保存された記録だけを使う。先に走っていた検査の記録は、記録に入れた「実行番号」で見分ける。待ち始める直前に保存された物も、逃さないためである。使ってよい記録がどちらも無ければ、前からある記録に頼らずに走らせる(4.1、4.2)。待っている間に鍵が変わっていたら、新しい鍵で初めから決め直す。 鍵が同じでも、同じ検査がほかにもまだ走っていれば、それも待つ(4.1)。
- **Why**: 要件 4 の 1 番は、走っている検査の結果を返すこと、2 番は、使える記録を残さずに終わったら走らせることを求める。前の記録があるのに同じ検査が走っているのは、だれかが前の結果を疑って走らせ直しているときなので、その結果を待つ意味もある。
- **Not chosen**: すぐに前の記録を返す(4 の 1 番に反する)。待ったあとに前の記録を返す(4 の 2 番に反する)。

### ビルドした物が残っているかは、記録に付けたハッシュで確かめる
- **Decision**: 設定の `makes` に、検査が作るファイルやフォルダを書く。走り終わったときに、その中身のハッシュを記録に付ける。記録を使うのは、いまの作業フォルダの同じ場所の中身が、そのハッシュと同じときだけである(6.7)。不合格のビルドで物ができなかったときは「無い」と記録し、いまも無ければ同じとみなす(2.2)。 `makes` に書いた物がシンボリックリンクなら、リンク先の文字列に加えて、行き先の中身もハッシュに含める。終了コード 0 なのに物が無い記録は、使わない。`makes` を書いていないビルドで、作った物をあとの手順で使うときは、スキルの決まりが `--fresh` を求める。
- **Why**: 「残っているはず」という役の判断に頼らずに、機械で確かめられる。
- **Not chosen**: 作った物を記録に入れて戻す(置き場が大きくなり、書き戻しで作業フォルダを変えてしまう)。

### 役と時刻は、標準エラーの終わりの 1 行で知らせる
- **Decision**: `kiro-check run` は、検査の標準出力と標準エラーをそのまま流し、検査が終わったあとに、`kiro-check:` で始まる 1 行を標準エラーに足す。走らせたか、記録の結果か、その記録を作った役、始まりの時刻、かかった時間、記録を残さなかったときの理由が書いてある(1.5、7.1)。標準出力には何も足さない。同じことは `kiro-check list --spec <名前>` でも読める。
- **Why**: 報告を書く役が、記録を作った役と時刻を知る方法が要る。検査が出したバイト列は変えていない。標準出力の JSON(品質検査)は、そのまま読める。
- **Not chosen**: 何も足さない(役が別のコマンドで調べ直すことになり、忘れると報告に載らない)。標準出力に足す(JSON が壊れる)。

### 役の名前は、必ず渡す
- **Decision**: `--role` を必須の引数にする。`--spec` は、スペックを進めているときだけ付ける(1.1、8.1)。
- **Why**: サブエージェントは親の環境変数を引き継ぐので、環境変数からは、点検役と実装者を見分けられない。
- **Not chosen**: 環境変数から推し量る。

### 検査には、呼んだ側の環境をそのまま渡す
- **Decision**: `bin/kiro-check` は、受け取った `PATH` と `VIRTUAL_ENV` を控えておき、検査と `versions` のコマンドを起動するときに元に戻す(1.5、4.4)。`PYTHONPATH` は、`run-python --clean-env` が防ぐ。
- **Why**: `run-python` が uv を通すとき、uv は自分の環境を `PATH` の先頭に入れる。そのまま渡すと、プロジェクトの物ではない Python で検査が走る。
- **Not chosen**: `run-python` を直す(ほかのコマンドの動きも変わる)。

### e2e のテストは、設定の 1 行で、いつも走らせる
- **Decision**: sdd の設定では、画面のビルドと e2e を 1 つの検査 `e2e` にまとめ、`always: true` を付ける(10.4)。スキルの決まりでは、e2e と、起動して動くかを確かめる検査を `--fresh` で走らせる(6.6)。この決まりは `rules/check-records.md` の 1 か所だけに書く。
- **Why**: sdd の e2e の結果は、git の管理に入らないビルドした物とブラウザ、起動したサーバーにも左右されるので、入力のファイルだけでは決まらない。設計者が選んだことで、利用者が要件として承認した。
- **Not chosen**: e2e も記録で済ませる(古いビルドに対する結果を使い続けうる)。結果が入力だけで決まる形に直せたら、`always` の行を消し、`rules/check-records.md` の 1 文を直せば変えられる。

### 古い記録は、頼まれたときだけ消す
- **Decision**: `kiro-check prune [--days 30]` が、その日数より前に保存した記録と、スペックごとの起動の控えのうち、最後の起動がその日数より前の物を、ファイルごとに消す(8.2)。ロックのファイルには触らない。使い終わったときに消えるためである。ほかのコマンドは、何も消さない。
- **Why**: 消すと、記録を作り直すまで検査が走る。いつ消すかは、利用者が選べるほうがよい。消した記録は戻せないが、検査を走らせれば同じ物が作れる。
- **Not chosen**: 保存のたびに自動で消す。

### 記録を書くのがコマンドだけであることは、決まりと報告で守る
- **Decision**: 記録には、壊れた物を見つけるためのハッシュだけを付ける。役が書いた偽の記録を見破る仕組みは作らない。決まりの文で禁じ、記録で済ませた検査を報告に載せる(5.4、7.1)。
- **Why**: 置き場は、どの役も書ける場所である。秘密の鍵を置いても、同じ役が読める。
- **Not chosen**: 署名。

### 変更の大きさを large に上げる
- **Decision**: `standard` から `large` に上げ、設計書に全部の節を書く。
- **Why**: `parts` は、別のスペック(quality-check-speed)が持ち続ける機能との境で、このスペックが形を決める。`change-size.md` の「機能をまたぐ」に当たるか迷うときは `large` とする決まりである。
- **Not chosen**: 同じ機能 `spec-workflow` の中の受け渡しとみて `standard` のままにする(聞き取りのときの判断)。

## File Structure Plan

### Directory Structure
```
plugins/kiro/
├── bin/
│   └── kiro-check                  # ラッパー。run-python を --clean-env で呼ぶ (1.1, 4.4)
├── backend/kiro_spec/checks/
│   ├── __init__.py                 # 空
│   ├── rules.py                    # 決まり。鍵・記録の型、使ってよいか、待つか、残すか (1.4, 2.1, 2.2, 2.3, 2.4, 2.5, 4.1, 4.2, 4.3)
│   ├── settings.py                 # checks.yaml を読み、検査する。範囲を狭めた変更を見つける (3.1, 3.2, 3.4)
│   ├── inputs.py                   # ファイルとコミットの中身、版、作った物のハッシュ (1.3, 3.2, 3.3, 6.7)
│   ├── store.py                    # 記録のファイル。保存、読み出し、控え、片付け (1.1, 1.2, 8.1, 8.2)
│   ├── turns.py                    # 同じ検査の順番。flock (4.1, 4.2, 4.3)
│   ├── process.py                  # 子プロセス。出力を流しながら、控えを取る、シグナルを渡す。呼んだ側の環境に戻す (1.5, 4.4)
│   ├── parts.py                    # quality-check-speed も使うインターフェース (9.1, 9.2)
│   ├── runner.py                   # 1 回の起動の流れ (1.4, 1.5, 2.1, 4.1)
│   └── cli.py                      # main。引数、終了コード、知らせの行、一覧 (1.1, 2.4, 7.1, 8.1, 8.2)
├── backend/tests/
│   ├── checks_project.py           # テストの補助。メモリの中のプロジェクトと、偽の Deps (全部)
│   ├── test_kiro_checks_run.py     # kiro-check run (1.1〜1.5, 2.1〜2.5, 3.1〜3.3, 4.1〜4.3, 6.7)
│   ├── test_kiro_checks_commands.py  # list・prune・narrowed (3.4, 8.1, 8.2)
│   ├── test_kiro_checks_parts.py   # parts (9.1, 9.2)
│   ├── test_kiro_checks_lean.py    # モデルとの差分テスト (2.1〜2.5, 3.2, 3.4, 4.1〜4.3)
│   ├── test_kiro_boundary_checks.py  # 本物の git・子プロセス・ロック・ファイル・時刻 (1.2, 1.3, 1.5, 2.3, 3.3, 3.4, 4.1〜4.3, 6.7)
│   └── test_kiro_boundary_bin_check.py  # bin/kiro-check をプロセスとして起動する (4.4)
├── rules/
│   └── check-records.md            # 役の決まり。走らせ方、証拠、--fresh を付けるとき、報告の書き方 (5.2, 5.3, 5.4, 6.1〜6.7, 7.1, 7.2)
└── templates/settings/
    └── checks.yaml                 # 設定のひな形 (3.1)
.kiro/settings/
└── checks.yaml                     # sdd の設定 (10.1, 10.2, 10.3, 10.4)
lean/Models/VerificationRecord/     # モデル。設計で書いた (2.1〜2.5, 3.2, 3.4, 4.1〜4.3)
```

### Modified Files
- `plugins/kiro/backend/kiro_spec/files.py` — リンク先の文字列を、書かれたまま返す `read_link` を足す(1.3)
- `plugins/kiro/backend/tests/conftest.py` — web のメモリの中の実装に、`read_link` を足す。web は変えない(1.3)
- `plugins/kiro/skills/verify-completion/SKILL.md` — 説明(`description`)と冒頭の文、Inputs、Gate Function の 3、Lean の「fresh run」、言い訳の表の 2 行を、「いまの中身に対する証拠」に直す(5.1、5.2、5.3)
- `plugins/kiro/skills/impl/SKILL.md` — 「Discover validation commands」で `checks.yaml` の検査を先に見る。「Verify yourself」、Lean の対象の検査、APPROVED のあとと GO のあとの確認を、`kiro-check` から走らせる。「fresh evidence」の文も合わせる(5.1、6.1)
- `plugins/kiro/skills/impl/templates/implementer-prompt.md` — 80 行目付近の、検証のコマンドの走らせ方(6.1)
- `plugins/kiro/skills/impl/templates/reviewer-prompt.md` — 渡す検証のコマンドの形と、役の名前(6.1)
- `plugins/kiro/skills/review/SKILL.md` — 1、6.5、11.5 の走らせ方と、報告の `CHECK_RECORDS`(6.1、7.1)
- `plugins/kiro/skills/validate-impl/SKILL.md` — 「Rules that always hold」の「fresh evidence」の文、A、D、D.5、D.7 の走らせ方、main を取り込んだあとの検証(判断の要る確認は、全体を読み直す)、報告の `CHECK_RECORDS` と `CHECK_NARROWED`。狭めた範囲を報告に載せる確認 D.75 を足す(3.4、5.1、6.1〜6.7、7.1、7.2)
- `plugins/kiro/rules/lean-model.md` — 「from a fresh run」を、いまの中身に対する結果に直す(5.1、6.1)
- `plugins/kiro/rules/quality-gate.md` — 「The command」に、`kiro-check` から走らせることを足す(6.1)
- `plugins/kiro/rules/project-settings.md` — 「Not covered」に、`checks.yaml` は、検査を走らせる作業フォルダの中の物を読む、という説明を足す(3.1)
- `plugins/kiro/agents/validator.md`・`plugins/kiro/agents/implementer.md` — 検査の走らせ方と、証拠の文(5.2、5.3、6.1、6.2)
- `plugins/kiro/README.md` — コマンドの一覧と、`kiro-check` の説明(8.1、8.2)
- `CLAUDE.md`(sdd) — テストと品質検査を `kiro-check` から走らせる方法(10.1)
- `lean/lakefile.toml`・`lean/README.md` — モデルの登録(設計で済んだ)

**届けるときに変える物**: `plugins/kiro/plugin.json` と `plugins/kiro/.claude-plugin/plugin.json` の `version`。最終の検証の前に、同じ値(1.18.6)に上げる。

**変えなくて済んだ物**: `plugins/kiro/backend/setup.cfg`。新しいテストは、どれも mutmut の写しの中で動く。

## System Flows

### 1 回の起動(`kiro-check run`)

```mermaid
flowchart TB
    Start[起動] --> Key[鍵を作る]
    Key -->|作れない| RunOnly[走らせて記録は残さない]
    Key -->|作れた| Forced{必ず走らせるか}
    Forced -->|はい| Mark[実行中を示すロックを取る]
    Forced -->|いいえ| Busy{同じ検査が走っているか}
    Busy -->|走っている| Wait[終わるのを待つ]
    Wait --> Key2{鍵を作り直して同じか}
    Key2 -->|違う| Forced
    Key2 -->|同じ| Busy2{まだ走っている物があるか}
    Busy2 -->|ある| Wait
    Busy2 -->|ない| New{先に走っていた検査が使える記録を残したか}
    New -->|残した| Reuse
    New -->|残さない| Mark
    Busy -->|走っていない| Find{使える記録があるか}
    Find -->|ある| Reuse[記録の結果を返す]
    Find -->|ない| Mark
    Mark --> Run[走らせる]
    Run --> Again[鍵をもう一度作る]
    Again -->|同じ| Save[記録を残す]
    Again -->|違う| Drop[記録を残さない]
```

- 記録は、`run-*.lock` を放す前に保存する。待っていた起動が、保存の前に記録を探さないためである。
- 「同じ検査が走っているか」から、「実行中を示すロックを取る」か「記録の結果を返す」に決まるまでは、`gate.lock` を持つ。待つ間は放す。
- 待ち始めたときに、待っていることを標準エラーに 1 行で出す。待つ時間の上限は無い。待つのをやめたいときは、起動を止める。止めても、走っている検査には影響しない。
- `kiro-check` が SIGINT・SIGTERM・SIGHUP を受けたら、検査のプロセスグループに同じシグナルを渡し、終わるのを待って、記録を残さずに `128 + 番号` で終わる。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 記録の項目 | store, runner, cli | `kiro-check run` | 1 回の起動 |
| 1.2 | 消えず、ほかの作業フォルダから読める | store | 置き場 | — |
| 1.3 | 作業フォルダの中身と結び付ける | inputs | `Parts.fingerprint` | 1 回の起動 |
| 1.4 | 途中で変わったら残さない | runner, rules | `kiro-check run` | 1 回の起動 |
| 1.5 | 終了コードと出力をそのまま返す | process, cli | `kiro-check run` | 1 回の起動 |
| 2.1, 2.2, 2.3 | 記録の結果を使う条件 | rules, runner | `kiro-check run` | 1 回の起動 |
| 2.4, 2.5 | 必ず走らせる指定 | rules, settings, cli | `--fresh`、`always` | 1 回の起動 |
| 3.1, 3.2 | 入力の範囲と既定 | settings, inputs | `checks.yaml` | — |
| 3.3 | コミットの中身 | inputs, settings | `commits` | 1 回の起動 |
| 3.4 | 狭めた変更を報告に載せる | settings, validate-impl | `kiro-check narrowed` | — |
| 4.1, 4.2, 4.3 | 二重起動 | turns, runner, rules | `kiro-check run` | 1 回の起動 |
| 4.4 | 直接走らせたときは変えない | kiro-check | — | — |
| 5.1, 5.2, 5.3, 5.4 | 証拠の決まり | verify-completion, check-records | — | — |
| 6.1〜6.6 | 役割ごとの走らせ方 | check-records, impl, review, validate-impl, 役の定義 | `kiro-check run` | — |
| 6.7 | ビルドした物 | inputs, rules, check-records | `makes` | 1 回の起動 |
| 7.1, 7.2 | 報告 | cli, review, validate-impl | 知らせの行、`CHECK_RECORDS` | — |
| 8.1 | スペックごとの一覧 | store, cli | `kiro-check list` | — |
| 8.2 | 片付け | store, cli | `kiro-check prune` | — |
| 9.1, 9.2 | 品質検査からも使える部品 | parts | `Parts` | — |
| 10.1〜10.4 | sdd の設定 | sdd の checks.yaml | `checks.yaml` | — |

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies (P0/P1) | Contracts |
|-----------|--------------|--------|--------------|--------------------------|-----------|
| cli | コマンド | 引数を読み、結果を返す | 1.1, 1.5, 2.4, 3.4, 7.1, 8.1, 8.2 | runner (P0), store (P0) | Service |
| runner | コマンド | 1 回の起動の流れ | 1.4, 1.5, 2.1, 4.1 | rules, parts, turns, process (P0) | — |
| rules | 決まり | 使うか、待つか、走らせるか、残すか | 1.4, 2.1〜2.5, 4.1〜4.3 | 無し | — |
| settings | 設定 | `checks.yaml` | 2.5, 3.1, 3.2, 3.4 | qa_yaml (P0) | State |
| inputs | 入力 | 中身と版のハッシュ | 1.3, 3.2, 3.3, 6.7 | git (P0) | — |
| store | 置き場 | 記録のファイル | 1.1, 1.2, 8.1, 8.2 | files (P0) | State |
| turns | 順番 | 二重起動 | 4.1〜4.3 | files (P0) | — |
| process | 子プロセス | 出力を流し、控えを取る | 1.5 | OS (P0) | — |
| parts | 共有の部品 | quality-check-speed との境 | 9.1, 9.2 | settings, inputs, store (P0) | Service |
| check-records | 決まりの文書 | 役の決まり | 5.2〜5.4, 6.1〜6.7, 7.1, 7.2 | cli (P0) | — |

### コマンド

#### kiro-check

```
kiro-check run --role <役> [--spec <スペック>] [--fresh] <検査の名前> [-- <足す引数> …]
kiro-check run --role <役> [--spec <スペック>] [--fresh] -- <コマンド> …
kiro-check list --spec <スペック>
kiro-check narrowed --base <コミット>
kiro-check prune [--days <日数>]
```

- 1 つ目の形は、`checks.yaml` の検査を、書かれたフォルダ(`cwd`)で走らせる。`--` のあとの引数は、書かれたコマンドの後ろに足す。2 つ目の形は、設定に無い検査を、カレントディレクトリで走らせる。範囲は全部のファイル、`verdicts` は 0 と 1 である。
- カレントディレクトリは、作業フォルダの中ならどこでもよい。設定は、作業フォルダの最上位の `.kiro/settings/checks.yaml` を読む。
- コマンドは、シェルを通さずに起動する。シェルが要るときは、`bash -c` をコマンドに書く。標準入力は、そのまま渡す。

| 終了コード | `run` | ほかのサブコマンド |
|---|---|---|
| 0 | 検査の終了コードをそのまま返す。シグナルで止まったときは `128 + 番号` | できた |
| 2 | 検査が終了コード 2 を返したときのほか、引数の誤り、設定の誤り、コマンドを起動できないとき(標準エラーに `kiro-check:` で始まる理由が出て、検査は走っていない) | 引数・設定・コミットの誤り、git のリポジトリでない |

**知らせの行**(標準エラーの最後の 1 行。どれか 1 つ):

```
kiro-check: 走らせた(server-tests、実装者、2026-12-24T10:00:00Z、291 秒、終了コード 0、記録 <番号>)
kiro-check: 走らせた(server-tests、実装者、2026-12-24T10:00:00Z、291 秒、終了コード 0、記録なし: 走っている間に入力が変わった)
kiro-check: 走らせた(server-tests、実装者、2026-12-24T10:00:00Z、2 秒、終了コード 2、記録 <番号>、次は使わない: 合否の判定まで進んでいない)
kiro-check: 記録の結果(server-tests、記録を作った役 実装者、2026-12-24T10:00:00Z、291 秒、終了コード 0、記録 <番号>)
```

名前の無い検査では、名前の所にコマンドが入る。番号は、記録のファイルの名前である。

- `list`: 検査ごとの、走らせた回数、合計の時間、記録で省いた回数、省いた時間と、全体の合計を出す。続けて、起動の 1 回ずつを、時刻の順に、上の知らせと同じ項目で並べる。行の頭に、起動した時刻と、起動した役を付ける。記録の結果で済んだ行では、起動した役と、記録を作った役が違うことがあるためである(7.1、8.1)。
- `narrowed`: `--base` のコミットの `checks.yaml` と、いまの `checks.yaml` を比べ、記録の結果で済ませる条件を緩める変更を 1 行に 1 つ出す。そのような変更が無ければ、「無い」ことを 1 行で知らせる。種類は、範囲を書いていなかった検査に範囲を書いた、検査に書いた範囲の一部を外した、含める物を減らした、除く物を増やした、`always` を外した、`versions`・`commits`・`makes`・`no_verdict` を減らした、`verdicts` を増やした、検査を消した、である(3.4)。検査の名前を変えると、前の名前は「検査を消した」、新しい名前は前の設定に無い検査として並ぶ。検査を消すと、`always` や `versions` の指定も一緒に無くなる。そのあとで、検査の名前の代わりに、同じコマンドを `kiro-check run` に直接渡すと、記録の結果で済んでしまうことがある。そのため、検査を消したことも報告に載せる。`--base` のコミットに `checks.yaml` が無いか、検査が載っていなければ、前は全部のファイルを数えていたとみなす。`commits` と `no_verdict` を書いていない `kiro-quality` は、組み込みの既定の値で比べる。どちらかの設定に誤りがあれば、終了コード 2 で終わる。
- `prune`: 消した件数を出す。このコマンドが作る物と名前や形の違うファイルは、消さずに残す。

### 共有の部品(quality-check-speed との境)

#### parts

| Field | Detail |
|-------|--------|
| Intent | 「入力が同じ」の決め方と、記録の置き場を、ほかのコマンドに渡す |
| Requirements | 9.1, 9.2 |

**Responsibilities & Constraints**
- `kiro-check` の `runner` も、このインターフェースを使う。決め方が 2 つに分かれないようにするためである。
- 保存する中身の形は、使う側が決める。`parts` は、中身を読み解かない。

**Contracts**: Service [x] / API [ ] / Event [ ] / Batch [ ] / State [ ]

`kiro_spec.checks.parts` から `open_parts`・`Parts`・`Unknown`・`Git`・`JsonValue` を import する。本物の git は、省いたときの既定(`system_git`)なので、使う側は渡さなくてよい。

##### Service Interface
```python
@dataclass(frozen=True)
class Unknown:
    """入力の中身や置き場が分からない理由。"""
    detail: str

def open_parts(
    root: Path, git: Git = system_git, now: Callable[[], int] = time.time_ns
) -> Parts | Unknown: ...

class Parts:
    store: Store                      # 記録の置き場。kiro-check だけが使う
    def fingerprint(
        self, names: Sequence[str] | None, commits: Sequence[str] = ()
    ) -> str | Unknown: ...
    def key(self, values: Mapping[str, JsonValue]) -> str: ...
    def load(self, area: str, key: str) -> list[Mapping[str, JsonValue]]: ...
    def save(self, area: str, key: str, data: Mapping[str, JsonValue]) -> Unknown | None: ...
    def add(self, area: str, key: str, data: Mapping[str, JsonValue]) -> str | Unknown: ...
```
- `open_parts`: `root` には、作業フォルダの git の最上位を渡す。最上位でないか、git のリポジトリでなければ `Unknown` を返す。`now` は、記録の番号に使う時刻(ナノ秒)を返す関数である。テストが時計の偽物を渡すための引数なので、ふつうは省く。
- `fingerprint`: `checks.yaml` の `inputs` に書いた範囲の名前を渡すと、いまの作業フォルダの、その範囲の中身のハッシュを返す。`None` なら、全部のファイル。`commits` を渡すと、そのコミットの、同じ範囲の中身も数える。次のどれかなら `Unknown` を返す: 知らない名前、空の並び、設定の誤り、無いコミット、どのファイルにも合わないパターン、除いたらファイルが残らない範囲、範囲の中のサブモジュールか別の git のリポジトリ。
- `key`: 値を、キーの順をそろえた JSON にしてハッシュにする。`fingerprint` の結果、コマンド、道具の版、使う側のコードの版などを入れる。
- `load`: その鍵の記録を、古い順に返す。壊れた記録、決まった形式になっていない記録は入らない。無いときと、置き場を読めないときは空。
- `area` が決まった形でないときは、`load` も `save` も `ValueError` にする。呼ぶ側のコードの誤りだからである。
- `kiro-check prune` は、全部の `area` の古い記録を消す。`measures` の記録も、同じ日数で消える。
- `save`: 1 件を保存する。書けなければ、理由を `Unknown` で返す。例外にしない。
- `add`: `save` と同じで、保存できたら、記録の番号を返す。番号が要らなければ `save` を使う。
- **使う側の決まり**:
  1. 走らせる前とあとで `fingerprint` を取り、違えば保存しない。
  2. `Unknown` のときは、保存した結果を使わず、保存もしない。
  3. `area` には、自分の名前(品質検査は `measures`)を使う。`checks` は `kiro-check` の物なので使わない。`area` の名前には、英小文字とハイフンだけが使える。
  4. 計測の入力の範囲の名前は、品質の設定の側に書く。範囲そのものは `checks.yaml` に書く。
- `kiro-check` は `kiro-quality` の全体を 1 つの検査として扱う。`--fresh` は、中の計測の使い回しには伝わらない。計測もやり直すときは、`kiro-quality` の指定を `--` のあとに足す。

### 中の部品のあいだの約束

```python
class Deps(Protocol):
    git: Git                 # git を起動して (終了コード, 標準出力のバイト列) を返す
    probe: Probe             # versions のコマンドを起動して (終了コード, 出力) を返す
    spawn: Spawn             # 検査を起動し、出力を流しながら、控えを取る。Finished か Stopped、起動できなければ Unstartable を返す
    turns: Turns             # 同じ検査の順番
    clock: Clock             # いまの時刻、かかった時間、待つ間の一時停止

class Turns(Protocol):
    place: str                                                   # 待ち始めの知らせに出す、ロックのフォルダの場所
    def deciding(self) -> AbstractContextManager[Gate]: ...      # gate.lock を持つ間
    def wait(self, runs: Sequence[str]) -> None: ...             # 実行番号の検査が全部終わるまで待つ

class Gate(Protocol):
    def running(self, key: str) -> list[str]: ...                # いま走っている検査の、実行番号
    def begin(self, key: str) -> Run: ...                        # 実行中を示すロックを取る。放すのは Run.end()
```
- `Run` は、実行番号と、検査に引き継がせるロックのファイル記述子を持つ。`Gate` を出たあとも、`end()` を呼ぶまでロックを持つ。
- `spawn` は、検査のプロセスが終わったら、それまでに届いた出力で打ち切る。検査が裏に残したプロセスが出力を開いたままでも、待ち続けない。
- `Deps` は `cli.main(argv, deps)` の引数である。省くと、本物を使う。

**鍵に入れる物**(1 つでも違えば、別の検査とみなす):

| 物 | 形 |
|---|---|
| コマンド | 引数の並び(つないだ文字列にはしない)。コミットの指定の値は除く |
| `{root}` を含む引数 | `--` のあとにそのまま書かれた `{root}`。設定に書いた、置き換わる `{root}` と分けるため |
| 走らせるフォルダ | 最上位からの相対のパス |
| 設定の `env`・`verdicts`・`no_verdict` | 書いたままの値 |
| 入力の中身 | 範囲の中のファイルの、パス・種類・中身のハッシュ |
| 読むコミットの中身 | オプションごとに、範囲の中のファイルの、パス・種類・中身のハッシュ |
| 道具と環境の版 | 「道具と環境の版は、4 つを鍵に含める」の 4 つ |

検査の名前、役、スペック、`always`、`--fresh` は入れない。

### 設定

#### checks.yaml

```yaml
version: 1
inputs:                      # 入力の範囲。名前は、検査と品質の設定から指す
  server:
    include: ['backend/**', 'uv.lock']
    exclude: ['**/*.md']     # 省ける
checks:
  server-tests:
    command: [uv, run, pytest]
    cwd: backend             # 省くと最上位
    env: {MODE: test}        # 足す環境変数。省ける
    inputs: [server]         # 省くと、全部のファイル
    versions: [[uv, --version]]   # 出力を鍵に含めるコマンド。省ける
    commits: ['--base', '--head=HEAD']   # コミットを渡すオプション。省ける
    makes: [dist]            # 検査が作る物。省ける
    verdicts: [0, 1]         # 合否の判定まで進んだ終了コード。省くと 0 と 1
    no_verdict: ['^ERROR: no space']   # 出力のどれかの行に合えば、判定まで進んでいない。省ける
    always: false            # いつも走らせる指定
```
- パスと、パスのパターン(`**`・`*`・`?`)は、最上位からの相対で、意味は `quality.yaml` と同じである。
- `command`・`cwd`・`env`・`versions`・`makes` では、`{root}` が作業フォルダの最上位の絶対パスに置き換わる。鍵には、置き換える前の文字列を入れる。作業フォルダが違っても、同じ検査として扱うためである。`cwd` が作業フォルダの外を指すときは、設定の誤りとする。
- `versions` は、最上位で走らせる。
- 知らないキー、重なる名前、`checks` が指しているのに `inputs` に無い範囲、`inputs`・`include`・`command` の空の並びや値の無いキーは、設定の誤りとする。空の並びを「何も数えない」と読むと、コードを変えても古い結果が返るためである。理由は、上の「鍵が作れないときは、記録を使わず残さずに走らせる」にある。

#### sdd の設定

| 検査 | コマンド | 入力の範囲 | ほか | テストの全件 |
|---|---|---|---|---|
| `server-tests` | `scripts/host test backend` | runner, plugin, lean | | 入る |
| `screen-tests` | `scripts/host test frontend` | runner, screen | | 入る |
| `lean-tests` | `scripts/host test lean` | runner, plugin, lean | | 入る |
| `lean-check` | `{root}/lean/check` | plugin, lean | `versions` に、道具の写し(`lean/check`・`lean/formulas`・`lean/OracleLib.lean`)の `sha256sum` を足す。`no_verdict` に、版の確認が通らなかったときの行、`kiro-lean ` で始まる行(Lean をインストールできなかったとき)、`lake が見つかりません` の行 | 入らない |
| `trials-tests` | `scripts/host test trials` | runner, plugin, trials | | 入る |
| `scripts-tests` | `scripts/host test scripts` | runner | | 入る |
| `lint` | `scripts/host test lint` | runner, plugin | | 入らない |
| `quality` | `{root}/plugins/kiro/bin/kiro-quality check` | runner, plugin, lean, quality | `commits`、`env`(`KIRO_QUALITY_BACKEND` と `KIRO_QUALITY_PYTHON`)。`versions` に、道具の写し(`lean/formulas`・`lean/OracleLib.lean`)の `sha256sum` を足す | 入らない |
| `e2e` | `bash -c` で、画面のビルドと、`plugins/kiro/frontend/e2e/` の 4 つを続けて走らせ、1 つでも失敗したら止まる。`cwd` は `.host/app/frontend`、`env` に `NODE_PATH` | screen, plugin, runner | `always: true` | 入らない |

- 「テストの全件」に入る 5 つが、最終の検証で 1 回は `--fresh` で走らせる物である。この区別は設定には無いので、`checks.yaml` のコメントと `CLAUDE.md` に書く。
- `lean-check` を `lean-tests` と分けるのは、`scripts/host` を通すと、`lean/check` の終了コード 2(比べる検査を走らせられなかった)が 1 に変わり、最終の検証が、NO-GO とすべきか、手での確認を求めるべきかを見分けられないためである。
- `scripts/host` を通す検査では、中の道具が起動できなかったときも終了コード 1 になる。`lean-tests` と `server-tests` の `no_verdict` には、`lean-check` と同じ行を書く。ほかの検査の `no_verdict` にも、実装で確かめた、道具が起動できなかったときの行を書く。

| 範囲 | 含める物 |
|---|---|
| `runner` | `host.json`、`scripts/**` |
| `plugin` | `plugins/**`、`.claude-plugin/**` |
| `screen` | `plugins/kiro/frontend/**`、`plugins/kiro/plugin.json` |
| `lean` | `lean/**` |
| `trials` | `.kiro/trials/**` |
| `quality` | `.kiro/settings/quality.yaml` |

- `host.json` は `runner` に入り、`lean-check` 以外の検査は、どれも `runner` を入力に数える。`lean-check` は `.host/` を使わない。使うパッケージの版を決めるファイル(`uv.lock`・`package-lock.json`)は web の側にあり、`host.json` のコミットで決まる(10.2)。
- `lean-check` 以外のどの検査にも、`versions` に、`.host/` のコミット(`git -C .host rev-parse HEAD`)、`uv`、`node`、`.host/` の Python の版を書く。`host.json` だけを変えて `scripts/host setup` を忘れたときも、`.host/` の違いが鍵に出る。
- `lean/` の道具の写しは、git が無視するので、範囲には入らない。写しを使う検査は 4 つある。`server-tests` と `lean-tests` は、`scripts/host` が毎回原本から置き直し、原本は範囲 `plugin` に入っているので、写しを数えなくてよい。`lean-check` と `quality` は、そこにある写しをそのまま使うので、`versions` で数える。数えないと、古い写しで合格した結果が、写しを置き直したあとにも返る。写しが 1 つも無い状態で始めた `quality` は、鍵を作れないので、その 1 回だけ記録が残らない。先に `kiro-lean init` を走らせれば残る。
- `.kiro/specs/`、`.kiro/steering/`、`.kiro/baseline/`、最上位の書類は、どの範囲にも入らない(10.3)。
- 上の範囲は、テストのコードを読んで決めた(`research.md`)。実装では、範囲の外のファイルを全部消した写しで検査を走らせ、もとの作業フォルダと同じ数のテストが通ることを確かめてから確定する。足りなければ、範囲を広げる(10.1)。

### web に渡す設定の書き方

この節は、web(agent-web-developer)で設定を書く人が、ここだけを読んで作業できるように書く。web の設定そのものを書くことは、このスペックの範囲の外である。作業は、`kiro-check` の入った kiro をインストールしたあとに始める。`command -v kiro-check` が場所を出せば、入っている。

**書く場所**: web のリポジトリの最上位の `.kiro/settings/checks.yaml`。コミットする。検査を走らせる作業フォルダの中の物が読まれる。設定の見本は、`kiro-root` が出すフォルダの `templates/settings/checks.yaml` にある。

**書かないときの動き**: ファイルが無くても `kiro-check` は使える。古い結果を誤って使うことは無いが、書類を 1 つ変えただけでも検査がやり直される。

| キー | 書く物 | 書かないとき |
|---|---|---|
| `version` | `1` | 設定の誤りになる |
| `inputs.<範囲>.include` | 検査の結果を変えうるファイルを表す、パスのパターンの並び。最上位からの相対で、`**`・`*`・`?` が使える。どのファイルにも合わないパターンが 1 つでもあると、記録が残らない | 設定の誤りになる |
| `inputs.<範囲>.exclude` | `include` から除く物 | 何も除かない |
| `checks.<検査>.command` | コマンドの引数の並び。シェルは通らない | 設定の誤りになる |
| `checks.<検査>.cwd` | 走らせるフォルダ。最上位からの相対 | 最上位 |
| `checks.<検査>.env` | 足す環境変数 | 何も足さない |
| `checks.<検査>.inputs` | 範囲の名前の並び | git が無視しない全部のファイルを数える |
| `checks.<検査>.versions` | 版を出すコマンドの並び。`cwd` を書いていても、最上位で走る。終了コード 0 で終わらない物があると、記録が残らない。git の管理に入らない物の違いも、ここで数える | OS と CPU、起動するコマンドの実体、kiro の版だけを数える |
| `checks.<検査>.commits` | コミットを渡すオプション。例: `['--base', '--head=HEAD']` | コミットの内容を数えない。`kiro-quality` だけは、書かなくても数える |
| `checks.<検査>.makes` | 検査が作り、あとの手順で使う物。`cwd` ではなく、最上位からの相対。例: `[app/frontend/dist]` | 作った物が残っているかを確かめない |
| `checks.<検査>.verdicts` | 合否の判定まで進んだ終了コード | `[0, 1]` |
| `checks.<検査>.no_verdict` | 「走らせられなかった」ことを示す出力の行の正規表現 | 終了コードだけで決める。`kiro-quality` だけは、既定の正規表現を使う |
| `checks.<検査>.always` | いつも走らせるなら `true` | `false` |

知らないキー、空の並び、値の無いキーは、設定の誤りになる。`command`・`cwd`・`env`・`versions`・`makes` の中の `{root}` は、作業フォルダの最上位の絶対パスに置き換わる。絶対パスが要るときに使う。

**手順**:
1. 検査を並べる。バックエンドのテスト、画面のテスト、画面のビルド、lint、Lean の検査、品質検査、e2e。
2. 検査ごとに、結果を変えうるファイルを、テストのコードを読んで調べる。web では、テストがほかのフォルダも読む。kiro が web にあったときに調べた例では、バックエンドのテストは `lean/` と、実物の QA の記録(`.kiro/specs/*/qa/*.yaml`)を読み、画面のテストは `lean/` と、バックエンドのテストのデータの一部を読んでいた。kiro が移ったあとの形で、調べ直す。
3. `uv.lock` と `package-lock.json` を、それに頼る検査の範囲に入れる。
4. 画面のビルドには `makes` を書く。e2e には `always: true` を書く。品質検査には `commits` を書き、範囲に `.kiro/settings/quality.yaml` を入れる。
5. 迷うファイルは、範囲に入れる。入れすぎても、検査が余分に走るだけで済む。

**正しいかの確かめ方**:
1. `kiro-check run --role 実装者 <検査>` を 2 回続けて走らせる。2 回目の最後の行が `kiro-check: 記録の結果` で始まれば、記録が使えている。設定の誤りがあれば、終了コード 2 と理由が出る。`記録なし:` と出たら、続く理由を直す。`always` を書いた検査は、2 回とも走る。
2. 範囲に入れたファイルを 1 つ変えて、もう一度走らせる。`kiro-check: 走らせた` と出ればよい。変更は元に戻す。
3. `.kiro/specs/` の下の、範囲に入れていない書類を変えて、もう一度走らせる。`記録の結果` と出ればよい。変更は元に戻す。
4. 範囲の漏れを見る。`git worktree add` で使い捨ての作業フォルダを作り、依存パッケージをインストールして、検査が通ることを見る。次に、`git ls-files` で全部のファイルを並べ、範囲の `include` に合わない物(と `exclude` に合う物)を消して、検査を直接走らせる。もとの作業フォルダと同じ数のテストが通れば、漏れは見つからなかったことになる。落ちたら、読めなかったファイルを範囲に足す。
5. `kiro-check narrowed --base <変更の前のコミット>` で、狭めた範囲が並ぶことを見る。

### 役の決まり(rules/check-records.md)

スキルと役の定義は、決まりを写さず、この文書を指す。書くことは次のとおり。

| 場面 | 走らせ方 |
|---|---|
| 完了や合格の根拠にする検査 | `kiro-check run --role <役> --spec <スペック> …`。設定に同じ検査があれば、名前で走らせる |
| 途中で一部のテストを試す(RED と GREEN など) | 直接走らせてよい。完了の根拠にはしない |
| 最終の検証のテストの全件 | 1 回目は `--fresh`。その検証の中でもう一度要るときは、付けない |
| e2e のテストと、起動して動くかを確かめる検査 | いつも `--fresh` |
| ビルドした物をあとで使う | 設定に `makes` があれば付けない。無ければ `--fresh` |
| ほかの検査 | 付けない。たまたま不合格になったと思うときか、入力に数えない物(環境)を直したときだけ付ける |
| 合格のあとで main を取り込んだ | 全部の検査を、上の 2 行(e2e と起動、ビルド)のほかは `--fresh` を付けずに起動する。テストの全件にも付けない(下の決まりに当たるときを除く)。入力が変わった物だけが走る |
| `kiro-check` が無い(プラグインが古い) | 検査を直接走らせ、報告にそう書く |

- 最終の検証で、テストの全件に入る検査に記録の結果が返り、その記録を作った役が最終検証者でなければ、`--fresh` で走らせ直す。取り込んだあとの中身で、ほかの役だけがテストの全件を走らせていることがあるためである。
- 設定に書いていない検査がコミットの内容を読むときは、`--fresh` を付ける。`kiro-quality` は、設定が無くても付けなくてよい。
- 「合格のあと」とは、`spec.json` の `phase` が `implementation-complete` で、`phase` をその値に変えたコミットのあとに、main を取り込んだコミットしか無いことである。ほかのコミットがあれば、テストの全件の 1 回目に `--fresh` を付ける。
- 証拠になるのは、この検証で `kiro-check` が返した結果だけである。知らせの行の無い「前に通った」という文と、ほかの役の報告は、証拠にならない。
- 記録のフォルダのファイルを、役が書いたり、書き換えたりしない。
- 要件や設計との照らし合わせなど、判断の要る確認は、記録で済ませる物ではない。その役が自分で行う。合格のあとで main を取り込んだときも、取り込みで変わった所だけでなく、全体を読み直す。減らしてよいのは、コマンドで走らせる検査だけである(6.4、6.5)。
- 報告には、起動した検査ごとに 1 行を書く。`- CHECK_RECORDS:` の下に、`<検査>: 自分で走らせた(<終了コード>)` または `<検査>: 記録の結果(<役>、<時刻>、<終了コード>)`。最終の検証は、`- CHECK_NARROWED:` に `kiro-check narrowed --base <起点>` の出力を写す。起点は、品質検査と同じ `--base` である。

## Data Models

### 記録の置き場

```
<git の共有のフォルダ>/kiro/records/
├── areas/<area>/<鍵>/<番号>.json      # 記録。1 件 1 ファイル
├── usage/<スペック>.jsonl             # 起動の控え。1 行 1 回
└── turns/<作業フォルダのハッシュ>/      # gate.lock、run-<鍵>-<実行番号>.lock
```
- 番号は、保存した時刻(ナノ秒、20 桁)と乱数をつないだ物。名前の順が、古い順になる。時計が戻っても順が崩れないように、同じ鍵の最後の記録より後の時刻にする。
- 記録は、別の名前で書いてから置き換える。書きかけの物が、記録として読まれることは無い。権限は、持ち主だけが読める物にする。出力に秘密が混じることがあるためである。

### 記録の形

共通の部分(`parts` が書く):

| キー | 中身 |
|---|---|
| `version` | 1 |
| `area`・`key` | 置き場と同じ値。違えば使わない |
| `digest` | `data` のハッシュ。違えば使わない |
| `data` | 使う側の中身 |

`area` が `checks` のときの `data`(1.1):

| キー | 中身 |
|---|---|
| `check`・`command`・`cwd` | 検査の名前(無ければ null)、コマンド、フォルダ |
| `inputs`・`tools` | 入力の中身のハッシュ、版の並び |
| `commit` | 走らせたときの `HEAD`。コミットしていない変更があったかどうかも書く |
| `run` | 実行番号。先に走っていた検査の記録を見分けるために使う |
| `role`・`spec` | 走らせた役、スペック(無ければ null) |
| `started_at`・`seconds` | 始まりの時刻(UTC)、かかった時間 |
| `code`・`judged` | 終了コード、合否の判定まで進んだか |
| `made` | `makes` の中身のハッシュ。書いていなければ null |
| `stdout`・`stderr` | 出力の控え。zlib で圧縮して base64 にする |

起動の控えの 1 行: 時刻、起動した役、検査、走らせたか記録の結果か、記録を作った役とその始まりの時刻、かかった時間、終了コード、記録の番号と鍵、記録が使えるかどうか。記録を残さなかった回も書く。回数と時間を数えるためで、検査の結果としては使わない。`--spec` の無い起動は書かない。

- **形を変えるとき**: `version` を上げる。知らない版の記録は使わず、検査が走る。前の版の記録を読み替える処理は作らない。

## Error Handling

### Error Strategy
記録の仕組みが失敗しても、検査は止めない。使えない記録を使うこともしない。記録を使えるかどうか分からないときは、検査を走らせる。

### Error Categories and Responses

| 起きたこと | 動き |
|---|---|
| 鍵が作れない | 走らせる。記録は使わず、残さない。知らせの行に理由を書く |
| 記録が読めない、形が違う | 無い物として扱う |
| 記録や控えを書けない(容量など) | 検査の終了コードを返す。知らせの行に理由を書く |
| ロックのフォルダを作れない | 順番を待たずに走らせる。知らせの行に理由を書く |
| 検査を起動できない | 終了コード 2。理由を標準エラーに出す |
| 設定の誤り、引数の誤り、設定を読む部品(YAML)が無い | 終了コード 2。検査は走らせない |
| 呼んだ側が、出力を途中で読まなくなった | 検査は終わりまで走らせ、記録を残す |

### Monitoring
`kiro-check list` で、走らせた回数と時間、省いた回数を見る。ほかの監視は要らない。

## Lean Model

条件と要件の対応(手で書く):

| Condition | Requirements |
|---|---|
| `reuse_same_inputs` | 2.1, 2.3, 5.2, 6.7 |
| `reuse_every_counted_file` | 1.3, 2.1, 3.1 |
| `unscoped_counts_every_file` | 3.2 |
| `forced_runs` | 2.4, 2.5, 4.3 |
| `unknown_inputs_run` | 2.1 |
| `waits_iff_same_running` | 4.1 |
| `resume_waits_iff_same_running` | 4.1 |
| `waited_result_is_returned` | 4.1 |
| `waited_without_result_runs` | 4.2 |
| `finished_is_reused` | 1.1, 2.1, 2.2 |
| `changed_while_running_leaves_nothing` | 1.4 |
| `reuse_has_real_run` | 2.1, 2.3, 5.2 |
| `outside_scope_is_ignored` | 6.5, 10.3 |
| `narrowing_is_reported` | 3.4 |

条件を置かなかった、式で書ける受け入れ条件:

- 3.3(コミットの中身を数える): 鍵の `commits` に入れてあり、`reuse_same_inputs` が同じであることを求める。どのオプションがコミットの指定かは、設定の読み取りなので、ふつうのテストで確かめる。
- 6.5(main を取り込んだあと): 走るかどうかは `reuse_same_inputs` と `outside_scope_is_ignored` で決まる。どの検査を起動するかは、スキルの決まりである。
- 8.1(回数と時間の合計): 足し算の言い直しにしかならない。ふつうのテストで確かめる。

<!-- lean-formulas:begin model=VerificationRecord -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/VerificationRecord/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `File`

入力になりうるファイル 1 つ。`path` は最上位からの相対のパス、`content` は中身(実装ではハッシュ)。

```lean
structure File where
  path : String
  content : String
deriving DecidableEq, Repr
```

#### `Check`

検査 1 つ。`command` はコマンドと、フォルダや環境変数など、起動の仕方の全部。`scope` はパスを入力に数えるか、
`always` はいつも走らせる指定。

```lean
structure Check where
  command : String
  scope : String → Bool
  always : Bool
```

#### `View`

作業フォルダの様子。`commits` は検査が読むコミットごとのファイル、`tools` は道具と環境の版、`made` は検査が作る物の中身、
`known` はそれらを全部読み取れたか。

```lean
structure View where
  files : List File
  commits : List (List File)
  tools : String
  made : String
  known : Bool
deriving Repr
```

#### `Key`

記録を探し出す鍵。全部が同じときだけ、同じ検査とみなす。

```lean
structure Key where
  command : String
  files : List File
  commits : List (List File)
  tools : String
deriving DecidableEq, Repr
```

#### `Record`

検査を 1 回走らせた記録。`id` は記録の番号、`code` は終了コード、`judged` は合否の判定まで進んだか、
`made` は走り終わったときに検査が作っていた物の中身。

```lean
structure Record where
  id : Nat
  key : Key
  code : Nat
  judged : Bool
  made : String
deriving DecidableEq, Repr
```

#### `Action`

起動された検査をどうするか。`reuse` は記録の結果を返す、`wait` は走っている同じ検査を待つ、`run` は走らせる。

```lean
inductive Action where
  | reuse (r : Record)
  | wait
  | run
deriving DecidableEq, Repr
```

#### `Event`

検査の実行中に起きること。`finished` は終わりまで走った(始まりと終わりの様子、終了コード、判定まで進んだか)、`killed` は途中で止まった。

```lean
inductive Event where
  | finished (id : Nat) (check : Check) (before after : View) (code : Nat) (judged : Bool)
  | killed (check : Check) (before : View)
```

#### `Range`

設定に書いた、名前付きの入力の範囲。`takes` は含める物、`drops` は除く物の、パスのパターンの並び。

```lean
structure Range where
  name : String
  takes : List String
  drops : List String
deriving Repr
```

#### `Narrowing`

入力の範囲を狭めた変更。`scoped` は書かれていなかった範囲を書いた、`dropped` は検査から範囲を外したか範囲を消した、
`lessInclude` は範囲から含める物を減らした、`moreExclude` は範囲で除く物を増やした。

```lean
inductive Narrowing where
  | scoped
  | dropped (name : String)
  | lessInclude (name : String)
  | moreExclude (name : String)
deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `inputsOf` | 検査の入力に数えるファイル。 |
| `keyOf` | 検査と作業フォルダの様子から、記録を探し出す鍵を作る。読み取れない物があれば、鍵は作れない。 |
| `usable` | 記録の結果を使ってよいか。鍵が同じで、合否の判定まで進んでいて、検査が作った物が作業フォルダに残っている。 |
| `pick` | 使ってよい記録のうち、いちばん新しい物(記録は古い順に並ぶ)。 |
| `reuseOrRun` | 使ってよい記録があれば返し、無ければ走らせる。 |
| `start` | 起動された検査をどうするかを決める。`fresh` は記録を使わない指定、`running` は同じ作業フォルダで走っている検査の鍵。 |
| `resume` | 先に走っていた検査が終わったあとに、どうするかを決める。`before`・`after` は待つ前とあとの様子、`seen` は待つ前からあった記録の番号。 様子が変わっていれば、初めから決め直す。変わっていなければ、同じ検査がほかにまだ走っている間はもう一度待ち、 走っていなければ、待っている間に残った記録だけを使う。 |
| `record` | 検査の実行中に起きたことを、記録に写す。終わりまで走り、鍵が作れて、始まりと終わりで同じときだけ、1 件足す。 |
| `replay` | 起きたことの並びから、残っている記録を作る。 |
| `rangeOf` | 名前の範囲を探す(同じ名前は無いので、初めに見つかった物)。 |
| `counts` | パスが検査の入力に数えられるか。`hit` はパターンがパスに合うか。範囲の名前が 1 つも書かれていなければ全部を数える。 |
| `narrowedRange` | 1 つの範囲で狭めた変更。 |
| `narrowings` | 検査 1 つについて、入力の範囲を狭めた変更を全部並べる。`oldNames`・`newNames` は検査に書かれた範囲の名前。 |

### 条件

#### `reuse_same_inputs`(証明済み)

**記録の結果を返すのは、コマンド、道具と環境の版、入力に数えるファイル、読むコミットの中身が、その記録を作ったときと全部同じで、判定まで進んでいて、作った物も残っているときだけである。**

`start` が `reuse r` なら、`r` は残っている記録で、鍵が今と等しく、`judged` が真で、`made` が今と同じ。

```lean
theorem reuse_same_inputs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r ∈ records ∧ keyOf c v = some r.key ∧ r.judged = true ∧ r.made = v.made
```

#### `reuse_every_counted_file`(証明済み)

**入力に数えるファイルが 1 つでも増えるか、消えるか、変わっていれば、古い記録の結果は返らない。**

`start` が `reuse r` で、`f` のパスが範囲に入るなら、`f` が今あることと、`r` の鍵に同じ中身の `f` があることは同じ。

```lean
theorem reuse_every_counted_file (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record) (f : File)
    (h : start c fresh v running records = .reuse r) (hs : c.scope f.path = true) :
    f ∈ v.files ↔ f ∈ r.key.files
```

#### `unscoped_counts_every_file`(証明済み)

**範囲の名前が 1 つも書かれていなければ、全部のファイルが入力に数えられる。**

範囲を `counts … none` で決めた検査の鍵のファイルは、作業フォルダのファイルと同じ並び。

```lean
theorem unscoped_counts_every_file (hit : String → String → Bool) (ranges : List Range) (c : Check) (v : View) (k : Key)
    (hs : c.scope = counts hit ranges none) (hk : keyOf c v = some k) :
    k.files = v.files
```

#### `forced_runs`(証明済み)

**記録を使わない指定か、いつも走らせる指定があれば、記録があっても、同じ検査が走っていても、必ずすぐに走らせる。**

`fresh` か `always` が真なら、`start` は `run`。

```lean
theorem forced_runs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record)
    (h : fresh = true ∨ c.always = true) :
    start c fresh v running records = .run
```

#### `unknown_inputs_run`(証明済み)

**入力や版を読み取れないときは、待たず、記録も使わずに走らせ、記録も残さない。**

`known` が偽なら、`start` は `run` で、その状態で始まった検査を `record` に渡しても、記録の並びは変わらない。

```lean
theorem unknown_inputs_run (c : Check) (fresh : Bool) (v after : View) (running : List Key) (records : List Record) (id code : Nat) (judged : Bool)
    (h : v.known = false) :
    start c fresh v running records = .run ∧ record records (.finished id c v after code judged) = records
```

#### `waits_iff_same_running`(証明済み)

**待つのは、同じ作業フォルダで同じ検査が走っている間だけである。走っていなければ待たない。**

`start` が `wait` になるのは、どちらの指定も無く、今の鍵が `running` にあるとき、かつそのときだけ。

```lean
theorem waits_iff_same_running (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) :
    start c fresh v running records = .wait ↔ fresh = false ∧ c.always = false ∧ ∃ k ∈ running, keyOf c v = some k
```

#### `resume_waits_iff_same_running`(証明済み)

**待ったあとも、同じ検査がほかにまだ走っている間は、もう一度待つ。使える記録がもう残っていても待つ。走っていなければ待たない。**

待つ前とあとで鍵が同じか、`always` が偽なら、`resume` が `wait` になるのは、待ったあとの鍵が `running` にあるとき、かつそのときだけ。

```lean
theorem resume_waits_iff_same_running (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (h : keyOf c v = keyOf c w ∨ c.always = false) :
    resume c v w seen running records = .wait ↔ ∃ k ∈ running, keyOf c w = some k
```

#### `waited_result_is_returned`(証明済み)

**先に走っていた検査が、使える記録を残して終わり、同じ検査がほかに走っていなければ、合格でも不合格でも、その結果が返る。**

待つ前とあとで鍵が同じで、その鍵が `running` に無く、待っている間の `finished` が今と同じ鍵で始まって終わり、`judged` が真で、番号が新しければ、`resume` はその記録の `reuse`。

```lean
theorem waited_result_is_returned (c : Check) (v w b a : View) (seen : List Nat) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hv : keyOf c v = some k) (hw : keyOf c w = some k) (hb : keyOf c b = some k) (ha : keyOf c a = some k)
    (hm : a.made = w.made) (hi : id ∉ seen) (hr : k ∉ running) :
    resume c v w seen running (record records (.finished id c b a code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := a.made }
```

#### `waited_without_result_runs`(証明済み)

**先に走っていた検査が、使える記録を残さずに終わり、同じ検査がほかに走っていなければ、前からあった記録に頼らずに走らせる。**

待つ前とあとで鍵が同じで、待ったあとの鍵が `running` に無く、残っている記録がどれも、待つ前からの物か、今の鍵では使えない物なら、`resume` は `run`。

```lean
theorem waited_without_result_runs (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (hk : keyOf c v = keyOf c w) (hs : ∀ r ∈ records, r.id ∈ seen ∨ usable c w r = false)
    (hr : ∀ k ∈ running, keyOf c w ≠ some k) :
    resume c v w seen running records = .run
```

#### `finished_is_reused`(証明済み)

**終わりまで走って判定の出た検査は、合格でも不合格でも、同じ中身への次の起動で、その結果が返る。**

始まりと終わりの鍵が `k` で `judged` が真なら、鍵が `k` で、作られた物が残っている次の起動 `now` は、その記録の `reuse`。

```lean
theorem finished_is_reused (c : Check) (before after now : View) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hb : keyOf c before = some k) (he : keyOf c after = some k) (ha : c.always = false)
    (hk : keyOf c now = some k) (hm : now.made = after.made) (hr : k ∉ running) :
    start c false now running (record records (.finished id c before after code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := after.made }
```

#### `changed_while_running_leaves_nothing`(証明済み)

**走っている間に、範囲に入るファイルが 1 つでも増えるか、消えるか、変わった検査は、記録を残さない。**

範囲に入る `f` が、始まりと終わりの片方にだけあれば、`record` は記録の並びを変えない。

```lean
theorem changed_while_running_leaves_nothing (c : Check) (before after : View) (records : List Record) (id code : Nat) (judged : Bool) (f : File)
    (hs : c.scope f.path = true) (h : ¬(f ∈ before.files ↔ f ∈ after.files)) :
    record records (.finished id c before after code judged) = records
```

#### `reuse_has_real_run`(証明済み)

**何がどんな順番で起きても、返る結果は、今と同じ中身に対して、実際に終わりまで走って判定の出た検査の終了コードである。**

`events` から作った記録を使う `start` が `reuse r` なら、始まりも終わりも今と同じ鍵で、終了コードが `r.code` の、判定の出た `finished` が `events` にある。

```lean
theorem reuse_has_real_run (c : Check) (fresh : Bool) (v : View) (running : List Key) (events : List Event) (r : Record)
    (h : start c fresh v running (replay events) = .reuse r) :
    ∃ d before after, Event.finished r.id d before after r.code true ∈ events ∧
      keyOf d before = keyOf c v ∧ keyOf d after = keyOf c v
```

#### `outside_scope_is_ignored`(証明済み)

**入力に数えないファイルだけが変わっても、走らせるか、待つか、記録の結果を返すかの判断は変わらない(書類だけの変更で、検査はやり直されない)。**

範囲に入るファイル、読むコミットの範囲に入る中身、版、作られた物が同じなら、`start` の結果は同じ。

```lean
theorem outside_scope_is_ignored (c : Check) (fresh : Bool) (v w : View) (running : List Key) (records : List Record)
    (hf : v.files.filter (fun f => c.scope f.path) = w.files.filter (fun f => c.scope f.path))
    (hc : v.commits.map (inputsOf c.scope) = w.commits.map (inputsOf c.scope))
    (ht : v.tools = w.tools) (hm : v.made = w.made) (hn : v.known = w.known) :
    start c fresh v running records = start c fresh w running records
```

#### `narrowing_is_reported`(証明済み)

**入力に数えられなくなるファイルがあるのに、狭めた変更として何も並ばないことは無い。**

`narrowings` が空なら、前の設定で数えていたパスは、どれも新しい設定で数える。

```lean
theorem narrowing_is_reported (hit : String → String → Bool) (old new : List Range) (oldNames newNames : Option (List String)) (path : String)
    (h : narrowings old new oldNames newNames = []) (hp : counts hit old oldNames path = true) :
    counts hit new newNames path = true
```

### 証明できなかった条件

ありません。

### 仮定

- ファイルの中身とコミットの中身は、値そのもので比べる。実装は SHA-256 のハッシュで比べるので、違う中身のハッシュが同じになることは無いとみなす。
- ファイルの並びは、パスの順にそろえてあり、同じパスは 2 つ無い。並べるのはモデルの外で行い、実装のふつうのテストで確かめる。
- 設定に書いたパターンがパスに合うか(`hit`)は、モデルの外で決める。どのパターンでも条件は成り立つ。
- `command` は、引数の並び、走らせるフォルダ、環境変数、判定の見分け方など、起動の仕方の全部を 1 つの文字列で表した物を受け取る。違う起動の仕方が同じ文字列になることは無いとみなす。
- 合否の判定まで進んだか(`judged`)は、終了コードと出力から、モデルの外で決める。用意ができていないのに、判定が出たときと同じ終了コードと出力を返す検査は、見分けられない。
- 入力や版を全部読み取れたか(`known`)は、モデルの外で決める。
- `tools` は、道具と環境の版を並べた文字列を受け取る。版に出ない違い(git の管理に入らないファイルの書き換え、環境変数、外のサービス)は扱わない。
- 検査を起動する前と、終わったあとで中身が同じなら、走っている間も同じだったとみなす。途中で変わって元に戻ったことは扱わない。
- 検査が作る物(`made`)は、設定に書いてあるときだけ中身が分かる。書いていない検査では、いつも同じ値として渡す。書いてある物が作業フォルダに無いときは「無い」を表す値を渡す。終了コード 0 で終わったのに物が無い記録には、ほかのどの値とも違う値を渡す。ビルドした物をあとで使うのに設定に書いていないときは、スキルの決まりが、記録を使わない指定で走らせる。
- `running` は、鍵と作業フォルダが同じ検査が今走っているかを、モデルの外(ファイルのロック)で確かめた結果。記録の結果を返しているだけの起動は、走っている物に数えない。ロックは、検査が終わると外れるとみなす。
- `resume` は、待ち終わるたびに呼ぶ。様子が同じままもう一度待ったときは、`seen` に、初めに待つ前からあった記録の番号をそのまま渡す。様子が変わって決め直したあとにまた待つときは、`before` と `seen` を、決め直したときの物に替える。
- 待っている間に残った記録かどうかは、記録の番号で見分ける。番号は重ならない。先に走っていた検査が、待ち始める直前に保存した記録は、待っている間に残った物として渡す(`seen` に入れない)。
- 読めない記録と、決まった形になっていない記録は、モデルに渡す前に除く。
- 記録を書くのは検査の実行コマンドだけとする。エージェントが記録のファイルを自分で書いたり書き換えたりすることは扱わない。
- 古い記録を消すことは扱わない。消した記録は「無い」のと同じで、検査が走るだけである。
- 範囲の名前は重ならない。重なりがあれば、設定を読む段階で誤りとして扱う。

<!-- lean-formulas:end -->

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `checks.cli.main` | `main(argv, deps) -> int`。`kiro-check` の引数を受け、標準出力・標準エラー・終了コードで返す。「コマンド」の節のとおり | New | 終了コード 97。標準エラーに `kiro-check: SKELETON` | `checks.parts.open_parts` | 1.1〜1.5, 2.1〜2.5, 3.1〜3.4, 4.1〜4.3, 6.7, 7.1, 8.1, 8.2 |
| `checks.parts.open_parts` | `open_parts(root, git) -> Parts | Unknown`。`Parts` の関数は「共有の部品」の節のとおり | New | `Unknown("SKELETON")` | — | 1.3, 9.1, 9.2 |

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| プロセスの起動: 検査(`deps.spawn`) | 短いコマンドを走らせて、次を確かめる。(1) 標準出力・標準エラー・終了コードがバイトのまま返る。(2) 呼んだ側の標準入力とロックのファイル記述子を引き継ぎ、決めたフォルダと環境変数で走る。(3) シグナルが検査の全体に届き、記録が残らない。無視しているシグナルは、無視したままにする。(4) 裏に残ったプロセスを待たない。(5) 出力を読む相手がいないとき、出力先に書き込めないとき、出力先が初めから閉じているときの、どれでも、検査が終わりまで走る。(6) 起動できないコマンドは、終了コード 2 になる | 決めた出力と終了コードを返し、走っている間にファイルを書き換えられる `spawn` | 1.1, 1.4, 1.5, 2.3 |
| プロセスの起動: git と版のコマンド(`deps.git`・`deps.probe`) | 本物のリポジトリと、もう 1 つの作業フォルダで、次を確かめる。(1) 記録が共有され、作業フォルダを消しても残る。(2) コミットしていない変更があると鍵が変わり、範囲の外の書類だけのコミットでは鍵が変わらない。(3) 指定したコミットが無いとき、範囲の中に別のリポジトリや読めないフォルダがあるときと、git のリポジトリでないとき、git が無いときは、鍵を作れない。(4) `narrowed` が、コミットの中の設定を読む。設定の無いコミットとも比べられる。(5) 版のコマンドの出力と終了コードを受け取る | ファイルの並び、コミットの中身、版を、決めた値で返す | 1.2, 1.3, 2.1, 3.3, 3.4 |
| プロセスの起動: `kiro-check` 自身(`bin/kiro-check`) | コマンドとして起動し、検査が `PYTHONPATH` を引き継がず、`PATH` と `VIRTUAL_ENV` が呼んだ側と同じであること。2 回目は記録の結果が返ること | ほかのテストは、`checks.cli.main` を直接呼ぶ | 2.1, 4.4 |
| プロセスの起動: YAML のパッケージのインストール(`uv`。`yaml_packages` が呼ぶ `subprocess.Popen`) | none(インストールそのものは、`yaml_packages` の前からあるテストが確かめる) | `FileNotFoundError` を出す `subprocess.Popen` | 3.1, 9.1 |
| ファイルの読み書き: 入力、記録、検査が作る物(`kiro_spec.files`) | 上の git と検査のテストの中で、本物のフォルダに読み書きする。メモリの中のファイルでは表せない物は、次の 3 つを確かめる。(1) リンク先の書き方の違いを見分ける。(2) 入力の場所に名前付きパイプがあれば、鍵を作れない。(3) 検査が作る物の場所に入る権限が無くても、検査の結果を失わない | テスト用の共通コードにある、メモリの中のファイル | 1.1, 1.2, 1.3, 6.7, 8.1, 8.2, 9.2 |
| ファイルの書き込み: ロック(`deps.turns`) | 次を確かめる。(1) 別のプロセスがロックを持つ間は待ち、終わると進む。`kiro-check` だけを強制終了しても、検査の本体が終わるまでは待つ。(2) 別の起動が、走らせるかどうかを決めている間は、それが決め終わるのを待つ。(3) 必ず走らせる起動は待たない。(4) 記録を返すだけの起動と重なっても、あとの起動は検査を走らせず、記録の結果を返す。(5) 強制終了で残ったロックのファイルは、同じ検査の物も別の検査の物も、必ず走らせる指定の無い次の起動で消える。(6) 検査が裏に残したプロセスは、ロックを持ち続けない。ロックのファイルを消せなくても、ロックは外れる。(7) ロックのフォルダを作れなければ、待たずに走る | 走っている検査の並びを持ち、待つ間に起きることを決められる `turns` | 4.1, 4.2, 4.3 |
| 時計(`deps.clock`) | 部品を渡さずに `checks.cli.main` を呼び、記録の時刻が、呼ぶ前と終わったあとの本物の時刻の間にあること。かかった時間の長さは比べない | 進めた分だけ進む時計 | 1.1, 7.1, 8.1, 8.2 |

部品を渡さずに `checks.cli.main` を呼ぶと、上の本物の部品がそろって使われる。このことは、リポジトリの中と外で 1 回ずつ確かめる。リポジトリの中では、別の作業フォルダで走っている検査の終わりを待たないことも確かめる。

偽物を使うテストと似ていても、次の 2 つは残す。消すと、本物の部品の動きを確かめる物が無くなるためである。
- `test_without_a_place_for_locks_the_check_runs_at_once`: 本物のロックの部品が、フォルダを作れないときに `OSError` を出すことを確かめる。偽物の `turns` は、この動きを前提にしている。
- `test_the_entry_point_works_outside_a_repository`: 本物の部品の一式が、リポジトリの外でも、ロックの場所を求めようとして止まらないことを確かめる。偽物の一式は、いつもロックの部品を持っているので、この失敗を見つけられない。

### 時間を待たないこと
どのテストも、実時間がたつのを待たない。
- 待つ間の一時停止は、`deps.clock` を通す。順番待ちを見るテストでは、本物のロックを使うときも、時計を偽物にする。一時停止に入ったことを合図にして、ロックを持つ側を終わらせる。
- 本物のプロセスには、標準入力が閉じるまで終わらない短いコマンドを使う。始まったことは、そのコマンドが出す 1 行を読んで知る。終わらせるときは、標準入力を閉じるか、シグナルを送り、プロセスの終わりを待つ。決めた秒数だけ眠るコマンドは使わない。
- 日数やかかった時間は、時計の偽物を進めて作る。

### `checks.cli.main` の `run`
- 走らせると、記録の項目が全部そろい、出力と終了コードがそのまま返り、知らせの行に役と時刻が出る。標準出力には何も足されない(1.1、1.5、7.1)
- 同じ中身でもう一度起動すると、走らせずに同じ出力と終了コードが返る。役が違っても同じ。不合格でも同じ(2.1、2.2)
- ファイルの中身、実行の権限、コマンド、`versions` の出力のどれか 1 つが変わると、走る。範囲の外だけが変わったときは、走らない(2.1、3.1、3.2)
- コミットしていない変更は、中身で見分ける。コミットしただけで中身が同じなら、走らない(1.3)
- 走っている間に中身が変わると、記録は残らず、次の起動で走る(1.4)
- `verdicts` に無い終了コード、`no_verdict` に合う出力(設定の無い `kiro-quality` の「道具が無い」も)、壊れた記録、形の違う記録、知らない版の記録は使わない。シグナルで止まった検査は記録を残さない(2.3)
- `--fresh` と `always` は、記録があっても、同じ検査が走っていても、待たずに走る(2.4、2.5、4.3)
- `commits` のある検査は、範囲の中の中身が違うコミットを渡すと走り、書類だけが違うコミットなら走らない。設定に無い `kiro-quality` も、`env` を前に付けた形も同じ。コミットの指定を見落としうる書き方があれば、記録を使わず、残さない(3.3)
- 走らせるフォルダや引数の区切りだけが違う 2 つの検査を、同じ検査とみなさない(2.1)
- 同じ検査が走っていれば待ち、その記録を返す。使える記録が残らなければ、前からの記録があっても走る。待っている間に中身が変わったら、新しい中身で決め直す。同じ検査がほかにもまだ走っていれば、もう一度待つ(4.1、4.2)
- `makes` の物が無いか、中身が違えば走る。同じなら走らない(6.7)
- 鍵が作れないとき、保存できないとき、設定の誤りのときの動き(「Error Handling」の表の 1 行ずつ)(1.1、3.1、3.2)

### `checks.cli.main` の `list`・`narrowed`・`prune`
- スペックを指定すると、検査ごとと全体の、回数、合計の時間、省いた回数が出る。起動ごとの、記録を作った役と時刻も出る。ほかのスペックの分は入らない(7.1、8.1)
- 「コマンド」の節に並べた種類の変更が、1 つずつ出る。範囲を広げた変更は出ない。`always` の付いた検査を消したときは、その検査の名前に「検査を消した」と付いて出る。検査の名前を変えたときは、前の名前に同じように付いて出る(3.4)
- 決めた日数より古い記録と控えだけが消える。新しい記録と控えは残る。ロックのファイルは、古くても残る(8.2)

### `checks.parts.open_parts`
- 範囲の名前で求めたハッシュが、同じ範囲の検査の `kiro-check` の判断と、同じときに変わり、同じときに変わらない(9.1)
- `checks` とは別の `area` に保存した物を、保存したときの `area` と鍵で読み出せる。鍵が同じでも、`checks` の記録とは混ざらない。壊れた物は返らない(9.2)
- 知らない名前と設定の誤りは `Unknown` になる(9.1)

### Lean のモデルとの差分テスト
どれも `checks.cli.main` を通す。設定・ファイル・起きたことを Hypothesis で作り、同じ入力をモデルに渡して比べる。
- `start`: 起きたことの並びのあとの起動が、走る・待つ・記録の結果(どの記録か)のどれになるか(2.1〜2.5、3.2、4.3、6.7)
- `resume`: 待っている間に起きたことの並びのあとに、走る・もう一度待つ・記録の結果(どの記録か)のどれになるか。待つ前とあとで鍵が同じで、同じ検査がほかにまだ走っている場合も比べる(4.1、4.2)
- `record`: 起きたことの並びのあとに残る記録(1.4、2.3)
- `narrowings`: `narrowed` が出す、範囲を狭めた変更(3.4)

### 本物の git・プロセス・ファイルを使うテスト
- 上の表の `Real check` と、表のすぐ下の文に挙げた物だけを確かめ、どのテストにもマーカー `boundary` を付ける(1.2、1.3、1.5、2.3、3.3、3.4、4.1、4.2、4.3、6.7)
- `bin/kiro-check` をプロセスとして起動するテストは 1 件だけにし、検査が `PYTHONPATH` を引き継がず、`PATH` と `VIRTUAL_ENV` が呼んだ側と同じであることを見る。検査のコマンドのファイルには手を入れないので、直接走らせたときの動きは変わらない(4.4)

### 文書と設定の確認
- sdd の `checks.yaml` は、実装で 1 回、手で確かめて `research.md` に残す。どの検査も設定の誤り無しに起動できること、`host.json` を変えると `host.json` に頼る検査が走ること、`.kiro/specs/` の下を変えても、`always` の無い検査が走らないこと、`e2e` が 2 回続けて走ること(10.2、10.3、10.4)。設定の中身を写すテストは作らない
- 範囲の外のファイルを消した写しで、検査ごとに、もとと同じ数のテストが通ることを、手で 1 回確かめて `research.md` に残す(10.1)
- スキルと決まりの文は、テストで固定しない。レビューで、5.1〜5.4、6.1〜6.6、7.1、7.2 の 1 つずつを、変えた文と照らし合わせる。実装のあとに、このスペック自身のレビューと最終の検証を `kiro-check` から走らせ、報告に `CHECK_RECORDS` が出ることを見る(5.1、5.2、5.3、5.4、6.1、6.2、6.3、6.4、6.5、6.6、7.1、7.2)

### Performance
- 鍵の計算: sdd の作業フォルダ(約 570 ファイル)で、中身のハッシュは 1 秒以内に終わる見込みである(`sha256sum` で全部を読むと 0.05 秒)。`versions` のコマンドの時間が加わる。実装のあとに、記録の結果が返るまでの時間を 1 回はかり、`research.md` に残す。

## Optional Sections

### 許した見逃し

迷う所は品質を優先して見直した。許すかどうかの判断は、要件を書いたときの見積もり(`research.md`)から変わっていない。

| 見逃しうる物 | 頻度 | 重要度 | 手当て |
|---|---|---|---|
| 範囲に数え漏れたファイルが変わった | 低い | 中 | 書かなければ全部を数える。狭めた変更は報告に載る。sdd の範囲は、写しで確かめる |
| 無視しているファイルや環境が違う | 低い | 低 | `versions` で数える。`--fresh` で走らせ直せる |
| 走っている間に変わって、元に戻った | ごく低い | 中 | 許す。前とあとの 2 回だけを比べる |
| たまたま通ったテストの結果を使い続ける | 低い | 中 | 最終の検証で、テストの全件を 1 回は走らせる |
| 役が記録を自分で書く | ごく低い | 高 | 決まりで禁じ、報告に載せる。テストの全件は最終検証者が走らせる |

### main に入れる順と、共有のファイル
- kiro-plugin-repo-split は完了し、その最後の直しも、`origin/main`(`5e630b1`)からこのブランチに取り込んだ。sdd にあったスペックの写しは消えた。web への依頼など、まだ使う記録は `docs/web-requests.md` にある。
- このスペックは、最終の検証が GO になりしだい、pending-approval-notice を待たずに `main` に入れる。そのあとに、quality-check-speed、quality-settings-screen の順に入れる。real-time-test-removal は、web のテストの直しが web の `main` に入ってから入れる。
- `review` と `validate-impl` の `SKILL.md` は、このスペックが先に変え、real-time-test-removal があとから合わせる。
- 2 つの `plugin.json` の `version` は、最終の検証の前に 1.18.6 に上げる。版のファイルは品質検査などの入力に入っているので、検証のあとに上げると、時間のかかる検査がやり直しになる。
- `.kiro/steering/roadmap.md` のこのスペックの行は、`main` に入れるときに済みにする。このファイルは、どの検査の入力にも入っていない。
- 入れる前に `main` が進んでいたら、`origin/main` を取り込み、スキル `kiro:validate-impl` の手順で検証し直す。`main` の版が 1.18.6 以上になっていたら、検証し直す前に、`main` より大きい版に上げる。

### ほかの仕事と重なるファイル

| ファイル | 重なる仕事 | 重なる所 |
|---|---|---|
| `skills/review/SKILL.md` | real-time-test-removal、quality-check-speed | 前者は 5.6 だけで、節は重ならない。後者は 6.5 と報告で重なる |
| `skills/validate-impl/SKILL.md` | real-time-test-removal、quality-check-speed | 前者は G.7 だけで、節は重ならない。後者は D.7 と報告で重なる |
| `skills/impl/templates/implementer-prompt.md` | real-time-test-removal | 向こうはテストの決まりの要約。こちらは検証のコマンド。節は重ならない |
| `skills/impl/SKILL.md`、`rules/quality-gate.md` | quality-check-speed | 引き渡しの前の品質検査と、コマンドの説明。向こうの設計は、このスペックのあとに書かれる |
| `plugins/kiro/README.md` | quality-settings-screen | 一覧の表と説明。別の行 |
| `lean/README.md`、`lean/lakefile.toml` | quality-check-speed(モデルを足すとき) | 表とライブラリの並び |

競合は、あとから `main` に入る側が解消する。
