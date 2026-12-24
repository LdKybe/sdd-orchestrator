import Models.QaAnswer.Defs

/-!
# QA の回答の保存のモデル: 条件の証明

`Statements.lean` の条件を、同じ名前・同じ文の定理として証明する。
補助の定理(`save_ok_cases` など)は、条件の証明のためだけに置く。
-/
namespace QaAnswer

theorem save_ok_cases {q q' : Question} {s : Submission} (h : save q s = .ok q') :
    q' = q ∨ ∃ chosen,
      q.status ≠ .«取り下げ» ∧ s.base = q.version ∧ chosenSelection q s = .ok chosen ∧
      ¬(s.text = q.text ∧ sameSet chosen q.selected = true) ∧
      q' = updated q s chosen := by
  unfold save at h
  split at h
  · simp at h
  rename_i hst
  split at h
  · simp at h
  rename_i hb
  split at h
  · simp at h
  rename_i chosen hch
  split at h
  · left; simp at h; exact h.symm
  · rename_i hne
    right
    refine ⟨chosen, hst, by simpa using hb, hch, by simpa using hne, ?_⟩
    simp [put, updated] at h
    exact h.symm

theorem updated_ne (q : Question) (s : Submission) (c : List String) : updated q s c ≠ q := by
  intro h
  have := congrArg Question.version h
  simp [updated] at this

/-- 重なりの無い並びの要素が、長さ 1 以下の並びに全部あれば、長さは 1 以下。 -/
theorem length_le_one {l m : List String} (hn : l.Nodup) (hs : ∀ x ∈ l, x ∈ m)
    (hm : m.length ≤ 1) : l.length ≤ 1 := by
  match l, hn, hs with
  | [], _, _ => simp
  | [_], _, _ => simp
  | a :: b :: t, hn, hs =>
    exfalso
    have ha := hs a (by simp)
    have hb := hs b (by simp)
    have hab : a ≠ b := by
      simp [List.nodup_cons] at hn
      exact hn.1.1
    match m, hm with
    | [], _ => simp at ha
    | [c], _ =>
      simp at ha hb
      exact hab (ha.trans hb.symm)
    | _ :: _ :: _, hm => simp at hm

theorem rejected_unchanged (q q' : Question) (s : Submission) (r : Rejection)
    (h : step q s = (q', .rejected r)) : q' = q := by
  unfold step at h
  split at h <;> simp_all

theorem withdrawn_fixed (q : Question) (s : Submission)
    (h : q.status = .«取り下げ») : (step q s).1 = q := by
  simp [step, save, h]

theorem same_content_noop (q : Question) (s : Submission)
    (hs : q.status ≠ .«取り下げ») (hb : s.base = q.version) (ht : s.text = q.text)
    (hsel : ∀ sel, s.selected = some sel →
      (∀ x ∈ sel, x ∈ q.choices) ∧ sel.Nodup ∧ (q.multi = false → sel.length ≤ 1) ∧
      (∀ x, x ∈ sel ↔ x ∈ q.selected)) :
    save q s = .ok q := by
  unfold save
  simp only [hs, hb, ht, bne_self_eq_false, ite_false, Bool.false_eq_true]
  cases hsq : s.selected with
  | none =>
    simp [chosenSelection, hsq, sameSet]
  | some sel =>
    obtain ⟨h1, h2, h3, h4⟩ := hsel sel hsq
    have hc : checkSelection q sel = .ok (q.choices.filter (· ∈ sel)) := by
      unfold checkSelection
      have hall : sel.all (· ∈ q.choices) = true := by simpa using h1
      cases hm : q.multi
      · have hl := h3 hm
        simp [hall, h2, Nat.not_lt.mpr hl]
      · simp [hall, h2]
    simp only [chosenSelection, hsq, hc]
    have hss : sameSet (q.choices.filter (· ∈ sel)) q.selected = true := by
      simp only [sameSet, Bool.and_eq_true, List.all_eq_true, decide_eq_true_eq, List.mem_filter]
      constructor
      · intro x hx; exact (h4 x).1 hx.2
      · intro x hx; exact ⟨h1 x ((h4 x).2 hx), by simpa using (h4 x).2 hx⟩
    simp [hss]

theorem version_plus_one (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) : q'.version = q.version + 1 := by
  rcases save_ok_cases h with h' | ⟨c, -, -, -, -, rfl⟩
  · exact absurd h' hne
  · simp [updated]

theorem status_after_save (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) :
    q'.status =
      if q'.text = "" ∧ q'.selected = [] then .«未回答»
      else if q.status = .«確定» ∨ q.status = .«回答済(変更)» then .«回答済(変更)»
      else .«回答済» := by
  rcases save_ok_cases h with h' | ⟨c, -, -, -, -, rfl⟩
  · exact absurd h' hne
  · simp only [updated, nextStatus, answered]
    by_cases ht : s.text = "" <;> by_cases hc : c = [] <;>
      simp [ht, hc, String.isEmpty_iff]

theorem history_growth (q q' : Question) (s : Submission)
    (h : save q s = .ok q') :
    q'.history = q.history + (if q' ≠ q ∧ q.status = .«確定» then 1 else 0) := by
  rcases save_ok_cases h with rfl | ⟨c, -, -, -, -, rfl⟩
  · simp
  · by_cases hq : q.status = .«確定»
    · rw [ite_eq_left ⟨updated_ne q s c, hq⟩]; simp [updated, hq]
    · rw [ite_eq_right (fun h => hq h.2)]; simp [updated, hq]

theorem selection_wellformed (q q' : Question) (s : Submission)
    (hc : q.choices.Nodup) (h : save q s = .ok q') (hne : q' ≠ q) (hsel : s.selected.isSome) :
    q'.selected.Sublist q.choices ∧ q'.selected.Nodup ∧
      (q.multi = false → q'.selected.length ≤ 1) := by
  rcases save_ok_cases h with h' | ⟨c, -, -, hch, -, rfl⟩
  · exact absurd h' hne
  obtain ⟨sel, hs⟩ := Option.isSome_iff_exists.mp hsel
  simp only [chosenSelection, hs] at hch
  unfold checkSelection at hch
  split at hch
  · simp at hch
  split at hch
  · simp at hch
  rename_i hnd
  split at hch
  · simp at hch
  rename_i hlen
  simp at hch
  subst hch
  have hsub : (q.choices.filter (· ∈ sel)).Sublist q.choices := List.filter_sublist
  have hnd' : (q.choices.filter (· ∈ sel)).Nodup := hc.sublist hsub
  refine ⟨by simp [updated], by simpa [updated] using hnd', ?_⟩
  intro hm
  have hsl : sel.length ≤ 1 := by simp_all
  simpa [updated] using
    length_le_one hnd' (fun x hx => by simp at hx; exact hx.2) hsl

theorem step_version_ge (q : Question) (s : Submission) : (step q s).1.version ≥ q.version := by
  unfold step
  split
  · rename_i q' h
    rcases save_ok_cases h with rfl | ⟨c, -, -, -, -, rfl⟩
    · exact Nat.le_refl _
    · simp [updated]
  · exact Nat.le_refl _

theorem version_monotone (q : Question) (ss : List Submission) :
    (run q ss).version ≥ q.version := by
  induction ss generalizing q with
  | nil => exact Nat.le_refl _
  | cons s ss ih =>
    exact Nat.le_trans (step_version_ge q s) (ih _)

end QaAnswer
