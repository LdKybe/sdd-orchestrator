import OracleLib
import Models.BehaviorKeep.Defs

/-!
# 既存の動きを勝手に消さないための検査のモデル: テストから呼ぶ入口

`app/plugins/kiro/backend/tests/test_kiro_behavior_lean.py` が、実装と同じ入力をこの実行ファイル
(`behavior_keep_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない。

## 操作

- `judge`: `{"before": [物, …], "now": [物, …], "hunks": [差分, …], "claims": [行き先, …], "removals": [項目, …]}` → `{"problems": [理由, …]}`

## 形

- 物: `{"kind": "criterion" | "code", "key": 文字列, "name": 文字列}`
- 差分: `{"pieces": [まとまり, …], "added": [[語, …], …]}`。まとまり: `{"key": 文字列, "lines": [行, …]}`。
  行: `{"words": [語, …], "elsewhere": 真偽, "others": 真偽}`
- 行き先: `{"key": 文字列, "fate": "moved", "target": 文字列}`・`{"key": 文字列, "fate": "internal"}`・
  `{"key": 文字列, "fate": "foreign", "confirmed": 真偽}`・`{"key": 文字列, "fate": "removed", "id": 整数}`
- 項目: `{"id": 整数, "sourced": 真偽, "agreed": 真偽}`
- 理由: `{"kind": "noFate" | "badTarget" | "notInternal" | "notForeign" | "noRemoval", "key": 文字列}`・
  `{"kind": "unsourced" | "notAgreed", "id": 整数}`
-/

namespace BehaviorKeep.Oracle

open Lean BehaviorKeep

def kindOfString : String → Except String Kind
  | "criterion" => .ok .criterion
  | "code" => .ok .code
  | s => .error s!"知らない種類: {s}"

def itemOfJson (j : Json) : Except String Item := do
  let k ← kindOfString (← j.getObjValAs? String "kind")
  return { kind := k, key := ← j.getObjValAs? String "key", name := ← j.getObjValAs? String "name" }

def claimOfJson (j : Json) : Except String Claim := do
  let key ← j.getObjValAs? String "key"
  match ← j.getObjValAs? String "fate" with
  | "moved" => return { key := key, fate := .moved (← j.getObjValAs? String "target") }
  | "internal" => return { key := key, fate := .internal }
  | "foreign" => return { key := key, fate := .foreign (← j.getObjValAs? Bool "confirmed") }
  | "removed" => return { key := key, fate := .removed (← j.getObjValAs? Nat "id") }
  | s => throw s!"知らない行き先: {s}"

def removalOfJson (j : Json) : Except String Removal := do
  return { id := ← j.getObjValAs? Nat "id", sourced := ← j.getObjValAs? Bool "sourced", agreed := ← j.getObjValAs? Bool "agreed" }

def problemToJson : Problem → Json
  | .noFate k => Json.mkObj [("kind", Json.str "noFate"), ("key", Json.str k)]
  | .badTarget k => Json.mkObj [("kind", Json.str "badTarget"), ("key", Json.str k)]
  | .notInternal k => Json.mkObj [("kind", Json.str "notInternal"), ("key", Json.str k)]
  | .notForeign k => Json.mkObj [("kind", Json.str "notForeign"), ("key", Json.str k)]
  | .noRemoval k => Json.mkObj [("kind", Json.str "noRemoval"), ("key", Json.str k)]
  | .unsourced i => Json.mkObj [("kind", Json.str "unsourced"), ("id", toJson i)]
  | .notAgreed i => Json.mkObj [("kind", Json.str "notAgreed"), ("id", toJson i)]

def listOf {α : Type} (j : Json) (key : String) (read : Json → Except String α) : Except String (List α) := do
  let xs ← j.getObjValAs? (Array Json) key
  xs.toList.mapM read

def lineOfJson (j : Json) : Except String Line := do
  return { words := ← j.getObjValAs? (List String) "words", elsewhere := ← j.getObjValAs? Bool "elsewhere", others := ← j.getObjValAs? Bool "others" }

def pieceOfJson (j : Json) : Except String Piece := do
  return { key := ← j.getObjValAs? String "key", lines := ← listOf j "lines" lineOfJson }

def hunkOfJson (j : Json) : Except String Hunk := do
  return { pieces := ← listOf j "pieces" pieceOfJson, added := ← j.getObjValAs? (List (List String)) "added" }

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "judge" =>
    let before ← listOf j "before" itemOfJson
    let now ← listOf j "now" itemOfJson
    let hunks ← listOf j "hunks" hunkOfJson
    let claims ← listOf j "claims" claimOfJson
    let removals ← listOf j "removals" removalOfJson
    return ((), Json.mkObj [("problems", Json.arr ((judge before now hunks claims removals).map problemToJson).toArray)])
  | _ => throw s!"知らない操作: {op}"

end BehaviorKeep.Oracle

def main : IO Unit := OracleLib.run () BehaviorKeep.Oracle.handle
