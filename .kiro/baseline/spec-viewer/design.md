# スペックの画面

> `plugins/kiro/` と `lean/` はこのリポジトリの場所である。「本体」のファイル(`app/frontend/…`、`push.py` など)は、web(agent-web-developer)のリポジトリにある。

<!-- 正の設計書(プラグインの rules/baseline.md)。この機能の今の設計だけを書く。反映のたびに、
     そのスペックが変えた所だけを直す。1 行目は `# <機能の題>` のまま(画面と kiro-baseline check が題として読む)。 -->

## 概要

Web チャットで、プロジェクトのスペック(`.kiro/specs/<名前>/`)と steering と正の書類(`.kiro/baseline/<機能>/`)を読み、QA の記録に答える画面群。スペック一覧で進み具合と作業中のスペックを見渡し、スペックの書類の画面で書類を全文で読み、QA の記録には選択肢と「その他」の行で回答を保存して、そのスペックを進めている会話へ送る。画面から書き込めるのは、QA の記録の回答、要件の承認、要件の修正の依頼、スペックのアーカイブとその取り消しだけ。サイドメニューの項目は「ドキュメント」(正の書類)・「スペック」・「QA」の 3 つ。

承認待ちと回答待ちは、スペックのフォルダのファイルから毎回求め(Lean の `SpecAttention`)、一覧の表示、QA の並び、端末への通知に同じ判定を使う。

会話の画面には、その会話が関わるスペックへのリンクと、QA に答える画面へ移る QA のボタンを出す。スペックの書類の画面と QA に答える画面からは「会話に戻る」で、そのスペックを進めている会話へ移る。スペックと会話の対応は、進めている会話の記録(`spec_holders`)1 つから決め、会話の記録(トランスクリプト)は読まない。

画面と API は kiro のプラグイン(`plugins/kiro/`)にある。Web チャットに kiro をインストールすると使え、プラグインが有効なプロジェクトにだけ出る。

## 境界

### 受け持つ物
- 承認待ち・回答待ちの判定、QA の一覧の並び、通知を出すかどうか、会話の QA のボタンが開く QA の決まり(Lean の `SpecAttention`)。
- 画面からの、要件の承認、修正の依頼、アーカイブとその取り消しの書き込み。修正の依頼の記録の形(`.kiro/specs/<名前>/revisions/RR-<番号>.yaml`)と、その読み方(プラグインの `rules/revision-requests.md`)。
- スペックをまたいだ QA の一覧と、スペックごとの回答の画面。
- 待ちになったときの端末への通知。
- どの会話がどのスペックを進めているかの記録と、記録する・引き継ぐ決まり(Lean の `SpecHolders`)。
- 画面と口を会話の仕組みから切り離す 2 つの型(`ScreenHost` と `SpecScreensHost`)。
- スペック一覧(進み具合、待ちの表示、「進行中」と「アーカイブ済み」の切り替え、作業中の行、分割の印のあるスペックを外すこと)と、プロジェクトの画面のスペックの件数と steering の一覧。
- スペックの書類の画面(書類の切り替え、Markdown と Mermaid の表示、進み具合、「会話に戻る」、反映した先の正の書類へのリンク)と、steering の画面。
- 正の書類の一覧と画面(画面での呼び名は「ドキュメント」。読むだけ。変えたスペックへのリンク)。
- QA の画面: サイドメニューの「QA」から開く画面と、スペックの画面の「QA」。一覧・開閉・回答欄・回答の保存・「回答を送信」。
- 会話の画面のスペックへのリンクと QA のボタンを出す対象とそのリンク先、会話の要約の「QA 未回答」「スペック」の数。
- 上の画面のための API(`/api/plugins/kiro/...`)と、読んでよいファイルの範囲。
- `?agent=` で、会話のワークツリーの写しを読むこと(画面の側の扱い)。

### 受け持たない物
- 前の版の仕事の記録にあるスペックの担当を読んで渡すこと(機能 work-records)。この機能は、渡された担当を、進めている会話の記録に合わせる。
- 会話を起動する操作と、起動にスペックの名前を付けたことの知らせ(子の会話の機能)。この機能は、知らせを受けて記録する。
- スペックの作り方・分け方、分割の印を書くこと、判断の質問を QA の記録に書く決まり(機能 spec-workflow)。この機能は、分割の印を読んで一覧から外すだけ。
- QA の記録の形(質問のファイル・面談のファイル・一覧のファイル)、検査と自動検査、検査のコマンド。この機能は、決まった形の記録を読み、回答の欄だけを書く。
- 正の書類の置き場と形、反映の手順(`kiro-baseline`)。`spec.json` の `archived_at` の形と `kiro-baseline archive` もそちらで決め、この機能は同じ欄を読み書きする。
- 続きの合図の形(`続き: <スペックの名前>`)と統括の印(kiro-orchestration が決めた物を使う)。
- Web Push の送り方と端末の登録(本体の `push.py`)。
- 書いた記録のコミット。画面は git の操作をしない。
- ワークツリーの作り方と片づけ方、会話の一覧と会話の画面そのもの、プラグインの差し込みの口と有効・無効の仕組み。

## 構成

置き場は `plugins/kiro/` の下。

| 置き場 | 役割 |
|---|---|
| `plugin.json` | サイドバーの「ドキュメント」(`baseline`)・「スペック」・「QA」、ページ(`specs`・`specs/:spec`・`specs/:spec/:doc`・`qa`・`qa/:spec`・`steering/:name`・`baseline`・`baseline/:feature`・`baseline/:feature/:doc`)、差し込み(`project.sections` の要約、`chat.panel` の QA) |
| `backend/kiro_spec/attention.py` | 待ちの判定、承認と修正の依頼を受けるか、QA の並び、通知、会話の QA のボタンの候補の並びを決める純粋な規則(Lean の `SpecAttention`) |
| `backend/kiro_spec/screens.py` | 画面の口の中身(`ScreenService`)、つなぎの型(`ScreenHost`)、フォルダ 1 つだけで動く実装(`FolderHost`) |
| `backend/kiro_spec/screen_routes.py` | `ScreenService` を HTTP の口にする薄い層(スペック・書類・steering・正の書類・QA)。誤りから HTTP の状態への読み替え。本体(`app`)を読み込まない |
| `backend/kiro_spec/revisions.py`・`spec_writes.py` | 修正の依頼の読み書き、`spec.json` への承認とアーカイブの書き込み |
| `backend/routes.py` | `screen_routes` の組み込みと、会話の QA・進めている会話の口 |
| `backend/web_host.py` | `ScreenHost` の Web チャットでの実装(使うスペックの場所、進めている会話) |
| `backend/spec_holders.py` | スペックを進めている会話の記録と、通知の覚えの保存。進めている会話の引き当て(`owner_of`)、使うスペックの場所(`used`)、一覧の行(`project_rows`)、会話の画面に出すスペック(`shown_for`)、QA の記録を読むフォルダと、そこで動く会話の id(`qa_place`)を決めること |
| `backend/store_view.py` | 本体の保存データの、読むだけの写し。ファイルが変わるまで使い回す |
| `backend/notices.py` | 待ちになったことを確かめて端末に通知する(`SpecNotices`) |
| `backend/conversation.py` | 会話の要約(`qa`・`qas`・`specs`・`unanswered`・`orchestrating`・`worktree_agent`) |
| `backend/kiro_spec/holders.py` | 進めている会話を決める・記録する・引き継ぐ規則(`leader`・`take`・`led_by`・`adopt`)と、一覧の行(`list_rows`)を決める純粋な規則(Lean の `SpecHolders`) |
| `backend/kiro_spec/specs.py` | 読んでよいファイルの形、一覧・詳細・進み具合・書類の本文、分割の印、アーカイブ済みか、要件の版 |
| `backend/kiro_spec/baseline_docs.py` | 正の書類の一覧と本文 |
| `backend/kiro_spec/qa.py`・`qa_store.py` | QA の記録を画面向けに組み立てること、回答の保存(Lean の `QaAnswer`)、版を確かめる書き込み |
| `frontend/pages/` | `specs`・`spec`・`qa`(一覧とスペックごとの回答)・`steering`・`baseline`・`baseline-feature` の画面 |
| `frontend/components/` | 書類の表示(`doc-view`)、進み具合、「会話に戻る」(`spec-back-button`)、スペックへのリンク、写しの知らせ、見つからない表示、承認と修正の依頼の帯(`approval-bar`)、アーカイブ(`archive-button`)、待ちの印(`wait-badges`)、知らせの行(`notice-line`)、QA の部品(`qa-answers`・`qa-list`・`qa-question`・`qa-other-row`・`qa-marks`・`spec-qa`) |
| `frontend/lib/` | アドレス(`specs`)、会話とのつなぎの型と既定(`host`)、進めている会話(`target`)、書き込みとそのあとの知らせ(`spec-action`・`notify`)、QA の状態と保存(`qa`・`qa-answers`)、開閉(`qa-open`)、404 の扱い(`not-found`) |
| `frontend/host/` | つなぎの Web チャットでの実装(`web-chat`) |
| `frontend/slots/` | 会話の画面の QA のボタンとスペックへのリンク(`qa-button`)、畳んだ行のまとめの文(`qa-summary`)、会話の要約の取り直し(`conversation`)、プロジェクトの画面の要約(`project-summary`) |

会話の入力欄の書きかけは、本体の `app/frontend/src/lib/composer-drafts.ts` が持つ。

API(頭に `/api/plugins/kiro` が付く):

| 口 | 中身 |
|---|---|
| `GET /projects/{p}/specs` | 一覧の行(`waits` と `archived_at` を含む。アーカイブ済みも返し、画面が分ける)。`?agent=` ならそのワークツリーだけを読む(作業中の欄は空) |
| `GET /projects/{p}/specs/{spec}`、`…/documents/{name}` | スペックの詳細(`waits`・`archived_at`・`requirements_rev`・`revision`・`work` を含む)と書類の本文 |
| `PUT /projects/{p}/specs/{spec}/approval` | 要件の承認(読んだ版 `requirements_rev` を添える) |
| `POST /projects/{p}/specs/{spec}/revisions` | 要件の修正の依頼(読んだ版と文) |
| `PUT /projects/{p}/specs/{spec}/archive` | アーカイブと取り消し |
| `GET /projects/{p}/specs/{spec}/owner` | 進めている会話(無ければ `null`、終了していれば `ended`、統括の印があれば `orchestrating`) |
| `GET /projects/{p}/qa` | QA のあるスペックの一覧(未回答のある物が先) |
| `GET /projects/{p}/specs/{spec}/qa`、`PUT …/qa/answers/{Q-n}` | スペックの画面の QA の読み書き |
| `GET /sessions/{id}/summary` | 会話の QA(候補ごとに、開く写しの会話の id `agent` を含む)・スペック・未回答の数 |
| `GET /sessions/{id}/qa`、`PUT /sessions/{id}/qa/answers/{Q-n}` | 会話ごとの QA の記録の読み書き(使う画面は無い) |
| `GET /projects/{p}/steering`、`…/steering/{name}` | steering(`?agent=` は受けない) |
| `GET /projects/{p}/baseline`、`…/baseline/{f}`、`…/baseline/{f}/documents/{name}` | 正の書類 |

## 決めたこと

### 読んでよいファイルは形で決め、外れたらどれも同じ 404
_From: baseline-source-sync_
- **決めたこと**: 内容を返すのは、決まった形のパス(スペックのフォルダ直下の Markdown と `spec.json`、QA の記録、steering の直下の Markdown、正の書類)だけ。`spec.json` は画面に出す値だけを返し、本文は返さない。対処の済んでいない要件の修正の依頼は、この形には入れず、`kiro_spec/revisions.py` が読んでスペックの詳細の `revision` で返す。形 → 解決 → 作業フォルダの内側か → 解決した先も同じ形か → 通常のファイルか、の順に確かめ、外れたらファイルが無いときと同じ 404 を返す。
- **理由**: 利用者認証の無い Web チャットから、作業フォルダの外や秘密の入ったファイルを読ませず、ファイルの有無も探らせないため。

### 正の書類も読んでよい範囲に入れる
_From: baseline-source-sync_
- **決めたこと**: 読んでよい形に、正の書類の置き場の正の要件・正の設計書を足す。`baseline.json` は本文を返さず、画面が要る欄(`changes` の各項目の `revision`・`spec`・`seeded_from`)だけをサーバーが読む。
- **理由**: 正の書類の画面のために読める範囲を広げつつ、記録のファイルそのものは返さないため。

### 開いた時点のファイルを読み、書き換える操作は決まった物だけにする
_From: baseline-source-sync_
- **決めたこと**: 要求のたびにファイルの今の内容を返す(`Cache-Control: no-store`。読む口のうち、会話ごとの QA の口だけは、この指定を付けない)。開いている画面は、QA の記録を除いて、自動では差し替えない。書き換える操作は、要件の承認、修正の依頼、アーカイブとその取り消し、QA への回答だけを置く。
- **理由**: 開き直せば、その時点の書きかけも含めたファイルが見えるため。

### 進み具合はサーバーが解釈する
_From: web-spec-viewer_
- **決めたこと**: 段階と承認 3 つは `spec.json` から取り、読めなければ「不明」。タスクの数は `tasks.md` のチェックボックスの行を数え(コードの囲みの中は数えない)、無い・数えられない・数えたの 3 つで返す。一覧は更新の新しい順、同じ日時は名前の順。
- **理由**: 画面が `spec.json` や `tasks.md` を自分で読まないようにするため。

### 小さな変更は、設計とタスクを「書かない」と出す
_From: small-change-flow_
- **決めたこと**: `change_size` が `small` のスペックは、承認は要件だけを出し、タスクの数の代わりに、設計とタスクを書かない規模であることを出す。設計とタスクの承認の項目は false のまま持ち、画面が `change_size` で出し分ける。
- **理由**: 書かない書類が未承認に見えないようにするため。

### 書類の並びと、書類と steering の共通の表示
_From: web-spec-viewer_
- **決めたこと**: 書類は brief → requirements → design → tasks → research → QA の記録 → QA の一覧のファイル → 残りを名前の順に並べる。書類と steering は同じ部品(`DocView`)で描き、切り替えはアドレスを変えるだけにする。
- **理由**: 決めた順で読め、違いが置き場と一覧だけの 2 つの画面を 1 つの部品で済ませるため。

### QA の記録はスペックの画面の 1 つの書類として出す
_From: qa-structured-store_
- **決めたこと**: 書類の一覧に QA の記録を 1 つの項目(`qa`)として出し、選ぶと本文の代わりに QA の画面を出す。一覧のファイル(`qa/index.yaml`)は読むだけの書類として出す。
- **理由**: 複数のファイルからなる記録を、スペックの画面から 1 か所で読み、答えられるようにするため。

### 画面と API は kiro のプラグインに置き、URL は前のまま
_From: kiro-plugin, qa-panel-removal_
- **決めたこと**: 画面の URL は `/projects/<p>/specs…` のまま、API は `/api/plugins/kiro` の下に置く。パンくずは「スペック / 名前」「QA / 名前」「ドキュメント / 機能」「steering / 名前」。会話の画面には `chat.panel` の差し込み(id `qa`)で、入力欄の上の行に、スペックへのリンクと QA のボタン(未回答があればその数を付ける)を並べる。
- **理由**: 本体が kiro を知らない形にし、有効なプロジェクトでは前と同じ所で使えるようにするため。

### 会話の横に QA のパネルを出さず、ボタンで QA に答える画面へ移る
_From: qa-panel-removal_
- **決めたこと**: kiro は `chat.panel` の差し込みで、入力欄の上の行のボタンとまとめの文だけを出し、`Panel` を渡さない。本体は、`Panel` を渡さないプラグインのパネルを、画面の幅によらず開かない。本体のパネルの仕組みは、ほかのプラグインのために残す。
- **理由**: 答えるときには見ない会話に、画面の場所を取られないようにするため。行にボタンやまとめの文を出す仕組みは、パネルをなくしても要る。

### QA のボタンは、進めている会話の作業フォルダにある QA の記録を直接開く
_From: baseline-source-sync_
- **決めたこと**: 会話の要約の QA の候補に `agent` を持たせる。値は、スペックを進めている会話がワークツリーで動いていればその会話の id(終了していても、ワークツリーが残っていれば返す)、プロジェクトのフォルダで動いていれば `null`。ボタンは候補の先頭の `/projects/<p>/qa/<スペック>` へのリンクで、`agent` があれば `?agent=` を付ける。
- **理由**: 進めている会話でない会話にもボタンが出る。今見ている会話の id を付けると、進めている会話の作業フォルダと違う場所が開き、すぐには答えられない。

### 入力欄の書きかけは、会話ごとにブラウザのメモリに持つ
_From: qa-panel-removal, composer-draft-fixes_
- **決めたこと**: 書きかけの文と画像を、会話の id ごとに `lib/composer-drafts.ts` に持ち、会話の画面を開くときに入力欄の初期値にする。空の書きかけも、消さずに空として覚える。どの操作で離れたかは区別せず、ページをリロードすると消える。未読から戻した文と送れなかった文の入れ方は、機能 `composer-draft` が決める。
- **理由**: QA の画面へはリロードせずに移るので、メモリで足りる。画像はブラウザの保存領域の上限に当たりやすい。

### 「会話に戻る」はスペックの書類の画面と QA に答える画面の見出しの行に置く
_From: baseline-source-sync_
- **決めたこと**: 「会話に戻る」を、スペックの書類の画面と、スペックごとの QA に答える画面の見出しの行に置く(上の帯には置かない)。アドレスにプロジェクトとスペックがあるときだけ描く。
- **理由**: 上の帯は本体の部品で、プラグインが差し込む口が無い。画面の中に置けば同じ働きをする。

### 「会話に戻る」は本文を待たせず、移れないときも押せない形で出す
_From: spec-back-to-chat_
- **決めたこと**: ボタンは描いたあとに移り先を取りに行き、調べ中・移れる・移る先が無い・取れなかった、の 4 つの状態を持つ。移れないときはリンクでなく押せないボタンにして理由を出す。書類を切り替えても取り直さず、別のスペックに移ったら前の要求を捨てる。名前は 1 行に省き、省かない名前を支援技術に渡す。
- **理由**: 書類の表示を待たせず、失敗を画面のほかの部分へ広げないため。

### 「会話に戻る」と、承認や回答を知らせる先は、進めている会話を返す口 1 つから決める
_From: baseline-source-sync_
- **決めたこと**: `GET …/specs/{spec}/owner` が、そのスペックを進めている会話を返す。「会話に戻る」はその会話を開く(終了していても開く)。スペックの画面と QA の画面の「回答を送信」はその会話に送り、会話が無い・終了しているときは、押せない・回答は保存される・送れないことを出す。書いた会話の一覧は持たない。
- **理由**: 会話の記録(トランスクリプト)を読まずに、進めている会話の記録だけで決めるため。終了した会話は送信を断るので、送り先にしない。

### 会話の画面のスペックは、進めている会話・同じ仕事・下の会話で決め、QA のボタンは未回答のある QA を開く
_From: baseline-source-sync_
- **決めたこと**: 会話の要約(`GET /sessions/{id}/summary`)の `specs` は、その会話、同じ仕事の会話、下にネストした会話のどれかが進めているスペック(記録した順)。`qas` は、その中で、進めている会話の作業フォルダに QA の記録があり、アーカイブ済みでないスペックを、未回答のある物、更新の新しい物の順に並べた候補(並べる規則は Lean の `SpecAttention`。規則にある「その会話が進めている物か」は、どの候補でも真を渡す)。`qa` と `unanswered` は候補の先頭の物。`revision` は QA の記録のファイルの更新時刻の最大。QA のボタンは候補の先頭を対象にする。
- **理由**: 会話の記録を読まずに決め、別のスペックの QA を開かないため。

### 会話の要約は会話ごとに 1 つの取り直しを共有する
_From: kiro-plugin_
- **決めたこと**: 畳んだ行の要約は「QA 未回答 n」(0 なら「QA」)と「スペック n」。会話を開いたときはすぐ読み、`revision` が変わったら 400 ms 待って取り直す。取り直しは会話ごとに 1 つを共有する。画面は、スペックへのリンクを実在するスペックに絞り、ワークツリーが残っている終了していない会話では `?agent=` 付きで開く。
- **理由**: 本体は要約の中身を渡さず `revision` だけを渡すので、プラグインが自分で取り直すため。

### 一覧の行は、分割の印と、進めている会話の写しで決める
_From: baseline-source-sync_
- **決めたこと**: `holders.list_rows(main, tree, holders, chats, titles)` が一覧の行を決める(Lean の `rows`)。分割の印(`.kiro/specs/<名前>/split.json`)があるスペックは、本体と、進めている会話の写しのどちらにあっても外す。進めている会話が終了していないスペックは、その会話のワークツリーから読んで作業中の行にし(ワークツリーが無い・読めなければ本体から読む)、同じ名前の本体の行は出さない。本体でアーカイブ済みのスペックは、写しが残っていても本体の行にする。作業中の行の `work` は `{session, title, worktree}`(会話の id、会話の題、ワークツリーから読んだか)。git は呼ばない。
- **理由**: 作業中を書き換えの有無でなく、進めている会話で決め、ワークツリーの数に比例して git を呼ばないため。印が壊れていても外す方が安全なので、中身は読まない。

### 作業中の行は印と会話の題を出し、写しのときだけ `?agent=` で開く
_From: baseline-source-sync_
- **決めたこと**: 作業中の行に「作業中 · {会話の題}」の印を付ける。行のリンクは `work.worktree` が真のときだけ `?agent=` を付ける。プロジェクトの画面の「スペック N 件」は、アーカイブ済みを除いた一覧の行の数を数える。
- **理由**: 承認や回答を待つ写しにたどり着けるようにしつつ、ワークツリーの無い会話で書類の口が 404 にならないようにするため。件数と一覧を食い違わせないため。

### `?agent=` でワークツリーの写しを読む
_From: baseline-source-sync_
- **決めたこと**: スペックの一覧・詳細・書類・スペックごとの QA・進めている会話の口と正の書類の口は `?agent=<id>`(会話の id)を受け、その会話のワークツリーを読む。同じプロジェクトの会話でない、またはワークツリーが無いときは 404。写しを開いている画面は、リンクに同じ `?agent=` を付け、ブランチの写しであることを知らせる。
- **理由**: 作業中の写しを、本体と取り違えずに読むため。

### 404 は画面の中で扱う
_From: kiro-plugin_
- **決めたこと**: 画面の loader は 404 を投げず、見つからないことと「スペック一覧に戻る」を画面の中で出す。404 でない失敗は投げる。
- **理由**: プラグインが無効なときの知らせと混ざらないようにするため。

### 正の書類の画面と、スペックとの行き来
_From: spec-baseline-screen, spec-side-menu_
- **決めたこと**: 正の書類の画面は、サイドメニューと同じ「ドキュメント」と呼び(URL は `baseline` のまま。スペックの画面の、反映した先を示す見出し「現行仕様: <機能>」は残す)、「要件」「設計」を切り替える。変えたスペックを新しい回から並べ、まとめの元にしたスペックも出す。スペックの画面には、`spec.json` の `baseline_reflected` にある機能へのリンクを出し、スペック一覧の見出しの右に正の書類の一覧へのリンクを置く。写しから開いたときは同じ `?agent=` で行き来する。
- **理由**: 今の姿と、それを変えたスペックを 1 回の操作で行き来できるようにするため。

### QA の記録の解釈と書き込みはサーバーだけが行い、読み書きは 3 つの操作に絞る
_From: baseline-source-sync_
- **決めたこと**: 画面は構造化した QA のデータ(面談、面談の誤り、質問。読めない質問はその番号の場所に誤りと中身)を受け取って描くだけにする。質問の読み出しと回答の保存は、`QaStore` の「1 件を読む」「1 つの面談の件を一覧で取る」「版の番号を確かめて 1 件を書く」だけで行う。一覧と待ちの判定に使うあらまし(未回答の番号など)は、`FileQaStore.summary` で読む。
- **理由**: 形の解釈を 1 か所にまとめ、保存先が変わっても API と画面を変えずに済ませるため。壊れた 1 問で全体を読めなくしないため。

### 回答の保存は版の番号を確かめ、食い違いは利用者に選ばせる
_From: baseline-source-sync_
- **決めたこと**: 保存の要求に、画面が読んだときの版を添える。版が違えば保存せず、409 と今の内容を返し、画面は入力を残したまま「自分の入力で上書き」か「ファイルの内容にする」を選ばせる。書き込みはロックの中で版を確かめ直し、一時ファイルからの置き換えで行い、保存のあとに一覧のファイルを作り直す(検査に通らないファイルが 1 つでもあれば、一覧は変えない)。状況は、空なら「未回答」、前が「確定」か「回答済(変更)」なら「回答済(変更)」、ほかは「回答済」にし、「確定」から変えたときだけ経緯に前の回答を足す(Lean の `QaAnswer`)。
- **理由**: エージェントや別の画面が書いた内容を黙って上書きしないため。「確定」と「取り下げ」にするのはエージェントだけにするため。

### 回答欄は 2 つの場所で同じ部品を使う
_From: baseline-source-sync_
- **決めたこと**: 読み書きの相手を `QaSource` で受け、状態と保存(`useQaAnswers`)と描画を QA に答える画面とスペックの画面で共有する。選択はすぐ保存し、自由入力は入力が 800 ms 止まってから保存する。画面を離れるときは保存を試みる。保存だけでは送らない。送信を押すと、保存していない入力を保存してから「QA ファイルに回答しました: …」で始まる文面を送る(統括の印のある会話には、続きの合図 `続き: <スペックの名前>` だけを送る)。
- **理由**: どちらで答えても同じ回答が見え、入力を失わないため。文面の 1 行目は、エージェントが合図として読む。

### 読み直しても保存していない入力を消さない
_From: baseline-source-sync_
- **決めたこと**: 読み直したときに置き換えるのは、保存できていない入力の無い質問だけにする。取り下げになった質問と、無くなった質問の入力は捨てる。古い版で新しい版を上書きしない。
- **理由**: 送信や読み直しのあとで、利用者の入力が消えないようにするため。取り下げになった質問と無くなった質問は回答を受け付けないので、入力を残すと、送信の前の保存が毎回失敗して送れなくなる。

### QA は一覧から始め、決着した質問は閉じる
_From: baseline-source-sync_
- **決めたこと**: 並びは 一覧(数の行と 1 問 1 行) → 面談の誤り → 「インタビューについて」(閉じて置く) → 質問。開閉は純粋な関数(`qa-open`)で決め、決着した質問に変わったら閉じ(「確定」に変わった質問に、保存できていない入力があれば閉じない。「取り下げ」に変わった質問は、入力を捨てて閉じる)、答えが要る質問に変わったら開く。開閉の状態は面談ごとにメモリだけに持つ。閉じた質問の本体は外さず隠す。保存できていない入力は「保存待ち」「保存できませんでした」「競合」の 3 つの印で一覧の行と見出しに出す。一覧の行を押すとその質問を開いて移り、操作位置も移す。
- **理由**: 何が決まり何が残っているかを先に見せ、閉じた質問でも保存と食い違いに気づけるようにするため。隠すだけにして、保存のタイマーと入力の状態を保つため。

### 質問の欄の並びと「その他」の行
_From: qa-question-readability_
- **決めたこと**: 欄は 背景 → 質問 → 影響 → 推奨 → 結論 → 経緯 → 選択肢と「その他」の行 → 保存の表示と食い違いの選択 の順に出し、選択肢の前に区切りを入れる。「その他」の行は、どの幅でも文字と入力欄をはじめから出し、書き始めると選んだ状態、すべて消すと外れた状態にする。印を押すと入力欄に移る。
- **理由**: 選択肢のあとの文は読み飛ばされるため。押すまで欄が出ない形では、書けないと思われたため。

### 画面の見出しだけを替え、記録の項目の名前は替えない
_From: short-labels_
- **決めたこと**: 「なぜ聞くか」の見出しを「影響」と出す(記録の項目 `why` は替えない)。「回答が無い場合」の項目は API と画面に出さない(型には無くてもよい項目として残す)。
- **理由**: これまでの質問のファイルを書き換えずに、画面の言葉だけを直すため。

### 作業中も保存と送信を受け付ける
_From: baseline-source-sync_
- **決めたこと**: エージェントが作業している間も、回答欄・保存・「回答を送信」を止めない。送信は普段の送信と同じく、作業を止めない。表で動いているコマンドやサブエージェントがあれば裏に回して、すぐ読ませる。作業中かどうかは、作業が終わったときに QA の記録を読み直す合図にだけ使う(スペックの画面はプロジェクトの作業中を 5 秒ごとに見る)。保存の 409 は、版の食い違いと、仕事が別のフォルダで進んでいるときだけ返す。
- **理由**: 作業の終わりを待たずに判断を伝えられるようにするため。

### スペックの画面は送信のあと移らず、送れた知らせを送信の帯に出す
_From: answered-qa-not-asked-again_
- **決めたこと**: スペックの画面の「回答を送信」は、送れても会話の画面へ移らない。送れたら、送信の帯の「送り先: 名前」の行を「送信しました(送り先: 名前)」に替え、読み上げられる知らせ(`role="status"`)にする。次に「回答を送信」を押したら消す。送れた状態は `SpecQa` が持ち、共通の部品(`useQaAnswers`・`QaSendBar`)の形は変えない。
- **理由**: 送るたびに会話の画面へ移されず、続けて読めるようにするため。一定時間で消すと読みそびれる。

### 足された質問は、QA の記録を 2 秒ごとに読み直して出す
_From: qa-panel-removal_
- **決めたこと**: 共通のフック `useQaAnswers` が、画面を開いている間、前の読み直しが終わってから 2 秒待って次を読む。タブが隠れている間は休み、見えるようになったらすぐ読む。読んだ内容が表示中と同じなら何も変えない(食い違いを選んでもらっている質問があるときは取り込む)。ほかの質問が変わっても、保存したときの版のままの質問では「保存しました」を残す。読めなければ、表示中の内容を残して次の回を待つ。開いたとき、送信の前、作業が終わったときの読み直しも行う。
- **理由**: QA の画面は会話のイベントを受け取らないので、作業の途中で足された質問が出ないため。記録は 1 スペック分の小さなファイルなので、負担は小さい。

### QA の記録は、ピュア版で字句を確かめてから C 版で読み、結果はピュア版と同じにする
_From: baseline-source-sync_
- **決めたこと**: QA の記録の YAML の読み込み(`kiro_spec/qa_yaml.py` の `load`)は、字句の走査を Python の読み取り(ピュア版)で行ってから、ruamel.yaml の C の拡張(C 版)で読む。C 版が誤りにしたとき、または読んだ値の入れ子が 100 段(`C_DEPTH_LIMIT`)より深いときは、ピュア版で読み直して、その値か誤りを返す。U+FEFF を含むファイルは、初めからピュア版で読む。書き出し(`dump`)はピュア版のまま。C の拡張(`ruamel.yaml.clib`)の版は `kiro_spec/yaml-requirements.txt` で固定し、`reader_in_use()` の試験で、C 版が実際に使われることを確かめる。
- **理由**: 読み取りを速くしつつ、利用者の条件「出力が変わらないなら」を守るため。C 版だけで読むと、崩れたファイルで誤りの文言・場所や、誤りにするかどうかがピュア版と変わる。

### YAML のパッケージを用意できないときは、503 と理由を返す
_From: kiro-plugin-repo-split_
- **決めたこと**: QA の記録を読み書きする `ruamel.yaml` は、kiro が使うときに用意する(`kiro_spec/yaml_packages.py`。`lean-model` の設計)。`qa_yaml.py` は、初めて呼ばれたときに用意してから `yaml_engine.py` を読み込む。用意できないときは、YAML を使う API が 503 と理由を返す。サーバーの起動は止めず、用意できるようになれば、再起動せずに使える。
- **理由**: web のサーバーの依存に `ruamel.yaml` が無くても、画面を今と同じに使えるようにする。

### 待ちは、印を足さずにファイルから求める
_From: spec-side-menu_
- **決めたこと**: 承認待ちは、要件が書かれていて、承認済みでなく、未対処の修正の依頼が無いこと。回答待ちは、未回答の質問があること。アーカイブ済みのスペックはどちらにもならない。判定は `kiro_spec/attention.py` の純粋な関数に置き、一覧、QA の並び、通知で同じ物を使う(Lean の `SpecAttention`)。
- **理由**: 待ちの印を別に持つと、エージェントがファイルを直に書いたときに食い違うため。

### 承認とアーカイブは、`spec.json` の今の欄に書く
_From: spec-side-menu_
- **決めたこと**: 承認は `approvals.requirements.approved` と `updated_at` を書き、小さな変更では `ready_for_implementation` も `true` にする。アーカイブは `archived_at` に時刻を書き、取り消しはその欄を消す。ほかの欄は変えない。書き込みはスペックのフォルダの錠を取り、一時ファイルから置き換える。
- **理由**: スキルが読む欄をそのまま使い、`kiro-baseline archive` によるアーカイブと利用者の操作を 1 つの扱いにするため。

### 修正の依頼は、1 件を 1 ファイルの YAML にする
_From: spec-side-menu_
- **決めたこと**: `revisions/RR-01.yaml` から番号順に置く。画面は新しいファイルを作るだけで、直し終えたエージェントが `status`・`handled_at`・`response` を書く。読めないファイルは未対処と見なす。
- **理由**: 依頼と対処を書く人が別なので、書き込みがぶつからないようにするため。読めない依頼を無い物とすると、直っていない要件が承認待ちに戻る。

### 承認できるのは、読んだ本文だけにする
_From: spec-side-menu_
- **決めたこと**: スペックの詳細が要件の本文のハッシュ(`requirements_rev`)を返し、承認と修正の依頼はそれを添えて送る。今の本文と違えば 409 で断り、画面は再読み込みを促す。
- **理由**: 開いたままの画面は差し替わらないので、読んでいない内容を承認しないようにするため。

### 書き込む先は、仕事が進んでいる方のスペック 1 つに決める
_From: baseline-source-sync_
- **決めたこと**: 使うスペックは、本体でアーカイブ済みなら本体、終了していない、進めている会話の作業用フォルダにあればそちら、どちらでもなければ本体。画面で開いている方がこれと違えば 409 で断り、「作業中のスペックを開く」のリンクを出す。アーカイブの取り消しだけは、本体と作業用フォルダの両方から `archived_at` を消す。
- **理由**: 本体の古い方を承認しても、作業用フォルダのエージェントには見えず、承認が黙って失われるため。取り込みのあとは両方に付いているので、片方だけを消しても一覧に戻らない。

### どの会話がスペックを進めているかは、1 つの記録に持つ
_From: baseline-source-sync_
- **決めたこと**: スペックごとに、進めている会話 1 つを `spec_holders` に記録する。置き場は、プロジェクトごとに 1 つのファイル `<CLAUDE_CONFIG_DIR>/web-chat/spec-holders/<プロジェクト>.json`。記録するのは次のとき。
  - 会話(そのサブエージェントを含む)が、書き換えの道具(Write・Edit・MultiEdit)で、スペックの書類・`spec.json`・QA の記録・修正の依頼のファイルに書いたとき
  - 会話が、スペックの名前を付けて子の会話を起動したとき(子の会話を記録する)
- 決まり(`kiro_spec/holders.py`、Lean の `SpecHolders`)は、進めている会話が無いか、終了しているか、消えていれば記録する。終了していない別の会話が進めていれば、統括の印のある会話だけが引き継ぐ。起動のときは、起動した親の会話に印があれば引き継ぐ。前の版の仕事の記録にある担当は、起動のたびに合わせる(`adopt`)。替えるのは、担当の会話が今もあり、進めている会話が無い(記録の会話が消えたときも)か、担当の会話が終了していなくて記録より古くないときだけ。
- **理由**: 正が 1 つなら、一覧、「会話に戻る」、知らせる先、会話の画面の対応が食い違わない。ふつうの会話が少し直しただけで、知らせる相手が変わらないようにするため。

### 書いたことは、画面が進めている会話へ送る
_From: spec-side-menu_
- **決めたこと**: 記録を書いたあとに、画面が `SpecScreensHost` を通して送る。統括の印のある会話には `続き: <スペックの名前>` の 1 行だけ、ほかの会話には、した操作と記録の場所を送る。送れなければ「もう一度通知する」を出し、会話が無くても操作はできる。
- **理由**: 会話ごとのモデルや実行のモードの選択をそのまま使い、画面の口に会話の都合を入れないため。

### 端末への通知は、書き込みが落ち着いてから 1 回にまとめる
_From: spec-side-menu, qa-panel-removal_
- **決めたこと**: 書き込みが 60 秒止まるか、会話の作業が終わったら(裏の作業が残っていれば 60 秒の方を待つ)、今の待ちを前に覚えた待ちと比べ、新しい待ちだけを通知する。覚えはファイルに残す。利用者が画面で操作したら、済んだ待ちを覚えから外す。
- **理由**: 質問を書くたびに鳴らさず、作業の終わりを待って遅れることも無いようにするため。再起動しても同じ待ちを繰り返さない。

### 画面と口は、会話に頼る物と分けておく
_From: spec-side-menu_
- **決めたこと**: 会話に頼るのは、サーバーでは `kiro_spec/` の外、画面では `host/`・`slots/`・`index.tsx` だけ。`kiro_spec/` は `app` を読み込まない(テストで確かめる)。画面の `pages/`・`components/`・`lib/` は会話の口を読み込まない(lint の `no-restricted-imports` で確かめる)。つなぎを与えなければ、会話の無い環境として動く。
- **理由**: Web チャットなしで動く画面が、同じコードをそのまま使えるようにするため。

### 説明の呼び名を「QA のボタン」に直しても、モデルとコードの名前は変えない
_From: composer-draft-fixes_
- **決めたこと**: モデル `SpecAttention` の説明、それを紹介する README、実装のコメントでは、会話から QA を開く物を「QA のボタン」と呼ぶ。モデルの `Panel`・`panelOrder`、実装の `panel_order`、テストがモデルを呼び出すときに使う名前 `panel` は残す。
- **理由**: 名前を変えると、式、証明、実装、テストのすべてが変わる。直したいのは説明の文だけである。

## Lean Model

<!-- この機能が Lean のモデルを持つときだけ置く。モデルごとに枠を置き、`lean/formulas sync` で写す。
     枠の中は手で書かない(プラグインの rules/lean-model.md)。 -->

<!-- lean-formulas:begin model=SpecHolders -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/SpecHolders/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Holder`

スペックを進めている会話の記録 1 つ。`spec` はスペックの名前、`session` は会話の id、`time` は記録した時刻(大きいほど新しい)。

```lean
structure Holder where
  spec    : String
  session : String
  time    : Nat
  deriving DecidableEq, Repr
```

#### `Chat`

今ある会話 1 つ。消えた会話は並びに無い。`ended` は終了したか。

```lean
structure Chat where
  id    : String
  ended : Bool
  deriving DecidableEq, Repr
```

#### `Spec`

スペック 1 つ。`name` はスペックの名前、`updated` は最後に更新された時刻(秒)、`split` は分割の印があるか。

```lean
structure Spec where
  name    : String
  updated : Nat
  split   : Bool
  deriving DecidableEq, Repr
```

#### `Located`

進めている会話の作業用フォルダ(無ければプロジェクトのフォルダ)から読んだスペック。`session` はその会話の id。

```lean
structure Located where
  session : String
  spec    : Spec
  deriving DecidableEq, Repr
```

#### `Row`

一覧の行 1 つ。作業中の行は `session` に進めている会話の id を持ち、ほかの行は `none`。

```lean
structure Row where
  name    : String
  updated : Nat
  session : Option String
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `present` | id `id` の会話が今あるか。 |
| `live` | id `id` の会話が、今あって、終了していないか。 |
| `leader` | スペック `spec` を進めている会話の記録。記録が無いか、記録の会話が消えていれば `none`。 |
| `put` | スペックの記録を、`h` に置き換える。 |
| `take` | 会話 `h.session` がスペック `h.spec` を書いたとき、進めている会話として記録するか。進めている会話が無いか終了していれば記録する。終了していない別の会話が進めていれば、書いた会話に統括の印がある(`marked`)ときだけ引き継ぐ。すでに自分が進めていれば何も変えない。 |
| `ledBy` | 会話 `session` が進めているスペックの名前。 |
| `ownerLeads` | 移し替えの前に、仕事の記録の担当 `o` がそのスペックを進めているか。担当の会話が今あり、ほかに進めている会話の記録が無いか、担当の会話が終了していなくて記録がその会話より古くない(同じ時刻なら担当が進める)とき。 |
| `oldLeader` | 移し替えの前の決まりで、スペック `spec` を進めている会話。仕事の記録の担当 `owners` と、進めている会話の記録 `hs` の両方から決める。 |
| `adopt` | 担当の移し替え。進めている担当を記録に入れ、そのスペックの前の記録を除く。 |
| `splitNames` | 分割の印のあるスペックの名前(本体と、進めている会話の写しのどちらかに印があれば)。 |
| `working` | 写しから読んだスペック `l` が作業中か。その写しの会話が進めていて、終了していないときだけ。 |
| `workingNames` | 作業中のスペックの名前。 |
| `mainRow` | 本体のスペックの行。 |
| `workRow` | 写しから読んだスペックの、作業中の行。 |
| `rows` | 一覧の行を決める。分割の印も作業中でもない本体のスペックの行と、分割の印の無い作業中の行を並べる。 |

### 条件

#### `take_first`(証明済み)

**進めている会話が決まっていないスペックを会話が書くと、その会話が進めている会話になる。**

`h.spec` を進めている会話が無く、書いた会話が今あれば、書いたあとの進めている会話の記録は `h`。

```lean
theorem take_first (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (hnone : leader hs chats h.spec = none) (hp : present chats h.session = true) :
    leader (take hs chats marked h) chats h.spec = some h
```

#### `take_refused`(証明済み)

**進めている会話が終了していなければ、統括の印の無い別の会話が書いても、引き継がない。**

終了していない会話 `now.session` が進めていれば、印の無い会話が書いても記録は変わらない。

```lean
theorem take_refused (hs : List Holder) (chats : List Chat) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hlive : live chats now.session = true) :
    take hs chats false h = hs
```

#### `take_by_orchestrator`(証明済み)

**統括の印のある会話が書くと、いつでもその会話が進めている会話になる。**

書いた会話が今あれば、書いたあとに進めている会話は `h.session`。

```lean
theorem take_by_orchestrator (hs : List Holder) (chats : List Chat) (h : Holder)
    (hp : present chats h.session = true) :
    ∃ now, leader (take hs chats true h) chats h.spec = some now ∧ now.session = h.session
```

#### `take_from_ended`(証明済み)

**進めている会話が終了していれば、次に書いた会話が引き継ぐ。**

進めている会話 `now.session` が終了していて、書いた会話が今あれば、書いたあとに進めている会話は `h.session`。

```lean
theorem take_from_ended (hs : List Holder) (chats : List Chat) (marked : Bool) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hend : live chats now.session = false)
    (hp : present chats h.session = true) :
    ∃ n, leader (take hs chats marked h) chats h.spec = some n ∧ n.session = h.session
```

#### `take_keeps_other`(証明済み)

**スペックを書いても、ほかのスペックを進めている会話は変わらない。**

`h.spec` と違うスペック `s` を進めている会話は、書く前と後で同じ。

```lean
theorem take_keeps_other (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (s : String) (hne : s ≠ h.spec) :
    leader (take hs chats marked h) chats s = leader hs chats s
```

#### `leader_present`(証明済み)

**消えた会話は、どのスペックも進めていない。**

進めている会話の記録 `h` があれば、`h.session` の会話は今ある。

```lean
theorem leader_present (hs : List Holder) (chats : List Chat) (s : String) (h : Holder)
    (hl : leader hs chats s = some h) : present chats h.session = true
```

#### `ledBy_iff`(証明済み)

**会話の画面に出すスペックは、その会話が進めているスペックと、ちょうど同じ。**

`n` が `ledBy` にあるのは、`n` を進めている会話が `session` のとき、そのときだけ。

```lean
theorem ledBy_iff (hs : List Holder) (chats : List Chat) (session n : String) :
    n ∈ ledBy hs chats session ↔ ∃ h, leader hs chats n = some h ∧ h.session = session
```

#### `adopt_keeps_leader`(証明済み)

**担当を移し替えても、どのスペックも、進めている会話は変わらない。**

担当の並び `owners` に同じスペックの重なりが無ければ、移し替えたあとの記録だけで決めた会話は、移し替える前の決まりで決めた会話と同じ。

```lean
theorem adopt_keeps_leader (owners hs : List Holder) (chats : List Chat) (spec : String)
    (hnd : (owners.map (fun o => o.spec)).Nodup) :
    leader (adopt owners hs chats) chats spec = oldLeader owners hs chats spec
```

#### `split_never_shown`(証明済み)

**分割の印のあるスペックは、一覧にどの行としても出ない。**

一覧の行 `r` の名前は、`splitNames main tree` に無い。

```lean
theorem split_never_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) : r.name ∉ splitNames main tree
```

#### `work_row_is_live_leader`(証明済み)

**作業中の行に出る会話は、そのスペックを進めている、終了していない会話。**

一覧の行 `r` の `session` が `some x` なら、`r.name` を進めている会話は `x` で、`x` は終了していない。

```lean
theorem work_row_is_live_leader (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (x : String) (hr : r ∈ rows main tree hs chats) (hx : r.session = some x) :
    (∃ h, leader hs chats r.name = some h ∧ h.session = x) ∧ live chats x = true
```

#### `live_leader_shown`(証明済み)

**進めている会話が終了していないスペックは、分割の印が無ければ、作業中の行として出る。**

写しの `l` の会話が `l` のスペックを進めていて、終了していなくて、名前が `splitNames` に無ければ、名前と更新時刻が `l` と同じで、`l.session` を付けた行がある。

```lean
theorem live_leader_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (l : Located) (h : Holder) (hl : l ∈ tree) (hlead : leader hs chats l.spec.name = some h)
    (hs' : h.session = l.session) (hlive : live chats l.session = true)
    (hn : l.spec.name ∉ splitNames main tree) :
    ∃ r ∈ rows main tree hs chats, r.name = l.spec.name ∧ r.updated = l.spec.updated ∧ r.session = some l.session
```

#### `no_main_row_when_working`(証明済み)

**作業中のスペックには、本体の行が出ない(同じスペックが 2 行にならない)。**

一覧の行 `r` の `session` が `none` なら、`r.name` は `workingNames` に無い。

```lean
theorem no_main_row_when_working (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) (hj : r.session = none) :
    r.name ∉ workingNames hs chats tree
```

#### `main_shown`(証明済み)

**分割の印が無く、作業中でもない本体のスペックは、一覧に出る(進めている会話が終了したスペックも含む)。**

`main` の `s` の名前が `splitNames` にも `workingNames` にも無ければ、`mainRow s` が一覧にある。

```lean
theorem main_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (s : Spec) (hm : s ∈ main) (hn : s.name ∉ splitNames main tree)
    (hw : s.name ∉ workingNames hs chats tree) : mainRow s ∈ rows main tree hs chats
```

### 証明できなかった条件

ありません。

### 仮定

- 時刻は比べられる整数とする。実装は時刻の文字列を時刻に直して比べる。
- 並びの順(更新の新しい順、名前の順)、ファイルの読み方、アーカイブ済みのスペックの扱いは持たない。
- 会話の中のサブエージェントが書いたファイルは、その会話が書いた物とみなす。
- 移し替えの前の担当 `owners` は、スペックごとに最後の担当の出来事 1 つにした物を受け取る。
- 移し替えの前の、進めている会話の記録には、終了した会話は無い(ロールなしの会話を終了する操作が無かったため)。
- 統括の印を付ける規則は `Models/OrchestrationGuard` の側にある。

<!-- lean-formulas:end -->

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

端末に通知した待ちの覚え。`approval` は承認待ちを通知したか、`questions` は通知した未回答の質問の番号。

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

### 操作

| 名前 | 説明 |
|---|---|
| `awaitingApproval` | 承認待ちか。要件が書かれていて未承認で、対処の済んでいない修正の依頼が無く、アーカイブ済みでない。 |
| `openQuestions` | 利用者の回答を待つ質問の番号。アーカイブ済みなら無い。 |
| `awaitingAnswer` | 回答待ちか。利用者の回答を待つ質問が 1 つ以上ある。 |
| `act` | 操作のあとのスペック。断るときは `none`。承認と修正の依頼は、承認待ちで、読んだ版が今の版と同じときだけ受ける。 |
| `qaBefore` | QA の一覧で `a` を `b` より前(か同じ所)に置いてよいか。回答待ちを先に、同じなら更新の新しい方を先に。 |
| `qaList` | QA の一覧。QA があってアーカイブ済みでないスペックを、`qaBefore` の順に並べる。 |
| `remember` | 今の待ちを覚える。 |
| `settle` | 利用者が画面で操作したあとの覚え。済んだ待ちだけを外し、まだ通知していない待ちは足さない。 |
| `notifyApproval` | 承認待ちの通知を出すか。承認待ちで、まだ通知していないとき。 |
| `notifyAnswer` | 回答待ちの通知を出すか。まだ通知していない未回答の質問があるとき。 |
| `panelBefore` | QA のボタンが開く QA の候補で `a` を `b` より前(か同じ所)に置いてよいか。未回答のある方、その会話が担当の方、更新の新しい方の順に先に。 |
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

#### `no_repeated_notice`(証明済み)

**同じ待ちを 2 回通知しない。**

`s` の待ちを覚えたあと、`s` が変わらなければ、どちらの通知も出さない。

```lean
theorem no_repeated_notice (s : Spec) :
    notifyApproval (remember s) s = false ∧ notifyAnswer (remember s) s = false
```

#### `new_wait_is_notified`(証明済み)

**待ちでなかったスペックが待ちになれば、必ず通知する。**

覚えた時点の `s` が承認待ちでなく、今の `t` が承認待ちなら承認待ちの通知を、`s` が回答待ちでなく `t` が回答待ちなら回答待ちの通知を出す。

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

**利用者が画面で操作しても、まだ通知していない待ちの通知は失われず、通知した待ちの通知が増えもしない。**

覚えを `settle` で直す前と後で、`s` についてどちらの通知を出すかは同じ。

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
- 分割の印のあるスペックは、モデルに渡す前に外す。
- どの写し(作業用フォルダか本体か)のスペックを見るか、だれに知らせるか、いつ通知を確かめるかは扱わない。
- 同じ時刻に更新されたスペックどうしは、渡された並びの順のまま残る(実装は名前の順に渡す)。

<!-- lean-formulas:end -->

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
