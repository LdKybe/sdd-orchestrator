import OracleLib
import Models.QaAnswer.Defs

/-!
# QA の回答の保存のモデル: テストから呼ぶ入口

`plugins/kiro/backend/tests/test_kiro_qa_lean.py` が、実装と同じ入力をこの実行ファイル(`qa_answer_oracle`)に送り、
返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。

## 操作

- `save`: `{"op":"save","question":<質問>,"submission":<送信>}` →
  `{"result":"ok"|"withdrawn"|"conflict"|"invalid","question":<保存のあとの質問>}`。
  断ったときの質問は元のまま。
- `put`: `{"op":"put","stored":<質問>,"new":<質問>,"expected":<版>}` →
  `{"result":"ok"|"conflict"|"value_error","question":<書き込みのあとの質問>}`。
  断ったときの質問は `stored` のまま。

質問は `{"status","select","choices","version","selected","text","history"}`。
`status` は QA の記録の文字のまま(`回答済(変更)` など)。`select` は QA の記録の選び方の文字か `null`
(「複数可」のときだけ複数選べる)。`history` は経緯の件数。
返事の質問は `select` を除いた同じ形。送信は `{"base","text","selected"}` で、`selected` は記号の並びか
`null`(今の選択を保つ)。
-/

namespace QaAnswer.Oracle

open Lean QaAnswer

def statusOfString : String → Except String Status
  | "未回答" => .ok .«未回答»
  | "回答済" => .ok .«回答済»
  | "回答済(変更)" => .ok .«回答済(変更)»
  | "確定" => .ok .«確定»
  | "取り下げ" => .ok .«取り下げ»
  | s => .error s!"知らない状況: {s}"

def statusToString : Status → String
  | .«未回答» => "未回答"
  | .«回答済» => "回答済"
  | .«回答済(変更)» => "回答済(変更)"
  | .«確定» => "確定"
  | .«取り下げ» => "取り下げ"

def questionOfJson (j : Json) : Except String Question := do
  let status ← statusOfString (← j.getObjValAs? String "status")
  let multi ← match j.getObjValD "select" with
    | .null => pure false
    | .str s => pure (s == "複数可")
    | _ => throw "select は文字か null です"
  return {
    status
    multi
    choices := ← j.getObjValAs? (List String) "choices"
    version := ← j.getObjValAs? Nat "version"
    selected := ← j.getObjValAs? (List String) "selected"
    text := ← j.getObjValAs? String "text"
    history := ← j.getObjValAs? Nat "history" }

def questionToJson (q : Question) : Json :=
  Json.mkObj [
    ("status", Json.str (statusToString q.status)),
    ("choices", toJson q.choices),
    ("version", toJson q.version),
    ("selected", toJson q.selected),
    ("text", Json.str q.text),
    ("history", toJson q.history)]

def submissionOfJson (j : Json) : Except String Submission := do
  let selected ← match j.getObjValD "selected" with
    | .null => pure none
    | v => some <$> fromJson? (α := List String) v
  return {
    base := ← j.getObjValAs? Nat "base"
    text := ← j.getObjValAs? String "text"
    selected }

def reply (result : String) (q : Question) : Json :=
  Json.mkObj [("result", Json.str result), ("question", questionToJson q)]

def rejectionName : Rejection → String
  | .«取り下げ» => "withdrawn"
  | .«版の不一致» => "conflict"
  | .«選択の誤り» => "invalid"

def putErrorName : PutError → String
  | .«版の不一致» => "conflict"
  | .«版の誤り» => "value_error"

/-- モデルは状態を持たない(質問は毎回送られてくる)ので、状態は `Unit`。 -/
def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "save" =>
    let q ← questionOfJson (← j.getObjVal? "question")
    let s ← submissionOfJson (← j.getObjVal? "submission")
    match save q s with
    | .ok q' => return ((), reply "ok" q')
    | .error r => return ((), reply (rejectionName r) q)
  | "put" =>
    let stored ← questionOfJson (← j.getObjVal? "stored")
    let new ← questionOfJson (← j.getObjVal? "new")
    let expected ← j.getObjValAs? Nat "expected"
    match put stored new expected with
    | .ok q' => return ((), reply "ok" q')
    | .error e => return ((), reply (putErrorName e) stored)
  | _ => throw s!"知らない操作: {op}"

end QaAnswer.Oracle

def main : IO Unit := OracleLib.run () QaAnswer.Oracle.handle
