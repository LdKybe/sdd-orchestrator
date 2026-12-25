import Models.VerificationRecord.Defs

/-!
# 検査の記録のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理は、条件の証明のためだけに置く。
-/

namespace VerificationRecord

theorem reuseOrRun_reuse {c : Check} {v : View} {records : List Record} {r : Record}
    (h : reuseOrRun c v records = .reuse r) :
    r ∈ records ∧ keyOf c v = some r.key ∧ r.judged = true ∧ r.made = v.made := by
  unfold reuseOrRun at h
  split at h
  · rename_i q hp
    injection h with h
    subst h
    have hu := List.find?_some hp
    simp only [usable, Bool.and_eq_true, decide_eq_true_eq] at hu
    exact ⟨List.mem_reverse.mp (List.mem_of_find?_eq_some hp), hu.1.1, hu.1.2, hu.2⟩
  · cases h

theorem start_reuse {c : Check} {fresh : Bool} {v : View} {running : List Key} {records : List Record} {r : Record}
    (h : start c fresh v running records = .reuse r) :
    (fresh || c.always) = false ∧ running.any (fun k => decide (keyOf c v = some k)) = false ∧
      reuseOrRun c v records = .reuse r := by
  unfold start at h
  split at h
  · cases h
  · rename_i h1
    split at h
    · cases h
    · rename_i h2
      exact ⟨by simpa using h1, by simpa using h2, h⟩

theorem mem_key {c : Check} {v : View} {k : Key} {f : File} (hk : keyOf c v = some k) (hs : c.scope f.path = true) :
    f ∈ k.files ↔ f ∈ v.files := by
  unfold keyOf at hk
  split at hk
  · injection hk with hk
    rw [← hk]
    simp [inputsOf, hs]
  · cases hk

theorem replay_origin (events : List Event) (records : List Record) (r : Record)
    (h : r ∈ events.foldl record records) :
    r ∈ records ∨ ∃ d before after, Event.finished r.id d before after r.code r.judged ∈ events ∧
      keyOf d before = some r.key ∧ keyOf d after = some r.key := by
  induction events generalizing records with
  | nil => exact Or.inl h
  | cons e es ih =>
    rcases ih (record records e) h with hr | ⟨d, b, a, he, h1, h2⟩
    · cases e with
      | killed c b => exact Or.inl hr
      | finished i c b a code judged =>
        cases hb : keyOf c b with
        | none =>
          simp only [record, hb] at hr
          exact Or.inl hr
        | some k =>
          by_cases ha : keyOf c a = some k
          · simp only [record, hb, ha, ite_true] at hr
            rcases List.mem_append.mp hr with hr | hr
            · exact Or.inl hr
            · have hr := List.mem_singleton.mp hr
              subst hr
              exact Or.inr ⟨c, b, a, List.mem_cons_self, hb, ha⟩
          · simp only [record, hb, ha, ite_false] at hr
            exact Or.inl hr
    · exact Or.inr ⟨d, b, a, List.mem_cons_of_mem _ he, h1, h2⟩

theorem range_kept {hit : String → String → Bool} {old new : List Range} {n path : String}
    (h : narrowedRange old new n = [])
    (hp : (match rangeOf old n with
      | some g => g.takes.any (hit · path) && !g.drops.any (hit · path)
      | none => false) = true) :
    (match rangeOf new n with
      | some g => g.takes.any (hit · path) && !g.drops.any (hit · path)
      | none => false) = true := by
  unfold narrowedRange at h
  cases ho : rangeOf old n with
  | none => simp [ho] at hp
  | some a =>
    cases hw : rangeOf new n with
    | none => simp [ho, hw] at h
    | some b =>
      simp only [ho, hw, List.append_eq_nil_iff, ite_eq_left_iff, imp_false, Decidable.not_not, List.cons_ne_nil] at h
      simp only [ho, Bool.and_eq_true, List.any_eq_true, Bool.not_eq_true', List.any_eq_false] at hp ⊢
      obtain ⟨⟨p, hp1, hp2⟩, hx⟩ := hp
      have hi := List.all_eq_true.mp h.1
      have he := List.all_eq_true.mp h.2
      exact ⟨⟨p, List.contains_iff_mem.mp (hi p hp1), hp2⟩, fun q hq => hx q (List.contains_iff_mem.mp (he q hq))⟩

theorem reuse_same_inputs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r ∈ records ∧ keyOf c v = some r.key ∧ r.judged = true ∧ r.made = v.made := by
  exact reuseOrRun_reuse (start_reuse h).2.2

theorem reuse_every_counted_file (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record) (f : File)
    (h : start c fresh v running records = .reuse r) (hs : c.scope f.path = true) :
    f ∈ v.files ↔ f ∈ r.key.files := by
  have hk := (reuse_same_inputs c fresh v running records r h).2.1
  unfold keyOf at hk
  split at hk
  · injection hk with hk
    rw [← hk]
    simp [inputsOf, hs]
  · cases hk

theorem unscoped_counts_every_file (hit : String → String → Bool) (ranges : List Range) (c : Check) (v : View) (k : Key)
    (hs : c.scope = counts hit ranges none) (hk : keyOf c v = some k) :
    k.files = v.files := by
  unfold keyOf at hk
  split at hk
  · injection hk with hk
    rw [← hk]
    simp [inputsOf, hs, counts]
  · cases hk

theorem forced_runs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record)
    (h : fresh = true ∨ c.always = true) :
    start c fresh v running records = .run := by
  rcases h with h | h <;> simp [start, h]

theorem unknown_inputs_run (c : Check) (fresh : Bool) (v after : View) (running : List Key) (records : List Record) (id code : Nat) (judged : Bool)
    (h : v.known = false) :
    start c fresh v running records = .run ∧ record records (.finished id c v after code judged) = records := by
  have hk : keyOf c v = none := by simp [keyOf, h]
  have hp : pick c v records = none := by simp [pick, usable, hk]
  constructor
  · simp [start, reuseOrRun, hk, hp]
  · simp [record, hk]

theorem waits_iff_same_running (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) :
    start c fresh v running records = .wait ↔ fresh = false ∧ c.always = false ∧ ∃ k ∈ running, keyOf c v = some k := by
  unfold start
  cases fresh <;> cases ha : c.always <;> simp
  constructor
  · intro h
    apply Classical.byContradiction
    intro hn
    have hw := h (fun k hk he => hn ⟨k, hk, he⟩)
    unfold reuseOrRun at hw
    split at hw <;> cases hw
  · rintro ⟨k, hk, he⟩ h
    exact absurd he (h k hk)

theorem resume_waits_iff_same_running (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (h : keyOf c v = keyOf c w ∨ c.always = false) :
    resume c v w seen running records = .wait ↔ ∃ k ∈ running, keyOf c w = some k := by
  by_cases hk : keyOf c v = keyOf c w
  · unfold resume
    rw [ite_eq_left hk]
    by_cases hr : ∃ k ∈ running, keyOf c w = some k
    · simp [hr]
    · simp only [List.any_eq_true, decide_eq_true_eq, hr, ite_false, iff_false]
      unfold reuseOrRun
      split <;> simp
  · have ha := h.resolve_left hk
    unfold resume
    rw [ite_eq_right hk]
    simpa [ha] using waits_iff_same_running c false w running records

theorem waited_result_is_returned (c : Check) (v w b a : View) (seen : List Nat) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hv : keyOf c v = some k) (hw : keyOf c w = some k) (hb : keyOf c b = some k) (ha : keyOf c a = some k)
    (hm : a.made = w.made) (hi : id ∉ seen) (hr : k ∉ running) :
    resume c v w seen running (record records (.finished id c b a code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := a.made } := by
  have hu : usable c w { id := id, key := k, code := code, judged := true, made := a.made } = true := by
    simp [usable, hw, hm]
  have hs : (!seen.contains id) = true := by simpa using hi
  have hn : ¬ running.any (fun q => decide (keyOf c w = some q)) = true := by
    simp only [List.any_eq_true, decide_eq_true_eq]
    rintro ⟨q, hq, h⟩
    rw [hw] at h
    injection h with h
    exact hr (h ▸ hq)
  unfold resume
  rw [ite_eq_left (hv.trans hw.symm), ite_eq_right hn]
  simp only [record, hb, ha, ite_true, List.filter_append, List.filter_cons, List.filter_nil, hs]
  simp [reuseOrRun, pick, hu]

theorem waited_without_result_runs (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (hk : keyOf c v = keyOf c w) (hs : ∀ r ∈ records, r.id ∈ seen ∨ usable c w r = false)
    (hr : ∀ k ∈ running, keyOf c w ≠ some k) :
    resume c v w seen running records = .run := by
  have hp : pick c w (records.filter (fun r => !seen.contains r.id)) = none := by
    unfold pick
    rw [List.find?_eq_none]
    intro r hr hu
    have hr := List.mem_filter.mp (List.mem_reverse.mp hr)
    rcases hs r hr.1 with h | h
    · simp [h] at hr
    · rw [h] at hu
      cases hu
  have hn : ¬ running.any (fun q => decide (keyOf c w = some q)) = true := by
    simp only [List.any_eq_true, decide_eq_true_eq]
    rintro ⟨q, hq, h⟩
    exact hr q hq h
  unfold resume reuseOrRun
  rw [ite_eq_left hk, ite_eq_right hn, hp]

theorem finished_is_reused (c : Check) (before after now : View) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hb : keyOf c before = some k) (he : keyOf c after = some k) (ha : c.always = false)
    (hk : keyOf c now = some k) (hm : now.made = after.made) (hr : k ∉ running) :
    start c false now running (record records (.finished id c before after code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := after.made } := by
  have hu : usable c now { id := id, key := k, code := code, judged := true, made := after.made } = true := by
    simp [usable, hk, hm]
  have hn : running.any (fun q => decide (keyOf c now = some q)) = false := by
    simp only [List.any_eq_false, decide_eq_true_eq]
    intro q hq h
    rw [hk] at h
    injection h with h
    exact hr (h ▸ hq)
  simp [start, ha, hn, record, hb, he, reuseOrRun, pick, hu]

theorem changed_while_running_leaves_nothing (c : Check) (before after : View) (records : List Record) (id code : Nat) (judged : Bool) (f : File)
    (hs : c.scope f.path = true) (h : ¬(f ∈ before.files ↔ f ∈ after.files)) :
    record records (.finished id c before after code judged) = records := by
  cases hb : keyOf c before with
  | none => simp [record, hb]
  | some k =>
    have hn : keyOf c after ≠ some k := by
      intro ha
      have h1 := mem_key hb (f := f) hs
      have h2 := mem_key ha (f := f) hs
      exact h (h1.symm.trans h2)
    simp [record, hb, hn]

theorem reuse_has_real_run (c : Check) (fresh : Bool) (v : View) (running : List Key) (events : List Event) (r : Record)
    (h : start c fresh v running (replay events) = .reuse r) :
    ∃ d before after, Event.finished r.id d before after r.code true ∈ events ∧
      keyOf d before = keyOf c v ∧ keyOf d after = keyOf c v := by
  obtain ⟨hm, hk, hj, _⟩ := reuse_same_inputs c fresh v running _ r h
  rcases replay_origin events [] r hm with hn | ⟨d, b, a, he, h1, h2⟩
  · cases hn
  · rw [hj] at he
    exact ⟨d, b, a, he, h1.trans hk.symm, h2.trans hk.symm⟩

theorem outside_scope_is_ignored (c : Check) (fresh : Bool) (v w : View) (running : List Key) (records : List Record)
    (hf : v.files.filter (fun f => c.scope f.path) = w.files.filter (fun f => c.scope f.path))
    (hc : v.commits.map (inputsOf c.scope) = w.commits.map (inputsOf c.scope))
    (ht : v.tools = w.tools) (hm : v.made = w.made) (hn : v.known = w.known) :
    start c fresh v running records = start c fresh w running records := by
  have hk : keyOf c v = keyOf c w := by simp [keyOf, inputsOf, hf, hc, ht, hn]
  have hu : usable c v = usable c w := by funext r; simp [usable, hk, hm]
  simp [start, reuseOrRun, pick, hk, hu]

theorem narrowing_is_reported (hit : String → String → Bool) (old new : List Range) (oldNames newNames : Option (List String)) (path : String)
    (h : narrowings old new oldNames newNames = []) (hp : counts hit old oldNames path = true) :
    counts hit new newNames path = true := by
  cases newNames with
  | none => rfl
  | some ns =>
    cases oldNames with
    | none => simp [narrowings] at h
    | some os =>
      simp only [narrowings, List.flatMap_eq_nil_iff] at h
      simp only [counts, List.any_eq_true] at hp
      obtain ⟨n, hn, hg⟩ := hp
      have hr := h n hn
      by_cases hc : ns.contains n = true
      · rw [ite_eq_left hc] at hr
        simp only [counts, List.any_eq_true]
        exact ⟨n, List.contains_iff_mem.mp hc, range_kept hr hg⟩
      · rw [ite_eq_right hc] at hr
        cases hr

end VerificationRecord
