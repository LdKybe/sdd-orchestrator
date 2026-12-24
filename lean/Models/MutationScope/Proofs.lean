import Models.MutationScope.Defs

/-!
# ミューテーションテストの範囲のモデル: 条件の証明

`Statements.lean` と同じ名前・同じ文の定理を証明する。
-/

namespace MutationScope

theorem added_line_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (line : Nat) (hg : g ∈ fs) (hl : line ∈ added) (h1 : g.first ≤ line) (h2 : line ≤ g.last) :
    g.id ∈ select added cuts fs := by
  have hc : changed added cuts g = true := by
    have : added.any (holds g) = true := List.any_eq_true.mpr ⟨line, hl, by simp [holds, h1, h2]⟩
    simp [changed, this]
  exact List.mem_map.mpr ⟨g, List.mem_filter.mpr ⟨hg, hc⟩, rfl⟩

theorem cut_inside_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after + 1 ≤ g.last) :
    g.id ∈ select added cuts fs := by
  have hlt : c.after < g.last := h2
  have hch : changed added cuts g = true := by
    have : cuts.any (cutIn g) = true := List.any_eq_true.mpr ⟨c, hc, by simp [cutIn, h1, hlt]⟩
    simp [changed, this]
  exact List.mem_map.mpr ⟨g, List.mem_filter.mpr ⟨hg, hch⟩, rfl⟩

theorem cut_tail_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after ≤ g.reach)
    (h3 : g.indent < c.indent) :
    g.id ∈ select added cuts fs := by
  have hch : changed added cuts g = true := by
    have : cuts.any (cutIn g) = true := List.any_eq_true.mpr ⟨c, hc, by simp [cutIn, h1, h2, h3]⟩
    simp [changed, this]
  exact List.mem_map.mpr ⟨g, List.mem_filter.mpr ⟨hg, hch⟩, rfl⟩

theorem other_function_out (added : List Nat) (cuts : List Cut) (f g : Fn)
    (hf : f.last ≤ f.reach) (hg : g.last ≤ g.reach)
    (hd : f.reach < g.first ∨ g.reach < f.first)
    (ha : ∀ l ∈ added, f.first ≤ l ∧ l ≤ f.last)
    (hc : ∀ c ∈ cuts, f.first ≤ c.after ∧ c.after ≤ f.reach) :
    changed added cuts g = false := by
  have h1 : added.any (holds g) = false := by
    rw [List.any_eq_false]
    intro l hl
    have := ha l hl
    simp only [holds, Bool.and_eq_true, decide_eq_true_eq]
    omega
  have h2 : cuts.any (cutIn g) = false := by
    rw [List.any_eq_false]
    intro c hcm
    have := hc c hcm
    simp only [cutIn, Bool.and_eq_true, Bool.or_eq_true, decide_eq_true_eq]
    omega
  simp [changed, h1, h2]

theorem cut_between_out (cuts : List Cut) (f g : Fn)
    (hc : ∀ c ∈ cuts, f.last ≤ c.after ∧ c.after < g.first ∧ c.indent ≤ f.indent) :
    changed [] cuts f = false ∧ changed [] cuts g = false := by
  have h1 : cuts.any (cutIn f) = false := by
    rw [List.any_eq_false]
    intro c hcm
    have := hc c hcm
    simp only [cutIn, Bool.and_eq_true, Bool.or_eq_true, decide_eq_true_eq]
    omega
  have h2 : cuts.any (cutIn g) = false := by
    rw [List.any_eq_false]
    intro c hcm
    have := hc c hcm
    simp only [cutIn, Bool.and_eq_true, Bool.or_eq_true, decide_eq_true_eq]
    omega
  exact ⟨by simp [changed, h1], by simp [changed, h2]⟩

theorem only_changed_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (i : Nat)
    (h : i ∈ select added cuts fs) :
    ∃ g ∈ fs, g.id = i ∧ changed added cuts g = true := by
  obtain ⟨g, hg, hi⟩ := List.mem_map.mp h
  exact ⟨g, (List.mem_filter.mp hg).1, hi, (List.mem_filter.mp hg).2⟩

theorem missing_unreadable (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hn : m.result = none) :
    tally range ms = Tally.unreadable := by
  have hany : (ms.filter (fun m => range.contains m.fn)).any (fun m => m.result.isNone) = true :=
    List.any_eq_true.mpr ⟨m, List.mem_filter.mpr ⟨hm, hr⟩, by simp [hn]⟩
  simp only [tally]
  split
  · rfl
  · contradiction

theorem empty_range_measured (range : List Nat) (ms : List Mutant)
    (h : ∀ m ∈ ms, range.contains m.fn = false) :
    tally range ms = Tally.measured 0 0 := by
  have hnil : ms.filter (fun m => range.contains m.fn) = [] := by
    rw [List.filter_eq_nil_iff]
    intro m hm
    simpa using h m hm
  simp only [tally, hnil]
  rfl

theorem outside_ignored (range : List Nat) (ms others : List Mutant)
    (h : ∀ m ∈ others, range.contains m.fn = false) :
    tally range (ms ++ others) = tally range ms := by
  have hnil : others.filter (fun m => range.contains m.fn) = [] := by
    rw [List.filter_eq_nil_iff]
    intro m hm
    simpa using h m hm
  simp only [tally, List.filter_append, hnil, List.append_nil]

theorem missed_counted (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hs : m.result = some Status.missed) :
    tally range ms = Tally.unreadable ∨ ∃ s k, tally range ms = Tally.measured s k ∧ 1 ≤ s := by
  simp only [tally]
  split
  · exact Or.inl rfl
  · refine Or.inr ⟨_, _, rfl, ?_⟩
    apply List.countP_pos_iff.mpr
    exact ⟨m, List.mem_filter.mpr ⟨hm, hr⟩, by simp [hasResult, hs]⟩

end MutationScope
