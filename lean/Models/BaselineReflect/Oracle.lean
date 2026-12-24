import OracleLib
import Models.BaselineReflect.Defs

/-!
# 正の要件への反映のモデル: テストから呼ぶ入口

`app/plugins/kiro/backend/tests/test_kiro_baseline_lean.py` が、実装と同じ入力をこの実行ファイル
(`baseline_reflect_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない(正の要件は、入力と返事で受け渡す)。

## 操作

- `reflect`: `{"baseline": 正の要件, "change": 差分}` → `{"ok": 正の要件}` または `{"refused": 理由}`
- `empty`: `{}` → `{"baseline": 正の要件}`

## 形

- 正の要件: `{"revision": 整数, "nextId": 整数, "entries": [要件, …]}`
- 要件: `{"id": 整数, "body": 文字列}`
- 差分: `{"base": 整数, "added": [文字列, …], "replaced": [要件, …], "removed": [整数, …]}`
- 理由: `{"kind": "stale", "current": 整数}`・`{"kind": "duplicate", "id": 整数}`・`{"kind": "unknown", "id": 整数}`
-/

namespace BaselineReflect.Oracle

open Lean BaselineReflect

def entryOfJson (j : Json) : Except String Entry := do
  let i ← j.getObjValAs? Nat "id"
  let s ← j.getObjValAs? String "body"
  return { id := i, body := s }

def entryToJson (e : Entry) : Json :=
  Json.mkObj [("id", toJson e.id), ("body", Json.str e.body)]

def baselineOfJson (j : Json) : Except String Baseline := do
  let r ← j.getObjValAs? Nat "revision"
  let n ← j.getObjValAs? Nat "nextId"
  let es ← j.getObjValAs? (Array Json) "entries"
  let es ← es.toList.mapM entryOfJson
  return { revision := r, nextId := n, entries := es }

def baselineToJson (b : Baseline) : Json :=
  Json.mkObj [("revision", toJson b.revision), ("nextId", toJson b.nextId),
    ("entries", Json.arr (b.entries.map entryToJson).toArray)]

def changeOfJson (j : Json) : Except String Change := do
  let base ← j.getObjValAs? Nat "base"
  let added ← j.getObjValAs? (Array String) "added"
  let replaced ← j.getObjValAs? (Array Json) "replaced"
  let replaced ← replaced.toList.mapM entryOfJson
  let removed ← j.getObjValAs? (Array Nat) "removed"
  return { base := base, added := added.toList, replaced := replaced, removed := removed.toList }

def refusalToJson : Refusal → Json
  | .stale n => Json.mkObj [("kind", Json.str "stale"), ("current", toJson n)]
  | .duplicate i => Json.mkObj [("kind", Json.str "duplicate"), ("id", toJson i)]
  | .unknown i => Json.mkObj [("kind", Json.str "unknown"), ("id", toJson i)]

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "reflect" =>
    let b ← baselineOfJson (← j.getObjVal? "baseline")
    let c ← changeOfJson (← j.getObjVal? "change")
    match reflect b c with
    | .ok b' => return ((), Json.mkObj [("ok", baselineToJson b')])
    | .refused r => return ((), Json.mkObj [("refused", refusalToJson r)])
  | "empty" =>
    return ((), Json.mkObj [("baseline", baselineToJson empty)])
  | _ => throw s!"知らない操作: {op}"

end BaselineReflect.Oracle

def main : IO Unit := OracleLib.run () BaselineReflect.Oracle.handle
