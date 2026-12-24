import Models.VerificationRecord.Defs

/-!
# 検査の記録のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理は、条件の証明のためだけに置く。
-/

namespace VerificationRecord

theorem start_reuse {c : Check} {fresh : Bool} {v : View} {running : List Key} {records : List Record} {r : Record}
    (h : start c fresh v running records = .reuse r) :
    (fresh || c.always) = false ∧ running.contains (keyOf c v) = false ∧ pick c v records = some r := by
  unfold start at h
  split at h
  · cases h
  · rename_i h1
    split at h
    · cases h
    · rename_i h2
      split at h
      · rename_i r' hp
        injection h with h
        subst h
        exact ⟨by simpa using h1, by simpa using h2, hp⟩
      · cases h

theorem usable_iff {c : Check} {v : View} {r : Record} :
    usable c v r = true ↔ r.key = keyOf c v ∧ r.code ∈ c.verdicts ∧ r.made = v.made := by
  simp [usable, and_assoc]

theorem mem_inputsOf {scope : Option (List String)} {files : List File} {f : File}
    (hs : ∀ ps, scope = some ps → f.path ∈ ps) : f ∈ inputsOf scope files ↔ f ∈ files := by
  cases scope with
  | none => rfl
  | some ps => simp [inputsOf, hs ps rfl]

theorem replay_origin (events : List Event) (records : List Record) (r : Record)
    (h : r ∈ events.foldl record records) :
    r ∈ records ∨ ∃ d before after, Event.finished r.id d before after r.code ∈ events ∧
      r.key = keyOf d before ∧ r.key = keyOf d after := by
  induction events generalizing records with
  | nil => exact Or.inl h
  | cons e es ih =>
    rcases ih (record records e) h with hr | ⟨d, b, a, he, h1, h2⟩
    · cases e with
      | killed c b => exact Or.inl hr
      | finished i c b a code =>
        by_cases hk : keyOf c b = keyOf c a
        · rw [record, ite_eq_left hk] at hr
          rcases List.mem_append.mp hr with hr | hr
          · exact Or.inl hr
          · have hr := List.mem_singleton.mp hr
            subst hr
            exact Or.inr ⟨c, b, a, List.mem_cons_self, rfl, hk⟩
        · rw [record, ite_eq_right hk] at hr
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
    r ∈ records ∧ r.key = keyOf c v := by
  obtain ⟨_, _, hp⟩ := start_reuse h
  have hm := List.mem_reverse.mp (List.mem_of_find?_eq_some hp)
  have hu := usable_iff.mp (List.find?_some hp)
  exact ⟨hm, hu.1⟩

theorem reuse_every_counted_file (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record) (f : File)
    (h : start c fresh v running records = .reuse r) (hs : ∀ ps, c.scope = some ps → f.path ∈ ps) :
    f ∈ v.files ↔ f ∈ r.key.files := by
  have hk := (reuse_same_inputs c fresh v running records r h).2
  rw [hk]
  exact (mem_inputsOf hs).symm

theorem unscoped_counts_every_file (c : Check) (v : View) (h : c.scope = none) :
    (keyOf c v).files = v.files := by
  simp [keyOf, inputsOf, h]

theorem reuse_judged (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r.code ∈ c.verdicts := by
  obtain ⟨_, _, hp⟩ := start_reuse h
  exact (usable_iff.mp (List.find?_some hp)).2.1

theorem reuse_keeps_made (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r.made = v.made := by
  obtain ⟨_, _, hp⟩ := start_reuse h
  exact (usable_iff.mp (List.find?_some hp)).2.2

theorem forced_runs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record)
    (h : fresh = true ∨ c.always = true) :
    start c fresh v running records = .run := by
  rcases h with h | h <;> simp [start, h]

theorem waits_iff_same_running (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) :
    start c fresh v running records = .wait ↔ fresh = false ∧ c.always = false ∧ keyOf c v ∈ running := by
  unfold start
  cases fresh <;> cases ha : c.always <;> simp
  by_cases hr : keyOf c v ∈ running
  · simp [hr]
  · simp only [hr]
    cases pick c v records <;> simp

theorem finished_is_reused (c : Check) (before after now : View) (running : List Key) (records : List Record) (id code : Nat)
    (hs : keyOf c before = keyOf c after) (hc : code ∈ c.verdicts) (ha : c.always = false)
    (hk : keyOf c now = keyOf c before) (hm : now.made = after.made) (hr : keyOf c now ∉ running) :
    start c false now running (record records (.finished id c before after code)) =
      .reuse { id := id, key := keyOf c before, code := code, made := after.made } := by
  have hu : usable c now { id := id, key := keyOf c before, code := code, made := after.made } = true :=
    usable_iff.mpr ⟨hk.symm, hc, hm.symm⟩
  simp [start, ha, hr, record, hs, pick]
  rw [← hs, List.find?_cons, hu]

theorem changed_while_running_leaves_nothing (c : Check) (before after : View) (records : List Record) (id code : Nat)
    (h : keyOf c before ≠ keyOf c after) :
    record records (.finished id c before after code) = records := by
  simp [record, h]

theorem reuse_has_real_run (c : Check) (fresh : Bool) (v : View) (running : List Key) (events : List Event) (r : Record)
    (h : start c fresh v running (replay events) = .reuse r) :
    ∃ d before after, Event.finished r.id d before after r.code ∈ events ∧
      keyOf d before = keyOf c v ∧ keyOf d after = keyOf c v := by
  obtain ⟨hm, hk⟩ := reuse_same_inputs c fresh v running _ r h
  rcases replay_origin events [] r hm with hn | ⟨d, b, a, he, h1, h2⟩
  · cases hn
  · exact ⟨d, b, a, he, h1.symm.trans hk, h2.symm.trans hk⟩

theorem outside_scope_is_ignored (c : Check) (fresh : Bool) (v w : View) (running : List Key) (records : List Record)
    (hf : inputsOf c.scope v.files = inputsOf c.scope w.files)
    (hc : v.commits.map (inputsOf c.scope) = w.commits.map (inputsOf c.scope))
    (ht : v.tools = w.tools) (hm : v.made = w.made) :
    start c fresh v running records = start c fresh w running records := by
  have hk : keyOf c v = keyOf c w := by simp [keyOf, hf, hc, ht]
  have hu : usable c v = usable c w := by funext r; simp [usable, hk, hm]
  simp [start, pick, hk, hu]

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
