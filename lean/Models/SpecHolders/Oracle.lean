import OracleLib
import Models.SpecHolders.Defs

/-!
# スペックを進めている会話のモデル: テストから呼ぶ入口

`app/plugins/kiro/backend/tests/test_kiro_spec_holders_lean.py` が、実装と同じ入力をこの実行ファイル(`spec_holders_oracle`)に送り、
返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。モデルは状態を持たない。

## 操作

- `take`: `{"holders","chats","marked": 真偽,"holder": 記録}` → `{"holders": [記録]}`
- `leader`: `{"holders","chats","spec"}` → `{"holder": 記録 | null}`
- `led_by`: `{"holders","chats","session"}` → `{"specs": [名前]}`
- `adopt`: `{"owners": [記録],"holders","chats"}` → `{"holders": [記録]}`
- `old_leader`: `{"owners": [記録],"holders","chats","spec"}` → `{"holder": 記録 | null}`
- `rows`: `{"main": [スペック],"tree": [写し],"holders","chats"}` → `{"rows": [行]}`

## 形

- 記録: `{"spec","session","time": 整数}`。`holders` はその並び
- 会話: `{"id","ended": 真偽}`。`chats` はその並び
- スペック: `{"name","updated": 整数,"split": 真偽}`
- 写し: `{"session","spec": スペック}`
- 行: `{"name","updated","session": id | null}`
-/

namespace SpecHolders.Oracle

open Lean SpecHolders

def listOfJson {α : Type} (f : Json → Except String α) (j : Json) : Except String (List α) := do
  (← j.getArr?).toList.mapM f

def arr {α : Type} (f : α → Json) (xs : List α) : Json := Json.arr (xs.map f).toArray

def holderOfJson (j : Json) : Except String Holder := do
  return {
    spec := ← j.getObjValAs? String "spec"
    session := ← j.getObjValAs? String "session"
    time := ← j.getObjValAs? Nat "time" }

def holderToJson (h : Holder) : Json :=
  Json.mkObj [("spec", Json.str h.spec), ("session", Json.str h.session), ("time", toJson h.time)]

def optHolderToJson : Option Holder → Json
  | some h => holderToJson h
  | none => Json.null

def chatOfJson (j : Json) : Except String Chat := do
  return { id := ← j.getObjValAs? String "id", ended := ← j.getObjValAs? Bool "ended" }

def specOfJson (j : Json) : Except String Spec := do
  return {
    name := ← j.getObjValAs? String "name"
    updated := ← j.getObjValAs? Nat "updated"
    split := ← j.getObjValAs? Bool "split" }

def locatedOfJson (j : Json) : Except String Located := do
  return { session := ← j.getObjValAs? String "session", spec := ← specOfJson (← j.getObjVal? "spec") }

def rowToJson (r : Row) : Json :=
  Json.mkObj [("name", Json.str r.name), ("updated", toJson r.updated),
    ("session", match r.session with | some x => Json.str x | none => Json.null)]

def handle : OracleLib.Handler Unit := fun _ op j => do
  let hs ← listOfJson holderOfJson (← j.getObjVal? "holders")
  let chats ← listOfJson chatOfJson (← j.getObjVal? "chats")
  let owners : Except String (List Holder) := do listOfJson holderOfJson (← j.getObjVal? "owners")
  match op with
  | "take" =>
    let h ← holderOfJson (← j.getObjVal? "holder")
    return ((), Json.mkObj [("holders", arr holderToJson (take hs chats (← j.getObjValAs? Bool "marked") h))])
  | "leader" =>
    return ((), Json.mkObj [("holder", optHolderToJson (leader hs chats (← j.getObjValAs? String "spec")))])
  | "led_by" =>
    return ((), Json.mkObj [("specs", arr Json.str (ledBy hs chats (← j.getObjValAs? String "session")))])
  | "adopt" =>
    return ((), Json.mkObj [("holders", arr holderToJson (adopt (← owners) hs chats))])
  | "old_leader" =>
    return ((), Json.mkObj [("holder", optHolderToJson (oldLeader (← owners) hs chats (← j.getObjValAs? String "spec")))])
  | "rows" =>
    let main ← listOfJson specOfJson (← j.getObjVal? "main")
    let tree ← listOfJson locatedOfJson (← j.getObjVal? "tree")
    return ((), Json.mkObj [("rows", arr rowToJson (rows main tree hs chats))])
  | _ => throw s!"知らない操作: {op}"

end SpecHolders.Oracle

def main : IO Unit := OracleLib.run () SpecHolders.Oracle.handle
