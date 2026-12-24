import OracleLib
import Models.QualityGate.Defs

/-!
# 品質の確かめのモデル: テストから呼ぶ入口

`app/plugins/kiro/backend/tests/test_kiro_quality_lean.py` が、実装と同じ入力をこの実行ファイル
(`quality_gate_oracle`)に送り、返事を実装の結果と比べる。やり取りの形は `OracleLib.lean` の説明のとおり。
モデルは状態を持たない。

## 操作

- `judge`: `{"settings": 設定, "phase": 検証, "targets": [結果, …]}` → `{"passed": 真偽, "targets": [{"reasons": [理由, …], "listed": [除外コメント, …]}, …]}`
- `loosened`: `{"old": 設定, "new": 設定}` → `{"changes": [変更, …]}`
- `defaults`: `{}` → `{"settings": 設定}`

## 形

- 設定: `{"coverage": {"task": 範囲, "final": 範囲, "threshold": 整数}, "mutation": {"task": 範囲, "final": 範囲}, "function_size": {"complexity": 整数, "statements": 整数, "arguments": 整数, "nesting": 整数}, "rules": {"exclusion_reason": 真偽, "lint_suppression": 真偽, "loosened_settings": 真偽, "function_size_tool": 真偽}}`
- 範囲: `"all"`・`"diff"`・`"none"`
- 検証: `"task"`・`"final"`
- 結果: `{"cov_tool": 真偽, "mut_tool": 真偽, "size_tool": 真偽, "cov_unreadable": 真偽, "mut_unreadable": 真偽, "size_unreadable": 真偽, "covered": 整数, "total": 整数, "survivors": 整数, "fns": [{"changed": 真偽, "over": 整数}, …], "exclusions": [除外コメント, …]}`
- 除外コメント: `{"kind": "coverage"・"mutation"・"lint", "is_new": 真偽, "has_reason": 真偽}`
- 理由: `"coverage_tool_missing"`・`"mutation_tool_missing"`・`"size_tool_missing"`・`"coverage_unreadable"`・`"mutation_unreadable"`・`"size_unreadable"`・`"coverage_below"`・`"survivors"`・`"function_too_large"`・`"exclusion_without_reason"`
- 変更: `"coverage.task"`・`"coverage.final"`・`"mutation.task"`・`"mutation.final"`・`"coverage.threshold"`・`"function_size.complexity"`・`"function_size.statements"`・`"function_size.arguments"`・`"function_size.nesting"`・`"rules.exclusion_reason"`・`"rules.lint_suppression"`・`"rules.loosened_settings"`・`"rules.function_size_tool"`
-/

namespace QualityGate.Oracle

open Lean QualityGate

def scopeOfString : String → Except String Scope
  | "all" => pure .all
  | "diff" => pure .diff
  | "none" => pure .skip
  | s => throw s!"知らない範囲: {s}"

def scopeToString : Scope → String
  | .all => "all"
  | .diff => "diff"
  | .skip => "none"

def phaseOfString : String → Except String Phase
  | "task" => pure .task
  | "final" => pure .final
  | s => throw s!"知らない検証: {s}"

def kindOfString : String → Except String Kind
  | "coverage" => pure .coverage
  | "mutation" => pure .mutation
  | "lint" => pure .lint
  | s => throw s!"知らない種類: {s}"

def kindToString : Kind → String
  | .coverage => "coverage"
  | .mutation => "mutation"
  | .lint => "lint"

def reasonToString : Reason → String
  | .coverageToolMissing => "coverage_tool_missing"
  | .mutationToolMissing => "mutation_tool_missing"
  | .sizeToolMissing => "size_tool_missing"
  | .coverageUnreadable => "coverage_unreadable"
  | .mutationUnreadable => "mutation_unreadable"
  | .sizeUnreadable => "size_unreadable"
  | .coverageBelow => "coverage_below"
  | .survivors => "survivors"
  | .functionTooLarge => "function_too_large"
  | .exclusionWithoutReason => "exclusion_without_reason"

def changeToString : Change → String
  | .coverageTask => "coverage.task"
  | .coverageFinal => "coverage.final"
  | .mutationTask => "mutation.task"
  | .mutationFinal => "mutation.final"
  | .threshold => "coverage.threshold"
  | .complexity => "function_size.complexity"
  | .statements => "function_size.statements"
  | .arguments => "function_size.arguments"
  | .nesting => "function_size.nesting"
  | .ruleExclusionReason => "rules.exclusion_reason"
  | .ruleLintSuppression => "rules.lint_suppression"
  | .ruleLoosenedSettings => "rules.loosened_settings"
  | .ruleFunctionSizeTool => "rules.function_size_tool"

def scopeAt (j : Json) (key : String) : Except String Scope := do
  scopeOfString (← j.getObjValAs? String key)

def settingsOfJson (j : Json) : Except String Settings := do
  let c ← j.getObjVal? "coverage"
  let m ← j.getObjVal? "mutation"
  let z ← j.getObjVal? "function_size"
  let r ← j.getObjVal? "rules"
  return {
    covTask := ← scopeAt c "task", covFinal := ← scopeAt c "final",
    mutTask := ← scopeAt m "task", mutFinal := ← scopeAt m "final",
    threshold := ← c.getObjValAs? Nat "threshold",
    limits := {
      complexity := ← z.getObjValAs? Nat "complexity",
      statements := ← z.getObjValAs? Nat "statements",
      arguments := ← z.getObjValAs? Nat "arguments",
      nesting := ← z.getObjValAs? Nat "nesting" },
    rules := {
      exclusionReason := ← r.getObjValAs? Bool "exclusion_reason",
      lintSuppression := ← r.getObjValAs? Bool "lint_suppression",
      loosenedSettings := ← r.getObjValAs? Bool "loosened_settings",
      functionSizeTool := ← r.getObjValAs? Bool "function_size_tool" } }

def settingsToJson (s : Settings) : Json :=
  Json.mkObj [
    ("coverage", Json.mkObj [
      ("task", Json.str (scopeToString s.covTask)),
      ("final", Json.str (scopeToString s.covFinal)),
      ("threshold", toJson s.threshold)]),
    ("mutation", Json.mkObj [
      ("task", Json.str (scopeToString s.mutTask)),
      ("final", Json.str (scopeToString s.mutFinal))]),
    ("function_size", Json.mkObj [
      ("complexity", toJson s.limits.complexity),
      ("statements", toJson s.limits.statements),
      ("arguments", toJson s.limits.arguments),
      ("nesting", toJson s.limits.nesting)]),
    ("rules", Json.mkObj [
      ("exclusion_reason", Json.bool s.rules.exclusionReason),
      ("lint_suppression", Json.bool s.rules.lintSuppression),
      ("loosened_settings", Json.bool s.rules.loosenedSettings),
      ("function_size_tool", Json.bool s.rules.functionSizeTool)])]

def fnOfJson (j : Json) : Except String Fn := do
  return { changed := ← j.getObjValAs? Bool "changed", over := ← j.getObjValAs? Nat "over" }

def exclusionOfJson (j : Json) : Except String Exclusion := do
  return {
    kind := ← kindOfString (← j.getObjValAs? String "kind"),
    isNew := ← j.getObjValAs? Bool "is_new",
    hasReason := ← j.getObjValAs? Bool "has_reason" }

def exclusionToJson (e : Exclusion) : Json :=
  Json.mkObj [
    ("kind", Json.str (kindToString e.kind)),
    ("is_new", Json.bool e.isNew),
    ("has_reason", Json.bool e.hasReason)]

def factsOfJson (j : Json) : Except String Facts := do
  let fns ← (← j.getObjValAs? (Array Json) "fns").toList.mapM fnOfJson
  let exclusions ← (← j.getObjValAs? (Array Json) "exclusions").toList.mapM exclusionOfJson
  return {
    covTool := ← j.getObjValAs? Bool "cov_tool",
    mutTool := ← j.getObjValAs? Bool "mut_tool",
    sizeTool := ← j.getObjValAs? Bool "size_tool",
    covUnreadable := ← j.getObjValAs? Bool "cov_unreadable",
    mutUnreadable := ← j.getObjValAs? Bool "mut_unreadable",
    sizeUnreadable := ← j.getObjValAs? Bool "size_unreadable",
    covered := ← j.getObjValAs? Nat "covered",
    total := ← j.getObjValAs? Nat "total",
    survivors := ← j.getObjValAs? Nat "survivors",
    fns := fns,
    exclusions := exclusions }

def targetToJson (s : Settings) (p : Phase) (f : Facts) : Json :=
  Json.mkObj [
    ("reasons", Json.arr ((judge s p f).map (fun r => Json.str (reasonToString r))).toArray),
    ("listed", Json.arr ((listed s.rules f.exclusions).map exclusionToJson).toArray)]

def handle : OracleLib.Handler Unit := fun _ op j => do
  match op with
  | "judge" =>
    let s ← settingsOfJson (← j.getObjVal? "settings")
    let p ← phaseOfString (← j.getObjValAs? String "phase")
    let fs ← (← j.getObjValAs? (Array Json) "targets").toList.mapM factsOfJson
    return ((), Json.mkObj [
      ("passed", Json.bool (passedAll s p fs)),
      ("targets", Json.arr (fs.map (targetToJson s p)).toArray)])
  | "loosened" =>
    let o ← settingsOfJson (← j.getObjVal? "old")
    let n ← settingsOfJson (← j.getObjVal? "new")
    return ((), Json.mkObj [
      ("changes", Json.arr ((loosened o n).map (fun c => Json.str (changeToString c))).toArray)])
  | "defaults" =>
    return ((), Json.mkObj [("settings", settingsToJson defaults)])
  | _ => throw s!"知らない操作: {op}"

end QualityGate.Oracle

def main : IO Unit := OracleLib.run () QualityGate.Oracle.handle
