import OracleLib
import Models.OrchestrationGuard.Defs

/-!
# 統括の役ごとの道具の制限のモデル: テストから呼ぶ入口

差分テスト(`app/plugins/kiro/backend/tests/test_kiro_guard_lean.py`)が、実装と同じ入力をこの実行ファイル
(`orchestration_guard_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
状態は持たない。

## 操作

呼び出しは、`{"kind":"write","path":[<名前>, ...]}`、`{"kind":"command"}`、
`{"kind":"spawn","target":<エージェントの種類の名前>|null}`、`{"kind":"other"}` のどれか。
`spawn` の `target` は、フックの入力にある名前のまま渡す(役の名前でなければ、役でない相手として扱う)。

- `actor`: `{"op":"actor","agent_type":<名前>|null,"marked":<真偽>}` → `{"actor":<呼んだ側>}`。
  呼んだ側は `"orchestrator"`・`"plain"`・`"helper"` か、役の名前
  (`"spec-manager"`・`"designer"`・`"implementer"`・`"validator"`・`"reflector"`)。
- `area`: `{"op":"area","path":[<名前>, ...]}` → `{"area":"qa"|"model"|"elsewhere"}`。
- `judge`: `{"op":"judge","agent_type":<名前>|null,"marked":<真偽>,"call":<呼び出し>}` →
  `{"verdict":"allow"|"deny_tool"|"deny_path"|"deny_target"}`。
-/

namespace OrchestrationGuard.Oracle

open Lean OrchestrationGuard

def roleName : Role → String
  | .manager => "spec-manager"
  | .designer => "designer"
  | .implementer => "implementer"
  | .validator => "validator"
  | .reflector => "reflector"

def actorName : Actor → String
  | .orchestrator => "orchestrator"
  | .plain => "plain"
  | .helper => "helper"
  | .role r => roleName r

def areaName : Area → String
  | .qa => "qa"
  | .model => "model"
  | .elsewhere => "elsewhere"

def verdictName : Verdict → String
  | .allow => "allow"
  | .denyTool => "deny_tool"
  | .denyPath => "deny_path"
  | .denyTarget => "deny_target"

def optString (j : Json) (key : String) : Except String (Option String) :=
  match j.getObjVal? key with
  | .ok Json.null => pure none
  | .ok (Json.str s) => pure (some s)
  | .ok _ => throw s!"{key} は文字の並びか null"
  | .error _ => pure none

def callOfJson (j : Json) : Except String Call := do
  let kind ← j.getObjValAs? String "kind"
  match kind with
  | "write" =>
    let path ← j.getObjValAs? (Array String) "path"
    return .write path.toList
  | "command" => return .command
  | "spawn" =>
    let target ← optString j "target"
    return .spawn (target.bind roleOf)
  | "other" => return .other
  | _ => throw s!"知らない呼び出しの種類: {kind}"

def actorOf (j : Json) : Except String Actor := do
  let agentType ← optString j "agent_type"
  let marked ← j.getObjValAs? Bool "marked"
  return actor agentType marked

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "actor" =>
    let a ← actorOf j
    return ((), Json.mkObj [("actor", Json.str (actorName a))])
  | "area" =>
    let path ← j.getObjValAs? (Array String) "path"
    return ((), Json.mkObj [("area", Json.str (areaName (area path.toList)))])
  | "judge" =>
    let a ← actorOf j
    let raw ← j.getObjVal? "call"
    let c ← callOfJson raw
    return ((), Json.mkObj [("verdict", Json.str (verdictName (judge a c)))])
  | _ => throw s!"知らない操作: {op}"

end OrchestrationGuard.Oracle

def main : IO Unit := OracleLib.run () OrchestrationGuard.Oracle.handle
