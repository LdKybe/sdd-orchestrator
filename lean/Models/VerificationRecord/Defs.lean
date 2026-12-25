/-!
# 検査の記録のモデル: 状態と操作

検査を走らせるか、前に走らせた記録の結果を使うか、走っている同じ検査を待つかを決める規則と、
走り終わった検査を記録に残す規則、入力の範囲を狭めた設定の変更を見つける規則を書く。
守るべき条件は `Statements.lean`、仮定は `README.md` の「仮定」の節。
-/

namespace VerificationRecord

/-- 入力になりうるファイル 1 つ。`path` は最上位からの相対のパス、`content` は中身(実装ではハッシュ)。 -/
structure File where
  path : String
  content : String
deriving DecidableEq, Repr

/-- 検査 1 つ。`command` はコマンドと、フォルダや環境変数など、起動の仕方の全部。`scope` はパスを入力に数えるか、
    `always` はいつも走らせる指定。 -/
structure Check where
  command : String
  scope : String → Bool
  always : Bool

/-- 作業フォルダの様子。`commits` は検査が読むコミットごとのファイル、`tools` は道具と環境の版、`made` は検査が作る物の中身、
    `known` はそれらを全部読み取れたか。 -/
structure View where
  files : List File
  commits : List (List File)
  tools : String
  made : String
  known : Bool
deriving Repr

/-- 記録を探し出す鍵。全部が同じときだけ、同じ検査とみなす。 -/
structure Key where
  command : String
  files : List File
  commits : List (List File)
  tools : String
deriving DecidableEq, Repr

/-- 検査を 1 回走らせた記録。`id` は記録の番号、`code` は終了コード、`judged` は合否の判定まで進んだか、
    `made` は走り終わったときに検査が作っていた物の中身。 -/
structure Record where
  id : Nat
  key : Key
  code : Nat
  judged : Bool
  made : String
deriving DecidableEq, Repr

/-- 起動された検査をどうするか。`reuse` は記録の結果を返す、`wait` は走っている同じ検査を待つ、`run` は走らせる。 -/
inductive Action where
  | reuse (r : Record)
  | wait
  | run
deriving DecidableEq, Repr

/-- 検査の実行中に起きること。`finished` は終わりまで走った(始まりと終わりの様子、終了コード、判定まで進んだか)、`killed` は途中で止まった。 -/
inductive Event where
  | finished (id : Nat) (check : Check) (before after : View) (code : Nat) (judged : Bool)
  | killed (check : Check) (before : View)

/-- 設定に書いた、名前付きの入力の範囲。`takes` は含める物、`drops` は除く物の、パスのパターンの並び。 -/
structure Range where
  name : String
  takes : List String
  drops : List String
deriving Repr

/-- 入力の範囲を狭めた変更。`scoped` は書かれていなかった範囲を書いた、`dropped` は検査から範囲を外したか範囲を消した、
    `lessInclude` は範囲から含める物を減らした、`moreExclude` は範囲で除く物を増やした。 -/
inductive Narrowing where
  | scoped
  | dropped (name : String)
  | lessInclude (name : String)
  | moreExclude (name : String)
deriving DecidableEq, Repr

/-- 検査の入力に数えるファイル。 -/
def inputsOf (scope : String → Bool) (files : List File) : List File :=
  files.filter (fun f => scope f.path)

/-- 検査と作業フォルダの様子から、記録を探し出す鍵を作る。読み取れない物があれば、鍵は作れない。 -/
def keyOf (c : Check) (v : View) : Option Key :=
  if v.known then
    some { command := c.command, files := inputsOf c.scope v.files, commits := v.commits.map (inputsOf c.scope), tools := v.tools }
  else none

/-- 記録の結果を使ってよいか。鍵が同じで、合否の判定まで進んでいて、検査が作った物が作業フォルダに残っている。 -/
def usable (c : Check) (v : View) (r : Record) : Bool :=
  decide (keyOf c v = some r.key) && r.judged && decide (r.made = v.made)

/-- 使ってよい記録のうち、いちばん新しい物(記録は古い順に並ぶ)。 -/
def pick (c : Check) (v : View) (records : List Record) : Option Record :=
  records.reverse.find? (usable c v)

/-- 使ってよい記録があれば返し、無ければ走らせる。 -/
def reuseOrRun (c : Check) (v : View) (records : List Record) : Action :=
  match pick c v records with
  | some r => .reuse r
  | none => .run

/-- 起動された検査をどうするかを決める。`fresh` は記録を使わない指定、`running` は同じ作業フォルダで走っている検査の鍵。 -/
def start (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) : Action :=
  if fresh || c.always then .run
  else if running.any (fun k => decide (keyOf c v = some k)) then .wait
  else reuseOrRun c v records

/-- 先に走っていた検査が終わったあとに、どうするかを決める。`before`・`after` は待つ前とあとの様子、`seen` は待つ前からあった記録の番号。
    様子が変わっていれば、初めから決め直す。変わっていなければ、同じ検査がほかにまだ走っている間はもう一度待ち、
    走っていなければ、待っている間に残った記録だけを使う。 -/
def resume (c : Check) (before after : View) (seen : List Nat) (running : List Key) (records : List Record) : Action :=
  if keyOf c before = keyOf c after then
    if running.any (fun k => decide (keyOf c after = some k)) then .wait
    else reuseOrRun c after (records.filter (fun r => !seen.contains r.id))
  else start c false after running records

/-- 検査の実行中に起きたことを、記録に写す。終わりまで走り、鍵が作れて、始まりと終わりで同じときだけ、1 件足す。 -/
def record (records : List Record) (e : Event) : List Record :=
  match e with
  | .finished id c before after code judged =>
    match keyOf c before with
    | none => records
    | some k =>
      if keyOf c after = some k then
        records ++ [{ id := id, key := k, code := code, judged := judged, made := after.made }]
      else records
  | .killed _ _ => records

/-- 起きたことの並びから、残っている記録を作る。 -/
def replay (events : List Event) : List Record :=
  events.foldl record []

/-- 名前の範囲を探す(同じ名前は無いので、初めに見つかった物)。 -/
def rangeOf (ranges : List Range) (name : String) : Option Range :=
  ranges.find? (fun g => g.name == name)

/-- パスが検査の入力に数えられるか。`hit` はパターンがパスに合うか。範囲の名前が 1 つも書かれていなければ全部を数える。 -/
def counts (hit : String → String → Bool) (ranges : List Range) (names : Option (List String)) (path : String) : Bool :=
  match names with
  | none => true
  | some ns => ns.any (fun n =>
      match rangeOf ranges n with
      | some g => g.takes.any (hit · path) && !g.drops.any (hit · path)
      | none => false)

/-- 1 つの範囲で狭めた変更。 -/
def narrowedRange (old new : List Range) (name : String) : List Narrowing :=
  match rangeOf old name, rangeOf new name with
  | none, _ => []
  | some _, none => [.dropped name]
  | some a, some b =>
    (if a.takes.all b.takes.contains then [] else [.lessInclude name]) ++
      (if b.drops.all a.drops.contains then [] else [.moreExclude name])

/-- 検査 1 つについて、入力の範囲を狭めた変更を全部並べる。`oldNames`・`newNames` は検査に書かれた範囲の名前。 -/
def narrowings (old new : List Range) (oldNames newNames : Option (List String)) : List Narrowing :=
  match oldNames, newNames with
  | _, none => []
  | none, some _ => [.scoped]
  | some os, some ns =>
    os.flatMap (fun n => if ns.contains n then narrowedRange old new n else [.dropped n])

end VerificationRecord
