import OracleLib
import Models.MeasureReuse.Defs

/-!
# 計測の結果の使い回しのモデル: テストから呼ぶ入口

`plugins/kiro/backend/tests/test_kiro_measure_reuse_lean.py` が、実装と同じ入力をこの実行ファイル
(`measure_reuse_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない。

## 操作

- `check`: `{"fresh": 真偽, "early": 真偽, "last": [残り, …], "events": [出来事, …], "jobs": [計測, …], "outcomes": [道具の答え, …]}`
  → `{"passed": 真偽, "first": [行, …], "rows": [行, …], "skipped": [計測の名前, …], "last": [残り, …]}`。
  保存した結果は `events` から作る。返事の `last` は、この検査のあとに覚えている生き残り
- `replay`: `{"events": [出来事, …]}` → `{"ids": [整数, …]}`

## 形

- 計測: `{"target": 文字列, "mutation": 真偽, "range": [文字列, …], "inputs": 入力 | null}`
- 入力: `{"files": 文字列, "launch": 文字列, "versions": 文字列, "code": 文字列}`
- 結果: `{"readable": 真偽, "left": [文字列, …], "good": 真偽}`
- 出来事: `{"kind": "finished", "id": 整数, "before": 計測, "after": 計測, "result": 結果}`・`{"kind": "killed", "job": 計測}`
- 残り: `{"target": 文字列, "units": [文字列, …]}`
- 道具の答え: 計測の `target`・`mutation` と、結果の 3 つのキー。計測の結果の生き残りは、`left` のうち、はかる範囲に入る物。
  当てはまる答えの無い計測は、確かめられなかった結果になる
- 計測の名前: `{"target": 文字列, "mutation": 真偽}`
- 行: 計測の名前の 2 つのキーと、`{"range": [文字列, …], "saved": 整数 | null, "result": 結果}`。`saved` が null なら、はかった
-/

namespace MeasureReuse.Oracle

open Lean MeasureReuse

def listOf {α : Type} (j : Json) (key : String) (read : Json → Except String α) : Except String (List α) := do
  let xs ← j.getObjValAs? (Array Json) key
  xs.toList.mapM read

def inputsOfJson (j : Json) : Except String (Option Inputs) := do
  if j.isNull then return none
  return some {
    files := ← j.getObjValAs? String "files"
    launch := ← j.getObjValAs? String "launch"
    versions := ← j.getObjValAs? String "versions"
    code := ← j.getObjValAs? String "code" }

def jobOfJson (j : Json) : Except String Job := do
  return {
    target := ← j.getObjValAs? String "target"
    mutation := ← j.getObjValAs? Bool "mutation"
    range := ← j.getObjValAs? (List String) "range"
    inputs := ← inputsOfJson (← j.getObjVal? "inputs") }

def resultOfJson (j : Json) : Except String Result := do
  return {
    readable := ← j.getObjValAs? Bool "readable"
    left := ← j.getObjValAs? (List String) "left"
    good := ← j.getObjValAs? Bool "good" }

def eventOfJson (j : Json) : Except String Event := do
  match ← j.getObjValAs? String "kind" with
  | "finished" =>
    return .finished (← j.getObjValAs? Nat "id") (← jobOfJson (← j.getObjVal? "before"))
      (← jobOfJson (← j.getObjVal? "after")) (← resultOfJson (← j.getObjVal? "result"))
  | "killed" => return .killed (← jobOfJson (← j.getObjVal? "job"))
  | s => throw s!"知らない出来事: {s}"

def leftOfJson (j : Json) : Except String Left := do
  return { target := ← j.getObjValAs? String "target", units := ← j.getObjValAs? (List String) "units" }

/-- 道具の答え 1 つ。対象と計測の種類ごとに、確かめられたか、生き残る関数、ほかの基準。 -/
structure Outcome where
  target : String
  mutation : Bool
  result : Result

def outcomeOfJson (j : Json) : Except String Outcome := do
  return { target := ← j.getObjValAs? String "target", mutation := ← j.getObjValAs? Bool "mutation", result := ← resultOfJson j }

/-- 道具の答えの並びから、計測の結果を決める。 -/
def goOf (outcomes : List Outcome) (j : Job) : Result :=
  match outcomes.find? (fun o => o.target == j.target && o.mutation == j.mutation) with
  | some o => { o.result with left := o.result.left.filter j.range.contains }
  | none => { readable := false, left := [], good := false }

def nameOf (j : Job) : List (String × Json) :=
  [("target", Json.str j.target), ("mutation", Json.bool j.mutation)]

def resultToJson (r : Result) : Json :=
  Json.mkObj [("readable", Json.bool r.readable), ("left", toJson r.left), ("good", Json.bool r.good)]

def rowToJson (r : Row) : Json :=
  let saved := match r.how with
    | .saved i => toJson i
    | .ran => Json.null
  Json.mkObj (nameOf r.job ++ [("range", toJson r.job.range), ("saved", saved), ("result", resultToJson r.result)])

def leftToJson (l : Left) : Json :=
  Json.mkObj [("target", Json.str l.target), ("units", toJson l.units)]

def arr {α : Type} (f : α → Json) (xs : List α) : Json :=
  Json.arr (xs.map f).toArray

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "check" =>
    let fresh ← j.getObjValAs? Bool "fresh"
    let early ← j.getObjValAs? Bool "early"
    let last ← listOf j "last" leftOfJson
    let saved := replay (← listOf j "events" eventOfJson)
    let jobs ← listOf j "jobs" jobOfJson
    let outcomes ← listOf j "outcomes" outcomeOfJson
    let report := check fresh early last saved (goOf outcomes) jobs
    return ((), Json.mkObj [
      ("passed", Json.bool report.passed),
      ("first", arr rowToJson report.first),
      ("rows", arr rowToJson report.rows),
      ("skipped", arr (fun k => Json.mkObj (nameOf k)) report.skipped),
      ("last", arr leftToJson (remember last (report.first ++ report.rows)))])
  | "replay" =>
    let events ← listOf j "events" eventOfJson
    return ((), Json.mkObj [("ids", toJson ((replay events).map (·.id)))])
  | _ => throw s!"知らない操作: {op}"

end MeasureReuse.Oracle

def main : IO Unit := OracleLib.run () MeasureReuse.Oracle.handle
