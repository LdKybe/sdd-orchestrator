import Models.MeasureReuse.Defs

/-!
# 計測の結果の使い回しのモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理は、条件の証明のためだけに置く。
-/

namespace MeasureReuse

theorem obtain1_job (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) :
    (obtain1 fresh saved go j).job = j := by
  unfold obtain1
  split <;> rfl

theorem obtain1_cases (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) :
    (∃ s ∈ saved, fresh = false ∧ usable j s = true ∧
      obtain1 fresh saved go j = { job := j, how := .saved s.id, result := s.result }) ∨
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } := by
  unfold obtain1
  split
  · rename_i s hs
    cases fresh with
    | true => simp at hs
    | false =>
      simp only [Bool.false_eq_true, ite_false] at hs
      exact Or.inl ⟨s, List.mem_reverse.mp (List.mem_of_find?_eq_some hs), rfl, List.find?_some hs, rfl⟩
  · exact Or.inr rfl

theorem usable_iff {j : Job} {s : Saved} :
    usable j s = true ↔ j.inputs.isSome = true ∧ s.job = j ∧ s.result.readable = true := by
  simp [usable, and_assoc]

theorem obtain1_ran {fresh : Bool} {saved : List Saved} {go : Job → Result} {j : Job}
    (h : ∀ s ∈ saved, usable j s = false) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } := by
  rcases obtain1_cases fresh saved go j with ⟨s, hs, _, hu, _⟩ | h1
  · rw [h s hs] at hu
    cases hu
  · exact h1

theorem tryFirst_get {get : Job → Row} {js : List Job} {r : Row} (h : r ∈ tryFirst get js) :
    ∃ j ∈ js, r = get j := by
  induction js with
  | nil => cases h
  | cons j js ih =>
    unfold tryFirst at h
    split at h
    · exact ⟨j, List.mem_cons_self, List.mem_singleton.mp h⟩
    · rcases List.mem_cons.mp h with h | h
      · exact ⟨j, List.mem_cons_self, h⟩
      · obtain ⟨k, hk, e⟩ := ih h
        exact ⟨k, List.mem_cons_of_mem _ hk, e⟩

theorem rest_job {get : Job → Row} (hg : ∀ j, (get j).job = j) (first : List Row) (j : Job) :
    (rest get first j).job = j := by
  unfold rest
  split
  · rename_i r hr
    simpa using List.find?_some hr
  · exact hg j

theorem rest_get {get : Job → Row} (hg : ∀ j, (get j).job = j) {js : List Job} (j : Job) :
    rest get (tryFirst get js) j = get j := by
  unfold rest
  split
  · rename_i r hr
    obtain ⟨k, _, e⟩ := tryFirst_get (List.mem_of_find?_eq_some hr)
    have hj : r.job = j := by simpa using List.find?_some hr
    rw [e, hg k] at hj
    rw [e, hj]
  · rfl

theorem first_get (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (j : Job) :
    rest (obtain1 fresh saved go)
      (tried early (obtain1 fresh saved go) last jobs) j = obtain1 fresh saved go j := by
  cases early with
  | true => exact rest_get (obtain1_job fresh saved go) j
  | false => rfl

theorem rows_jobs (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) :
    (jobs.map (rest (obtain1 fresh saved go)
      (tried early (obtain1 fresh saved go) last jobs))).map Row.job = jobs := by
  simp only [List.map_map]
  have h : Row.job ∘ rest (obtain1 fresh saved go) (tried early (obtain1 fresh saved go) last jobs) = id :=
    funext (fun j => rest_job (obtain1_job fresh saved go) _ j)
  rw [h, List.map_id]

theorem replay_mem (events : List Event) (saved : List Saved) (s : Saved) (h : s ∈ events.foldl keep saved) :
    s ∈ saved ∨ (Event.finished s.id s.job s.job s.result ∈ events ∧ s.result.readable = true) := by
  induction events generalizing saved with
  | nil => exact Or.inl h
  | cons e es ih =>
    rcases ih (keep saved e) h with hs | ⟨h1, h2⟩
    · cases e with
      | killed j => exact Or.inl hs
      | finished i b a r =>
        simp only [keep] at hs
        split at hs
        · rename_i hc
          simp only [Bool.and_eq_true, decide_eq_true_eq] at hc
          rcases List.mem_append.mp hs with hs | hs
          · exact Or.inl hs
          · have hs := List.mem_singleton.mp hs
            subst hs
            have ha := hc.1.2
            subst ha
            exact Or.inr ⟨List.mem_cons_self, hc.2⟩
        · exact Or.inl hs
    · exact Or.inr ⟨List.mem_cons_of_mem _ h1, h2⟩

theorem keep_mono (events : List Event) (saved : List Saved) (s : Saved) (h : s ∈ saved) :
    s ∈ events.foldl keep saved := by
  induction events generalizing saved with
  | nil => exact h
  | cons e es ih =>
    apply ih
    cases e with
    | killed j => exact h
    | finished i b a r =>
      simp only [keep]
      split
      · exact List.mem_append_left _ h
      · exact h

theorem reuse_same_inputs (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh saved go j).how = .saved i) :
    fresh = false ∧ j.inputs.isSome = true ∧
      ∃ s ∈ saved, s.id = i ∧ s.job = j ∧ s.result.readable = true ∧ (obtain1 fresh saved go j).result = s.result := by
  rcases obtain1_cases fresh saved go j with ⟨s, hs, hf, hu, e⟩ | e
  · rw [e] at h ⊢
    have hu := usable_iff.mp hu
    injection h with h
    exact ⟨hf, hu.1, s, hs, h, hu.2.1, hu.2.2, rfl⟩
  · rw [e] at h
    cases h

theorem changed_input_measures_again (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job)
    (h : ∀ s ∈ saved, s.job.inputs ≠ j.inputs ∨ s.job.range ≠ j.range) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } := by
  apply obtain1_ran
  intro s hs
  cases hu : usable j s with
  | false => rfl
  | true =>
    have he := (usable_iff.mp hu).2.1
    rcases h s hs with h | h <;> exact absurd (by rw [he]) h

theorem fresh_measures_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check true early last saved go jobs).first ++ (check true early last saved go jobs).rows) :
    r.how = .ran ∧ r.result = go r.job := by
  have hg : ∀ j, obtain1 true saved go j = { job := j, how := .ran, result := go j } := fun j => rfl
  have hall : ∀ j, r = obtain1 true saved go j → r.how = .ran ∧ r.result = go r.job := by
    intro j e
    rw [e, hg j]
    exact ⟨rfl, rfl⟩
  have hfirst : r ∈ tried early (obtain1 true saved go) last jobs →
      r.how = .ran ∧ r.result = go r.job := by
    intro hm
    cases early with
    | false => cases hm
    | true =>
      obtain ⟨j, _, e⟩ := tryFirst_get hm
      exact hall j e
  unfold check at h
  simp only at h
  split at h
  · simp only [List.append_nil] at h
    exact hfirst h
  · rcases List.mem_append.mp h with h | h
    · exact hfirst h
    · obtain ⟨j, _, e⟩ := List.mem_map.mp h
      rw [first_get] at e
      exact hall j e.symm

theorem unknown_inputs_measure (fresh : Bool) (saved : List Saved) (go : Job → Result) (j a : Job) (id : Nat) (r : Result)
    (h : j.inputs = none) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } ∧ keep saved (.finished id j a r) = saved := by
  constructor
  · exact obtain1_ran (fun s _ => by simp [usable, h])
  · simp [keep, h]

theorem unfinished_leaves_nothing (saved : List Saved) (b a j : Job) (id : Nat) (r : Result)
    (h : a ≠ b ∨ r.readable = false) :
    keep saved (.finished id b a r) = saved ∧ keep saved (.killed j) = saved := by
  constructor
  · rcases h with h | h <;> simp [keep, h]
  · rfl

theorem finished_is_not_repeated (earlier later : List Event) (go : Job → Result) (j : Job) (id : Nat) (r : Result)
    (hi : j.inputs.isSome = true) (hr : r.readable = true) :
    ∃ s : Saved, obtain1 false (replay (earlier ++ .finished id j j r :: later)) go j = { job := j, how := .saved s.id, result := s.result } ∧
      s.job = j := by
  have hm : ({ id := id, job := j, result := r } : Saved) ∈ replay (earlier ++ .finished id j j r :: later) := by
    unfold replay
    rw [List.foldl_append, List.foldl_cons]
    apply keep_mono
    simp [keep, hi, hr]
  rcases obtain1_cases false (replay (earlier ++ .finished id j j r :: later)) go j with ⟨s, _, _, hu, e⟩ | e
  · exact ⟨s, e, (usable_iff.mp hu).2.1⟩
  · exfalso
    unfold obtain1 at e
    split at e
    · injection e with _ e _
      cases e
    · rename_i hn
      simp only [Bool.false_eq_true, ite_false, List.find?_eq_none] at hn
      exact hn _ (List.mem_reverse.mpr hm) (usable_iff.mpr ⟨hi, rfl, hr⟩)

theorem reuse_has_real_run (events : List Event) (fresh : Bool) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh (replay events) go j).how = .saved i) :
    ∃ r, Event.finished i j j r ∈ events ∧ r.readable = true ∧ (obtain1 fresh (replay events) go j).result = r := by
  obtain ⟨_, _, s, hs, hi, hj, hr, e⟩ := reuse_same_inputs fresh (replay events) go j i h
  rcases replay_mem events [] s hs with hn | ⟨h1, _⟩
  · cases hn
  · rw [hi, hj] at h1
    exact ⟨s.result, h1, hr, e⟩

theorem pass_needs_every_result (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).passed = true) :
    (check fresh early last saved go jobs).rows.map Row.job = jobs ∧
      (∀ r ∈ (check fresh early last saved go jobs).rows, ok r.result = true) ∧
      (check fresh early last saved go jobs).skipped = [] := by
  unfold check at h ⊢
  simp only at h ⊢
  split at h
  · cases h
  · rename_i hn
    rw [ite_eq_right hn]
    exact ⟨rows_jobs fresh early last saved go jobs, List.all_eq_true.mp h, rfl⟩

theorem without_early_everything_is_measured (fresh : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) :
    (check fresh false last saved go jobs).first = [] ∧
      (check fresh false last saved go jobs).rows.map Row.job = jobs ∧
      (check fresh false last saved go jobs).skipped = [] :=
  ⟨rfl, rows_jobs fresh false last saved go jobs, rfl⟩

theorem first_is_left_in_range (last : List Left) (j : Job) (h : j.mutation = true) :
    (∀ k, again last j = some k → k.target = j.target ∧ k.inputs = j.inputs ∧
      ∀ u, u ∈ k.range ↔ u ∈ j.range ∧ u ∈ leftOf last j.target) ∧
    (again last j = none → ∀ u ∈ j.range, u ∉ leftOf last j.target) := by
  constructor
  · intro k hk
    unfold again at hk
    simp only at hk
    split at hk
    · injection hk with hk
      subst hk
      exact ⟨rfl, rfl, fun u => by simp⟩
    · cases hk
  · intro hn u hu hl
    unfold again at hn
    simp only at hn
    split at hn
    · cases hn
    · rename_i hc
      apply hc
      simp only [h, Bool.true_and, Bool.not_eq_true', List.isEmpty_eq_false_iff, ne_eq, List.filter_eq_nil_iff]
      intro hx
      exact hx u hu (by simpa using hl)

theorem skipping_needs_survivors (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).skipped ≠ []) :
    early = true ∧ (check fresh early last saved go jobs).passed = false ∧
      ∃ r ∈ (check fresh early last saved go jobs).first, remains r = true := by
  unfold check at h ⊢
  simp only at h ⊢
  split at h
  · rename_i hy
    rw [ite_eq_left hy]
    refine ⟨?_, rfl, List.any_eq_true.mp hy⟩
    cases early with
    | true => rfl
    | false => simp [tried] at hy
  · exact absurd rfl h

theorem survivors_stop_the_rest (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check fresh early last saved go jobs).first) (hr : remains r = true) :
    (check fresh early last saved go jobs).rows = [] ∧ (check fresh early last saved go jobs).passed = false := by
  unfold check at h ⊢
  simp only at h ⊢
  split at h
  · rename_i hy
    rw [ite_eq_left hy]
    exact ⟨rfl, rfl⟩
  · rename_i hn
    exact absurd (List.any_eq_true.mpr ⟨r, h, hr⟩) hn

theorem every_job_is_listed (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (j : Job)
    (h : j ∈ jobs) :
    (∃ r ∈ (check fresh early last saved go jobs).first ++ (check fresh early last saved go jobs).rows, r.job = j) ∨
      j ∈ (check fresh early last saved go jobs).skipped := by
  unfold check
  simp only
  split
  · rename_i hy
    simp only [List.append_nil, List.mem_filter, Bool.not_eq_true', List.any_eq_false, decide_eq_true_eq]
    by_cases hx : ∃ r ∈ tried early (obtain1 fresh saved go) last jobs, r.job = j
    · exact Or.inl hx
    · exact Or.inr ⟨h, fun r hr he => hx ⟨r, hr, he⟩⟩
  · refine Or.inl ⟨_, List.mem_append_right _ (List.mem_map_of_mem h), ?_⟩
    exact rest_job (obtain1_job fresh saved go) _ j

theorem same_verdict_as_measuring_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (hs : ∀ s ∈ saved, s.result = go s.job)
    (hc : ∀ j ∈ jobs, ∀ k, again last j = some k → (go k).readable = true → (go k).left ≠ [] → ok (go j) = false) :
    (check false early last saved go jobs).passed = (check true false last [] go jobs).passed := by
  have hg : ∀ j, (obtain1 false saved go j).result = go j := by
    intro j
    rcases obtain1_cases false saved go j with ⟨s, hm, _, hu, e⟩ | e
    · rw [e]
      simp only
      rw [hs s hm, (usable_iff.mp hu).2.1]
    · rw [e]
  have hf : (check true false last [] go jobs).passed = jobs.all (fun j => ok (go j)) := by
    simp only [check, tried, Bool.false_eq_true, ite_false, List.any_nil, List.all_map]
    rfl
  rw [hf]
  unfold check
  simp only
  split
  · rename_i hy
    obtain ⟨r, hm, hr⟩ := List.any_eq_true.mp hy
    cases early with
    | false => cases hm
    | true =>
      obtain ⟨k, hk, e⟩ := tryFirst_get hm
      obtain ⟨j, hj, ha⟩ := List.mem_filterMap.mp hk
      subst e
      simp only [remains, hg k, Bool.and_eq_true, Bool.not_eq_true', List.isEmpty_eq_false_iff] at hr
      have hb := hc j hj k ha hr.1 hr.2
      symm
      simp only [List.all_eq_false]
      exact ⟨j, hj, by simp [hb]⟩
  · simp only [List.all_map]
    congr 1
    funext j
    simp only [Function.comp, first_get, hg j]

theorem latest_survivors_are_remembered (last : List Left) (rows : List Row) (r : Row) :
    if r.job.mutation = true ∧ r.result.readable = true then
      leftOf (remember last (rows ++ [r])) r.job.target = r.result.left
    else remember last (rows ++ [r]) = remember last rows := by
  split
  · rename_i h
    simp [remember, List.foldl_append, remember1, h.1, h.2, leftOf]
  · rename_i h
    simp only [remember, List.foldl_append, List.foldl_cons, List.foldl_nil, remember1]
    rw [ite_eq_right]
    simpa using h

end MeasureReuse
