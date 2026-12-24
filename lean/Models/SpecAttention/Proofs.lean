import Models.SpecAttention.Defs

/-!
# 利用者の操作を待つスペックのモデル: 証明

`Statements.lean` と同じ名前・同じ文の定理と、その証明。
-/

namespace SpecAttention

theorem archived_waits_for_nothing (s : Spec) (h : s.archived = true) :
    awaitingApproval s = false ∧ awaitingAnswer s = false := by
  simp [awaitingApproval, awaitingAnswer, openQuestions, h]

theorem approve_only_what_was_read (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    awaitingApproval s = true ∧ r = s.rev ∧ t.approved = true ∧ awaitingApproval t = false := by
  simp only [act] at h
  split at h
  · rename_i hc
    simp only [Bool.and_eq_true, beq_iff_eq] at hc
    cases h
    exact ⟨hc.1, hc.2, rfl, by simp [awaitingApproval]⟩
  · cases h

theorem approve_accepted (s : Spec) (h : awaitingApproval s = true) :
    (act s (.approve s.rev)).isSome = true := by
  simp [act, h]

theorem revised_waits_again (s t u : Spec) (r r' : Nat)
    (h : act s (.revise r) = some t) (h' : act t (.resolve r') = some u) :
    awaitingApproval t = false ∧ awaitingApproval u = true ∧ u.rev = r' := by
  simp only [act] at h
  split at h
  · rename_i hc
    simp only [Bool.and_eq_true] at hc
    cases h
    simp only [act, ite_true] at h'
    cases h'
    have ha := hc.1
    simp only [awaitingApproval, Bool.and_eq_true] at ha
    refine ⟨by simp [awaitingApproval], ?_, rfl⟩
    simp only [awaitingApproval, Bool.and_eq_true]
    exact ⟨ha.1, rfl⟩
  · cases h

theorem open_revision_blocks_approval (s : Spec) (r : Nat) (h : s.openRevision = true) :
    act s (.approve r) = none := by
  simp [act, awaitingApproval, h]

theorem unarchive_restores (s : Spec) (h : s.archived = false) :
    (act s .archive).bind (fun t => act t .unarchive) = some s := by
  cases s
  simp_all [act]

theorem act_keeps_questions (s t : Spec) (a : Act) (h : act s a = some t) :
    t.unanswered = s.unanswered ∧ t.name = s.name := by
  cases a <;> simp only [act] at h
  case archive => cases h; exact ⟨rfl, rfl⟩
  case unarchive => cases h; exact ⟨rfl, rfl⟩
  all_goals
    split at h
    · cases h; exact ⟨rfl, rfl⟩
    · cases h

theorem qaList_members (specs : List Spec) (s : Spec) :
    s ∈ qaList specs ↔ s ∈ specs ∧ s.hasQa = true ∧ s.archived = false := by
  simp [qaList, List.mem_mergeSort]

theorem qaBefore_trans (a b c : Spec) : qaBefore a b = true → qaBefore b c = true → qaBefore a c = true := by
  unfold qaBefore
  cases awaitingAnswer a <;> cases awaitingAnswer b <;> cases awaitingAnswer c <;> simp <;> omega

theorem qaBefore_total (a b : Spec) : (qaBefore a b || qaBefore b a) = true := by
  unfold qaBefore
  cases awaitingAnswer a <;> cases awaitingAnswer b <;> simp <;> omega

theorem qaList_order (specs : List Spec) :
    (qaList specs).Pairwise (fun a b =>
      (awaitingAnswer b = true → awaitingAnswer a = true) ∧
      (awaitingAnswer a = awaitingAnswer b → b.updated ≤ a.updated)) := by
  have h := List.pairwise_mergeSort (le := qaBefore) qaBefore_trans qaBefore_total
    (specs.filter (fun s => s.hasQa && !s.archived))
  refine List.Pairwise.imp ?_ h
  intro a b hab
  unfold qaBefore at hab
  cases ha : awaitingAnswer a <;> cases hb : awaitingAnswer b <;> simp_all

theorem listBefore_trans (a b c : Row) : listBefore a b = true → listBefore b c = true → listBefore a c = true := by
  unfold listBefore
  cases waiting a.spec <;> cases waiting b.spec <;> cases waiting c.spec <;> simp <;> omega

theorem listBefore_total (a b : Row) : (listBefore a b || listBefore b a) = true := by
  unfold listBefore
  cases waiting a.spec <;> cases waiting b.spec <;> simp <;> omega

theorem approvalCount_matches_list (rows : List Row) :
    approvalCount (rows.map Row.spec) = ((specList rows).filter (fun r => awaitingApproval r.spec)).length := by
  have hp : (specList rows).Perm rows := List.mergeSort_perm rows listBefore
  rw [(hp.filter _).length_eq]
  simp [approvalCount, List.filter_map, Function.comp_def]

theorem answerCount_matches_list (rows : List Row) :
    answerCount (rows.map Row.spec) =
      (((specList rows).filter (fun r => awaitingAnswer r.spec)).map (fun r => (openQuestions r.spec).length)).sum := by
  have hp : (specList rows).Perm rows := List.mergeSort_perm rows listBefore
  rw [((hp.filter _).map _).sum_nat]
  clear hp
  induction rows with
  | nil => rfl
  | cons r rs ih =>
    simp only [answerCount, List.map_cons, List.sum_cons, List.filter_cons] at ih ⊢
    rw [ih]
    cases h : awaitingAnswer r.spec
    · have : openQuestions r.spec = [] := by simpa [awaitingAnswer] using h
      simp [this]
    · simp

theorem count_zero_iff_none_waits (specs : List Spec) :
    (approvalCount specs = 0 ↔ ∀ s ∈ specs, awaitingApproval s = false) ∧
    (answerCount specs = 0 ↔ ∀ s ∈ specs, awaitingAnswer s = false) := by
  constructor
  · simp [approvalCount]
  · induction specs with
    | nil => simp [answerCount]
    | cons s ss ih =>
      simp only [answerCount, List.map_cons, List.sum_cons, Nat.add_eq_zero_iff, List.forall_mem_cons] at ih ⊢
      rw [ih]
      simp [awaitingAnswer]

theorem approve_lowers_count (before after : List Spec) (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    approvalCount (before ++ s :: after) = approvalCount (before ++ t :: after) + 1 ∧
    answerCount (before ++ s :: after) = answerCount (before ++ t :: after) := by
  obtain ⟨hs, _, _, ht⟩ := approve_only_what_was_read s t r h
  have hq : openQuestions t = openQuestions s := by
    simp only [act] at h
    split at h
    · cases h; rfl
    · cases h
  constructor
  · simp [approvalCount, List.filter_append, hs, ht]
    omega
  · simp [answerCount, hq]

theorem specList_keeps_rows (rows : List Row) :
    (specList rows).Perm rows := by
  exact List.mergeSort_perm rows listBefore

theorem specList_order (rows : List Row) :
    (specList rows).Pairwise (fun a b =>
      (waiting b.spec = true → waiting a.spec = true) ∧
      (waiting a.spec = waiting b.spec → b.changed ≤ a.changed)) := by
  have h := List.pairwise_mergeSort (le := listBefore) listBefore_trans listBefore_total rows
  refine List.Pairwise.imp ?_ h
  intro a b hab
  unfold listBefore at hab
  cases ha : waiting a.spec <;> cases hb : waiting b.spec <;> simp_all

theorem no_repeated_notice (s : Spec) :
    notifyApproval (remember s) s = false ∧ notifyAnswer (remember s) s = false := by
  simp [notifyApproval, notifyAnswer, remember]

theorem new_wait_is_notified (s t : Spec) :
    (awaitingApproval s = false → awaitingApproval t = true → notifyApproval (remember s) t = true) ∧
    (awaitingAnswer s = false → awaitingAnswer t = true → notifyAnswer (remember s) t = true) := by
  constructor
  · intro h h'
    simp [notifyApproval, remember, h, h']
  · intro h h'
    simp only [awaitingAnswer, Bool.not_eq_false', Bool.not_eq_true', List.isEmpty_iff] at h h'
    cases hq : openQuestions t with
    | nil => simp [hq] at h'
    | cons q qs => simp [notifyAnswer, remember, h, hq]

theorem notice_only_when_waiting (seen : Seen) (s : Spec) :
    (notifyApproval seen s = true → awaitingApproval s = true) ∧
    (notifyAnswer seen s = true → awaitingAnswer s = true) := by
  constructor
  · intro h
    simp only [notifyApproval, Bool.and_eq_true] at h
    exact h.1
  · intro h
    cases hq : openQuestions s with
    | nil => simp [notifyAnswer, hq] at h
    | cons q qs => simp [awaitingAnswer, hq]

theorem settle_keeps_new_notices (seen : Seen) (s : Spec) :
    notifyApproval (settle seen s) s = notifyApproval seen s ∧
    notifyAnswer (settle seen s) s = notifyAnswer seen s := by
  constructor
  · cases h : awaitingApproval s <;> simp [notifyApproval, settle, h]
  · unfold notifyAnswer settle
    rw [Bool.eq_iff_iff]
    simp only [List.any_eq_true]
    constructor
    · rintro ⟨q, hq, hn⟩
      exact ⟨q, hq, by simp_all⟩
    · rintro ⟨q, hq, hn⟩
      exact ⟨q, hq, by simp_all⟩

theorem panelBefore_trans (a b c : Panel) : panelBefore a b = true → panelBefore b c = true → panelBefore a c = true := by
  unfold panelBefore
  cases decide (0 < a.unanswered) <;> cases decide (0 < b.unanswered) <;> cases decide (0 < c.unanswered) <;>
    cases a.own <;> cases b.own <;> cases c.own <;> simp <;> omega

theorem panelBefore_total (a b : Panel) : (panelBefore a b || panelBefore b a) = true := by
  unfold panelBefore
  cases decide (0 < a.unanswered) <;> cases decide (0 < b.unanswered) <;>
    cases a.own <;> cases b.own <;> simp <;> omega

theorem panel_head (ps : List Panel) (p : Panel) (hp : p ∈ ps) :
    ∃ q, (panelOrder ps).head? = some q ∧ q ∈ ps ∧ (q = p ∨ panelBefore q p = true) := by
  have h := List.pairwise_mergeSort (le := panelBefore) panelBefore_trans panelBefore_total ps
  have hm : p ∈ ps.mergeSort panelBefore := List.mem_mergeSort.mpr hp
  unfold panelOrder
  cases hs : ps.mergeSort panelBefore with
  | nil => simp [hs] at hm
  | cons q qs =>
    rw [hs] at h hm
    refine ⟨q, rfl, ?_, ?_⟩
    · exact List.mem_mergeSort.mp (hs ▸ List.mem_cons_self)
    · cases List.mem_cons.mp hm with
      | inl e => exact Or.inl e.symm
      | inr e => exact Or.inr ((List.pairwise_cons.mp h).1 p e)

theorem panel_opens_unanswered (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q ∈ ps := by
  obtain ⟨q, hq, hm, hb⟩ := panel_head ps p hp
  refine ⟨q, hq, ?_, hm⟩
  cases hb with
  | inl e => rw [e]; exact hu
  | inr hb =>
    unfold panelBefore at hb
    by_cases hz : 0 < q.unanswered
    · exact hz
    · simp [hu, hz] at hb

theorem panel_prefers_own (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered)
    (ho : p.own = true) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q.own = true := by
  obtain ⟨q, hq, _, hb⟩ := panel_head ps p hp
  refine ⟨q, hq, ?_⟩
  cases hb with
  | inl e => rw [e]; exact ⟨hu, ho⟩
  | inr hb =>
    unfold panelBefore at hb
    by_cases hz : 0 < q.unanswered
    · refine ⟨hz, ?_⟩
      cases hown : q.own
      · simp [hu, hz, ho, hown] at hb
      · rfl
    · simp [hu, hz] at hb

end SpecAttention
