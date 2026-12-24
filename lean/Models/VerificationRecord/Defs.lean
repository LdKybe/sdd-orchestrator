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

/-- 検査 1 つの設定。`scope` は入力の範囲に入るパス(`none` は、範囲が書かれていない)、
    `verdicts` は合否の判定まで進んだことを示す終了コード、`always` はいつも走らせる指定。 -/
structure Check where
  command : String
  scope : Option (List String)
  verdicts : List Nat
  always : Bool
deriving Repr

/-- 起動したときの作業フォルダの様子。`commits` は検査が読むコミットごとのファイル、`tools` は道具と環境の版、
    `made` は検査が作る物の今の中身。 -/
structure View where
  files : List File
  commits : List (List File)
  tools : String
  made : String
deriving Repr

/-- 記録を探し出す鍵。全部が同じときだけ、同じ検査とみなす。 -/
structure Key where
  command : String
  files : List File
  commits : List (List File)
  tools : String
deriving DecidableEq, Repr

/-- 検査を 1 回走らせた記録。`code` は終了コード、`made` は走り終わったときに検査が作っていた物の中身、
    `id` は記録の番号。 -/
structure Record where
  id : Nat
  key : Key
  code : Nat
  made : String
deriving DecidableEq, Repr

/-- 起動された検査をどうするか。`reuse` は記録の結果を返す、`wait` は走っている同じ検査を待つ、`run` は走らせる。 -/
inductive Action where
  | reuse (r : Record)
  | wait
  | run
deriving DecidableEq, Repr

/-- 検査の実行に起きること。`finished` は終わりまで走った(始まりと終わりの様子、終了コード)、`killed` は途中で止まった。 -/
inductive Event where
  | finished (id : Nat) (check : Check) (before after : View) (code : Nat)
  | killed (check : Check) (before : View)
deriving Repr

/-- 設定に書いた、名前付きの入力の範囲。`takes` は含める物、`drops` は除く物の書き方の並び。 -/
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

/-- 検査の入力に数えるファイル。範囲が書かれていなければ全部。 -/
def inputsOf (scope : Option (List String)) (files : List File) : List File :=
  match scope with
  | none => files
  | some paths => files.filter (fun f => paths.contains f.path)

/-- 検査と作業フォルダの様子から、記録を探し出す鍵を作る。 -/
def keyOf (c : Check) (v : View) : Key :=
  { command := c.command, files := inputsOf c.scope v.files, commits := v.commits.map (inputsOf c.scope), tools := v.tools }

/-- 記録の結果を使ってよいか。鍵が同じで、合否の判定まで進んでいて、検査が作った物が作業フォルダに残っている。 -/
def usable (c : Check) (v : View) (r : Record) : Bool :=
  decide (r.key = keyOf c v) && c.verdicts.contains r.code && decide (r.made = v.made)

/-- 使ってよい記録のうち、いちばん新しい物(記録は古い順に並ぶ)。 -/
def pick (c : Check) (v : View) (records : List Record) : Option Record :=
  records.reverse.find? (usable c v)

/-- 起動された検査をどうするかを決める。`fresh` は記録を使わない指定、`running` は同じ作業フォルダで走っている検査の鍵。 -/
def start (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) : Action :=
  if fresh || c.always then .run
  else if running.contains (keyOf c v) then .wait
  else match pick c v records with
    | some r => .reuse r
    | none => .run

/-- 検査の実行に起きたことを、記録に写す。終わりまで走り、始まりと終わりで鍵が同じときだけ、1 件足す。 -/
def record (records : List Record) (e : Event) : List Record :=
  match e with
  | .finished id c before after code =>
    if keyOf c before = keyOf c after then
      records ++ [{ id := id, key := keyOf c before, code := code, made := after.made }]
    else records
  | .killed _ _ => records

/-- 起きたことの並びから、残っている記録を作る。 -/
def replay (events : List Event) : List Record :=
  events.foldl record []

/-- 名前の範囲を探す(同じ名前は無いので、初めに見つかった物)。 -/
def rangeOf (ranges : List Range) (name : String) : Option Range :=
  ranges.find? (fun g => g.name == name)

/-- パスが検査の入力に数えられるか。`hit` は書き方がパスに合うか。範囲の名前が 1 つも書かれていなければ全部を数える。 -/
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
