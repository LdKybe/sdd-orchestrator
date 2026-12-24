# Design Document

## Overview

**Purpose**: 利用者が、どの画面を見ていても、承認待ちと回答待ちに気づけるようにする。この設計は、そのうち kiro の分、つまり件数を数えて本体に渡すことと、スペックの一覧の並べ替えを定める。

**Users**: Web チャットで、要件を承認し、質問に回答する利用者。

**Impact**: kiro のサーバーのコードに、件数を返す関数を 1 つ足す。スペックの一覧は、今は更新の新しい順に並ぶが、承認待ちと回答待ちのスペックを先に出す並びに変わる。本体(web)が件数を受け取って出す仕組みは、web のスペックが作る。そのスペックが従う形は「本体との取り決め」に書く。

### Goals
- 本体が、プロジェクトごとの承認待ちと回答待ちの件数を、いつでも今の値で受け取れる
- 件数と、スペックの一覧の表示が食い違わない
- 件数を受け取る仕組みの無い本体でも、kiro が今までどおり動く

### Non-Goals
- 件数をサイドバー、左上のボタン、プロジェクトの一覧に出すこと(web のスペック)
- 承認待ちと回答待ちの判定を変えること
- 端末への通知、会話の行の「!」のマークを変えること

## Boundary Commitments

### This Spec Owns
- 承認待ちと回答待ちの件数の数え方と、その計算
- kiro が本体に件数を渡す関数 `sidebar_counts`
- 「本体との取り決め」の最初の案。どのプラグインにも当てはまる形で書く
- スペックの一覧の並び順
- kiro と本体を組み合わせたときの確認

### Out of Boundary
- 件数を受け取り、使い回し、画面に出す本体のコード。web のリポジトリにあり、web のスペックが受け持つ
- 承認待ちと回答待ちの判定(`attention.waits`)と、スペックをどのフォルダから読むかの決め方(`spec_holders.project_rows`)。使うだけで変えない
- QA の一覧の並び、通知、会話の QA のボタン
- `plugin.json` の `contributes`。欄も種類も足さない

### Allowed Dependencies
- `kiro_spec/` の中は、今の向き `attention` → `specs` → `screens` → `screen_routes` を保つ。右の物が左の物を読み込む。`kiro_spec/` は、本体の `app` を読み込まない
- 件数を渡す関数は、`routes.py` が組み立てた `ScreenService` を使う。本体の `app` の新しいモジュールは読み込まない
- `backend/__init__.py` は、件数を渡す関数を公開するだけで、計算を持たない

### Revalidation Triggers
- 取り決めの関数の名前、引数、返す値、例外の意味を変えるとき(web のスペックと本体を確認し直す必要がある)
- `plugin.json` の `sidebar` の `id`(`specs`・`qa`)を変えるとき。件数の行き先が変わる
- `attention.waits` の判定を変えるとき
- 本体が、プラグインの `backend/__init__.py` を読み込む方法を変えるとき

## 本体との取り決め

web のスペックは、この節をそのまま使って設計してよい。この節は、kiro の名前を使わない一般の決まりとして書く。kiro に当てはめた値は、最後の「kiro が渡す値」にある。web の側で変えたい点が出たら、このスペックと web のスペックを一緒に直す。

### プラグインが公開する関数

件数を渡したいプラグインは、`backend/__init__.py` で、次の名前の関数を公開する。`router` と同じ場所である。

```python
def sidebar_counts(project: str) -> dict[str, int] | None:
    """プロジェクトの、サイドバーの項目ごとの件数。プロジェクトが無ければ None。"""
```

| 点 | 決まり |
|---|---|
| 名前 | `sidebar_counts`。件数を渡さないプラグインは、この関数を公開しなくてよい。`plugin.json` には何も書かない |
| 前提 | `plugin.json` の `api` が `true` であること。`true` のときだけ、本体がサーバーのコードを読み込むため |
| 引数 `project` | プロジェクトの名前。本体が、今あるプロジェクトの名前だけを渡す |
| 返す値 | キーが、そのプラグインの `contributes.sidebar` の項目の `id`、値が 0 以上の整数の辞書。プロジェクトが無ければ `None` |
| 0 と、キーが無いこと | `0` は「数えた結果が 0 件」、キーが無いことは「その項目には件数が無い」。どちらも画面には何も出さない |
| 値の新しさ | 呼ばれるたびに、その時点の値を返す。プラグインは、古い値を返さない |
| 呼ばれ方 | 本体が、イベントループの外のスレッドから呼ぶ。`async` の関数にはしない |
| してよいこと | プロジェクトのファイルと状態は、読むだけで変えない。初めて呼ばれたときに、プラグインが使うパッケージをインストールすることはある |
| 例外 | どの例外も「今は数えられない」を表す。プロジェクトが無いことは、例外でなく `None` で表す。`LookupError` にすると、その一種である `KeyError`(プログラムの間違いで出る)と見分けられないためである |

### 件数を出す場所

| 場所 | 出す物 |
|---|---|
| サイドバー | 今のプロジェクトの件数を、その `id` の項目の名前の横に出す |
| スマホの幅の、左上のサイドバーを開くボタン | サイドバーを開かないと件数が見えない幅のとき、今のプロジェクトのどれかの項目の件数が 1 以上なら、それが分かる物を出す。数字にするか、丸い点にするかは、web のスペックが決める |
| プロジェクトの一覧の各カード | そのプロジェクトの、1 以上の件数を全部出す。項目の名前を添えて、何の件数か分かるようにする |

- 件数が 0 の項目には何も出さない。
- 複数のプラグインから件数を受け取ったときも、同じ形で出す。カードの中の順番は、サイドバーの項目の順にする。
- 今のプロジェクトが無い画面(プロジェクトの一覧、アプリ全体の設定、作業場の直下の会話)では、サイドバーと左上のボタンに件数を出さない。
- 色、大きさ、大きな数の縮め方、読み上げの文は、web のスペックが決める。

### 本体がすること

| 場面 | 本体の動き |
|---|---|
| 関数を見つける | 起動のときに読み込んだ、プラグインのサーバーのコードのモジュールから、`getattr(module, "sidebar_counts", None)` で取り出す |
| 関数が無いプラグイン | 件数を渡さないプラグインとして扱う。エラーにせず、ログにも出さない |
| 関数でない物か、`async` の関数が置いてある | 起動のときにログに 1 回出し、件数を渡さないプラグインとして扱う。プラグインの取り込みは止めない |
| プラグインが無効のプロジェクト | 関数を呼ばず、件数を出さない。無効になったら、持っている値も捨てる。計算の途中で無効になったら、その結果も捨てる |
| 有効か無効かの設定を読めない | 呼ばず、出さない。画面の問い合わせはエラーにせず、件数が無いという応答を返す。持っている値はサーバーに残し、読めるようになったら使う。ログに出す |
| `None` が返った | そのプロジェクトでは、そのプラグインから受け取った件数を出さない。持っている値も捨てる。ログには出さない |
| 例外が出た、10 秒たっても返らない、返した物が辞書でも `None` でもない | 失敗として扱う。前に受け取った値があれば出し続け、無ければ何も出さない。ほかのプラグインから受け取った件数と画面は、そのまま動かす |
| 前はあったキーが、次に返された辞書に無い | その項目の値を捨て、何も出さない |
| 辞書に、サイドバーに無い `id` がある | その `id` だけを捨て、ログに出す |
| サイドバーにある `id` の値が、0 以上の整数でない(真偽値もここに入る) | その項目だけ、前に受け取った値を出し続ける。ログに出す。ほかの項目は使う。計算の失敗とは数えず、次の計算までの間隔も変えない |
| ログに出すことが続く | プラグインとプロジェクトの組ごとに、最初の 1 回だけ出す。ログに出す原因が変わっても、続いている間は出さない。問題なく受け取れたあとに(`None` もここに入る)、また問題が起きたら、もう 1 回出す |

失敗したときに前の値を残すのは、件数を消すと、利用者には「承認待ちも回答待ちも無い」と見えるためである。本体の会話の状態の表示も、同じように前の値を残す。

### 新しい値の受け取り方

件数が変わっても、プラグインは本体に知らせない。本体は、件数を出す画面が開いている間、次の形で取り直す。

1. 画面は、開いたときと、今のプロジェクトを替えたときに、すぐにサーバーに件数を問い合わせる。そのあとは、前の問い合わせが終わってから 5 秒後に、また問い合わせる。会話の状態とベルの表示と同じ間隔である。
2. サーバーは、持っている値をすぐに返す。計算が終わるのを待たせない。まだ値が無い項目は、無いことが分かる形で返し、画面は何も出さない。
3. サーバーは、まだ 1 回も計算していないか、値が古ければ、計算の予定に入れる。新しい値は、次の問い合わせで画面に届く。

| 点 | 決まり |
|---|---|
| 値の持ち方 | プラグインとプロジェクトの組ごとに 1 つを、サーバーのメモリに持つ。どの画面からの問い合わせにも、同じ値を使う。保存はしないので、再起動すると消える |
| 古いと見なす時間 | 計算が終わってから、今のプロジェクトの件数の問い合わせでは 5 秒、プロジェクトの一覧に出す件数の問い合わせでは 30 秒。`None` が返った計算のあとも、同じだけ空ける |
| 計算の予定 | 同じ組は、実行中の物も合わせて 1 つだけにする。計算はアプリの全体で 1 つずつ行う。今のプロジェクトの分を、一覧の分より先にする。一覧の分として予定に入っている組を、今のプロジェクトとして問い合わせたら、先に回す |
| 待ち時間が延びるとき | 5 秒と 30 秒は最短の間隔である。ほかの計算を待つ間は延びてよい |
| 問い合わせの失敗 | 通信が切れたときや、サーバーがエラーを返したときは、出ている件数を残し、5 秒後にまた問い合わせる |
| 今のプロジェクトを替えたとき | 前のプロジェクトの件数をすぐに消す。前のプロジェクトの応答があとから届いても、使わない |
| 変わってから画面に出るまで | 今のプロジェクトでは、ふつう 15 秒以内を目安とする。計算が混んでいるときは延びる |
| 失敗したあと | その組は、60 秒空けてから計算し直す。起動のあとの初めての呼び出しは、パッケージのインストールで 10 秒を過ぎることがある。この失敗は想定した動きで、次の計算から値が届く |
| 10 秒を過ぎた計算 | 失敗として扱い、「計算は 1 つずつ」の決まりでは実行中と数えない。次の計算を始めてよい。あとから返った結果は使わない。その計算が終わるまで、本体は、同じプラグインの関数を、ほかのプロジェクトの分でも呼ばない。呼ばなかったほかのプロジェクトの分は、予定に残し、失敗とは数えない。Python のスレッドは外から止められないので、アプリの終了を妨げないスレッド(`daemon`)で動かす |
| 見えていない画面 | タブが裏にある間は問い合わせず、表に戻ったらすぐに問い合わせる。問い合わせが無ければ、計算を新しく予定に入れない。すでに予定にある計算は、行っても行わなくてもよい |
| プロジェクトの一覧の画面 | 一覧を先に出し、件数はあとから出す |

画面とサーバーの間の API の URL と応答の形は、本体の中だけのことなので、web のスペックが決める。

### web のテストで確かめる項目

次の値は、名前を付けた定数にして 1 か所に置く。テストは、その定数を使って時計を進める。

| 既定の値 | 秒 |
|---|---|
| 画面が、前の問い合わせが終わってから次に問い合わせるまで | 5 |
| 今のプロジェクトの値を、古いと見なすまで | 5 |
| プロジェクトの一覧に出す値を、古いと見なすまで | 30 |
| 計算を、失敗と見なすまで | 10 |
| 失敗したあと、計算し直すまで | 60 |

時間に関わる項目は、実時間を待たずに確かめる。そのために、次の形で作る。
- サーバーは、時刻も、待つ時間の上限も、本体の `app.clock` を通す。テストは、本体のテスト用の時計(`fake_clock`)を進める。
- 画面のテストは、フェイクタイマーを進める。
- 返らない計算は、テストが合図を出すまで終わらない関数で作る。時計を進めて失敗になったことを確かめたあと、合図を出して終わらせる。
- 計算が終わったことは、sleep で待たず、計算の終わりを知らせる合図で待つ。合図を待つ上限は、コードが正しければ、負荷が高くても超えない長さにする。

テストには、件数を返すだけの小さなプラグインを使う。kiro は要らない。

- **見つけ方**: 関数がある、無い、関数でない物、`async` の関数の 4 通りで、どのプラグインも取り込まれる。件数が出るのは、関数がある物だけである。
- **出す場所**: 1 以上の件数が、サイドバー、スマホの幅の左上のボタン、プロジェクトの一覧のカードに出る。0 と、キーの無い項目では、何も出ない。今のプロジェクトが無い画面では、サイドバーと左上のボタンに出ない。
- **無効**: プラグインが無効のプロジェクトでは、関数が 1 回も呼ばれず、件数が出ない。計算の途中で無効にすると、その結果は使われない。有効か無効かの設定を読めないときは出ず、読めるようになると、また出る。
- **失敗**: 例外が出たときと、辞書でも `None` でもない物が返ったときは、前の件数が残り、前の件数が無ければ何も出ない。ほかのプラグインから受け取った件数は変わらない。`None` では、前の件数も消える。値の一部だけが決まりに合わないときは、その項目だけが前の値のままになる。サイドバーに無い `id` は、どこにも出ない。
- **ログ**: 失敗が続く間は、失敗の原因が変わっても 1 回だけ出る。成功したあとに失敗すると、もう 1 回出る。
- **計算の間隔**: 古いと見なす時間になる前の問い合わせでは、関数が呼ばれず、時計をその時間まで進めたあとの問い合わせで 1 回呼ばれる。今のプロジェクトと一覧の、それぞれで確かめる。
- **すぐに返す**: 計算が終わっていなくても、問い合わせには、持っている値がすぐに返る。新しい値は、計算が終わったあとの問い合わせで返る。
- **同時に走る計算**: 2 つの画面が同じ件数を問い合わせても、計算は 1 回である。別の組の計算は、前の計算が終わるまで始まらない。今のプロジェクトの分が、一覧の分より先に始まる。一覧の分として予定に入っている組を、今のプロジェクトとして問い合わせると、先に回る。
- **返らない計算**: 時計を 10 秒の直前まで進めても、失敗にならない。10 秒まで進めると失敗になり、ほかのプラグインの計算が始まる。返らない計算が終わるまで、同じプラグインは、ほかのプロジェクトの分も呼ばれない。あとから返った値は、使われない。返らない計算が終わると、残っていた予定の計算が始まる。
- **失敗のあと**: 時計を 60 秒の直前まで進めても呼ばれず、60 秒まで進めたあとの問い合わせで呼ばれる。
- **画面の問い合わせ**: 画面を開くと、すぐに問い合わせる。問い合わせが終わったあと、フェイクタイマーを 5 秒進めると、次の問い合わせをする。問い合わせが失敗しても、件数は残り、5 秒進めるとまた問い合わせる。今のプロジェクトを替えると、前の件数が消え、すぐに問い合わせる。前のプロジェクトの応答をあとから届けても、件数は変わらない。タブが裏にある間は問い合わせず、表に戻すとすぐに問い合わせる。

### 組み合わせごとの動き

| プラグイン | 本体 | 動き |
|---|---|---|
| 関数がある | 仕組みが無い | 本体は `router` だけを取り出し、関数を見ない。画面も API も今までどおり動き、件数は出ない |
| 関数が無い | 仕組みがある | 件数を渡さないプラグインとして扱う |
| 関数がある | 仕組みがある | 件数が出る |

そのため、kiro と本体は、どちらを先に更新してもよい。版の番号を比べる必要は無い。引数や返す値の意味を変えるときは、`sidebar_counts` を変えずに、別の名前の関数を足す。古い本体も、`sidebar_counts` を使い続けられる。

### kiro が渡す値

| キー | サイドバーの項目 | 値 |
|---|---|---|
| `specs` | スペック | 承認待ちの件数。要件の承認を待つスペックの数 |
| `qa` | QA | 回答待ちの件数。未回答の質問の数の合計 |

`documents`(ドキュメント)には件数が無いので、キーを入れない。`specs` と `qa` は、0 件でも必ず入れる。

## Architecture

### Existing Architecture Analysis
- 承認待ちと回答待ちは、`attention.waits` が判定する。スペックの一覧の表示、QA の一覧の並び、端末への通知が、同じ判定を使っている。
- `ScreenService` は、スペックの一覧の行と、承認待ち・回答待ちの状態を一緒に読む。会話の作業用フォルダで進んでいるスペックは、そのフォルダから読む。
- スペックの一覧の画面は、サーバーから受け取った順に行を出す。並び順は、サーバーだけで決まる。
- 書類が変わったことを、開いている画面に伝える仕組みは、kiro には無い。本体が知らせるのも、会話の中の書き込みだけである。

### Architecture Pattern & Boundary Map

```mermaid
graph LR
    subgraph Host[Web chat host]
        HostScreens[Sidebar and project list]
        HostCounts[Counts collector]
    end
    subgraph Kiro[kiro]
        Entry[sidebar_counts]
        Service[ScreenService]
        Attention[attention]
        SpecsPage[SpecsPage]
    end
    Files[Spec files]
    HostScreens --> HostCounts
    HostCounts --> Entry
    Entry --> Service
    SpecsPage --> Service
    Service --> Attention
    Service --> Files
```

- **選んだ形**: 件数も一覧も、`ScreenService` の同じ読み出しと、`attention` の同じ判定から求める。食い違う場所を作らないためである。
- **受け持ちの分け方**: 数えるのはプラグイン、いつ数えるかと、どこに出すかは本体が決める。
- **変えずに保つ今の構成**: `attention.py` は、ファイルも時計も使わない純粋な関数だけを持つ。`kiro_spec/` は本体を読み込まない。
- **新しい部品**: `sidebar_counts` だけである。本体が決まった名前で見つける入口が要るため。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Backend / Services | Python 3.12 | 件数の計算、並べ替え、本体に渡す関数 | 新しい依存は無い |
| Model | Lean 4.36.0 | モデル `SpecAttention` の拡張 | 今の道具のまま |

## Design Decisions

### 件数を、決まった名前の Python の関数で渡す
- **Decision**: プラグインが `backend/__init__.py` で `sidebar_counts` を公開し、本体が起動のときに見つける。2 つのリポジトリの間に新しい取り決めができるので、変更の大きさは large になる。
- **Why**: 仕組みの無い本体は `router` しか見ないので、何も変えなくても今までどおり動く(要件 3)。計算の結果を画面どうしで使い回すことと、間隔を調整することを、本体が 1 か所でできる。本体が `router` を見つける今の方法と同じなので、覚えることも増えない。
- **Not chosen**: HTTP の API を宣言する形は、画面が直接呼ぶと、開いている画面の数だけ計算が走る。`plugin.json` の `contributes` や `sidebar` に欄を足す形は、仕組みの無い本体で kiro の全体が取り込まれなくなる。kiro が本体のモジュールに登録する形は、登録先の無い本体で読み込みが失敗する。

### 本体が取り直し、kiro からは知らせない
- **Decision**: 要件 1.6 は、呼ばれるたびに今の値を返すことで満たす。変化の知らせは作らない。
- **Why**: スペックの書類は、画面の操作や会話の書き込みだけでなく、Bash での書き換え、git の操作、作業用フォルダの片付けでも変わる。これらを漏れなく知る方法が無いので、知らせに頼ると古い件数が残る。本体の会話の状態とベルも、5 秒ごとの問い合わせで動いている。
- **Not chosen**: 会話の書き込みの知らせ(`write_watch`)を使って、変化を本体に伝える形。漏れる変化があり、結局は取り直しも要る。

### kiro は件数をキャッシュしない
- **Decision**: 計算の結果を使い回すのは本体だけにし、kiro は毎回数える。
- **Why**: スペックが 103 件あるリポジトリで、1 回に 0.5 秒ほどかかる(`research.md`)。使い回しは必要だが、2 か所で行うと、古い値がどこに残ったのかが分からなくなる。本体で行えば、ほかのプラグインにも効く。5 秒に 1 回なら、CPU 1 コアの 1 割ほどで済む。
- **Not chosen**: kiro が数秒の間、結果をキャッシュする形。利用者が承認した直後に、一覧と件数が食い違う時間が延びる。

### 件数は、一覧と同じ読み出しから求める
- **Decision**: 件数のために、読む物を減らした別の読み出し処理を作らない。
- **Why**: 件数と一覧の食い違いは、似たアプリでよくある不満である(`research.md`)。どのスペックを数えるか(作業用フォルダ、分割済み、アーカイブ済みの扱い)が 1 か所で決まれば、食い違わない(1.4、1.5)。
- **Not chosen**: アーカイブ済みのスペックを先に外し、`spec.json` だけを読んで速くする形。どのスペックを数えるかの決まりが 2 か所に分かれる。重さが問題になったら、一覧と件数の両方が使う読み出しを速くする。

### 並べ替えは、`ScreenService` の一覧で行う
- **Decision**: 行ごとの承認待ち・回答待ちの状態が分かったあとの `ScreenService.spec_rows` で並べる。承認待ちか回答待ちのスペックを先にし、同じ組の中は書類の更新の新しい順、同じ時刻なら今までと同じく名前の順にする。
- **Why**: 並びを決める `holders.list_rows` の時点では、承認待ち・回答待ちの状態をまだ読んでいない。画面で並べると、同じ一覧を使うほかの画面と順番がずれる。
- **Not chosen**: 画面で並べる形と、`holders.list_rows` に承認待ち・回答待ちの状態を渡す形。後者では、モデル `SpecHolders` が扱う部分まで変えることになる。

### プラグインがそのプロジェクトで有効かどうかは、本体が確かめる
- **Decision**: `sidebar_counts` は、kiro が有効かどうかを見ない。
- **Why**: 有効・無効は本体の設定で、どのプラグインにも同じ扱いが要る。プラグインごとに確かめると、確かめ忘れたプラグインから受け取った件数が出てしまう。
- **Not chosen**: kiro が無効のプロジェクトで、空の辞書を返す形。

### 組み合わせの確認だけ、web のスペックが済むのを待つ
- **Decision**: kiro の実装は、`kiro-plugin-repo-split` の、web 側のタスク 5.2 を待たずに、ブランチ `agent/pending-approval-notice` の上で始める。sdd の `main` に入れるのは、`kiro-plugin-repo-split` のタスク 7 が済んだあとにする。web のリポジトリから sdd のリポジトリに引き継いだスペックの中では、このスペックを最初に入れる。web のスペックが済むのを待つのは、組み合わせの確認だけにする。`main` に入れるまでに、`kiro-plugin-repo-split` のタスク 5〜7 で kiro に直しが入ったら、`origin/main` をブランチに取り込んでから進める。
- **Why**: ブランチの上の変更は、利用者がインストールする版には混ざらないので、タスク 5.2 を待つ理由が無い。仕組みの無い本体でも動くので、kiro だけを先に届けても困らない。先に届ければ、一覧の並べ替えはすぐに使える。
- **Not chosen**: 2 つのリポジトリの変更を同時に届ける形。どちらかの遅れで、全部が止まる。

### 版の番号は、`main` に入れるときに上げる
- **Decision**: ブランチでは、2 つの `plugin.json` を変えない。`main` に入れるときに、2 つの `plugin.json` の `version` を、その時点の `main` の版より大きい値に上げ、2 つとも同じ値にする。
- **Why**: いくつかのスペックが別々のブランチで進んでいる。それぞれのブランチで上げると、同じ番号が重なり、取り込むたびに食い違う。組み合わせの確認で kiro の動きを直したときも、`main` に入れるときに上げる。上げないと、同じ番号で中身の違う kiro ができる。
- **Not chosen**: 実装の最後のタスクで上げる形。`main` に入れるまで待つ間に、値が古くなる。

### テストは、実時間の経過に頼らない
- **Decision**: 固まったプロセスを止める試験だけに認められている、実時間を待つ例外を使わない。組み合わせの確認では、サーバーの時計と画面のタイマーを、テストの側から進める。
- **Why**: この例外は、スペック `real-time-test-removal` がなくす。件数の更新には 5 秒の間隔があり、そのまま待つと、実時間を待つテストになる。
- **Not chosen**: 組み合わせの確認で、件数が変わるまで 15 秒ほど待つ形。機械の負荷が高いと落ちうる。

## File Structure Plan

### Directory Structure
```
plugins/kiro/backend/
├── __init__.py                    # sidebar_counts を公開する (1.1, 3.1)
├── counts.py                      # 新しいファイル。sidebar_counts。無いプロジェクトでは None を返す (1.1, 1.6)
├── routes.py                      # 組み立てた ScreenService を counts.py からも使えるようにする (1.1)
├── kiro_spec/
│   ├── attention.py               # 件数と、一覧の並び順の純粋な関数。承認待ち・回答待ちの状態と更新の時刻だけを受け取る (1.2, 1.3, 2.4, 2.5)
│   └── screens.py                 # ScreenService の件数を返す関数と、一覧の並べ替え (1.1-1.6, 2.4, 2.5, 3.2)
└── tests/
    ├── test_kiro_sidebar_counts.py        # 新しいファイル。本体に渡す関数 (1.1, 1.4-1.6, 3.1)
    ├── test_kiro_screens.py               # 件数と並び順 (1.2-1.6, 2.1, 2.4, 2.5, 3.2)
    ├── test_kiro_web_host.py              # 会話の作業用フォルダのスペックの件数と並び順 (1.4, 1.5, 2.4)
    └── test_kiro_attention_lean.py        # 足した操作の差分テスト (1.2-1.5, 2.1, 2.4, 2.5)
plugins/kiro/frontend/
├── pages/specs.tsx                # 並び順の説明のコメントだけを直す (2.4, 2.5)
├── pages/specs.test.tsx           # 受け取った順に出すことの確認 (2.1-2.10)
└── e2e/sidebar-counts.boundary.cjs        # 新しいファイル。本体と組み合わせた確認 (1.1, 1.4-1.6, 2.4)
```

### Modified Files
- `lean/Models/SpecAttention/` — 件数と一覧の並びの定義、条件、テストから呼ぶ操作。設計のときに書いた (1.2-1.6, 2.1, 2.4, 2.5, 3.2)
- `plugins/kiro/README.md` — `sidebar_counts` と、並び順の説明 (1.1, 2.4, 2.5)
- `plugins/kiro/plugin.json`、`plugins/kiro/.claude-plugin/plugin.json` — ブランチでは変えない。`main` に入れるときに、`version` だけを上げる。`contributes` は変えない (3.1)
- `host.json` — 組み合わせの確認のときに、件数を出す仕組みの入った web のコミットに変える (1.1, 1.6)

## System Flows

```mermaid
sequenceDiagram
    participant User
    participant Screen as Host screen
    participant Host as Host server
    participant Kiro as sidebar_counts
    participant Files as Spec files
    loop 5 seconds after each reply
        Screen->>Host: ask counts of the project
        Host-->>Screen: counts held in memory
        opt held value is old
            Host->>Kiro: call with project name
            Kiro->>Files: read rows and waits
            Kiro-->>Host: specs and qa counts
        end
    end
    User->>Files: approve or answer
    Note over Screen,Kiro: the next call returns the lower count
```

- 利用者が回答を保存すると、エージェントが受け取る前でも、次に呼ばれたときの件数は減っている。
- 修正の依頼を出したスペックは、承認待ちではなくなるので、件数から外れる。エージェントが直し終えると、また数える。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 本体が求めたら 2 つの件数を渡す | SidebarCounts、ScreenService | `sidebar_counts` | 件数の取り直し |
| 1.2 | 承認待ちはスペックの数 | attention、ScreenService | `ScreenService.counts` | — |
| 1.3 | 回答待ちは質問の数 | attention、ScreenService | `ScreenService.counts` | — |
| 1.4 | 「承認待ち」の表示の数と一致 | ScreenService | `ScreenService.counts`、`ScreenService.spec_rows` | — |
| 1.5 | 「回答待ち」の質問の合計と一致 | ScreenService | `ScreenService.counts`、`ScreenService.spec_rows` | — |
| 1.6 | 読み込み直さずに新しい件数 | SidebarCounts | `sidebar_counts` | 件数の取り直し |
| 2.1–2.3、2.6–2.11 | 一覧の今の動きを保つ | ScreenService、SpecsPage | `ScreenService.spec_rows`、`SpecsPage` | — |
| 2.4 | 承認待ちか回答待ちのスペックを上に | attention、ScreenService | `ScreenService.spec_rows` | — |
| 2.5 | 組の中は更新の新しい順 | attention、ScreenService | `ScreenService.spec_rows` | — |
| 3.1 | 仕組みの無い本体で今までどおり | SidebarCounts | `plugin_host.load` | — |
| 3.2 | 仕組みの無い本体でも並べ替える | ScreenService | `ScreenService.spec_rows` | — |

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies (P0/P1) | Contracts |
|-----------|--------------|--------|--------------|--------------------------|-----------|
| SidebarCounts(`counts.py`) | プラグインの入口 | 本体に件数を渡す | 1.1, 1.6, 3.1 | ScreenService (P0) | Service |
| ScreenService(`screens.py`) | 画面の中身 | 件数を求め、一覧を並べる | 1.1–1.6, 2.1–2.5, 2.8–2.11, 3.2 | attention (P0)、ScreenHost (P0) | Service |
| attention(`attention.py`) | 純粋な関数 | 数え方と並び順 | 1.2, 1.3, 2.4, 2.5 | なし | Service |
| SpecsPage(`specs.tsx`) | 画面 | 受け取った順に行を出す | 2.1–2.10 | スペックの一覧の API (P0) | — |

SpecsPage は、コメントのほかは変えない。

### プラグインの入口

#### SidebarCounts

| Field | Detail |
|-------|--------|
| Intent | 「本体との取り決め」の関数を公開する |
| Requirements | 1.1, 1.6, 3.1 |

**Responsibilities & Constraints**
- 取り決めのキー(`specs`・`qa`)と、`ScreenService` の件数を結び付ける
- 先に、プロジェクトのフォルダがあるかを確かめ、無ければ `None` を返す。フォルダがあるのに数えられなかったとき(数えている間に会話の作業用フォルダが片付けられたときなど)は、`ScreenService` の例外を変えずに呼び出し元に伝える。例外を `None` に変えると、件数が黙って消えるためである
- 値をキャッシュしない。状態を持たない。複数のスレッドから同時に呼ばれても困らない

**Dependencies**
- Inbound: 本体の、件数を集める所 — `sidebar_counts` を呼んで件数を受け取る (P0。無い間は、だれも呼ばない)
- Outbound: ScreenService — 件数を計算する (P0)
- Outbound: 本体の `project_dirs.directory` — プロジェクトのフォルダがあるかを確かめる。今の kiro も使っている (P0)

**Contracts**: Service [x] / API [ ] / Event [ ] / Batch [ ] / State [ ]

##### Service Interface
```python
def sidebar_counts(project: str) -> dict[str, int] | None: ...
```
- Preconditions: `project` は、今あるプロジェクトの名前
- Postconditions: 辞書を返すとき、キーは `specs` と `qa` の 2 つだけで、値は 0 以上の整数。呼ばれた時点のファイルから数えた値である
- プロジェクトが無ければ `None`。数えられなければ例外

### 画面の中身

#### ScreenService(足す所だけ)

| Field | Detail |
|-------|--------|
| Intent | 一覧と同じ読み出しから件数を求め、一覧を並べる |
| Requirements | 1.2, 1.3, 1.4, 1.5, 2.4, 2.5, 3.2 |

**Contracts**: Service [x] / API [ ] / Event [ ] / Batch [ ] / State [ ]

##### Service Interface
```python
class Counts(TypedDict):
    specs: int  # 承認待ちのスペックの数
    qa: int  # 未回答の質問の数の合計

def counts(self, project: str) -> Counts: ...
def spec_rows(self, project: str, agent: str | None = None) -> list[SpecRow]: ...  # 形は今のまま
```
- Preconditions: なし
- Postconditions: `counts` は、同じ時点の `spec_rows(project)` の承認待ち・回答待ちの状態から数えた値と等しい。`spec_rows` は、承認待ちか回答待ちのスペックを先に、同じ組の中は更新の新しい順に返す。行の数と中身は、並べ替える前と同じである
- Invariants: アーカイブ済みのスペックは、件数に入らない。`spec_rows` には今までどおり入り、画面が分けて出す
- Errors: プロジェクトが無ければ、今の `spec_rows` と同じ `NotFound`

**Implementation Notes**
- Integration: 会話の作業用フォルダを指定した一覧(`agent` を渡したとき)も、同じ順に並べる
- Risks: スペックの一覧の API が返す行の並び順が変わる。この並び順に頼っている画面は、スペックの一覧だけである。プロジェクトの画面は数だけを、会話の画面はスペックの名前だけを使う

## Data Models

保存する物は変わらない。新しい形は `Counts` だけで、メモリの中で渡す。

## Error Handling

### Error Strategy
- プロジェクトが無い: `None` を返す。本体は件数を出さない。
- スペックの 1 つが読めない: 今の一覧と同じ扱いにする。読めないスペックは承認待ちにも回答待ちにもならず、件数に入らない。ほかのスペックは数える。
- YAML を読むパッケージを用意できない: 今ある `PackagesUnavailable` を、そのまま呼び出し元に伝える。次に呼ばれたときに、またインストールを試みる。本体は失敗のあと 60 秒空けるので、短い間に繰り返すことはない。
- 予想していない失敗: 例外をそのまま呼び出し元に伝える。本体がログに出し、前の値を残す。kiro が `0` を返すと、「承認待ちも回答待ちも無い」という誤った知らせになるので、返さない。

### Monitoring
kiro には足さない。失敗は、本体が取り決めのとおりにログに出す。

## Lean Model

モデルは、今ある `SpecAttention` に足した。件数と一覧の並びが、今の判定(`awaitingApproval`・`openQuestions`)の上に成り立つためである。足した条件と、要件の対応は次のとおり。

| Condition | Requirements |
|---|---|
| `approvalCount_matches_list` | 1.2, 1.4 |
| `answerCount_matches_list` | 1.3, 1.5 |
| `count_zero_iff_none_waits` | 1.2, 1.3 |
| `approve_lowers_count` | 1.2, 1.3, 1.6 |
| `specList_keeps_rows` | 2.1 |
| `specList_order` | 2.4, 2.5, 3.2 |

もとからある 15 個の条件は、文を変えていない。このうち `archived_waits_for_nothing` は、アーカイブ済みのスペックが件数に入らない理由にもなる(1.2、1.3)。残りは、このスペックの要件とは対応しない。

要件の受け入れ基準のうち、式で書けそうだが、条件を作らなかった物は次のとおり。

- 1.1: 2 つの件数を、どちらのキーで渡すか。対応を 1 行で書いた物なので、条件にすると定義の言い換えになる。`sidebar_counts` のテストで確かめる。
- 1.6: 取り直した値が新しいこと。ファイルを読む時点の話で、モデルの外にある。`sidebar_counts` のテストで確かめる。
- 2.11: タスクの数え方。このスペックでは変えない。今のテストが確かめている。

<!-- lean-formulas:begin model=SpecAttention -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/SpecAttention/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Spec`

スペック 1 つ。`updated` は QA が最後に更新された時刻、`hasQa` は QA があるか、`written` は要件が書かれているか、`rev` は要件の本文の版、`approved` は要件が承認済みか、`openRevision` は対処の済んでいない修正の依頼があるか、`unanswered` は未回答の質問の番号、`archived` はアーカイブ済みか。

```lean
structure Spec where
  name         : String
  updated      : Nat
  hasQa        : Bool
  written      : Bool
  rev          : Nat
  approved     : Bool
  openRevision : Bool
  unanswered   : List Nat
  archived     : Bool
  deriving DecidableEq, Repr
```

#### `Act`

スペックへの操作。`approve r` は版 `r` の要件を読んだ利用者の承認、`revise r` は版 `r` の要件への修正の依頼、`resolve r` はエージェントが要件を直し(新しい版が `r`)、修正の依頼を対処済みにすること、`archive` と `unarchive` はアーカイブとその取り消し。

```lean
inductive Act where
  | approve (r : Nat)
  | revise (r : Nat)
  | resolve (r : Nat)
  | archive
  | unarchive
  deriving DecidableEq, Repr
```

#### `Seen`

端末に通知した承認待ちと回答待ちの記録。`approval` は承認待ちを通知したか、`questions` は通知した未回答の質問の番号。

```lean
structure Seen where
  approval  : Bool
  questions : List Nat
  deriving DecidableEq, Repr
```

#### `Panel`

会話の QA のボタンから開ける QA 1 つ。`unanswered` は未回答の質問の数、`own` はその会話がスペックの担当か、`revision` は QA が最後に更新された時刻。

```lean
structure Panel where
  name       : String
  unanswered : Nat
  own        : Bool
  revision   : Nat
  deriving DecidableEq, Repr
```

#### `Row`

スペックの一覧の 1 行。`spec` はそのスペック、`changed` はスペックの書類が最後に更新された時刻(`Spec.updated` は QA だけの更新の時刻なので、別に持つ)。

```lean
structure Row where
  spec    : Spec
  changed : Nat
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `awaitingApproval` | 承認待ちか。要件が書かれていて未承認で、対処の済んでいない修正の依頼が無く、アーカイブ済みでない。 |
| `openQuestions` | 利用者の回答を待つ質問の番号。アーカイブ済みなら無い。 |
| `awaitingAnswer` | 回答待ちか。利用者の回答を待つ質問が 1 つ以上ある。 |
| `act` | 操作のあとのスペック。断るときは `none`。承認と修正の依頼は、承認待ちで、読んだ版が今の版と同じときだけ受ける。 |
| `qaBefore` | QA の一覧で `a` を `b` より前(か同じ所)に置いてよいか。回答待ちを先に、同じなら更新の新しい方を先に。 |
| `qaList` | QA の一覧。QA があってアーカイブ済みでないスペックを、`qaBefore` の順に並べる。 |
| `approvalCount` | 承認待ちの件数。承認待ちのスペックの数。 |
| `answerCount` | 回答待ちの件数。利用者の回答を待つ質問の数の、全部のスペックの合計。 |
| `waiting` | 利用者の操作を待っているか。承認待ちか回答待ちのとき。 |
| `listBefore` | スペックの一覧で `a` を `b` より前(か同じ所)に置いてよいか。利用者の操作を待つ方を先に、同じなら書類の更新の新しい方を先に。 |
| `specList` | スペックの一覧。渡された行の全部を、`listBefore` の順に並べる。 |
| `remember` | 今の承認待ちと回答待ちを記録する。 |
| `settle` | 利用者が画面で操作したあとの記録。済んだ承認待ちと回答待ちだけを外し、まだ通知していない物は足さない。 |
| `notifyApproval` | 承認待ちの通知を出すか。承認待ちで、まだ通知していないとき。 |
| `notifyAnswer` | 回答待ちの通知を出すか。まだ通知していない未回答の質問があるとき。 |
| `panelBefore` | QA のボタンが開く QA の候補で `a` を `b` より前(か同じ所)に置いてよいか。未回答の質問がある QA を先に、同じならその会話が担当する QA を先に、それも同じなら更新の新しい QA を先に。 |
| `panelOrder` | QA のボタンが開く QA の候補の並び。ボタンは先頭の QA を開く。 |

### 条件

#### `archived_waits_for_nothing`(証明済み)

**アーカイブ済みのスペックは、承認待ちにも回答待ちにもならない。**

`s.archived` が真なら、`awaitingApproval` も `awaitingAnswer` も偽。

```lean
theorem archived_waits_for_nothing (s : Spec) (h : s.archived = true) :
    awaitingApproval s = false ∧ awaitingAnswer s = false
```

#### `approve_only_what_was_read`(証明済み)

**承認を受けるのは、承認待ちで、利用者が読んだ版が今の要件の版と同じときだけ。受けたあとは承認済みで、承認待ちではない。**

`act s (.approve r)` が `t` なら、`s` は承認待ち、`r` は `s.rev`、`t` は承認済み。

```lean
theorem approve_only_what_was_read (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    awaitingApproval s = true ∧ r = s.rev ∧ t.approved = true ∧ awaitingApproval t = false
```

#### `approve_accepted`(証明済み)

**承認待ちのスペックは、今の版を読んだ利用者がいつでも承認できる。**

`s` が承認待ちなら、`act s (.approve s.rev)` は断られない。

```lean
theorem approve_accepted (s : Spec) (h : awaitingApproval s = true) :
    (act s (.approve s.rev)).isSome = true
```

#### `revised_waits_again`(証明済み)

**修正を頼むと承認待ちでなくなり、エージェントが直し終えると、再び承認待ちになる。**

修正の依頼のあとが `t`、直し終えたあとが `u` なら、`t` は承認待ちでなく、`u` は承認待ちで、版は直したあとの `r'`。

```lean
theorem revised_waits_again (s t u : Spec) (r r' : Nat)
    (h : act s (.revise r) = some t) (h' : act t (.resolve r') = some u) :
    awaitingApproval t = false ∧ awaitingApproval u = true ∧ u.rev = r'
```

#### `open_revision_blocks_approval`(証明済み)

**修正の依頼の対処が済むまで、承認は受けない。**

`s.openRevision` が真なら、どの版の承認も断る。

```lean
theorem open_revision_blocks_approval (s : Spec) (r : Nat) (h : s.openRevision = true) :
    act s (.approve r) = none
```

#### `unarchive_restores`(証明済み)

**アーカイブを取り消すと、アーカイブする前の状態にそのまま戻る。**

アーカイブ済みでない `s` をアーカイブして取り消すと、`s` と同じ。

```lean
theorem unarchive_restores (s : Spec) (h : s.archived = false) :
    (act s .archive).bind (fun t => act t .unarchive) = some s
```

#### `act_keeps_questions`(証明済み)

**どの操作も、未回答の質問とスペックの名前を変えない。**

`act s a` が `t` なら、`t` の `unanswered` と `name` は `s` と同じ。

```lean
theorem act_keeps_questions (s t : Spec) (a : Act) (h : act s a = some t) :
    t.unanswered = s.unanswered ∧ t.name = s.name
```

#### `qaList_members`(証明済み)

**QA の一覧に出るのは、QA があってアーカイブ済みでないスペックの全部で、ほかは出ない。**

`s` が一覧にあることと、`s` が元の並びにあって `hasQa` が真、`archived` が偽であることは同じ。

```lean
theorem qaList_members (specs : List Spec) (s : Spec) :
    s ∈ qaList specs ↔ s ∈ specs ∧ s.hasQa = true ∧ s.archived = false
```

#### `qaList_order`(証明済み)

**QA の一覧では、回答待ちのスペックが、そうでないスペックより必ず先に並び、同じ組の中では更新の新しい物が先に並ぶ。**

前にある `a` と後ろにある `b` は、`b` が回答待ちなら `a` も回答待ちで、回答待ちかどうかが同じなら `b.updated ≤ a.updated`。

```lean
theorem qaList_order (specs : List Spec) :
    (qaList specs).Pairwise (fun a b =>
      (awaitingAnswer b = true → awaitingAnswer a = true) ∧
      (awaitingAnswer a = awaitingAnswer b → b.updated ≤ a.updated))
```

#### `approvalCount_matches_list`(証明済み)

**承認待ちの件数は、スペックの一覧に出る承認待ちのスペックの数と同じ。**

一覧の行 `rows` のスペックから数えた件数は、並べたあとの一覧から承認待ちの行だけを残した長さと等しい。

```lean
theorem approvalCount_matches_list (rows : List Row) :
    approvalCount (rows.map Row.spec) = ((specList rows).filter (fun r => awaitingApproval r.spec)).length
```

#### `answerCount_matches_list`(証明済み)

**回答待ちの件数は、スペックの一覧に出る回答待ちのスペックの、未回答の質問の数の合計と同じ。**

一覧の行 `rows` のスペックから数えた件数は、並べたあとの一覧から回答待ちの行だけを残し、質問の数を足した物と等しい。

```lean
theorem answerCount_matches_list (rows : List Row) :
    answerCount (rows.map Row.spec) =
      (((specList rows).filter (fun r => awaitingAnswer r.spec)).map (fun r => (openQuestions r.spec).length)).sum
```

#### `count_zero_iff_none_waits`(証明済み)

**承認待ちの件数が 0 になるのは、承認待ちのスペックが 1 つも無いときだけ。回答待ちの件数も同じ。**

承認待ちの件数が 0 であることと、承認待ちのスペックが無いことは同じ。回答待ちも同じ。

```lean
theorem count_zero_iff_none_waits (specs : List Spec) :
    (approvalCount specs = 0 ↔ ∀ s ∈ specs, awaitingApproval s = false) ∧
    (answerCount specs = 0 ↔ ∀ s ∈ specs, awaitingAnswer s = false)
```

#### `approve_lowers_count`(証明済み)

**承認待ちのスペックを 1 つ承認すると、承認待ちの件数はちょうど 1 減り、回答待ちの件数は変わらない。**

並びの中の `s` を、承認を受けたあとの `t` に替えた前後の件数を比べる。

```lean
theorem approve_lowers_count (before after : List Spec) (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    approvalCount (before ++ s :: after) = approvalCount (before ++ t :: after) + 1 ∧
    answerCount (before ++ s :: after) = answerCount (before ++ t :: after)
```

#### `specList_keeps_rows`(証明済み)

**スペックの一覧の並べ替えで、スペックが消えたり、2 回出たり、増えたりしない。**

並べたあとの行は、渡された行の順番だけを変えた物。

```lean
theorem specList_keeps_rows (rows : List Row) :
    (specList rows).Perm rows
```

#### `specList_order`(証明済み)

**スペックの一覧では、承認待ちか回答待ちのスペックが、どちらでもないスペックより必ず先に並び、同じ組の中では更新の新しい物が先に並ぶ。**

前にある `a` と後ろにある `b` は、`b` が承認待ちか回答待ちなら `a` もそうで、そうかどうかが同じなら `b.changed ≤ a.changed`。

```lean
theorem specList_order (rows : List Row) :
    (specList rows).Pairwise (fun a b =>
      (waiting b.spec = true → waiting a.spec = true) ∧
      (waiting a.spec = waiting b.spec → b.changed ≤ a.changed))
```

#### `no_repeated_notice`(証明済み)

**同じ承認待ちや回答待ちを 2 回通知しない。**

`s` の承認待ちと回答待ちを記録したあと、`s` が変わらなければ、どちらの通知も出さない。

```lean
theorem no_repeated_notice (s : Spec) :
    notifyApproval (remember s) s = false ∧ notifyAnswer (remember s) s = false
```

#### `new_wait_is_notified`(証明済み)

**承認待ちでなかったスペックが承認待ちになるか、回答待ちでなかったスペックが回答待ちになれば、必ず通知する。**

記録した時点の `s` が承認待ちでなく、今の `t` が承認待ちなら承認待ちの通知を、`s` が回答待ちでなく `t` が回答待ちなら回答待ちの通知を出す。

```lean
theorem new_wait_is_notified (s t : Spec) :
    (awaitingApproval s = false → awaitingApproval t = true → notifyApproval (remember s) t = true) ∧
    (awaitingAnswer s = false → awaitingAnswer t = true → notifyAnswer (remember s) t = true)
```

#### `notice_only_when_waiting`(証明済み)

**通知を出すのは、承認待ち・回答待ちのスペックだけ(アーカイブ済みのスペックの通知は出ない)。**

承認待ちの通知を出すなら `s` は承認待ち、回答待ちの通知を出すなら `s` は回答待ち。

```lean
theorem notice_only_when_waiting (seen : Seen) (s : Spec) :
    (notifyApproval seen s = true → awaitingApproval s = true) ∧
    (notifyAnswer seen s = true → awaitingAnswer s = true)
```

#### `settle_keeps_new_notices`(証明済み)

**利用者が画面で操作しても、まだ通知していない承認待ちや回答待ちの通知は失われず、通知済みの物をもう一度通知することもない。**

記録を `settle` で直す前と後で、`s` についてどちらの通知を出すかは同じ。

```lean
theorem settle_keeps_new_notices (seen : Seen) (s : Spec) :
    notifyApproval (settle seen s) s = notifyApproval seen s ∧
    notifyAnswer (settle seen s) s = notifyAnswer seen s
```

#### `panel_opens_unanswered`(証明済み)

**未回答の質問のある QA が候補に 1 つでもあれば、QA のボタンは未回答の質問のある QA を開く。**

候補 `ps` に未回答のある `p` があれば、並びの先頭 `q` があり、`q` にも未回答があり、`q` は候補の 1 つ。

```lean
theorem panel_opens_unanswered (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q ∈ ps
```

#### `panel_prefers_own`(証明済み)

**その会話が担当のスペックに未回答の質問があれば、QA のボタンは、その会話が担当の QA を開く。**

候補 `ps` に、担当で未回答のある `p` があれば、並びの先頭 `q` は担当で、未回答がある。

```lean
theorem panel_prefers_own (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered)
    (ho : p.own = true) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q.own = true
```

### 証明できなかった条件

ありません。

### 仮定

- 要件の本文の版は、番号として扱う。実装は本文から作った短い文字列を使い、違う本文が同じ版になることは考えない。
- 質問の番号は、1 つのスペックの中で重ならない。
- ファイルの読み書き、同時の書き込み、読めないファイルの扱いはモデルの外。実装は、読めない修正の依頼を「対処の済んでいない依頼」として、`spec.json` が読めないスペックを「要件が書かれていない」として渡す。
- 複数のスペックに分けて、もう扱わなくなったスペックは、モデルに渡す前に外す。
- どの写し(会話の作業用フォルダか、プロジェクトの元のフォルダか)のスペックを見るか、だれに知らせるか、いつ通知を確かめるかは扱わない。
- 件数とスペックの一覧に渡すスペックは、同じ 1 つの並びである。どのプロジェクトのどのスペックを渡すかは扱わない。
- 本体へ件数を渡す方法と、取り直す間隔は扱わない。
- 同じ時刻に更新されたスペックどうしは、渡された並びの順のまま残る(実装は名前の順に渡す)。

<!-- lean-formulas:end -->

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `sidebar_counts` | 「本体との取り決め」と、SidebarCounts の Service Interface | New | `passes on ScreenService.counts` | `ScreenService.counts` | 1.1, 1.4, 1.5, 1.6 |
| `ScreenService.counts` | ScreenService の Service Interface。画面の中身を持つ共有の部品の、外から呼び出される関数 | New | `{"specs": 999999, "qa": 999999}` | — | 1.2, 1.3, 1.4, 1.5 |
| `ScreenService.spec_rows` | ScreenService の Service Interface。スペックの一覧の API が、そのまま呼ぶ | Existing | — | — | 1.4, 1.5, 2.1, 2.2, 2.3, 2.4, 2.5, 2.8, 2.9, 2.10, 2.11, 3.2 |
| `SpecsPage` | スペックの一覧の画面の部品 | Existing | — | — | 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10 |
| `plugin_host.load` | 本体が、プラグインを取り込む関数。`.host/` にある本体の物を、そのまま使う | Existing | — | — | 3.1 |

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| HTTP の通信(画面の `fetch` と、本体のサーバー) | `e2e/sidebar-counts.boundary.cjs`。本物のサーバーとブラウザで、件数の表示と更新を確かめる。web のスペックが済んだあとに作る。このテストは、HTTP だけを本物にし、時計は次の行の偽物を使う | `SpecsPage` のテストの、決まった応答を返す `fetch` | 1.1, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10 |
| プロセスの起動(`yaml_packages` が起動する `uv`) | 今ある `test_kiro_boundary_yaml_packages.py`。足さない | 失敗を返す `subprocess.Popen`。YAML のパッケージの無い環境は、今のテストの補助(`yaml_environment`)で作る | 1.1 |
| 時計(本体の `app.clock` と、画面のタイマー) | なし。間隔そのものは、web のスペックのテストが確かめる | `e2e/sidebar-counts.boundary.cjs` の中で、サーバーの `app.clock` と、ブラウザのタイマーを、テストの指示で進む物に替える | 1.6 |

ファイルは、今のテストと同じインメモリの実装と一時フォルダを使う。このスペックで足すコードは、ファイルを書かず、コマンドも起動しない。YAML のパッケージのインストールは今あるコードで、今のテストが確かめている。そのため、実際のファイルへの書き込みを確かめるテストは足さない。

### Items

**`sidebar_counts`**
- 承認待ちのスペック 2 つと、未回答の質問 3 つを持つプロジェクトで、`{"specs": 2, "qa": 3}` を返す(1.1)
- 承認待ちも回答待ちも無いプロジェクトでも、`specs` と `qa` の両方を `0` で返す(1.1)
- 会話の作業用フォルダで進んでいるスペックは、そのフォルダの状態で数え、プロジェクトの元のフォルダにある同じ名前のスペックを、重ねて数えない(1.4、1.5)
- 呼んだあとで承認し、回答を保存すると、次の呼び出しで両方の件数が減る。画面を通さずに `spec.json` を直に書き換えたときも、次の呼び出しで変わる。未回答の質問の数は、ファイルの更新時刻と大きさが同じ間は読み直さないので、テストは更新時刻を指定して書き、時刻が進むのを待たない(1.6)
- 無いプロジェクトの名前では `None` を返す(1.1)
- プロジェクトはあるのに数えられないときは、`None` でも `0` でもなく、例外が呼び出し元に伝わる。YAML のパッケージを用意できない環境を作って確かめる。プロジェクトには質問を 1 つ置く。無いと YAML を読まず、例外が出ないためである(1.1)

**`ScreenService.counts`**
- 1 つのスペックに未回答の質問が 3 つあれば 3 と数え、回答済みと取り下げの質問は数えない(1.3)
- アーカイブ済み、修正の依頼の対処待ち、要件が未作成のスペックは、承認待ちに数えない(1.2)
- 件数が、同じプロジェクトの `spec_rows` の承認待ち・回答待ちの状態から数えた値と等しい(1.4、1.5)

**`ScreenService.spec_rows`**
- 更新の古い承認待ちのスペックと、更新の古い回答待ちのスペックが、更新の新しい、どちらでもないスペックより上に来る。`host.json` を変える前の、仕組みの無い本体でも確かめる(2.4、3.2)
- 承認待ちか回答待ちのスペックどうし、どちらでもないスペックどうしは、更新の新しい順に並ぶ。同じ時刻なら名前の順になる(2.5)
- 並べ替えても、行の数と中身は変わらない。`spec.json` や `tasks.md` が無いスペックも残る。段階、承認の有無、タスクの数を確かめる今のテストが、そのまま通る(2.1、2.2、2.3、2.8、2.9、2.10、2.11)

**`SpecsPage`**
- サーバーから受け取った順に行を出し、アーカイブ済みを除く。承認待ちか回答待ちのスペックが先にある応答で、その順のまま出る(2.1、2.4、2.5)
- 項目の表示、書類への移動、スペックが 1 つも無いときの表示、「不明」の表示を確かめる今のテストが、そのまま通る(2.2、2.3、2.6、2.7、2.8、2.9、2.10)

**`plugin_host.load`**
- 件数を受け取る仕組みの無い本体(今の `host.json` のコミット)で確かめる。このテストは、`host.json` を変える前に書いて通す。組み合わせの確認で `host.json` を変えたあとは、仕組みのある本体での確認になるためである。kiro がエラーにならずに取り込まれ、サイドバーの項目の数、画面の数、API の数が、どれも今と変わらない。`plugin.json` の宣言が変わらないので、画面での操作を確かめる既存のテストも、そのまま通る(3.1)

**差分テスト**(モデル `SpecAttention` の、足した操作)
- `counts`: 作ったスペックをフォルダに書き、`ScreenService.counts` の結果を、モデルの件数と比べる。両方 0、片方だけ 0、両方 1 以上、アーカイブ済みを含む並びの場合を、すべて試すこと(1.2、1.3、1.4、1.5)
- `spec_list`: 作ったスペックを、更新の時刻を決めてフォルダに書き、`ScreenService.spec_rows` が返した行の並びを、スペックの名前で照らし合わせて、モデルの並びと比べる。更新の時刻が同じスペックがある並び、「承認待ちか回答待ちのスペック」と「どちらでもないスペック」が混ざる並び、「承認待ちだけのスペック」と「回答待ちだけのスペック」が混ざる並びの 3 つの場合を、すべて試すこと(2.1、2.4、2.5)
- もとからある操作の差分テストは、変えずに通す(2.3)
- どちらも、今の差分テストの補助を使い、待ち時間の上限も、時間を比べる確認も足さない

証明できなかった条件は無いので、代わりのテストは無い。

**組み合わせの確認**(web のスペックが済み、`host.json` をそのコミットに変えたあと)
- 本物の本体で、サイドバーの「スペック」と「QA」、スマホの幅の左上のボタン、プロジェクトの一覧のカードに、件数が出る。「スペック」の件数は一覧の「承認待ち」の数と、「QA」の件数は用意した未回答の質問の合計と一致する(1.1、1.4、1.5、2.4)
- 画面を読み込み直さずに、承認と回答のあとで件数が減り、0 件になると消える(1.6)
- kiro が無効のプロジェクトでは、件数が出ない(1.1)

3 つとも `e2e/sidebar-counts.boundary.cjs` の中で確かめる。テストは本体の画面を操作し、`sidebar_counts` は本体が呼ぶ。

件数の更新は、実時間を待たずに、次の順で確かめる。
1. サーバーを起動する前に、サーバーと同じ `CLAUDE_CONFIG_DIR` に、YAML のパッケージを用意し、終わるのを待つ。`yaml_packages.ensure` に、上限を長くした `run` を渡す。初めの計算の中でインストールすると、15 秒の実時間の上限で失敗し、サーバーの時計が止まっているので、計算し直されないためである。
2. サーバーは、テスト用の短い Python で起動する。その中で `app.clock` の `CLOCK` を、テストの指示で進む時計に替え、時計を進める指示を受けるテスト用の URL を足す。指示は、サーバーのイベントループの中で処理する。イベントループは、本体のテスト用の時計が使える `asyncio` の物を指定する(`uvloop` では動かない)。
3. ブラウザは、このテストの中で開く。画面を読み込む前に、Playwright の `page.clock` の `install` と `pauseAt` を続けて呼び、時計を止めておく。`install` だけでは、時計が普通に進み続ける。読み込んだあと、サイドバーに「スペック」が出るまで、時計を進めずに待つ。本体は、プラグインの画面のコードの読み込みを 10 秒のタイマーで打ち切るので、読み込みの途中で時計を進めると、kiro の画面が取り込まれないためである。今ある `harness.cjs` の `openMobile` は読み込みまで行うので使わない。時計を止めている間は、`waitFrames` も使わない。
4. ブラウザの時計を `runFor` で 1 秒ずつ進めて、初めの件数が出るまで繰り返す。サーバーの時計は進めない。画面を開き直したときは、「スペック」が出るのを待ってから、この手順を行う。
5. 承認か回答をする。ブラウザの時計を少しずつ進めて、保存が済んだ表示が出るまで繰り返す。回答の保存は画面のタイマーを経て行われるので、時計を進めないと始まらない。サーバーの時計は止まっていて、値が古くならないので、この間、計算は動かない。
6. 保存が済んだあとに、サーバーの時計を、値が古くなる所まで 1 回だけ進める。サイドバーを見るときは 5 秒、プロジェクトの一覧を見るときは 30 秒である。保存より先に進めると、古い件数が新しい値として残り、テストが落ちる。件数を渡すプロジェクトは 1 つにする。2 つ以上あると、ほかの計算が動いている間に時計が進み、失敗と見なされることがあるためである。
7. ブラウザの時計を 1 秒ずつ進めて、新しい件数が出るまで繰り返す。

手順 4、5、7 の繰り返しに、sleep は挟まない。「5 秒進めて、応答を 1 回待つ」という形にはしない。画面が次のタイマーを設定する前に時計が進むと、問い合わせが来ず、テストが落ちるためである。kiro が無効のプロジェクトで件数が出ないことは、有効なプロジェクトの件数が、同じ一覧の画面に出て、そのあとの件数の問い合わせの応答を 3 回受け取ってから確かめる。件数が届く前に見ると、壊れていても合格するためである。

応答や表示を待つ上限は、コードが正しければ、負荷が高くても超えない長さ(60 秒以上)にする。上限は、壊れたときにテストを止めるためだけに使う。

## Performance & Scalability

- スペックが 103 件(うちアーカイブ済み 95 件)のリポジトリで、1 回の計算は 0.46〜0.47 秒、起動の直後の 1 回目は 1.34 秒だった(`research.md`)。
- 取り決めの間隔(5 秒に 1 回、同時に 1 つ)なら、同じ大きさのプロジェクト 1 つで、CPU 1 コアの 1 割ほどを使う。
- プロジェクトの一覧は、同じ大きさのプロジェクトが 10 個あると、全部を数えるのに 5 秒ほどかかる。30 秒より短い間隔では数え直さないので、使う CPU は 1 コアの 15% ほどになる。
- 実装のあとに、同じ測り方で `sidebar_counts` を測り直し、完了の報告に書く。時間を比べるテストは書かない。
- 重さが問題になったら、一覧と件数の両方が使う読み出しを速くする。アーカイブ済みのスペックの、変わらないファイルを読み直さないことが候補になる。
