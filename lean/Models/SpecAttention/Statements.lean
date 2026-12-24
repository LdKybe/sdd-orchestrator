import Models.SpecAttention.Defs

/-!
# 利用者の操作を待つスペックのモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace SpecAttention

/-- アーカイブ済みのスペックは、承認待ちにも回答待ちにもならない。
    `s.archived` が真なら、`awaitingApproval` も `awaitingAnswer` も偽。 -/
theorem archived_waits_for_nothing (s : Spec) (h : s.archived = true) :
    awaitingApproval s = false ∧ awaitingAnswer s = false := by
  sorry

/-- 承認を受けるのは、承認待ちで、利用者が読んだ版が今の要件の版と同じときだけ。受けたあとは承認済みで、承認待ちではない。
    `act s (.approve r)` が `t` なら、`s` は承認待ち、`r` は `s.rev`、`t` は承認済み。 -/
theorem approve_only_what_was_read (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    awaitingApproval s = true ∧ r = s.rev ∧ t.approved = true ∧ awaitingApproval t = false := by
  sorry

/-- 承認待ちのスペックは、今の版を読んだ利用者がいつでも承認できる。
    `s` が承認待ちなら、`act s (.approve s.rev)` は断られない。 -/
theorem approve_accepted (s : Spec) (h : awaitingApproval s = true) :
    (act s (.approve s.rev)).isSome = true := by
  sorry

/-- 修正を頼むと承認待ちでなくなり、エージェントが直し終えると、再び承認待ちになる。
    修正の依頼のあとが `t`、直し終えたあとが `u` なら、`t` は承認待ちでなく、`u` は承認待ちで、版は直したあとの `r'`。 -/
theorem revised_waits_again (s t u : Spec) (r r' : Nat)
    (h : act s (.revise r) = some t) (h' : act t (.resolve r') = some u) :
    awaitingApproval t = false ∧ awaitingApproval u = true ∧ u.rev = r' := by
  sorry

/-- 修正の依頼の対処が済むまで、承認は受けない。
    `s.openRevision` が真なら、どの版の承認も断る。 -/
theorem open_revision_blocks_approval (s : Spec) (r : Nat) (h : s.openRevision = true) :
    act s (.approve r) = none := by
  sorry

/-- アーカイブを取り消すと、アーカイブする前の状態にそのまま戻る。
    アーカイブ済みでない `s` をアーカイブして取り消すと、`s` と同じ。 -/
theorem unarchive_restores (s : Spec) (h : s.archived = false) :
    (act s .archive).bind (fun t => act t .unarchive) = some s := by
  sorry

/-- どの操作も、未回答の質問とスペックの名前を変えない。
    `act s a` が `t` なら、`t` の `unanswered` と `name` は `s` と同じ。 -/
theorem act_keeps_questions (s t : Spec) (a : Act) (h : act s a = some t) :
    t.unanswered = s.unanswered ∧ t.name = s.name := by
  sorry

/-- QA の一覧に出るのは、QA があってアーカイブ済みでないスペックの全部で、ほかは出ない。
    `s` が一覧にあることと、`s` が元の並びにあって `hasQa` が真、`archived` が偽であることは同じ。 -/
theorem qaList_members (specs : List Spec) (s : Spec) :
    s ∈ qaList specs ↔ s ∈ specs ∧ s.hasQa = true ∧ s.archived = false := by
  sorry

/-- QA の一覧では、回答待ちのスペックが、そうでないスペックより必ず先に並び、同じ組の中では更新の新しい物が先に並ぶ。
    前にある `a` と後ろにある `b` は、`b` が回答待ちなら `a` も回答待ちで、回答待ちかどうかが同じなら `b.updated ≤ a.updated`。 -/
theorem qaList_order (specs : List Spec) :
    (qaList specs).Pairwise (fun a b =>
      (awaitingAnswer b = true → awaitingAnswer a = true) ∧
      (awaitingAnswer a = awaitingAnswer b → b.updated ≤ a.updated)) := by
  sorry

/-- 承認待ちの件数は、スペックの一覧に出る承認待ちのスペックの数と同じ。
    一覧の行 `rows` のスペックから数えた件数は、並べたあとの一覧から承認待ちの行だけを残した長さと等しい。 -/
theorem approvalCount_matches_list (rows : List Row) :
    approvalCount (rows.map Row.spec) = ((specList rows).filter (fun r => awaitingApproval r.spec)).length := by
  sorry

/-- 回答待ちの件数は、スペックの一覧に出る回答待ちのスペックの、未回答の質問の数の合計と同じ。
    一覧の行 `rows` のスペックから数えた件数は、並べたあとの一覧から回答待ちの行だけを残し、質問の数を足した物と等しい。 -/
theorem answerCount_matches_list (rows : List Row) :
    answerCount (rows.map Row.spec) =
      (((specList rows).filter (fun r => awaitingAnswer r.spec)).map (fun r => (openQuestions r.spec).length)).sum := by
  sorry

/-- 承認待ちの件数が 0 になるのは、承認待ちのスペックが 1 つも無いときだけ。回答待ちの件数も同じ。
    承認待ちの件数が 0 であることと、承認待ちのスペックが無いことは同じ。回答待ちも同じ。 -/
theorem count_zero_iff_none_waits (specs : List Spec) :
    (approvalCount specs = 0 ↔ ∀ s ∈ specs, awaitingApproval s = false) ∧
    (answerCount specs = 0 ↔ ∀ s ∈ specs, awaitingAnswer s = false) := by
  sorry

/-- 承認待ちのスペックを 1 つ承認すると、承認待ちの件数はちょうど 1 減り、回答待ちの件数は変わらない。
    並びの中の `s` を、承認を受けたあとの `t` に替えた前後の件数を比べる。 -/
theorem approve_lowers_count (before after : List Spec) (s t : Spec) (r : Nat) (h : act s (.approve r) = some t) :
    approvalCount (before ++ s :: after) = approvalCount (before ++ t :: after) + 1 ∧
    answerCount (before ++ s :: after) = answerCount (before ++ t :: after) := by
  sorry

/-- スペックの一覧の並べ替えで、スペックが消えたり、2 回出たり、増えたりしない。
    並べたあとの行は、渡された行の順番だけを変えた物。 -/
theorem specList_keeps_rows (rows : List Row) :
    (specList rows).Perm rows := by
  sorry

/-- スペックの一覧では、承認待ちか回答待ちのスペックが、どちらでもないスペックより必ず先に並び、同じ組の中では更新の新しい物が先に並ぶ。
    前にある `a` と後ろにある `b` は、`b` が承認待ちか回答待ちなら `a` もそうで、そうかどうかが同じなら `b.changed ≤ a.changed`。 -/
theorem specList_order (rows : List Row) :
    (specList rows).Pairwise (fun a b =>
      (waiting b.spec = true → waiting a.spec = true) ∧
      (waiting a.spec = waiting b.spec → b.changed ≤ a.changed)) := by
  sorry

/-- 同じ承認待ちや回答待ちを 2 回通知しない。
    `s` の承認待ちと回答待ちを記録したあと、`s` が変わらなければ、どちらの通知も出さない。 -/
theorem no_repeated_notice (s : Spec) :
    notifyApproval (remember s) s = false ∧ notifyAnswer (remember s) s = false := by
  sorry

/-- 承認待ちでなかったスペックが承認待ちになるか、回答待ちでなかったスペックが回答待ちになれば、必ず通知する。
    記録した時点の `s` が承認待ちでなく、今の `t` が承認待ちなら承認待ちの通知を、`s` が回答待ちでなく `t` が回答待ちなら回答待ちの通知を出す。 -/
theorem new_wait_is_notified (s t : Spec) :
    (awaitingApproval s = false → awaitingApproval t = true → notifyApproval (remember s) t = true) ∧
    (awaitingAnswer s = false → awaitingAnswer t = true → notifyAnswer (remember s) t = true) := by
  sorry

/-- 通知を出すのは、承認待ち・回答待ちのスペックだけ(アーカイブ済みのスペックの通知は出ない)。
    承認待ちの通知を出すなら `s` は承認待ち、回答待ちの通知を出すなら `s` は回答待ち。 -/
theorem notice_only_when_waiting (seen : Seen) (s : Spec) :
    (notifyApproval seen s = true → awaitingApproval s = true) ∧
    (notifyAnswer seen s = true → awaitingAnswer s = true) := by
  sorry

/-- 利用者が画面で操作しても、まだ通知していない承認待ちや回答待ちの通知は失われず、通知済みの物をもう一度通知することもない。
    記録を `settle` で直す前と後で、`s` についてどちらの通知を出すかは同じ。 -/
theorem settle_keeps_new_notices (seen : Seen) (s : Spec) :
    notifyApproval (settle seen s) s = notifyApproval seen s ∧
    notifyAnswer (settle seen s) s = notifyAnswer seen s := by
  sorry

/-- 未回答の質問のある QA が候補に 1 つでもあれば、QA のボタンは未回答の質問のある QA を開く。
    候補 `ps` に未回答のある `p` があれば、並びの先頭 `q` があり、`q` にも未回答があり、`q` は候補の 1 つ。 -/
theorem panel_opens_unanswered (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q ∈ ps := by
  sorry

/-- その会話が担当のスペックに未回答の質問があれば、QA のボタンは、その会話が担当の QA を開く。
    候補 `ps` に、担当で未回答のある `p` があれば、並びの先頭 `q` は担当で、未回答がある。 -/
theorem panel_prefers_own (ps : List Panel) (p : Panel) (hp : p ∈ ps) (hu : 0 < p.unanswered)
    (ho : p.own = true) :
    ∃ q, (panelOrder ps).head? = some q ∧ 0 < q.unanswered ∧ q.own = true := by
  sorry

end SpecAttention
