import OracleLib
import Models.VerificationRecord.Defs

/-!
# 検査の記録のモデル: テストから呼ぶ入口

`plugins/kiro/backend/tests/test_kiro_checks_lean.py` が、実装と同じ入力をこの実行ファイル
(`verification_record_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない。

## 操作

- `start`: `{"check": 検査, "fresh": 真偽, "view": 様子, "running": [様子, …], "events": [出来事, …]}`
  → `{"action": "reuse", "id": 整数, "code": 整数}` または `{"action": "wait"}`・`{"action": "run"}`。
  記録は `events` から作る。`running` は、同じ検査を起動したときの様子の並び(鍵はモデルが作る)
- `resume`: `{"check": 検査, "before": 様子, "view": 様子, "running": [様子, …], "waited": [出来事, …], "events": [出来事, …]}`
  → `start` と同じ形。`events` は待つ前に起きたこと、`waited` は待っている間に起きたこと
- `record`: `{"events": [出来事, …]}` → `{"ids": [整数, …]}`(残った記録の番号。古い順)
- `narrowings`: `{"old": [範囲, …], "new": [範囲, …], "old_names": [名前, …] | null, "new_names": [名前, …] | null}`
  → `{"narrowings": [{"kind": "scoped" | "dropped" | "lessInclude" | "moreExclude", "name": 名前 | null}, …]}`

## 形

- 検査: `{"command": 文字列, "ranges": [範囲, …], "names": [名前, …] | null, "always": 真偽}`。
  範囲のパターンは、パスそのものか、`フォルダ/**` だけを使う
- ファイル: `[パス, 中身]`
- 様子: `{"files": [ファイル, …], "commits": [[ファイル, …], …], "tools": 文字列, "made": 文字列, "known": 真偽}`
- 出来事: `{"kind": "finished", "id": 整数, "check": 検査, "before": 様子, "after": 様子, "code": 整数, "judged": 真偽}`・
  `{"kind": "killed", "check": 検査, "before": 様子}`
- 範囲: `{"name": 文字列, "include": [文字列, …], "exclude": [文字列, …]}`
-/

namespace VerificationRecord.Oracle

open Lean VerificationRecord

def listOf {α : Type} (j : Json) (key : String) (read : Json → Except String α) : Except String (List α) := do
  let xs ← j.getObjValAs? (Array Json) key
  xs.toList.mapM read

def fileOfJson (j : Json) : Except String File := do
  match ← fromJson? (α := List String) j with
  | [path, content] => return { path := path, content := content }
  | _ => throw "ファイルは [パス, 中身] の形で書く"

def filesOfJson (j : Json) : Except String (List File) := do
  (← j.getArr?).toList.mapM fileOfJson

def rangeOfJson (j : Json) : Except String Range := do
  return {
    name := ← j.getObjValAs? String "name"
    takes := ← j.getObjValAs? (List String) "include"
    drops := ← j.getObjValAs? (List String) "exclude" }

/-- 差分テストで使う 2 つのパターンだけの当てはめ。 -/
def hit (pattern path : String) : Bool :=
  if pattern.endsWith "/**" then path.startsWith (pattern.dropEnd 2).toString else pattern == path

def checkOfJson (j : Json) : Except String Check := do
  let ranges ← listOf j "ranges" rangeOfJson
  let names ← j.getObjValAs? (Option (List String)) "names"
  return {
    command := ← j.getObjValAs? String "command"
    scope := counts hit ranges names
    always := ← j.getObjValAs? Bool "always" }

def viewOfJson (j : Json) : Except String View := do
  return {
    files := ← listOf j "files" fileOfJson
    commits := ← listOf j "commits" filesOfJson
    tools := ← j.getObjValAs? String "tools"
    made := ← j.getObjValAs? String "made"
    known := ← j.getObjValAs? Bool "known" }

def eventOfJson (j : Json) : Except String Event := do
  let c ← checkOfJson (← j.getObjVal? "check")
  let before ← viewOfJson (← j.getObjVal? "before")
  match ← j.getObjValAs? String "kind" with
  | "finished" =>
    let after ← viewOfJson (← j.getObjVal? "after")
    return .finished (← j.getObjValAs? Nat "id") c before after (← j.getObjValAs? Nat "code") (← j.getObjValAs? Bool "judged")
  | "killed" => return .killed c before
  | s => throw s!"知らない出来事: {s}"

def actionToJson : Action → Json
  | .reuse r => Json.mkObj [("action", Json.str "reuse"), ("id", toJson r.id), ("code", toJson r.code)]
  | .wait => Json.mkObj [("action", Json.str "wait")]
  | .run => Json.mkObj [("action", Json.str "run")]

def narrowingToJson : Narrowing → Json
  | .scoped => Json.mkObj [("kind", Json.str "scoped"), ("name", Json.null)]
  | .dropped n => Json.mkObj [("kind", Json.str "dropped"), ("name", Json.str n)]
  | .lessInclude n => Json.mkObj [("kind", Json.str "lessInclude"), ("name", Json.str n)]
  | .moreExclude n => Json.mkObj [("kind", Json.str "moreExclude"), ("name", Json.str n)]

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "start" =>
    let c ← checkOfJson (← j.getObjVal? "check")
    let fresh ← j.getObjValAs? Bool "fresh"
    let v ← viewOfJson (← j.getObjVal? "view")
    let running ← listOf j "running" viewOfJson
    let events ← listOf j "events" eventOfJson
    return ((), actionToJson (start c fresh v (running.filterMap (keyOf c)) (replay events)))
  | "resume" =>
    let c ← checkOfJson (← j.getObjVal? "check")
    let before ← viewOfJson (← j.getObjVal? "before")
    let v ← viewOfJson (← j.getObjVal? "view")
    let running ← listOf j "running" viewOfJson
    let old := replay (← listOf j "events" eventOfJson)
    let records := (← listOf j "waited" eventOfJson).foldl record old
    return ((), actionToJson (resume c before v (old.map (·.id)) (running.filterMap (keyOf c)) records))
  | "record" =>
    let events ← listOf j "events" eventOfJson
    return ((), Json.mkObj [("ids", toJson ((replay events).map (·.id)))])
  | "narrowings" =>
    let old ← listOf j "old" rangeOfJson
    let new ← listOf j "new" rangeOfJson
    let oldNames ← j.getObjValAs? (Option (List String)) "old_names"
    let newNames ← j.getObjValAs? (Option (List String)) "new_names"
    return ((), Json.mkObj [("narrowings", Json.arr ((narrowings old new oldNames newNames).map narrowingToJson).toArray)])
  | _ => throw s!"知らない操作: {op}"

end VerificationRecord.Oracle

def main : IO Unit := OracleLib.run () VerificationRecord.Oracle.handle
