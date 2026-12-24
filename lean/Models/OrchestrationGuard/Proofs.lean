import Models.OrchestrationGuard.Defs

/-!
# 統括の役ごとの道具の制限のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。補題は条件の証明のための物。
-/

namespace OrchestrationGuard

theorem orchestrator_is_marked_main (t : Option String) (m : Bool) :
    actor t m = .orchestrator ↔ t = none ∧ m = true := by
  cases t with
  | none => cases m <;> simp [actor]
  | some s =>
    simp only [actor]
    cases roleOf s <;> simp

theorem orchestrator_cannot_edit (p : List String) :
    judge .orchestrator (.write p) = .denyTool ∧ judge .orchestrator .command = .denyTool := by
  simp [judge]

theorem orchestrator_calls_every_role (r : Role) :
    judge .orchestrator (.spawn (some r)) = .allow := by
  simp [judge]

theorem manager_calls_team (t : Role) :
    judge (.role .manager) (.spawn (some t)) = .allow ↔ team t = true := by
  cases t <;> simp [judge, team]

theorem role_called_only_from_above (a : Actor) (t : Role)
    (h : judge a (.spawn (some t)) = .allow) :
    a = .orchestrator ∨ a = .plain ∨ (a = .role .manager ∧ team t = true) := by
  cases a with
  | orchestrator => simp
  | plain => simp
  | helper => simp [judge] at h
  | role r =>
    cases r <;> cases t <;> simp [judge, team] at h ⊢

theorem team_calls_helpers (r : Role) (h : team r = true) :
    judge (.role r) (.spawn none) = .allow := by
  cases r <;> simp [judge, helpers, team] at h ⊢

/-- QA の記録のフォルダの形が途中にある並びは、`scan qaHead` が真。 -/
theorem scan_qa (pre rest : List String) (s : String) :
    scan qaHead (pre ++ ".kiro" :: "specs" :: s :: "qa" :: rest) = true := by
  induction pre with
  | nil => simp [scan, qaHead]
  | cons x xs ih => simp [scan, ih]

theorem qa_anywhere (pre rest : List String) (s : String) :
    area (pre ++ ".kiro" :: "specs" :: s :: "qa" :: rest) = .qa := by
  simp [area, scan_qa]

theorem manager_and_designer_write_qa (p : List String) (h : area p = .qa) :
    judge (.role .manager) (.write p) = .allow ∧ judge (.role .designer) (.write p) = .allow := by
  simp [judge, writeVerdict, h]

theorem manager_writes_only_qa (p : List String)
    (h : judge (.role .manager) (.write p) = .allow) : area p = .qa := by
  cases ha : area p <;> simp [judge, writeVerdict, ha] at h ⊢

theorem implementer_writes_elsewhere (p : List String) :
    judge (.role .implementer) (.write p) = .allow ↔ area p = .elsewhere := by
  cases ha : area p <;> simp [judge, writeVerdict, ha]

theorem other_roles_write_anywhere (r : Role) (p : List String)
    (hm : r ≠ .manager) (hi : r ≠ .implementer) :
    judge (.role r) (.write p) = .allow := by
  cases r <;> simp [judge, writeVerdict] at hm hi ⊢

theorem other_tools_pass (a : Actor) :
    judge a .other = .allow := by
  cases a <;> simp [judge]

theorem plain_untouched (c : Call) :
    judge .plain c = .allow := by
  cases c <;> simp [judge]

end OrchestrationGuard
