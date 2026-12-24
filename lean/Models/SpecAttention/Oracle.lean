import OracleLib
import Models.SpecAttention.Defs

/-!
# 利用者の操作を待つスペックのモデル: テストから呼ぶ入口

差分テスト(`plugins/kiro/backend/tests/test_kiro_attention_lean.py`)が、実装と同じ入力をこの実行ファイル
(`spec_attention_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
状態は持たない。

## 操作

スペックは `{"name","updated","hasQa","written","rev","approved","openRevision","unanswered":[<番号>,...],"archived"}`。

- `waits`: `{"op":"waits","spec":<スペック>}` → `{"approval":<真偽>,"answer":<真偽>}`。
- `act`: `{"op":"act","spec":<スペック>,"act":"approve"|"revise"|"resolve"|"archive"|"unarchive","rev":<版>}` →
  `{"spec":<スペック>|null}`(断るときは null。`rev` は archive・unarchive でも要り、使わない)。
- `qa_list`: `{"op":"qa_list","specs":[<スペック>,...]}` → `{"names":[<名前>,...]}`。
- `counts`: `{"op":"counts","specs":[<スペック>,...]}` → `{"approval":<承認待ちの件数>,"answer":<回答待ちの件数>}`。
- `spec_list`: `{"op":"spec_list","rows":[{"spec":<スペック>,"changed":<時刻>},...]}` → `{"names":[<名前>,...]}`。
- `notify`: `{"op":"notify","seen":{"approval":<真偽>,"questions":[<番号>,...]},"spec":<スペック>}` →
  `{"approval":<真偽>,"answer":<真偽>,"next":{"approval":<真偽>,"questions":[...]}}`。
- `settle`: `notify` と同じ入力 → `{"next":{"approval":<真偽>,"questions":[...]}}`。
- `panel`: `{"op":"panel","panels":[{"name","unanswered","own","revision"},...]}` → `{"names":[<名前>,...]}`。
-/

namespace SpecAttention.Oracle

open Lean SpecAttention

def nats (j : Json) (key : String) : Except String (List Nat) := do
  let xs ← j.getObjValAs? (Array Nat) key
  return xs.toList

def specOf (j : Json) : Except String Spec := do
  return {
    name := ← j.getObjValAs? String "name"
    updated := ← j.getObjValAs? Nat "updated"
    hasQa := ← j.getObjValAs? Bool "hasQa"
    written := ← j.getObjValAs? Bool "written"
    rev := ← j.getObjValAs? Nat "rev"
    approved := ← j.getObjValAs? Bool "approved"
    openRevision := ← j.getObjValAs? Bool "openRevision"
    unanswered := ← nats j "unanswered"
    archived := ← j.getObjValAs? Bool "archived" }

def natsJson (xs : List Nat) : Json := toJson xs.toArray

def specJson (s : Spec) : Json :=
  Json.mkObj [("name", toJson s.name), ("updated", toJson s.updated), ("hasQa", toJson s.hasQa),
    ("written", toJson s.written), ("rev", toJson s.rev), ("approved", toJson s.approved),
    ("openRevision", toJson s.openRevision), ("unanswered", natsJson s.unanswered),
    ("archived", toJson s.archived)]

def actOf (name : String) (r : Nat) : Except String Act :=
  match name with
  | "approve" => pure (.approve r)
  | "revise" => pure (.revise r)
  | "resolve" => pure (.resolve r)
  | "archive" => pure .archive
  | "unarchive" => pure .unarchive
  | _ => throw s!"知らないスペックへの操作: {name}"

def panelOf (j : Json) : Except String Panel := do
  return {
    name := ← j.getObjValAs? String "name"
    unanswered := ← j.getObjValAs? Nat "unanswered"
    own := ← j.getObjValAs? Bool "own"
    revision := ← j.getObjValAs? Nat "revision" }

def rowOf (j : Json) : Except String Row := do
  return { spec := ← specOf (← j.getObjVal? "spec"), changed := ← j.getObjValAs? Nat "changed" }

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "waits" =>
    let s ← specOf (← j.getObjVal? "spec")
    return ((), Json.mkObj [("approval", toJson (awaitingApproval s)), ("answer", toJson (awaitingAnswer s))])
  | "act" =>
    let s ← specOf (← j.getObjVal? "spec")
    let a ← actOf (← j.getObjValAs? String "act") (← j.getObjValAs? Nat "rev")
    return ((), Json.mkObj [("spec", ((act s a).map specJson).getD Json.null)])
  | "qa_list" =>
    let raw ← j.getObjValAs? (Array Json) "specs"
    let specs ← raw.toList.mapM specOf
    return ((), Json.mkObj [("names", toJson ((qaList specs).map Spec.name).toArray)])
  | "counts" =>
    let raw ← j.getObjValAs? (Array Json) "specs"
    let specs ← raw.toList.mapM specOf
    return ((), Json.mkObj [("approval", toJson (approvalCount specs)), ("answer", toJson (answerCount specs))])
  | "spec_list" =>
    let raw ← j.getObjValAs? (Array Json) "rows"
    let rows ← raw.toList.mapM rowOf
    return ((), Json.mkObj [("names", toJson ((specList rows).map (fun r => r.spec.name)).toArray)])
  | "notify" =>
    let seenJson ← j.getObjVal? "seen"
    let seen : Seen := { approval := ← seenJson.getObjValAs? Bool "approval", questions := ← nats seenJson "questions" }
    let s ← specOf (← j.getObjVal? "spec")
    let next := remember s
    return ((), Json.mkObj [("approval", toJson (notifyApproval seen s)), ("answer", toJson (notifyAnswer seen s)),
      ("next", Json.mkObj [("approval", toJson next.approval), ("questions", natsJson next.questions)])])
  | "settle" =>
    let seenJson ← j.getObjVal? "seen"
    let seen : Seen := { approval := ← seenJson.getObjValAs? Bool "approval", questions := ← nats seenJson "questions" }
    let s ← specOf (← j.getObjVal? "spec")
    let next := settle seen s
    return ((), Json.mkObj [("next", Json.mkObj [("approval", toJson next.approval), ("questions", natsJson next.questions)])])
  | "panel" =>
    let raw ← j.getObjValAs? (Array Json) "panels"
    let ps ← raw.toList.mapM panelOf
    return ((), Json.mkObj [("names", toJson ((panelOrder ps).map Panel.name).toArray)])
  | _ => throw s!"知らない操作: {op}"

end SpecAttention.Oracle

def main : IO Unit := OracleLib.run () SpecAttention.Oracle.handle
