import Models.QualityGate.Defs

/-!
# 品質の確かめのモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace QualityGate

/-- ミューテーションテストをはかる検証では、見逃しが 1 つでもあれば、ほかの値がどうであっても合格にならない。
    その検証の範囲が「なし」でなく、`survivors` が 1 以上なら、`passed` は偽。 -/
theorem survivors_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (mutScope s p) = true) (h : 0 < f.survivors) :
    passed s p f = false := by
  sorry

/-- カバレッジをはかる検証では、通った行の割合が基準を下回れば、ほかの値がどうであっても合格にならない。
    その検証の範囲が「なし」でなく、`covered * 100 < threshold * total` なら、`passed` は偽。 -/
theorem coverage_below_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (covScope s p) = true) (h : f.covered * 100 < s.threshold * f.total) :
    passed s p f = false := by
  sorry

/-- カバレッジが基準に届いていれば、カバレッジの不足は不合格の理由にならない。
    `threshold * total ≤ covered * 100` なら、理由の並びに `coverageBelow` は無い。 -/
theorem coverage_met_no_reason (s : Settings) (p : Phase) (f : Facts)
    (h : s.threshold * f.total ≤ f.covered * 100) :
    Reason.coverageBelow ∉ judge s p f := by
  sorry

/-- カバレッジの範囲が「なし」の検証では、カバレッジの値は判定に使わない。
    その検証の範囲が `skip` なら、通った行・数えられる行・確かめられなかったかを別の値に替えても、カバレッジの理由は同じ。 -/
theorem skip_ignores_coverage (s : Settings) (p : Phase) (f : Facts) (c t : Nat) (u : Bool)
    (h : covScope s p = Scope.skip) :
    covReasons s p { f with covered := c, total := t, covUnreadable := u } = covReasons s p f := by
  sorry

/-- ミューテーションテストの範囲が「なし」の検証では、見逃しの数は判定に使わない。
    その検証の範囲が `skip` なら、見逃しの数と確かめられなかったかを別の値に替えても、ミューテーションテストの理由は同じ。 -/
theorem skip_ignores_mutation (s : Settings) (p : Phase) (f : Facts) (n : Nat) (u : Bool)
    (h : mutScope s p = Scope.skip) :
    mutReasons s p { f with survivors := n, mutUnreadable := u } = mutReasons s p f := by
  sorry

/-- はかる設定なのに道具が無ければ、どちらの検証でも合格にならない。
    カバレッジ(またはミューテーションテスト)の範囲が、タスクの検証か最終の検証のどちらかで「なし」でなく、その道具が無ければ、`passed` は偽。 -/
theorem tool_missing_fail (s : Settings) (p : Phase) (f : Facts) :
    ((measured s.covTask = true ∨ measured s.covFinal = true) → f.covTool = false →
      passed s p f = false) ∧
    ((measured s.mutTask = true ∨ measured s.mutFinal = true) → f.mutTool = false →
      passed s p f = false) := by
  sorry

/-- どちらの検証でも「なし」の計測は、道具が無くても、結果がどうであっても、不合格の理由を出さない。
    タスクの検証も最終の検証も `skip` なら、その計測の理由は空。 -/
theorem skipped_everywhere_no_reason (s : Settings) (p : Phase) (f : Facts) :
    (s.covTask = Scope.skip → s.covFinal = Scope.skip → covReasons s p f = []) ∧
    (s.mutTask = Scope.skip → s.mutFinal = Scope.skip → mutReasons s p f = []) := by
  sorry

/-- はかる検証で、道具の結果から確かめられなければ、合格にならない(はかった物が無いことを合格にしない)。
    その検証の範囲が「なし」でなく、`covUnreadable`(または `mutUnreadable`)が真なら、`passed` は偽。関数の大きさは、道具があって `sizeUnreadable` が真なら、決まりの設定によらず `passed` は偽。 -/
theorem unreadable_fail (s : Settings) (p : Phase) (f : Facts) :
    (measured (covScope s p) = true → f.covUnreadable = true → passed s p f = false) ∧
    (measured (mutScope s p) = true → f.mutUnreadable = true → passed s p f = false) ∧
    (f.sizeTool = true → f.sizeUnreadable = true → passed s p f = false) := by
  sorry

/-- 変えた関数が上限を 1 つでも超えていれば、合格にならない。
    道具があり、`changed` が真で `over` が 1 以上の関数が並びにあれば、`passed` は偽。 -/
theorem large_changed_fn_fail (s : Settings) (p : Phase) (f : Facts) (fn : Fn)
    (ht : f.sizeTool = true) (hm : fn ∈ f.fns) (hc : fn.changed = true) (ho : 0 < fn.over) :
    passed s p f = false := by
  sorry

/-- 変えていない関数の大きさは、判定に使わない。
    関数の並びから変えていない関数を除いても、関数の大きさの理由は同じ。 -/
theorem unchanged_fns_ignored (s : Settings) (f : Facts) :
    sizeReasons s { f with fns := f.fns.filter (fun fn => fn.changed) } = sizeReasons s f := by
  sorry

/-- 関数の大きさをはかる道具が無いとき、決まりが有効なら合格にならず、無効なら関数の大きさの理由を出さない。
    `sizeTool` が偽のとき、`functionSizeTool` が真なら `passed` は偽、偽なら関数の大きさの理由は空。 -/
theorem size_tool_missing (s : Settings) (p : Phase) (f : Facts) (ht : f.sizeTool = false) :
    (s.rules.functionSizeTool = true → passed s p f = false) ∧
    (s.rules.functionSizeTool = false → sizeReasons s f = []) := by
  sorry

/-- 理由の無い除外コメントが新しく足されていれば、決まりが有効なら合格にならない。
    `exclusionReason` が真で、新しく、理由が無く、数える除外コメントが並びにあれば、`passed` は偽。 -/
theorem unexplained_exclusion_fail (s : Settings) (p : Phase) (f : Facts) (e : Exclusion)
    (hr : s.rules.exclusionReason = true) (hm : e ∈ f.exclusions)
    (hn : e.isNew = true) (hh : e.hasReason = false) (hc : counted s.rules e = true) :
    passed s p f = false := by
  sorry

/-- 新しく足された除外コメントの全部に理由が書いてあれば、除外コメントは不合格の理由にならない。
    新しい除外コメントがどれも `hasReason` なら、除外コメントの理由は空。 -/
theorem explained_exclusions_pass (s : Settings) (f : Facts)
    (h : ∀ e ∈ f.exclusions, e.isNew = true → e.hasReason = true) :
    exclusionReasons s f = [] := by
  sorry

/-- 前からある除外コメントは、判定にも一覧にも入れない。
    除外コメントの並びから新しくない物を除いても、除外コメントの理由は同じで、一覧に載る物はどれも新しい。 -/
theorem old_exclusions_ignored (s : Settings) (f : Facts) :
    exclusionReasons s { f with exclusions := f.exclusions.filter (fun e => e.isNew) } =
      exclusionReasons s f ∧
    ∀ e ∈ listed s.rules f.exclusions, e.isNew = true := by
  sorry

/-- 関数の大きさの検査を止めるコメントは、決まりが有効なら一覧に載り、無効なら判定にも一覧にも入れない。
    種類が `lint` で新しいコメントは、`lintSuppression` が真なら一覧に載る。偽なら、`unexplained` は偽で、一覧に載らない。 -/
theorem lint_suppression_rule (r : Rules) (es : List Exclusion) (e : Exclusion)
    (hk : e.kind = Kind.lint) (hm : e ∈ es) (hn : e.isNew = true) :
    (r.lintSuppression = true → e ∈ listed r es) ∧
    (r.lintSuppression = false → unexplained r e = false ∧ e ∉ listed r es) := by
  sorry

/-- 「理由の無い除外コメントを不合格にする」決まりが無効なら、除外コメントは不合格の理由にならない。
    `exclusionReason` が偽なら、除外コメントの理由は空。 -/
theorem reason_rule_off (s : Settings) (f : Facts) (h : s.rules.exclusionReason = false) :
    exclusionReasons s f = [] := by
  sorry

/-- 対象が複数あるとき、1 つでも不合格なら全体は合格にならない。
    並びの中の対象 `f` の `passed` が偽なら、`passedAll` は偽。 -/
theorem one_target_fails_all (s : Settings) (p : Phase) (fs : List Facts) (f : Facts)
    (hm : f ∈ fs) (h : passed s p f = false) :
    passedAll s p fs = false := by
  sorry

/-- 設定が変わっていなければ、基準を緩めた変更は 1 つも挙がらない。
    同じ設定どうしを比べると、`loosened` は空。 -/
theorem loosened_same (s : Settings) :
    loosened s s = [] := by
  sorry

/-- カバレッジの基準を下げると、基準を緩めた変更に挙がる。上げるか同じなら挙がらない。
    前の設定で決まりが有効なとき、`n.threshold < o.threshold` なら `threshold` が挙がる。`o.threshold ≤ n.threshold` なら挙がらない。 -/
theorem threshold_change_listed (o n : Settings) :
    (o.rules.loosenedSettings = true → n.threshold < o.threshold →
      Change.threshold ∈ loosened o n) ∧
    (o.threshold ≤ n.threshold → Change.threshold ∉ loosened o n) := by
  sorry

/-- はかっていた計測を「なし」にすると、基準を緩めた変更に挙がる。
    前の設定で決まりが有効なとき、4 つの範囲のどれについても、前が「なし」でなく今が `skip` なら、その範囲の変更が挙がる。 -/
theorem scope_skipped_listed (o n : Settings) (h : o.rules.loosenedSettings = true) :
    (measured o.covTask = true → n.covTask = Scope.skip → Change.coverageTask ∈ loosened o n) ∧
    (measured o.covFinal = true → n.covFinal = Scope.skip → Change.coverageFinal ∈ loosened o n) ∧
    (measured o.mutTask = true → n.mutTask = Scope.skip → Change.mutationTask ∈ loosened o n) ∧
    (measured o.mutFinal = true → n.mutFinal = Scope.skip → Change.mutationFinal ∈ loosened o n) := by
  sorry

/-- 決まりを無効にすると、基準を緩めた変更に挙がる。「基準を緩めた変更を報告に出す」決まり自身を無効にしたときも挙がる。
    前の設定で `loosenedSettings` が真で今が偽なら、`ruleLoosenedSettings` が挙がる。 -/
theorem rule_disabled_listed (o n : Settings)
    (h : o.rules.loosenedSettings = true) (hn : n.rules.loosenedSettings = false) :
    Change.ruleLoosenedSettings ∈ loosened o n := by
  sorry

end QualityGate
