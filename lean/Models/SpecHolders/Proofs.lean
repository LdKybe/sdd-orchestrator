import Models.SpecHolders.Defs

/-!
# スペックを進めている会話のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。補題は条件の証明のための物。
-/

namespace SpecHolders

/-! ## 記録の引き当ての補題 -/

theorem find_filter_same (hs : List Holder) (s : String) (q : Holder → Bool)
    (hq : ∀ h ∈ hs, h.spec = s → q h = true) :
    (hs.filter q).find? (fun h => h.spec == s) = hs.find? (fun h => h.spec == s) := by
  induction hs with
  | nil => rfl
  | cons a as ih =>
    have ih' := ih (fun h hm => hq h (List.mem_cons_of_mem _ hm))
    by_cases ha : a.spec = s
    · have hqa := hq a (List.mem_cons_self ..) ha
      simp [hqa, ha]
    · by_cases hqa : q a = true
      · simp [hqa, ha, ih']
      · simp [hqa, ha, ih']

theorem find_filter_none (hs : List Holder) (s : String) (q : Holder → Bool)
    (hq : ∀ h ∈ hs, h.spec = s → q h = false) :
    (hs.filter q).find? (fun h => h.spec == s) = none := by
  rw [List.find?_eq_none]
  intro h hm he
  obtain ⟨hm', hqt⟩ := List.mem_filter.1 hm
  have := hq h hm' (by simpa using he)
  rw [this] at hqt
  cases hqt

theorem find_put (hs : List Holder) (h : Holder) :
    (put hs h).find? (fun x => x.spec == h.spec) = some h := by
  unfold put
  rw [List.find?_append, find_filter_none hs h.spec _ (fun x _ hx => by simp [hx])]
  simp

theorem find_put_other (hs : List Holder) (h : Holder) (s : String) (hne : s ≠ h.spec) :
    (put hs h).find? (fun x => x.spec == s) = hs.find? (fun x => x.spec == s) := by
  unfold put
  rw [List.find?_append, find_filter_same hs s _ (fun x _ hx => by simp [hx, hne])]
  have : ([h] : List Holder).find? (fun x => x.spec == s) = none := by
    simp [Ne.symm hne]
  rw [this, Option.or_none]

theorem leader_put (hs : List Holder) (chats : List Chat) (h : Holder)
    (hp : present chats h.session = true) : leader (put hs h) chats h.spec = some h := by
  unfold leader
  rw [find_put]
  simp [hp]

theorem leader_spec (hs : List Holder) (chats : List Chat) (s : String) (h : Holder)
    (hl : leader hs chats s = some h) : h ∈ hs ∧ h.spec = s := by
  unfold leader at hl
  split at hl
  · rename_i x hx
    split at hl
    · cases hl
      exact ⟨List.mem_of_find?_eq_some hx, by simpa using List.find?_some hx⟩
    · cases hl
  · cases hl

/-! ## 条件の証明 -/

theorem take_first (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (hnone : leader hs chats h.spec = none) (hp : present chats h.session = true) :
    leader (take hs chats marked h) chats h.spec = some h := by
  simp only [take, hnone]
  exact leader_put hs chats h hp

theorem take_refused (hs : List Holder) (chats : List Chat) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hlive : live chats now.session = true) :
    take hs chats false h = hs := by
  simp [take, hl, hlive]

theorem take_by_orchestrator (hs : List Holder) (chats : List Chat) (h : Holder)
    (hp : present chats h.session = true) :
    ∃ now, leader (take hs chats true h) chats h.spec = some now ∧ now.session = h.session := by
  unfold take
  split
  · rename_i now hl
    split
    · rename_i hs
      exact ⟨now, hl, hs⟩
    · simp only [Bool.not_true, Bool.and_false, Bool.false_eq_true, ite_false]
      exact ⟨h, leader_put hs chats h hp, rfl⟩
  · exact ⟨h, leader_put hs chats h hp, rfl⟩

theorem take_from_ended (hs : List Holder) (chats : List Chat) (marked : Bool) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hend : live chats now.session = false)
    (hp : present chats h.session = true) :
    ∃ n, leader (take hs chats marked h) chats h.spec = some n ∧ n.session = h.session := by
  simp only [take, hl, hend, Bool.false_and, Bool.false_eq_true, ite_false]
  split
  · rename_i he
    exact ⟨now, hl, he⟩
  · exact ⟨h, leader_put hs chats h hp, rfl⟩

theorem take_keeps_other (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (s : String) (hne : s ≠ h.spec) :
    leader (take hs chats marked h) chats s = leader hs chats s := by
  have hput : leader (put hs h) chats s = leader hs chats s := by
    unfold leader
    rw [find_put_other hs h s hne]
  unfold take
  split
  · split
    · rfl
    · split
      · rfl
      · exact hput
  · exact hput

theorem leader_present (hs : List Holder) (chats : List Chat) (s : String) (h : Holder)
    (hl : leader hs chats s = some h) : present chats h.session = true := by
  unfold leader at hl
  split at hl
  · split at hl
    · rename_i hp
      cases hl
      exact hp
    · cases hl
  · cases hl

theorem ledBy_iff (hs : List Holder) (chats : List Chat) (session n : String) :
    n ∈ ledBy hs chats session ↔ ∃ h, leader hs chats n = some h ∧ h.session = session := by
  unfold ledBy
  rw [List.mem_filter]
  constructor
  · rintro ⟨_, hc⟩
    split at hc
    · rename_i h hl
      exact ⟨h, hl, by simpa using hc⟩
    · cases hc
  · rintro ⟨h, hl, he⟩
    obtain ⟨hm, hsp⟩ := leader_spec hs chats n h hl
    exact ⟨List.mem_map.2 ⟨h, hm, hsp⟩, by simp [hl, he]⟩

theorem owner_unique (owners : List Holder) (hnd : (owners.map (fun o => o.spec)).Nodup)
    (o x : Holder) (s : String) (hf : owners.find? (fun o => o.spec == s) = some o)
    (hx : x ∈ owners) (hxs : x.spec = s) : x = o := by
  induction owners with
  | nil => cases hx
  | cons a as ih =>
    simp only [List.map_cons, List.nodup_cons] at hnd
    by_cases ha : a.spec = s
    · simp only [List.find?_cons, ha, BEq.rfl] at hf
      cases hf
      rcases List.mem_cons.1 hx with rfl | hx
      · rfl
      · exact absurd (List.mem_map.2 ⟨x, hx, hxs.trans ha.symm⟩) hnd.1
    · have hab : (a.spec == s) = false := by simp [ha]
      simp only [List.find?_cons, hab] at hf
      rcases List.mem_cons.1 hx with rfl | hx
      · exact absurd hxs ha
      · exact ih hnd.2 hf hx

theorem adopt_keeps_leader (owners hs : List Holder) (chats : List Chat) (spec : String)
    (hnd : (owners.map (fun o => o.spec)).Nodup) :
    leader (adopt owners hs chats) chats spec = oldLeader owners hs chats spec := by
  unfold oldLeader
  cases hf : owners.find? (fun o => o.spec == spec) with
  | none =>
    have hno : ∀ x ∈ owners, x.spec ≠ spec := by
      intro x hx he
      have := List.find?_eq_none.1 hf x hx
      simp [he] at this
    have h1 := find_filter_same hs spec
      (fun h => !(owners.any (fun o => o.spec == h.spec && ownerLeads hs chats o)))
      (fun h _ he => by
        simp only [Bool.not_eq_true', List.any_eq_false, Bool.and_eq_true, beq_iff_eq, not_and]
        intro x hx hxs
        exact absurd (hxs.trans he) (hno x hx))
    have h2 := find_filter_none owners spec (fun o => ownerLeads hs chats o)
      (fun x hx he => absurd he (hno x hx))
    have hfind : (adopt owners hs chats).find? (fun h => h.spec == spec) = hs.find? (fun h => h.spec == spec) := by
      unfold adopt
      rw [List.find?_append, h1, h2, Option.or_none]
    simp only [leader, hfind]
  | some o =>
    have hom := List.mem_of_find?_eq_some hf
    have hos : o.spec = spec := by simpa using List.find?_some hf
    by_cases hw : ownerLeads hs chats o = true
    · have h1 := find_filter_none hs spec
        (fun h => !(owners.any (fun o => o.spec == h.spec && ownerLeads hs chats o)))
        (fun h _ he => by
          simp only [Bool.not_eq_false']
          exact List.any_eq_true.2 ⟨o, hom, by simp [hw, hos, he]⟩)
      have h2 := find_filter_same owners spec (fun o => ownerLeads hs chats o)
        (fun x hx he => by rw [owner_unique owners hnd o x spec hf hx he]; exact hw)
      have hfind : (adopt owners hs chats).find? (fun h => h.spec == spec) = some o := by
        unfold adopt
        rw [List.find?_append, h1, h2, hf]
        rfl
      have hp : present chats o.session = true := by
        unfold ownerLeads at hw
        exact (Bool.and_eq_true _ _ ▸ hw).1
      simp [leader, hfind, hw, hp]
    · have hw' : ownerLeads hs chats o = false := by simpa using hw
      have h1 := find_filter_same hs spec
        (fun h => !(owners.any (fun o => o.spec == h.spec && ownerLeads hs chats o)))
        (fun h _ he => by
          simp only [Bool.not_eq_true', List.any_eq_false, Bool.and_eq_true, beq_iff_eq, not_and]
          intro x hx hxs
          rw [owner_unique owners hnd o x spec hf hx (hxs.trans he)]
          exact hw)
      have h2 := find_filter_none owners spec (fun o => ownerLeads hs chats o)
        (fun x hx he => by rw [owner_unique owners hnd o x spec hf hx he]; exact hw')
      have hfind : (adopt owners hs chats).find? (fun h => h.spec == spec) = hs.find? (fun h => h.spec == spec) := by
        unfold adopt
        rw [List.find?_append, h1, h2, Option.or_none]
      simp only [leader, hfind, hw', Bool.false_eq_true, ite_false]

theorem mem_rows (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat) (r : Row) :
    r ∈ rows main tree hs chats ↔
      (∃ s ∈ main, s.name ∉ splitNames main tree ∧ s.name ∉ workingNames hs chats tree ∧ mainRow s = r) ∨
      (∃ l ∈ tree, l.spec.name ∉ splitNames main tree ∧ working hs chats l = true ∧ workRow l = r) := by
  unfold rows
  simp only [List.mem_append, List.mem_map, List.mem_filter, Bool.and_eq_true, Bool.not_eq_true',
    decide_eq_false_iff_not]
  constructor
  · rintro (⟨s, ⟨hm, hn, hw⟩, he⟩ | ⟨l, ⟨hm, hn, hw⟩, he⟩)
    · exact Or.inl ⟨s, hm, hn, hw, he⟩
    · exact Or.inr ⟨l, hm, hn, hw, he⟩
  · rintro (⟨s, hm, hn, hw, he⟩ | ⟨l, hm, hn, hw, he⟩)
    · exact Or.inl ⟨s, ⟨hm, hn, hw⟩, he⟩
    · exact Or.inr ⟨l, ⟨hm, hn, hw⟩, he⟩

theorem split_never_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) : r.name ∉ splitNames main tree := by
  rcases (mem_rows main tree hs chats r).1 hr with ⟨s, _, hn, _, rfl⟩ | ⟨l, _, hn, _, rfl⟩
  · exact hn
  · exact hn

theorem working_leader (hs : List Holder) (chats : List Chat) (l : Located)
    (h : working hs chats l = true) :
    (∃ x, leader hs chats l.spec.name = some x ∧ x.session = l.session) ∧ live chats l.session = true := by
  unfold working at h
  split at h
  · rename_i x hx
    simp only [Bool.and_eq_true, decide_eq_true_eq] at h
    exact ⟨⟨x, hx, h.1⟩, h.2⟩
  · cases h

theorem work_row_is_live_leader (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (x : String) (hr : r ∈ rows main tree hs chats) (hx : r.session = some x) :
    (∃ h, leader hs chats r.name = some h ∧ h.session = x) ∧ live chats x = true := by
  rcases (mem_rows main tree hs chats r).1 hr with ⟨s, _, _, _, rfl⟩ | ⟨l, _, _, hw, rfl⟩
  · cases hx
  · cases hx
    exact working_leader hs chats l hw

theorem live_leader_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (l : Located) (h : Holder) (hl : l ∈ tree) (hlead : leader hs chats l.spec.name = some h)
    (hs' : h.session = l.session) (hlive : live chats l.session = true)
    (hn : l.spec.name ∉ splitNames main tree) :
    ∃ r ∈ rows main tree hs chats, r.name = l.spec.name ∧ r.updated = l.spec.updated ∧ r.session = some l.session := by
  have hw : working hs chats l = true := by simp [working, hlead, hs', hlive]
  exact ⟨workRow l, (mem_rows main tree hs chats _).2 (Or.inr ⟨l, hl, hn, hw, rfl⟩), rfl, rfl, rfl⟩

theorem no_main_row_when_working (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) (hj : r.session = none) :
    r.name ∉ workingNames hs chats tree := by
  rcases (mem_rows main tree hs chats r).1 hr with ⟨s, _, _, hw, rfl⟩ | ⟨l, _, _, _, rfl⟩
  · exact hw
  · cases hj

theorem main_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (s : Spec) (hm : s ∈ main) (hn : s.name ∉ splitNames main tree)
    (hw : s.name ∉ workingNames hs chats tree) : mainRow s ∈ rows main tree hs chats :=
  (mem_rows main tree hs chats _).2 (Or.inl ⟨s, hm, hn, hw, rfl⟩)

end SpecHolders
