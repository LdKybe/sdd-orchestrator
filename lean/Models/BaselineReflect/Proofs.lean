import Models.BaselineReflect.Defs

/-!
# 正の要件への反映のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理は、条件の証明のためだけに置く。
-/

namespace BaselineReflect

theorem reflect_ok {b b' : Baseline} {c : Change} (hr : reflect b c = .ok b') :
    c.base = b.revision ∧ firstDup (touched c) = none ∧ firstUnknown b c = none ∧ b' = apply b c := by
  unfold reflect at hr
  by_cases h1 : c.base ≠ b.revision
  · simp [h1] at hr
  · simp only [h1, ite_false] at hr
    cases h2 : firstDup (touched c) with
    | some i => simp [h2] at hr
    | none =>
      cases h3 : firstUnknown b c with
      | some i => simp [h2, h3] at hr
      | none =>
        simp [h2, h3] at hr
        exact ⟨Classical.not_not.mp h1, rfl, rfl, hr.symm⟩

theorem lookup_some_mem {es : List Entry} {i : Nat} {s : String} (h : lookupEntry es i = some s) :
    ∃ e ∈ es, e.id = i ∧ e.body = s := by
  unfold lookupEntry at h
  cases hf : es.find? (fun e => e.id == i) with
  | none => simp [hf] at h
  | some e =>
    simp [hf] at h
    refine ⟨e, List.mem_of_find?_eq_some hf, ?_, h⟩
    have := List.find?_some hf
    simpa using this

theorem lookup_none_of_bound {es : List Entry} {n i : Nat} (hb : ∀ e ∈ es, e.id < n) (hi : n ≤ i) :
    lookupEntry es i = none := by
  cases h : lookupEntry es i with
  | none => rfl
  | some s =>
    obtain ⟨e, he, hid, _⟩ := lookup_some_mem h
    have := hb e he
    omega

theorem lookup_append (xs ys : List Entry) (i : Nat) :
    lookupEntry (xs ++ ys) i =
      match lookupEntry xs i with
      | some s => some s
      | none => lookupEntry ys i := by
  unfold lookupEntry
  rw [List.find?_append]
  cases xs.find? (fun e => e.id == i) <;> simp

theorem step_id {c : Change} {e e' : Entry} (h : step c e = some e') : e'.id = e.id := by
  unfold step at h
  split at h
  · simp at h
  · split at h
    · simp at h; rw [← h]
    · simp at h; rw [← h]

theorem lookup_filterMap_step (c : Change) (es : List Entry) (i : Nat) :
    lookupEntry (es.filterMap (step c)) i =
      if i ∈ c.removed then none
      else (lookupEntry es i).map (fun x => (lookupEntry c.replaced i).getD x) := by
  induction es with
  | nil => by_cases h : i ∈ c.removed <;> simp [h, lookupEntry]
  | cons e rest ih =>
    rw [List.filterMap_cons]
    by_cases he : e.id = i
    · subst he
      cases hs : step c e with
      | none =>
        simp only []
        unfold step at hs
        by_cases hm : e.id ∈ c.removed
        · simp [hm]
          rw [ih]; simp [hm]
        · simp only [hm, ite_false] at hs
          split at hs <;> simp at hs
      | some e' =>
        have hid := step_id hs
        simp only []
        have hl : lookupEntry (e' :: rest.filterMap (step c)) e.id = some e'.body := by
          simp [lookupEntry, hid]
        rw [hl]
        unfold step at hs
        by_cases hm : e.id ∈ c.removed
        · simp [hm] at hs
        · simp only [hm, ite_false] at hs
          have he0 : lookupEntry (e :: rest) e.id = some e.body := by simp [lookupEntry]
          rw [he0]
          cases hrp : lookupEntry c.replaced e.id with
          | none => simp [hrp] at hs; simp [hm, ← hs]
          | some s => simp [hrp] at hs; simp [hm, ← hs]
    · have hl0 : lookupEntry (e :: rest) i = lookupEntry rest i := by
        simp [lookupEntry, he]
      cases hs : step c e with
      | none => simp only []; rw [ih, hl0]
      | some e' =>
        have hid := step_id hs
        have hl : lookupEntry (e' :: rest.filterMap (step c)) i = lookupEntry (rest.filterMap (step c)) i := by
          simp [lookupEntry, hid, he]
        simp only []
        rw [hl, ih, hl0]

theorem lookup_numbered (start : Nat) (ss : List String) (i : Nat) :
    lookupEntry (numbered start ss) i = if start ≤ i then ss[i - start]? else none := by
  induction ss generalizing start with
  | nil => simp [numbered, lookupEntry]
  | cons s rest ih =>
    simp only [numbered]
    by_cases h : start = i
    · subst h; simp [lookupEntry]
    · have h' : lookupEntry ({ id := start, body := s } :: numbered (start + 1) rest) i =
          lookupEntry (numbered (start + 1) rest) i := by
        simp [lookupEntry, h]
      rw [h', ih]
      by_cases hle : start + 1 ≤ i
      · have h2 : start ≤ i := by omega
        have h3 : i - start = (i - (start + 1)) + 1 := by omega
        simp [hle, h2, h3]
      · have h2 : ¬ start ≤ i := by omega
        simp [hle, h2]

theorem mem_of_lookup_replaced {c : Change} {i : Nat} {s : String}
    (h : lookupEntry c.replaced i = some s) : i ∈ touched c := by
  obtain ⟨e, he, hid, _⟩ := lookup_some_mem h
  unfold touched
  apply List.mem_append_left
  rw [← hid]
  exact List.mem_map_of_mem he

theorem touched_known {b : Baseline} {c : Change} {i : Nat} (h : firstUnknown b c = none)
    (hi : i ∈ touched c) : (lookupEntry b.entries i).isSome = true := by
  unfold firstUnknown at h
  have := List.find?_eq_none.mp h i hi
  cases hl : lookupEntry b.entries i <;> simp_all

theorem nodup_of_firstDup : ∀ (l : List Nat), firstDup l = none → l.Nodup
  | [], _ => List.nodup_nil
  | x :: xs, h => by
    unfold firstDup at h
    split at h
    · simp at h
    · rename_i hx
      exact List.nodup_cons.mpr ⟨hx, nodup_of_firstDup xs h⟩

theorem not_removed_of_replaced {c : Change} {i : Nat} {s : String}
    (hd : firstDup (touched c) = none) (h : lookupEntry c.replaced i = some s) : i ∉ c.removed := by
  intro hm
  have hn := nodup_of_firstDup _ hd
  unfold touched at hn
  obtain ⟨e, he, hid, _⟩ := lookup_some_mem h
  have hmem : i ∈ c.replaced.map (fun e => e.id) := by rw [← hid]; exact List.mem_map_of_mem he
  rw [List.nodup_append] at hn
  exact hn.2.2 i hmem i hm rfl

theorem keeps_untouched (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry b.entries i = some s) (ht : i ∉ touched c) :
    lookupEntry b'.entries i = some s := by
  obtain ⟨_, _, _, rfl⟩ := reflect_ok hr
  have hnr : i ∉ c.removed := fun h => ht (List.mem_append_right _ h)
  have hrp : lookupEntry c.replaced i = none := by
    cases h : lookupEntry c.replaced i with
    | none => rfl
    | some s' => exact absurd (mem_of_lookup_replaced h) ht
  simp only [apply]
  rw [lookup_append, lookup_filterMap_step]
  simp [hnr, hs, hrp]

theorem applies_replaced (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry c.replaced i = some s) :
    lookupEntry b'.entries i = some s := by
  obtain ⟨_, hd, hu, rfl⟩ := reflect_ok hr
  have hk := touched_known hu (mem_of_lookup_replaced hs)
  have hnr := not_removed_of_replaced hd hs
  simp only [apply]
  rw [lookup_append, lookup_filterMap_step]
  cases hx : lookupEntry b.entries i with
  | none => simp [hx] at hk
  | some x => simp [hnr, hs]

theorem drops_removed (b b' : Baseline) (c : Change) (i : Nat)
    (hw : WellFormed b) (hr : reflect b c = .ok b') (hi : i ∈ c.removed) :
    lookupEntry b'.entries i = none := by
  obtain ⟨_, _, hu, rfl⟩ := reflect_ok hr
  have hk := touched_known hu (List.mem_append_right _ hi)
  have hlt : i < b.nextId := by
    cases hx : lookupEntry b.entries i with
    | none => simp [hx] at hk
    | some x =>
      obtain ⟨e, he, hid, _⟩ := lookup_some_mem hx
      rw [← hid]; exact hw.1 e he
  simp only [apply]
  rw [lookup_append, lookup_filterMap_step, lookup_numbered]
  have hnle : ¬ b.nextId ≤ i := by omega
  simp [hi, hnle]

theorem adds_with_fresh_ids (b b' : Baseline) (c : Change) (k : Nat) (s : String)
    (hw : WellFormed b) (hr : reflect b c = .ok b') (hs : c.added[k]? = some s) :
    lookupEntry b'.entries (b.nextId + k) = some s := by
  obtain ⟨_, _, _, rfl⟩ := reflect_ok hr
  have hnone : lookupEntry b.entries (b.nextId + k) = none :=
    lookup_none_of_bound hw.1 (by omega)
  simp only [apply]
  rw [lookup_append, lookup_filterMap_step, lookup_numbered]
  by_cases hm : b.nextId + k ∈ c.removed <;> simp [hm, hnone, hs]

theorem nothing_else_appears (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry b'.entries i = some s) :
    (lookupEntry b.entries i = some s ∧ i ∉ touched c) ∨ lookupEntry c.replaced i = some s ∨
      (∃ k, i = b.nextId + k ∧ c.added[k]? = some s) := by
  obtain ⟨_, _, _, rfl⟩ := reflect_ok hr
  simp only [apply] at hs
  rw [lookup_append, lookup_filterMap_step] at hs
  by_cases hm : i ∈ c.removed
  · simp only [hm, ite_true] at hs
    rw [lookup_numbered] at hs
    right; right
    by_cases hle : b.nextId ≤ i
    · simp [hle] at hs
      exact ⟨i - b.nextId, by omega, hs⟩
    · simp [hle] at hs
  · simp only [hm, ite_false] at hs
    cases hx : lookupEntry b.entries i with
    | none =>
      simp [hx] at hs
      rw [lookup_numbered] at hs
      right; right
      by_cases hle : b.nextId ≤ i
      · simp [hle] at hs
        exact ⟨i - b.nextId, by omega, hs⟩
      · simp [hle] at hs
    | some x =>
      cases hrp : lookupEntry c.replaced i with
      | some y =>
        simp [hx, hrp] at hs
        right; left; rw [hs]
      | none =>
        simp [hx, hrp] at hs
        left
        refine ⟨by rw [hs], ?_⟩
        intro ht
        unfold touched at ht
        rcases List.mem_append.mp ht with h | h
        · obtain ⟨e, he, hid⟩ := List.mem_map.mp h
          have : (lookupEntry c.replaced i).isSome = true := by
            unfold lookupEntry
            cases hf : c.replaced.find? (fun e => e.id == i) with
            | some _ => simp
            | none =>
              have := List.find?_eq_none.mp hf e he
              simp [hid] at this
          simp [hrp] at this
        · exact hm h

theorem touched_existed (b b' : Baseline) (c : Change) (i : Nat)
    (hr : reflect b c = .ok b') (hi : i ∈ touched c) :
    (lookupEntry b.entries i).isSome = true := by
  obtain ⟨_, _, hu, _⟩ := reflect_ok hr
  exact touched_known hu hi

theorem refuses_stale (b b' : Baseline) (c : Change)
    (h : c.base ≠ b.revision) : reflect b c ≠ .ok b' := by
  unfold reflect
  simp [h]

theorem advances_revision (b b' : Baseline) (c : Change)
    (hr : reflect b c = .ok b') : b'.revision = b.revision + 1 := by
  obtain ⟨_, _, _, rfl⟩ := reflect_ok hr
  rfl

theorem numbered_ids (start : Nat) (ss : List String) :
    (numbered start ss).map (fun e => e.id) = List.range' start ss.length := by
  induction ss generalizing start with
  | nil => simp [numbered]
  | cons s rest ih => simp [numbered, ih, List.range'_succ]

theorem filterMap_step_ids (c : Change) (es : List Entry) :
    (es.filterMap (step c)).map (fun e => e.id) =
      (es.filter (fun e => !(decide (e.id ∈ c.removed)))).map (fun e => e.id) := by
  induction es with
  | nil => simp
  | cons e rest ih =>
    rw [List.filterMap_cons]
    cases hs : step c e with
    | none =>
      unfold step at hs
      by_cases hm : e.id ∈ c.removed
      · simp [hm, ih]
      · simp only [hm, ite_false] at hs
        split at hs <;> simp at hs
    | some e' =>
      have hid := step_id hs
      have hm : e.id ∉ c.removed := by
        intro hm
        unfold step at hs
        simp [hm] at hs
      simp [hm, hid, ih]

theorem keeps_well_formed (b b' : Baseline) (c : Change)
    (hw : WellFormed b) (hr : reflect b c = .ok b') : WellFormed b' := by
  obtain ⟨_, _, _, rfl⟩ := reflect_ok hr
  refine ⟨?_, ?_⟩
  · intro e he
    simp only [apply] at he ⊢
    rcases List.mem_append.mp he with h | h
    · obtain ⟨e0, he0, hs⟩ := List.mem_filterMap.mp h
      have := step_id hs
      have := hw.1 e0 he0
      omega
    · have hmem : e.id ∈ (numbered b.nextId c.added).map (fun e => e.id) := List.mem_map_of_mem h
      rw [numbered_ids, List.mem_range'] at hmem
      omega
  · simp only [apply, List.map_append]
    rw [filterMap_step_ids, numbered_ids]
    rw [List.nodup_append]
    refine ⟨?_, List.nodup_range', ?_⟩
    · exact List.Nodup.sublist (List.Sublist.map _ (List.filter_sublist)) hw.2
    · intro a ha x hx
      obtain ⟨e0, he0, hid⟩ := List.mem_map.mp ha
      have h1 := hw.1 e0 ((List.mem_filter.mp he0).1)
      rw [List.mem_range'] at hx
      omega

theorem empty_well_formed : WellFormed empty := by
  refine ⟨?_, ?_⟩
  · intro e he; simp [empty] at he
  · simp [empty]

end BaselineReflect
