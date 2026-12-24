/-!
# 計測の結果の使い回しのモデル: 状態と操作

品質検査の計測ごとに、保存した結果を使うか、はかるかを決める規則と、終わった計測の結果を保存する規則、
生き残りが残っているときに残りの計測をせずに返す規則を書く。
守るべき条件は `Statements.lean`、仮定は `README.md` の「仮定」の節。
-/

namespace MeasureReuse

/-- 計測の入力のうち、はかる範囲のほかの物。`files` は入力の範囲のファイルの中身、`launch` は道具の起動の仕方と計測の設定、
    `versions` は道具の版、`code` は品質検査のコマンド自身のコード。 -/
structure Inputs where
  files : String
  launch : String
  versions : String
  code : String
deriving DecidableEq, Repr

/-- 計測 1 つ。`target` は対象の名前、`mutation` はミューテーションテストか、`range` ははかる範囲(ファイルか関数の名前)、
    `inputs` は入力の中身(読み取れなければ `none`)。 -/
structure Job where
  target : String
  mutation : Bool
  range : List String
  inputs : Option Inputs
deriving DecidableEq, Repr

/-- 計測の結果。`readable` は確かめられたか、`left` は生き残りのあった関数、`good` は、生き残りが無いこと以外の基準を満たすか。 -/
structure Result where
  readable : Bool
  left : List String
  good : Bool
deriving DecidableEq, Repr

/-- 保存した結果。`id` は保存した物の番号、`job` ははかったときの計測とその入力。 -/
structure Saved where
  id : Nat
  job : Job
  result : Result
deriving DecidableEq, Repr

/-- 計測の間に起きること。`finished` は道具が終わった(始まりと終わりの入力、結果)、`killed` は途中で止まった。 -/
inductive Event where
  | finished (id : Nat) (before after : Job) (result : Result)
  | killed (job : Job)
deriving Repr

/-- 結果をどこから得たか。`saved` は保存した結果を使った(その番号)、`ran` ははかった。 -/
inductive How where
  | saved (id : Nat)
  | ran
deriving DecidableEq, Repr

/-- 検査の結果の 1 行。計測、結果をどこから得たか、その結果。 -/
structure Row where
  job : Job
  how : How
  result : Result
deriving DecidableEq, Repr

/-- 作業フォルダごとに覚えておく、対象の直前の計測に残っていた生き残りの関数。 -/
structure Left where
  target : String
  units : List String
deriving DecidableEq, Repr

/-- 検査 1 回の結果。`passed` は合否、`first` は先にはかった分、`rows` はそのあとの計測、`skipped` は行わなかった計測。 -/
structure Report where
  passed : Bool
  first : List Row
  rows : List Row
  skipped : List Job
deriving Repr

/-- 保存した結果を使ってよいか。入力が読み取れていて、計測と入力が全部同じで、確かめられた結果である。 -/
def usable (j : Job) (s : Saved) : Bool :=
  j.inputs.isSome && decide (s.job = j) && s.result.readable

/-- 計測 1 つの結果を得る。使ってよい保存した結果のうち、いちばん新しい物を使い、無ければはかる(`go`)。`fresh` は保存した結果を使わない指定。 -/
def obtain1 (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) : Row :=
  match (if fresh then none else saved.reverse.find? (usable j)) with
  | some s => { job := j, how := .saved s.id, result := s.result }
  | none => { job := j, how := .ran, result := go j }

/-- 起きたことを、保存した結果に写す。終わりまではかり、入力が始まりと終わりで同じで、確かめられた結果のときだけ、1 件足す。 -/
def keep (saved : List Saved) (e : Event) : List Saved :=
  match e with
  | .finished id b a r =>
    if b.inputs.isSome && decide (a = b) && r.readable then saved ++ [{ id := id, job := b, result := r }] else saved
  | .killed _ => saved

/-- 起きたことの並びから、残っている保存した結果を作る。 -/
def replay (events : List Event) : List Saved :=
  events.foldl keep []

/-- 合格にしてよい結果か。確かめられて、生き残りが無く、ほかの基準も満たす。 -/
def ok (r : Result) : Bool :=
  r.readable && r.left.isEmpty && r.good

/-- 対象の直前の計測に残っていた関数。 -/
def leftOf (last : List Left) (target : String) : List String :=
  match last.find? (fun l => l.target == target) with
  | some l => l.units
  | none => []

/-- 先にはかる分。直前の計測で生き残りのあった関数のうち、いまのはかる範囲に入る物だけに、範囲を絞った計測。無ければ `none`。 -/
def again (last : List Left) (j : Job) : Option Job :=
  let units := j.range.filter (fun u => (leftOf last j.target).contains u)
  if j.mutation && !units.isEmpty then some { j with range := units } else none

/-- 確かめられた結果に、生き残りが残っているか。 -/
def remains (r : Row) : Bool :=
  r.result.readable && !r.result.left.isEmpty

/-- 先にはかる分を順にはかり、生き残りが残っている物が出たら、そこで止まる。 -/
def tryFirst (get : Job → Row) : List Job → List Row
  | [] => []
  | j :: js => if remains (get j) then [get j] else get j :: tryFirst get js

/-- 同じ起動の中で先にはかった計測と同じ物なら、その結果を使い、違えば結果を得る。 -/
def rest (get : Job → Row) (first : List Row) (j : Job) : Row :=
  match first.find? (fun r => decide (r.job = j)) with
  | some r => r
  | none => get j

/-- 早く返す指定があるときに、先にはかる分の行。指定が無ければ空。 -/
def tried (early : Bool) (get : Job → Row) (last : List Left) (jobs : List Job) : List Row :=
  if early then tryFirst get (jobs.filterMap (again last)) else []

/-- 検査 1 回。`early` は早く返す指定、`last` は直前の計測の生き残り、`jobs` は合格に要る計測の全部。 -/
def check (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) : Report :=
  let get := obtain1 fresh saved go
  let first := tried early get last jobs
  if first.any remains then
    { passed := false, first := first, rows := [], skipped := jobs.filter (fun j => !first.any (fun r => decide (r.job = j))) }
  else
    let rows := jobs.map (rest get first)
    { passed := rows.all (fun r => ok r.result), first := first, rows := rows, skipped := [] }

/-- ミューテーションテストの確かめられた結果が出るたびに、その対象の生き残りの関数を書き換える。 -/
def remember1 (last : List Left) (r : Row) : List Left :=
  if r.job.mutation && r.result.readable then
    { target := r.job.target, units := r.result.left } :: last.filter (fun l => l.target != r.job.target)
  else last

/-- 検査 1 回のあとに覚えている生き残り。はかった順に書き換える。 -/
def remember (last : List Left) (rows : List Row) : List Left :=
  rows.foldl remember1 last

end MeasureReuse
