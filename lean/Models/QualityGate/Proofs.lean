import Models.QualityGate.Defs

/-!
# 品質の確かめのモデル: 条件の証明

`Statements.lean` と同じ名前・同じ文の定理と、その証明。条件の説明は `Statements.lean` にある。
-/

namespace QualityGate

theorem passed_iff (s : Settings) (p : Phase) (f : Facts) :
    passed s p f = true ↔
      covReasons s p f = [] ∧ mutReasons s p f = [] ∧ sizeReasons s f = [] ∧
        exclusionReasons s f = [] := by
  simp [passed, judge, List.isEmpty_iff]

theorem fail_of_cov (s : Settings) (p : Phase) (f : Facts) (h : covReasons s p f ≠ []) :
    passed s p f = false := by
  cases hp : passed s p f
  · rfl
  · exact absurd ((passed_iff s p f).mp hp).1 h

theorem fail_of_mut (s : Settings) (p : Phase) (f : Facts) (h : mutReasons s p f ≠ []) :
    passed s p f = false := by
  cases hp : passed s p f
  · rfl
  · exact absurd ((passed_iff s p f).mp hp).2.1 h

theorem fail_of_size (s : Settings) (p : Phase) (f : Facts) (h : sizeReasons s f ≠ []) :
    passed s p f = false := by
  cases hp : passed s p f
  · rfl
  · exact absurd ((passed_iff s p f).mp hp).2.2.1 h

theorem fail_of_excl (s : Settings) (p : Phase) (f : Facts) (h : exclusionReasons s f ≠ []) :
    passed s p f = false := by
  cases hp : passed s p f
  · rfl
  · exact absurd ((passed_iff s p f).mp hp).2.2.2 h

theorem survivors_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (mutScope s p) = true) (h : 0 < f.survivors) :
    passed s p f = false := by
  apply fail_of_mut
  have hm : (measured s.mutTask || measured s.mutFinal) = true := by
    cases p <;> simp_all [mutScope]
  unfold mutReasons
  simp only [hm, hs, h]
  cases f.mutTool <;> cases f.mutUnreadable <;> simp

theorem coverage_below_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (covScope s p) = true) (h : f.covered * 100 < s.threshold * f.total) :
    passed s p f = false := by
  apply fail_of_cov
  have hm : (measured s.covTask || measured s.covFinal) = true := by
    cases p <;> simp_all [covScope]
  unfold covReasons
  simp only [hm, hs, h]
  cases f.covTool <;> cases f.covUnreadable <;> simp

theorem coverage_met_no_reason (s : Settings) (p : Phase) (f : Facts)
    (h : s.threshold * f.total ≤ f.covered * 100) :
    Reason.coverageBelow ∉ judge s p f := by
  have hn : ¬ f.covered * 100 < s.threshold * f.total := Nat.not_lt.mpr h
  have hc : Reason.coverageBelow ∉ covReasons s p f := by
    simp only [covReasons, hn, ite_false]
    repeat' split
    all_goals simp
  have hm : Reason.coverageBelow ∉ mutReasons s p f := by
    unfold mutReasons
    repeat' split
    all_goals simp
  have hz : Reason.coverageBelow ∉ sizeReasons s f := by
    unfold sizeReasons
    repeat' split
    all_goals simp
  have he : Reason.coverageBelow ∉ exclusionReasons s f := by
    unfold exclusionReasons
    repeat' split
    all_goals simp
  simp [judge, hc, hm, hz, he]

theorem skip_ignores_coverage (s : Settings) (p : Phase) (f : Facts) (c t : Nat) (u : Bool)
    (h : covScope s p = Scope.skip) :
    covReasons s p { f with covered := c, total := t, covUnreadable := u } = covReasons s p f := by
  simp [covReasons, h, measured]

theorem skip_ignores_mutation (s : Settings) (p : Phase) (f : Facts) (n : Nat) (u : Bool)
    (h : mutScope s p = Scope.skip) :
    mutReasons s p { f with survivors := n, mutUnreadable := u } = mutReasons s p f := by
  simp [mutReasons, h, measured]

theorem tool_missing_fail (s : Settings) (p : Phase) (f : Facts) :
    ((measured s.covTask = true ∨ measured s.covFinal = true) → f.covTool = false →
      passed s p f = false) ∧
    ((measured s.mutTask = true ∨ measured s.mutFinal = true) → f.mutTool = false →
      passed s p f = false) := by
  constructor
  · intro hm ht
    apply fail_of_cov
    have hm' : (measured s.covTask || measured s.covFinal) = true := by
      rcases hm with h | h <;> simp [h]
    simp [covReasons, hm', ht]
  · intro hm ht
    apply fail_of_mut
    have hm' : (measured s.mutTask || measured s.mutFinal) = true := by
      rcases hm with h | h <;> simp [h]
    simp [mutReasons, hm', ht]

theorem skipped_everywhere_no_reason (s : Settings) (p : Phase) (f : Facts) :
    (s.covTask = Scope.skip → s.covFinal = Scope.skip → covReasons s p f = []) ∧
    (s.mutTask = Scope.skip → s.mutFinal = Scope.skip → mutReasons s p f = []) := by
  constructor
  · intro h1 h2
    simp [covReasons, h1, h2, measured]
  · intro h1 h2
    simp [mutReasons, h1, h2, measured]

theorem unreadable_fail (s : Settings) (p : Phase) (f : Facts) :
    (measured (covScope s p) = true → f.covUnreadable = true → passed s p f = false) ∧
    (measured (mutScope s p) = true → f.mutUnreadable = true → passed s p f = false) ∧
    (f.sizeTool = true → f.sizeUnreadable = true → passed s p f = false) := by
  refine ⟨?_, ?_, ?_⟩
  · intro hs hu
    apply fail_of_cov
    have hm : (measured s.covTask || measured s.covFinal) = true := by
      cases p <;> simp_all [covScope]
    unfold covReasons
    simp only [hm, hs, hu]
    cases f.covTool <;> simp
  · intro hs hu
    apply fail_of_mut
    have hm : (measured s.mutTask || measured s.mutFinal) = true := by
      cases p <;> simp_all [mutScope]
    unfold mutReasons
    simp only [hm, hs, hu]
    cases f.mutTool <;> simp
  · intro ht hu
    apply fail_of_size
    simp [sizeReasons, ht, hu]

theorem large_changed_fn_fail (s : Settings) (p : Phase) (f : Facts) (fn : Fn)
    (ht : f.sizeTool = true) (hm : fn ∈ f.fns) (hc : fn.changed = true) (ho : 0 < fn.over) :
    passed s p f = false := by
  apply fail_of_size
  have ha : f.fns.any tooLarge = true :=
    List.any_eq_true.mpr ⟨fn, hm, by simp [tooLarge, hc, ho]⟩
  cases hu : f.sizeUnreadable <;> simp [sizeReasons, ht, ha, hu]

theorem unchanged_fns_ignored (s : Settings) (f : Facts) :
    sizeReasons s { f with fns := f.fns.filter (fun fn => fn.changed) } = sizeReasons s f := by
  have ha : (f.fns.filter (fun fn => fn.changed)).any tooLarge = f.fns.any tooLarge := by
    rw [List.any_filter]
    congr 1
    funext fn
    simp only [tooLarge]
    cases fn.changed <;> simp
  simp [sizeReasons, ha]

theorem size_tool_missing (s : Settings) (p : Phase) (f : Facts) (ht : f.sizeTool = false) :
    (s.rules.functionSizeTool = true → passed s p f = false) ∧
    (s.rules.functionSizeTool = false → sizeReasons s f = []) := by
  constructor
  · intro hr
    apply fail_of_size
    simp [sizeReasons, ht, hr]
  · intro hr
    simp [sizeReasons, ht, hr]

theorem unexplained_exclusion_fail (s : Settings) (p : Phase) (f : Facts) (e : Exclusion)
    (hr : s.rules.exclusionReason = true) (hm : e ∈ f.exclusions)
    (hn : e.isNew = true) (hh : e.hasReason = false) (hc : counted s.rules e = true) :
    passed s p f = false := by
  apply fail_of_excl
  have ha : f.exclusions.any (unexplained s.rules) = true :=
    List.any_eq_true.mpr ⟨e, hm, by simp [unexplained, hn, hh, hc]⟩
  simp [exclusionReasons, hr, ha]

theorem explained_exclusions_pass (s : Settings) (f : Facts)
    (h : ∀ e ∈ f.exclusions, e.isNew = true → e.hasReason = true) :
    exclusionReasons s f = [] := by
  have ha : f.exclusions.any (unexplained s.rules) = false := by
    apply List.any_eq_false.mpr
    intro e he
    cases hn : e.isNew
    · simp [unexplained, hn]
    · simp [unexplained, hn, h e he hn]
  simp [exclusionReasons, ha]

theorem old_exclusions_ignored (s : Settings) (f : Facts) :
    exclusionReasons s { f with exclusions := f.exclusions.filter (fun e => e.isNew) } =
      exclusionReasons s f ∧
    ∀ e ∈ listed s.rules f.exclusions, e.isNew = true := by
  constructor
  · have ha : (f.exclusions.filter (fun e => e.isNew)).any (unexplained s.rules) =
        f.exclusions.any (unexplained s.rules) := by
      rw [List.any_filter]
      congr 1
      funext e
      simp only [unexplained]
      cases e.isNew <;> simp
    simp [exclusionReasons, ha]
  · intro e he
    simp only [listed, List.mem_filter, Bool.and_eq_true] at he
    exact he.2.1

theorem lint_suppression_rule (r : Rules) (es : List Exclusion) (e : Exclusion)
    (hk : e.kind = Kind.lint) (hm : e ∈ es) (hn : e.isNew = true) :
    (r.lintSuppression = true → e ∈ listed r es) ∧
    (r.lintSuppression = false → unexplained r e = false ∧ e ∉ listed r es) := by
  constructor
  · intro hr
    simp [listed, List.mem_filter, hm, hn, counted, hk, hr]
  · intro hr
    constructor
    · simp [unexplained, counted, hk, hr]
    · simp [listed, List.mem_filter, counted, hk, hr]

theorem reason_rule_off (s : Settings) (f : Facts) (h : s.rules.exclusionReason = false) :
    exclusionReasons s f = [] := by
  simp [exclusionReasons, h]

theorem one_target_fails_all (s : Settings) (p : Phase) (fs : List Facts) (f : Facts)
    (hm : f ∈ fs) (h : passed s p f = false) :
    passedAll s p fs = false := by
  cases ha : passedAll s p fs
  · rfl
  · have := List.all_eq_true.mp ha f hm
    rw [h] at this
    cases this

theorem weaker_same (x : Scope) : weaker x x = false := by
  cases x <;> rfl

theorem loosened_same (s : Settings) :
    loosened s s = [] := by
  unfold loosened
  cases s.rules.loosenedSettings <;>
    cases s.rules.exclusionReason <;> cases s.rules.lintSuppression <;>
    cases s.rules.functionSizeTool <;> simp [note, weaker_same]

theorem mem_note (b : Bool) (c d : Change) : d ∈ note b c ↔ b = true ∧ d = c := by
  cases b <;> simp [note]

theorem threshold_change_listed (o n : Settings) :
    (o.rules.loosenedSettings = true → n.threshold < o.threshold →
      Change.threshold ∈ loosened o n) ∧
    (o.threshold ≤ n.threshold → Change.threshold ∉ loosened o n) := by
  constructor
  · intro hr hl
    simp [loosened, hr, mem_note, hl]
  · intro hl
    have hn : ¬ n.threshold < o.threshold := Nat.not_lt.mpr hl
    unfold loosened
    cases o.rules.loosenedSettings <;> simp [mem_note, hn]

theorem weaker_skip (x : Scope) (h : measured x = true) : weaker x Scope.skip = true := by
  cases x <;> simp_all [measured, weaker]

theorem scope_skipped_listed (o n : Settings) (h : o.rules.loosenedSettings = true) :
    (measured o.covTask = true → n.covTask = Scope.skip → Change.coverageTask ∈ loosened o n) ∧
    (measured o.covFinal = true → n.covFinal = Scope.skip → Change.coverageFinal ∈ loosened o n) ∧
    (measured o.mutTask = true → n.mutTask = Scope.skip → Change.mutationTask ∈ loosened o n) ∧
    (measured o.mutFinal = true → n.mutFinal = Scope.skip → Change.mutationFinal ∈ loosened o n) := by
  refine ⟨?_, ?_, ?_, ?_⟩ <;> intro hm hs <;>
    simp [loosened, h, mem_note, hs, weaker_skip _ hm]

theorem rule_disabled_listed (o n : Settings)
    (h : o.rules.loosenedSettings = true) (hn : n.rules.loosenedSettings = false) :
    Change.ruleLoosenedSettings ∈ loosened o n := by
  simp [loosened, h, hn, mem_note]

end QualityGate
