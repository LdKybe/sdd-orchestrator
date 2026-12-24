import Models.BehaviorKeep.Defs

/-!
# 既存の動きを勝手に消さないための検査のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理は、条件の証明のためだけに置く。
-/

namespace BehaviorKeep

theorem judge_nil {before now : List Item} {hunks : List Hunk} {claims : List Claim} {removals : List Removal}
    (hj : judge before now hunks claims removals = []) :
    (∀ x ∈ missing before now ++ lostPieces hunks, examine before now claims removals x = none) ∧
      (∀ r ∈ removals, examineRemoval r = none) := by
  unfold judge at hj
  rw [List.append_eq_nil_iff, List.filterMap_eq_nil_iff, List.filterMap_eq_nil_iff] at hj
  exact hj

theorem countName_cons (n : String) (x : Item) (xs : List Item) :
    countName n (x :: xs) = countName n xs + (if x.name = n then 1 else 0) := by
  simp [countName, List.countP_cons]

theorem countName_dropName (m n : String) (xs : List Item) :
    countName n (dropName m xs) = if m = n then countName n xs - 1 else countName n xs := by
  induction xs with
  | nil => simp [dropName, countName]
  | cons x xs ih =>
    unfold dropName
    by_cases hx : x.name = m
    · subst hx
      by_cases hn : x.name = n <;> simp [countName_cons, hn]
    · by_cases hn : m = n
      · subst hn
        simp [countName_cons, hx, ih]
      · simp [countName_cons, hx, ih, hn]

theorem any_name_iff (n : String) (xs : List Item) :
    xs.any (fun y => y.name = n) = true ↔ 0 < countName n xs := by
  simp [countName, List.countP_pos_iff]

theorem counts_every_loss (before now : List Item) (n : String) :
    countName n (missing before now) = countName n before - countName n now := by
  induction before generalizing now with
  | nil => simp [missing, countName]
  | cons x xs ih =>
    unfold missing
    by_cases h : now.any (fun y => y.name = x.name) = true
    · have hp := (any_name_iff x.name now).mp h
      rw [ite_eq_left h, ih, countName_dropName, countName_cons]
      by_cases hn : x.name = n
      · subst hn; simp; omega
      · simp [hn]
    · have hz : countName x.name now = 0 := by
        have := mt (any_name_iff x.name now).mpr h
        omega
      rw [ite_eq_right h, countName_cons, ih, countName_cons]
      by_cases hn : x.name = n
      · subst hn; simp; omega
      · simp [hn]

theorem mem_missing_or_now {before now : List Item} {x : Item} (hx : x ∈ before) :
    x ∈ missing before now ∨ ∃ y ∈ now, y.name = x.name := by
  by_cases h : ∃ y ∈ now, y.name = x.name
  · exact Or.inr h
  · left
    induction before generalizing now with
    | nil => simp at hx
    | cons z zs ih =>
      unfold missing
      rcases List.mem_cons.mp hx with rfl | hz
      · have hn : ¬ now.any (fun y => y.name = x.name) = true := by
          intro ha
          simp at ha
          exact h ha
        rw [ite_eq_right hn]
        exact List.mem_cons_self
      · by_cases ha : now.any (fun y => y.name = z.name) = true
        · rw [ite_eq_left ha]
          refine ih hz ?_
          rintro ⟨y, hy, he⟩
          have h1 : 0 < countName x.name (dropName z.name now) := by
            rw [← any_name_iff]; simp; exact ⟨y, hy, he⟩
          have h2 : countName x.name now = 0 := by
            have hn : ¬ now.any (fun y => y.name = x.name) = true := by
              intro ht
              simp at ht
              exact h ht
            have := mt (any_name_iff x.name now).mpr hn
            omega
          rw [countName_dropName] at h1
          split at h1 <;> omega
        · rw [ite_eq_right ha]
          exact List.mem_cons_of_mem _ (ih hz h)

theorem removal_ok {r : Removal} (h : examineRemoval r = none) : r.sourced = true ∧ r.agreed = true := by
  unfold examineRemoval at h
  cases hs : r.sourced <;> cases ha : r.agreed <;> simp_all

theorem criterion_never_lost (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ before) (hk : x.kind = .criterion) :
    (∃ y ∈ now, y.name = x.name) ∨
      (∃ t, fateOf claims x.key = some (.moved t) ∧ ∃ y ∈ fresh before now, y.key = t) ∨
      (∃ r ∈ removals, fateOf claims x.key = some (.removed r.id) ∧ r.sourced = true ∧ r.agreed = true) := by
  obtain ⟨h1, h2⟩ := judge_nil hj
  rcases mem_missing_or_now (now := now) hx with hm | hn
  · right
    have he := h1 x (List.mem_append_left _ hm)
    unfold examine at he
    cases hf : fateOf claims x.key with
    | none => simp [hf] at he
    | some f =>
      cases f with
      | moved t =>
        left
        simp [hf, targetOk, hk] at he
        exact ⟨t, rfl, he⟩
      | internal => simp [hf, hk] at he
      | foreign ok => simp [hf, hk] at he
      | removed i =>
        right
        simp [hf] at he
        obtain ⟨r, hr, hi⟩ := he
        exact ⟨r, hr, by rw [hi], removal_ok (h2 r hr)⟩
  · exact Or.inl hn

theorem no_silent_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ missing before now) :
    fateOf claims x.key ≠ none := by
  intro hf
  have := (judge_nil hj).1 x (List.mem_append_left _ hx)
  simp [examine, hf] at this

theorem criterion_never_internal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hx : x ∈ missing before now) (hk : x.kind = .criterion) (hf : fateOf claims x.key = some .internal) :
    judge before now hunks claims removals ≠ [] := by
  intro hj
  have := (judge_nil hj).1 x (List.mem_append_left _ hx)
  simp [examine, hf, hk] at this

theorem refuses_unfounded_removal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (r : Removal)
    (hr : r ∈ removals) (hb : r.sourced = false ∨ r.agreed = false) :
    judge before now hunks claims removals ≠ [] := by
  intro hj
  obtain ⟨h1, h2⟩ := removal_ok ((judge_nil hj).2 r hr)
  rcases hb with h | h <;> simp_all

theorem takeCover_none {ws : List String} {pool : List (List String)} (h : ∀ a ∈ pool, covers ws a = false) :
    takeCover ws pool = none := by
  induction pool with
  | nil => rfl
  | cons a rest ih =>
    simp only [List.mem_cons, forall_eq_or_imp] at h
    simp [takeCover, h.1, ih h.2]

theorem takeCover_sub {ws : List String} {pool pool' : List (List String)} (h : takeCover ws pool = some pool') :
    (∀ a ∈ pool', a ∈ pool) ∧ pool'.length + 1 = pool.length := by
  induction pool generalizing pool' with
  | nil => simp [takeCover] at h
  | cons a rest ih =>
    unfold takeCover at h
    split at h
    · cases h
      exact ⟨fun b hb => List.mem_cons_of_mem _ hb, by simp⟩
    · cases hr : takeCover ws rest with
      | none => simp [hr] at h
      | some q =>
        simp [hr] at h
        subst h
        obtain ⟨h1, h2⟩ := ih hr
        constructor
        · intro b hb
          rcases List.mem_cons.mp hb with rfl | hb
          · exact List.mem_cons_self
          · exact List.mem_cons_of_mem _ (h1 b hb)
        · simp; omega

theorem scanLines_sub (pool : List (List String)) (ls : List Line) :
    ∀ a ∈ (scanLines pool ls).2, a ∈ pool := by
  induction ls generalizing pool with
  | nil => intro a ha; exact ha
  | cons l ls ih =>
    intro a ha
    unfold scanLines at ha
    split at ha
    · split at ha
      · rename_i q hq
        exact (takeCover_sub hq).1 a (ih q a ha)
      · exact ih pool a ha
    · exact ih pool a ha

theorem scanLines_hit {pool : List (List String)} {ls : List Line} {l : Line} (hl : l ∈ ls)
    (hm : matters l = true) (hn : ∀ a ∈ pool, covers l.words a = false) : (scanLines pool ls).1 = true := by
  induction ls generalizing pool with
  | nil => simp at hl
  | cons x xs ih =>
    unfold scanLines
    rcases List.mem_cons.mp hl with rfl | hx
    · simp [hm, takeCover_none hn]
    · split
      · split
        · rename_i q hq
          exact ih hx (fun a ha => hn a ((takeCover_sub hq).1 a ha))
        · rfl
      · exact ih hx hn

theorem scanPieces_hit {pool : List (List String)} {ps : List Piece} {p : Piece} {l : Line} (hp : p ∈ ps)
    (hl : l ∈ p.lines) (hm : matters l = true) (hn : ∀ a ∈ pool, covers l.words a = false) :
    { kind := .code, key := p.key, name := p.key } ∈ scanPieces pool ps := by
  induction ps generalizing pool with
  | nil => simp at hp
  | cons q qs ih =>
    unfold scanPieces
    rcases List.mem_cons.mp hp with rfl | hq
    · simp [scanLines_hit hl hm hn]
    · have hi := ih (pool := (scanLines pool q.lines).2) hq (fun a ha => hn a (scanLines_sub pool q.lines a ha))
      dsimp only
      split
      · exact List.mem_cons_of_mem _ hi
      · exact hi

theorem scanLines_count {pool : List (List String)} {ls : List Line} (h : (scanLines pool ls).1 = false) :
    (scanLines pool ls).2.length + ls.countP matters = pool.length := by
  induction ls generalizing pool with
  | nil => simp [scanLines]
  | cons l ls ih =>
    unfold scanLines at h ⊢
    by_cases hm : matters l = true
    · cases ht : takeCover l.words pool with
      | none => simp [hm, ht] at h
      | some q =>
        simp only [hm, ht, ite_true] at h ⊢
        have h1 := ih h
        have h2 := (takeCover_sub ht).2
        rw [List.countP_cons_of_pos hm]
        omega
    · simp only [hm] at h ⊢
      rw [List.countP_cons_of_neg hm]
      exact ih h

theorem scanPieces_count {pool : List (List String)} {ps : List Piece} (h : scanPieces pool ps = []) :
    countMatters ps ≤ pool.length := by
  induction ps generalizing pool with
  | nil => simp [countMatters]
  | cons p ps ih =>
    unfold scanPieces at h
    dsimp only at h
    split at h
    · simp at h
    · rename_i hf
      have h1 := scanLines_count (by simpa using hf)
      have h2 := ih h
      simp only [countMatters, List.flatMap_cons, List.countP_append] at h2 ⊢
      omega

theorem scanPieces_mem {pool : List (List String)} {ps : List Piece} {x : Item} (h : x ∈ scanPieces pool ps) :
    ∃ p ∈ ps, x.key = p.key := by
  induction ps generalizing pool with
  | nil => simp [scanPieces] at h
  | cons q qs ih =>
    unfold scanPieces at h
    dsimp only at h
    split at h
    · rcases List.mem_cons.mp h with rfl | h
      · exact ⟨q, List.mem_cons_self, rfl⟩
      · obtain ⟨p, hp, he⟩ := ih h
        exact ⟨p, List.mem_cons_of_mem _ hp, he⟩
    · obtain ⟨p, hp, he⟩ := ih h
      exact ⟨p, List.mem_cons_of_mem _ hp, he⟩

theorem lost_has_fate {before now : List Item} {hunks : List Hunk} {claims : List Claim} {removals : List Removal}
    {h : Hunk} {x : Item} (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks)
    (hx : x ∈ scanPieces h.added h.pieces) : fateOf claims x.key ≠ none := by
  intro hf
  have hm : x ∈ missing before now ++ lostPieces hunks :=
    List.mem_append_right _ (List.mem_flatMap.mpr ⟨h, hh, hx⟩)
  have := (judge_nil hj).1 x hm
  simp [examine, hf] at this

theorem no_silent_line_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (p : Piece) (l : Line)
    (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks) (hp : p ∈ h.pieces) (hl : l ∈ p.lines)
    (hm : matters l = true) (hn : ∀ a ∈ h.added, covers l.words a = false) :
    fateOf claims p.key ≠ none :=
  lost_has_fate (x := { kind := .code, key := p.key, name := p.key }) hj hh (scanPieces_hit hp hl hm hn)

theorem one_added_line_answers_once (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks)
    (hc : h.added.length < countMatters h.pieces) :
    ∃ p ∈ h.pieces, fateOf claims p.key ≠ none := by
  cases hs : scanPieces h.added h.pieces with
  | nil => have := scanPieces_count hs; omega
  | cons x xs =>
    have hx : x ∈ scanPieces h.added h.pieces := by rw [hs]; exact List.mem_cons_self
    obtain ⟨p, hp, he⟩ := scanPieces_mem hx
    exact ⟨p, hp, by rw [← he]; exact lost_has_fate hj hh hx⟩

theorem adding_only_passes (before added : List Item) (hunks : List Hunk) (hp : ∀ h ∈ hunks, h.pieces = []) :
    judge before (before ++ added) hunks [] [] = [] := by
  have hm : missing before (before ++ added) = [] := by
    apply List.eq_nil_iff_forall_not_mem.mpr
    intro x hx
    have h1 : 0 < countName x.name (missing before (before ++ added)) := by
      rw [← any_name_iff]; simp; exact ⟨x, hx, rfl⟩
    rw [counts_every_loss] at h1
    have h2 : countName x.name (before ++ added) = countName x.name before + countName x.name added := by
      simp [countName, List.countP_append]
    omega
  have hl : lostPieces hunks = [] := by
    apply List.eq_nil_iff_forall_not_mem.mpr
    intro x hx
    obtain ⟨h, hh, hx⟩ := List.mem_flatMap.mp hx
    rw [hp h hh] at hx
    simp [scanPieces] at hx
  simp [judge, hm, hl]

end BehaviorKeep
