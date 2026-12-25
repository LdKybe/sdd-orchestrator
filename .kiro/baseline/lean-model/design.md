# Lean のモデル

> `lean/` と `plugins/kiro/` はこのリポジトリの場所である。`app/backend/…`・`app/frontend/…`・`infra/…` は、web(agent-web-developer)のリポジトリにある。

## 概要

必要になったときに `kiro-lean` が版の決まった Lean をインストールし、機能の決まりを Lean のモデルとして書き、条件を証明で確かめ、実装との一致を差分テスト(同じ入力をモデルと実装に流して比べるテスト)で確かめる仕組み。証明の抜け・許していない公理・条件の文と証明の食い違いは、検査のコマンド `lean/check` が 1 つで止める。

モデルはテストからだけ動かし、本番のアプリは Lean を実行しない。テストからモデルを動かす呼び口は、バックエンド(Python)と画面(TypeScript)に 1 つずつあり、どちらもモデルの実行ファイルとは 1 行に 1 つの JSON でやり取りする。最初のモデルは QA の回答の保存(`QaAnswer`)。

## 境界

### 受け持つ物
- kiro だけが使う物(Lean、bubblewrap、YAML のパッケージ)のインストール: `kiro-lean install`・`kiro-lean run` と、`kiro_spec/yaml_packages.py`
- リポジトリの `lean/`: Lake のプロジェクト、モデルの置き方の決まり、検査のコマンド `lean/check`
- テストからモデルを動かす呼び口(`app/backend/tests/lean_oracle.py`、`app/frontend/src/test/lean-oracle.ts`)と、モデルとのやり取りの形
- テストの走らせでのモデルのビルド(走らせごとに 1 回、バックエンドと画面のテストの間の錠)
- QA の回答の保存のモデル、証明、差分テスト、モデルの説明

### 受け持たない物
- 各機能の決まりと実装。各機能のモデルと差分テストは、その機能のスペックが足す(この機能は置き方と呼び口を決める)
- QA の回答の保存の実装と要件(spec-viewer の正の書類)
- kiro のプラグインのスキル(`skills/`)と決まり(`rules/`)、プロジェクトの設定(`.kiro/settings/`)の進め方。どのスペックが Lean の対象か、設計書への式の写しは、スペックの進め方の側が決める
- 開発コンテナの seccomp の設定と、イメージのビルド・反映の手順(web が持つ。要件は web の今の仕様の `plugins` にある)
- web のテストでのモデルのビルドの要件(web の今の仕様の `lean-model` の R-8 にある。sdd のテストも、web の呼び口を使うので、同じ動きになる)

## 構成

| 置き場 | 役目 |
|---|---|
| `lean/lean-toolchain` | Lean の版。`kiro-lean` もここを読む(無いプロジェクトでは、`plugins/kiro/lean-tools/` の版を使う) |
| `lean/lakefile.toml`・`lake-manifest.json` | Lake の設定。モデルごとのライブラリと実行ファイル(`<モデル>_oracle`) |
| `lean/check` | 検査のコマンド(版の確かめ、`lake build --wfail`、危うい書き方の検索、`lake comparator`) |
| `lean/OracleLib.lean` | 1 行ずつ読んで返す繰り返しと、`reset` の扱い |
| `lean/Models/<名前>/` | `Defs`・`Statements`・`Proofs`・`Oracle` の 4 つの `.lean`、`README.md`、証明できなかった条件があれば `unproved.txt` |
| `lean/README.md` | 版、置き方、走らせ方、モデルの足し方、確かめる範囲 |
| `app/backend/tests/lean_oracle.py` | バックエンドの呼び口。走らせで最初にモデルを起動するときに、道具(`lean/OracleLib.lean`)が無ければ置いてから、全部の `*_oracle` を 1 回ビルドし、実行ファイルを起動する |
| `app/frontend/src/test/lean-oracle.ts` | 画面の呼び口。`startOracle(<モデル>)` で実行ファイルを起動する |
| `app/frontend/src/test/lean-build.global.ts` | vitest の globalSetup。走らせの初めに、道具が無ければ置いてから、全部の `*_oracle` を 1 回ビルドし、結果を `startOracle` に渡す |
| `lean/.lake/test-build.lock` | テストのビルドの錠(flock)。バックエンドと画面のテストが共有する |
| `plugins/kiro/backend/tests/test_kiro_qa_lean.py` | QA の回答の保存の差分テスト |
| `plugins/kiro/bin/kiro-lean`、`plugins/kiro/backend/kiro_spec/lean_tools.py`・`lean_install.py` | 道具を置く `init`、Lean と bubblewrap を用意する `install`、用意してからコマンドを走らせる `run` |
| `plugins/kiro/backend/kiro_spec/yaml_packages.py`・`yaml-requirements.txt` | YAML のパッケージの用意と、版とハッシュの一覧 |
| `infra/seccomp/` | 開発コンテナの seccomp と、比べる相手の Docker の既定の設定(web にある) |

依存の向きは `lean/Models/<名前>/Defs` ← `Statements`・`Proofs`・`Oracle`、`lean/OracleLib` ← 各モデルの `Oracle`。テストの側は呼び口 ← `test_*_lean.py`・`*.lean.test.ts`・`*.lean.test.tsx`。アプリのコードは `lean/` にもテストの呼び口にも頼らない。

## 決めたこと

### kiro だけが使う物は、必要になったときに kiro がインストールする
_From: kiro-plugin-repo-split_
- **決めたこと**: 次の 3 つは、web のイメージに入れない。使うときに探し、無ければインストールしてから処理を続ける。要件 R-1 の 1 の「表にある物」は、この 3 つである。

  | 物 | 使う場面 | 用意する物 |
  |---|---|---|
  | Lean | モデルの証明と検査、モデルと実装を比べるテスト | `kiro-lean install`・`kiro-lean run` |
  | bubblewrap | Lean の証明の検査(隔離した環境) | 同じ |
  | `ruamel.yaml`・`ruamel.yaml.clib` | QA の記録の読み書き | `yaml_packages.ensure` |

  インストール先は `<CLAUDE_CONFIG_DIR か ~/.claude>/kiro/tools/` である。取得した elan と bubblewrap、YAML のパッケージは、SHA-256 を確かめる。一時フォルダに入れ終えてから正式な名前に変え、同時に走ったときは、ロックを取った 1 つだけがインストールする。
- **理由**: kiro を使わない環境に、約 3 GB の Lean などを入れたままにせずに済む。途中で止まっても、不完全な物を使わない。

### Lean の版は `lean/lean-toolchain` が正
_From: lean-model-pilot, kiro-plugin-repo-split_
- **決めたこと**: `kiro-lean` は、`ELAN_HOME`、`~/.elan`、インストール先の順に、`lean/lean-toolchain` の版の Lean を探す。版は、利用者が頼んだときだけ変える。
- **理由**: 版を 1 か所に書けば、プロジェクトが求める版と、インストールする版がずれない。

### 版のずれは、`lean/check` が Lake を呼ぶ前に止める
_From: lean-model-pilot_
- **決めたこと**: `lean/check` は最初に、求める版が入っているかを見て、無ければ両方の版を示して失敗する。`kiro-lean` があれば、`lean/check` は `kiro-lean run` の中で自分を走らせ直すので、求める版はその前に用意される。失敗するのは、`kiro-lean` を通さずに走らせたときである。
- **理由**: 入っていない版を elan が取りに行くと、分かりにくい誤りになる。

### サンドボックスは、開発コンテナの seccomp を緩めて作る
_From: lean-model-pilot_
- **決めたこと**: サンドボックスは bubblewrap で作る。web は、開発コンテナ(本体とプレビュー)の seccomp に、名前空間の作成に要るシステムコールだけを許す。サンドボックスが作れないときの検査は「実行できなかった」として終了コード 2 にし、通ったと数えない。
- **理由**: 公理の検査と文の比較をサンドボックスつきで走らせるため。緩めるのは要る分に限る。

### ごまかしの検査は、`lake build --wfail`・文字の検索・`lake comparator` の 3 段
_From: lean-model-pilot_
- **決めたこと**: 版の確かめのあと、警告で止めるビルド、危うい書き方(`axiom`・`native_decide`・`unsafe` など、`Statements` の外の `sorry`)の検索、モデルごとの `lake comparator`(文と定義の一致、許した公理だけ)を走らせ、結果を一覧で示す。1 つでも落ちたら終了コード 1。
- **理由**: `#print axioms` に出ないすり抜けがあるため、カーネルでの再生と書き方の検索を両方置く。

### 条件の文は `Statements.lean`、証明は `Proofs.lean` に分ける
_From: lean-model-pilot_
- **決めたこと**: モデルは `Defs`(型と操作)・`Statements`(条件の文、本体は `sorry`)・`Proofs`(同じ文の証明)・`Oracle`(JSON との変換)に分ける。`lake comparator` の設定は `lean/check` が `Statements.lean` から作る。
- **理由**: `lake comparator` の「文だけのモジュール」と「証明のあるモジュール」を比べる作りに合わせ、文の一致を機械が確かめる。

### モデルを動かせなければ、テストは失敗する
_From: baseline-source-sync_
- **決めたこと**: 呼び口は、`lean/OracleLib.lean` が無ければ、ビルドの前に `kiro-lean init` で道具を置く。`lake` が無いときは `kiro-lean run` を通してビルドする。`kiro-lean run` は、Lean と bubblewrap を探し、無ければインストールしてからコマンドを走らせる(先に用意だけをするときは `kiro-lean install`)。道具か `lake` が無くて `kiro-lean` も無い、Lean をインストールできない、ビルドに失敗した、実行ファイルが返事をしない、`error` が返った、のどれでも理由つきで失敗させ、飛ばさない。
- **理由**: 飛ばすと、差分テストが消えたことに誰も気づかない。`lake` の無い環境でも、`kiro-lean` があれば差分テストを走らせられる。

### モデルとのやり取りは 1 行に 1 つの JSON
_From: baseline-source-sync_
- **決めたこと**: 実行ファイルはモデルごとに 1 つ(`<名前>_oracle`)。標準入力から 1 行に 1 つの JSON を読み、1 行に 1 つ返す。`{"op": "reset"}` で状態を最初に戻す。数は整数だけを使う。実行ファイルは、テストの走らせ(バックエンドはセッション、画面はファイルの `beforeAll`)で 1 回だけ起動する。覚えた状態を使うテストは、例ごとに `reset` する。
- **理由**: 2 つの言語で合わせる約束を小さく保つ。

### モデルのビルドは走らせごとに 1 回、錠で順番を守る
_From: flaky-tests_
- **決めたこと**: テストの走らせごとに、`lakefile.toml` の全部の `*_oracle` を 1 つの `lake build` でまとめてビルドする。足りない道具は、同じ錠の中で、ビルドの前に置く。テストのファイルやモデルごとにはビルドしない。バックエンドは走らせで最初にモデルを起動するときに 1 回ビルドして結果を使い回し(Lean を使わない走らせではビルドしない)、画面は vitest の globalSetup が走らせの初めに 1 回ビルドして、結果(成功か失敗の理由)を `startOracle` に渡す。ビルドの間は、どちらも `lean/.lake/test-build.lock` の錠を持つ(バックエンドは `fcntl.flock`、画面は `flock(1)`)。同時に走ったときは後の方が先のビルドの終わりを待つ。ビルドに失敗しても走らせは止めず、モデルを使うテストだけが理由つきで失敗する。
- **理由**: Lake は別のプロセスとのビルドの重なりを防がず、同じ置き場へのビルドが重なると片方が失敗していた(vitest のファイルどうし、バックエンドと画面のテストの間)。
- **気を付けること**: 画面のテストは、Lean を使わないファイルだけを走らせるときもビルドする。watch では、モデルを直しても走らせ直すまでビルドされない。

### 差分テストは、乱数の入力に加えて、種類ごとに決めた入力を毎回流す
_From: flaky-tests_
- **決めたこと**: QA の回答の保存の差分テストは、Hypothesis で作る入力とは別に、確かめる種類(5 つの状況、1 つだけ選ぶ質問と複数選べる質問、空の回答、今と同じ中身、選択肢に無い記号、同じ記号の重なり、古い版の番号、選択を変えない送信)ごとに決めた入力を毎回モデルと実装に流して比べる。決めた入力が種類を全部含むことは、乱数によらないテストで確かめる。乱数で作った入力の種類を数えるテストは置かない。
- **理由**: 乱数の入力の種類を数えるテストは、偏りでときどき欠けて落ちていた。決めた入力なら、どの回でも全部の種類を比べられる。

### モデルは、文章をそろえたあとの値と、読み書きの成功を前提にする
_From: lean-model-pilot_
- **決めたこと**: QA の回答の保存のモデルは、文章をそろえる処理、壊れたファイル、読み書きの失敗、同時の保存、経緯の中身を扱わず、仮定としてモデルの説明に書く。
- **理由**: モデルにするのは分岐と数の規則。そこまで写すと、モデルが実装の写しになる。

## Lean Model

<!-- lean-formulas:begin model=QaAnswer -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/QaAnswer/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Status`

質問の状況。QA の記録の `status` の文字のまま。

```lean
inductive Status where
  | «未回答» | «回答済» | «回答済(変更)» | «確定» | «取り下げ»
  deriving DecidableEq, Repr
```

#### `Question`

保存されている質問のうち、回答の保存に関わる部分。

```lean
structure Question where
  status   : Status
  /-- 複数選べる質問か(`select` が「複数可」)。 -/
  multi    : Bool
  /-- 選択肢の記号。並びの順。 -/
  choices  : List String
  version  : Nat
  selected : List String
  /-- そろえたあとの文章。 -/
  text     : String
  /-- 経緯の件数。 -/
  history  : Nat
  deriving DecidableEq, Repr
```

#### `Submission`

画面からの送信。

```lean
structure Submission where
  /-- 画面が見ていた版。 -/
  base     : Nat
  /-- そろえたあとの文章。 -/
  text     : String
  /-- `none` は「今の選択を保つ」(選択を送らない画面からの保存)。 -/
  selected : Option (List String)
  deriving DecidableEq, Repr
```

#### `Rejection`

保存を断る理由。

```lean
inductive Rejection where
  | «取り下げ» | «版の不一致» | «選択の誤り»
  deriving DecidableEq, Repr
```

#### `PutError`

`put` が断る理由。

```lean
inductive PutError where
  /-- 保存されている版が、期待した版と違う(実装の `VersionConflict`)。 -/
  | «版の不一致»
  /-- 書き込む版が、期待した版 + 1 でない(実装の `ValueError`)。 -/
  | «版の誤り»
  deriving DecidableEq, Repr
```

#### `Outcome`

1 手の結果。

```lean
inductive Outcome where
  | saved
  | rejected (r : Rejection)
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `sameSet` | 2 つの並びが、集まりとして同じか(順と重なりを見ない)。 |
| `checkSelection` | 送られた選択を確かめ、選択肢の並びの順にする。無い記号、重なり、1 つだけの質問に 2 つ以上は断る。 |
| `answered` | 回答があるか: 文章が空でない、または選択が 1 つ以上。 |
| `nextStatus` | 保存のあとの状況。空なら未回答、確定か回答済(変更)からなら回答済(変更)、ほかは回答済。 |
| `put` | 版を確かめる書き込み。保存されている版が `expected` のときだけ `new` で置き換える。 |
| `chosenSelection` | 保存する選択。選択を送らなければ今の選択を保ち、送れば確かめる。 |
| `updated` | 中身の変わる保存で書き込む質問。確定からの変更なら経緯を 1 件足し、状況と版を進める。 |
| `save` | 1 問の回答の保存。成功すれば保存のあとの質問を返す。 |
| `step` | 1 手進める。断ったときは質問を変えない。 |
| `run` | 送信の列を順に進めたあとの質問。 |

### 条件

#### `rejected_unchanged`(証明済み)

**保存を断ったとき、質問は変わらない。**

1 手(`step`)が断り(`.rejected r`)で終わったなら、あとの質問 `q'` は元の `q` と同じ。

```lean
theorem rejected_unchanged (q q' : Question) (s : Submission) (r : Rejection)
    (h : step q s = (q', .rejected r)) : q' = q
```

#### `withdrawn_fixed`(証明済み)

**取り下げた質問は、何を送っても変わらない。**

状況が取り下げなら、どの送信 `s` でも、1 手のあとの質問は `q` のまま。

```lean
theorem withdrawn_fixed (q : Question) (s : Submission)
    (h : q.status = .«取り下げ») : (step q s).1 = q
```

#### `same_content_noop`(証明済み)

**中身の変わらない送信では、何も変わらない(取り下げでなく、版が合い、選択が正しいとき)。**

取り下げでなく、版が合い、文章が同じで、選択を送るならそれが正しく(選択肢の記号だけ・重なりなし・1 つだけの質問では 1 つ以下)今の選択と集まりとして同じなら、`save` は `q` をそのまま返す。選択を送らないときは今の選択を保つので、選択の条件はない。

```lean
theorem same_content_noop (q : Question) (s : Submission)
    (hs : q.status ≠ .«取り下げ») (hb : s.base = q.version) (ht : s.text = q.text)
    (hsel : ∀ sel, s.selected = some sel →
      (∀ x ∈ sel, x ∈ q.choices) ∧ sel.Nodup ∧ (q.multi = false → sel.length ≤ 1) ∧
      (∀ x, x ∈ sel ↔ x ∈ q.selected)) :
    save q s = .ok q
```

#### `version_plus_one`(証明済み)

**中身の変わる保存が成功したら、版はちょうど 1 増える。**

`save` が `q'` を返し、`q'` が `q` と違うなら、`q'` の版は `q` の版 + 1。

```lean
theorem version_plus_one (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) : q'.version = q.version + 1
```

#### `status_after_save`(証明済み)

**保存のあとの状況は、空なら未回答、確定か回答済(変更)からなら回答済(変更)、ほかは回答済。**

`save` が `q` と違う `q'` を返したら、`q'` の文章が空で選択も空なら未回答、そうでなく元の状況が確定か回答済(変更)なら回答済(変更)、ほかは回答済。

```lean
theorem status_after_save (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) :
    q'.status =
      if q'.text = "" ∧ q'.selected = [] then .«未回答»
      else if q.status = .«確定» ∨ q.status = .«回答済(変更)» then .«回答済(変更)»
      else .«回答済»
```

#### `history_growth`(証明済み)

**経緯は、確定の回答を変えたときにちょうど 1 件増え、ほかでは増えない。**

`save` が `q'` を返したら、経緯の件数は、`q'` が `q` と違い元の状況が確定のときだけ 1 増え、ほかは同じ。

```lean
theorem history_growth (q q' : Question) (s : Submission)
    (h : save q s = .ok q') :
    q'.history = q.history + (if q' ≠ q ∧ q.status = .«確定» then 1 else 0)
```

#### `selection_wellformed`(証明済み)

**保存された選択は、選択肢の記号だけで、重なりが無く、並びの順で、1 つだけの質問では 1 つ以下。**

選択肢に重なりが無い質問で、選択を送った保存が `q` と違う `q'` を返したら、`q'` の選択は選択肢の部分列(`Sublist`。記号だけ・並びの順を一度に表す)で、重なりが無く、1 つだけの質問では長さ 1 以下。

```lean
theorem selection_wellformed (q q' : Question) (s : Submission)
    (hc : q.choices.Nodup) (h : save q s = .ok q') (hne : q' ≠ q) (hsel : s.selected.isSome) :
    q'.selected.Sublist q.choices ∧ q'.selected.Nodup ∧
      (q.multi = false → q'.selected.length ≤ 1)
```

#### `version_monotone`(証明済み)

**保存を何度重ねても、版は減らない。**

どんな送信の列 `ss` を順に進めても(`run`)、あとの版は元の版以上。

```lean
theorem version_monotone (q : Question) (ss : List Submission) :
    (run q ss).version ≥ q.version
```

### 証明できなかった条件

ありません。

### 仮定

- 文章は、改行と前後の空行をそろえたあとの値を受け取る(実装の `_clean`)。保存されている文章も、そろえたあとの値とする。
- 壊れた質問のファイル、質問が無い場合、書けない文字、一覧の作り直し、ファイルの読み書きの失敗は扱わない。
- 1 回の保存は、分けられない 1 手とする。同時に行われる保存は扱わない(実装はロックで守る。`plugins/kiro/backend/tests/test_kiro_boundary_qa_store_files.py` が確かめる)。そのため `save` の中の `put` は、版の不一致では断られない。
- 経緯は件数だけを持つ(1 件の日付と文面は持たない)。
- 選択肢の無い質問(`select` が無い)は、1 つだけ選ぶ質問と同じに扱う(実装も「複数可」以外を同じに扱う)。

<!-- lean-formulas:end -->
