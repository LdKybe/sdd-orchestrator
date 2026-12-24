import OracleLib
import Models.MutationScope.Defs

/-!
# ミューテーションテストの範囲のモデル: テストから呼ぶ入口

`app/plugins/kiro/backend/tests/test_kiro_mutation_scope_lean.py` が、実装(`kiro_spec.quality.scope`)と同じ入力をこの実行ファイル
(`mutation_scope_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない。

## 操作

- `select`: `{"added": [行], "cuts": [消した所], "fns": [単位]}` → `{"range": [番号]}`(1 つのファイルの物。`fns` の順のまま、変えた単位の番号)
- `tally`: `{"range": [番号], "mutants": [書き換え]}` → `{"tally": "unreadable"}` または `{"tally": "measured", "survived": 整数, "killed": 整数}`

## 形

- 単位: `{"id": 整数, "start": 整数, "end": 整数, "indent": 整数, "reach": 整数}`
- 消した所: `{"after": 整数, "indent": 整数}`
- 書き換え: `{"fn": 整数, "result": "caught" | "missed" | "other" | null}`
-/

namespace MutationScope.Oracle

open Lean MutationScope

def fnOfJson (j : Json) : Except String Fn := do
  let id ← j.getObjValAs? Nat "id"
  let first ← j.getObjValAs? Nat "start"
  let last ← j.getObjValAs? Nat "end"
  let indent ← j.getObjValAs? Nat "indent"
  let reach ← j.getObjValAs? Nat "reach"
  return { id := id, first := first, last := last, indent := indent, reach := reach }

def cutOfJson (j : Json) : Except String Cut := do
  let after ← j.getObjValAs? Nat "after"
  let indent ← j.getObjValAs? Nat "indent"
  return { after := after, indent := indent }

def statusOfJson (j : Json) : Except String (Option Status) :=
  match j with
  | Json.null => pure none
  | Json.str "caught" => pure (some .caught)
  | Json.str "missed" => pure (some .missed)
  | Json.str "other" => pure (some .other)
  | _ => throw s!"知らない結果: {j.compress}"

def mutantOfJson (j : Json) : Except String Mutant := do
  let fn ← j.getObjValAs? Nat "fn"
  let result ← statusOfJson (← j.getObjVal? "result")
  return { fn := fn, result := result }

def tallyToJson : Tally → Json
  | .unreadable => Json.mkObj [("tally", Json.str "unreadable")]
  | .measured s k =>
    Json.mkObj [("tally", Json.str "measured"), ("survived", toJson s), ("killed", toJson k)]

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "select" =>
    let fs ← (← j.getObjValAs? (Array Json) "fns").toList.mapM fnOfJson
    let added ← j.getObjValAs? (List Nat) "added"
    let cuts ← (← j.getObjValAs? (Array Json) "cuts").toList.mapM cutOfJson
    return ((), Json.mkObj [("range", toJson (select added cuts fs))])
  | "tally" =>
    let range ← j.getObjValAs? (List Nat) "range"
    let ms ← (← j.getObjValAs? (Array Json) "mutants").toList.mapM mutantOfJson
    return ((), tallyToJson (tally range ms))
  | _ => throw s!"知らない操作: {op}"

end MutationScope.Oracle

def main : IO Unit := OracleLib.run () MutationScope.Oracle.handle
