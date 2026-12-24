import Models.SpecHolders.Defs

/-!
# スペックを進めている会話のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace SpecHolders

/-- 進めている会話が決まっていないスペックを会話が書くと、その会話が進めている会話になる。
    `h.spec` を進めている会話が無く、書いた会話が今あれば、書いたあとの進めている会話の記録は `h`。 -/
theorem take_first (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (hnone : leader hs chats h.spec = none) (hp : present chats h.session = true) :
    leader (take hs chats marked h) chats h.spec = some h := by
  sorry

/-- 進めている会話が終了していなければ、統括の印の無い別の会話が書いても、引き継がない。
    終了していない会話 `now.session` が進めていれば、印の無い会話が書いても記録は変わらない。 -/
theorem take_refused (hs : List Holder) (chats : List Chat) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hlive : live chats now.session = true) :
    take hs chats false h = hs := by
  sorry

/-- 統括の印のある会話が書くと、いつでもその会話が進めている会話になる。
    書いた会話が今あれば、書いたあとに進めている会話は `h.session`。 -/
theorem take_by_orchestrator (hs : List Holder) (chats : List Chat) (h : Holder)
    (hp : present chats h.session = true) :
    ∃ now, leader (take hs chats true h) chats h.spec = some now ∧ now.session = h.session := by
  sorry

/-- 進めている会話が終了していれば、次に書いた会話が引き継ぐ。
    進めている会話 `now.session` が終了していて、書いた会話が今あれば、書いたあとに進めている会話は `h.session`。 -/
theorem take_from_ended (hs : List Holder) (chats : List Chat) (marked : Bool) (h now : Holder)
    (hl : leader hs chats h.spec = some now) (hend : live chats now.session = false)
    (hp : present chats h.session = true) :
    ∃ n, leader (take hs chats marked h) chats h.spec = some n ∧ n.session = h.session := by
  sorry

/-- スペックを書いても、ほかのスペックを進めている会話は変わらない。
    `h.spec` と違うスペック `s` を進めている会話は、書く前と後で同じ。 -/
theorem take_keeps_other (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder)
    (s : String) (hne : s ≠ h.spec) :
    leader (take hs chats marked h) chats s = leader hs chats s := by
  sorry

/-- 消えた会話は、どのスペックも進めていない。
    進めている会話の記録 `h` があれば、`h.session` の会話は今ある。 -/
theorem leader_present (hs : List Holder) (chats : List Chat) (s : String) (h : Holder)
    (hl : leader hs chats s = some h) : present chats h.session = true := by
  sorry

/-- 会話の画面に出すスペックは、その会話が進めているスペックと、ちょうど同じ。
    `n` が `ledBy` にあるのは、`n` を進めている会話が `session` のとき、そのときだけ。 -/
theorem ledBy_iff (hs : List Holder) (chats : List Chat) (session n : String) :
    n ∈ ledBy hs chats session ↔ ∃ h, leader hs chats n = some h ∧ h.session = session := by
  sorry

/-- 担当を移し替えても、どのスペックも、進めている会話は変わらない。
    担当の並び `owners` に同じスペックの重なりが無ければ、移し替えたあとの記録だけで決めた会話は、移し替える前の決まりで決めた会話と同じ。 -/
theorem adopt_keeps_leader (owners hs : List Holder) (chats : List Chat) (spec : String)
    (hnd : (owners.map (fun o => o.spec)).Nodup) :
    leader (adopt owners hs chats) chats spec = oldLeader owners hs chats spec := by
  sorry

/-- 分割の印のあるスペックは、一覧にどの行としても出ない。
    一覧の行 `r` の名前は、`splitNames main tree` に無い。 -/
theorem split_never_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) : r.name ∉ splitNames main tree := by
  sorry

/-- 作業中の行に出る会話は、そのスペックを進めている、終了していない会話。
    一覧の行 `r` の `session` が `some x` なら、`r.name` を進めている会話は `x` で、`x` は終了していない。 -/
theorem work_row_is_live_leader (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (x : String) (hr : r ∈ rows main tree hs chats) (hx : r.session = some x) :
    (∃ h, leader hs chats r.name = some h ∧ h.session = x) ∧ live chats x = true := by
  sorry

/-- 進めている会話が終了していないスペックは、分割の印が無ければ、作業中の行として出る。
    写しの `l` の会話が `l` のスペックを進めていて、終了していなくて、名前が `splitNames` に無ければ、名前と更新時刻が `l` と同じで、`l.session` を付けた行がある。 -/
theorem live_leader_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (l : Located) (h : Holder) (hl : l ∈ tree) (hlead : leader hs chats l.spec.name = some h)
    (hs' : h.session = l.session) (hlive : live chats l.session = true)
    (hn : l.spec.name ∉ splitNames main tree) :
    ∃ r ∈ rows main tree hs chats, r.name = l.spec.name ∧ r.updated = l.spec.updated ∧ r.session = some l.session := by
  sorry

/-- 作業中のスペックには、本体の行が出ない(同じスペックが 2 行にならない)。
    一覧の行 `r` の `session` が `none` なら、`r.name` は `workingNames` に無い。 -/
theorem no_main_row_when_working (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (r : Row) (hr : r ∈ rows main tree hs chats) (hj : r.session = none) :
    r.name ∉ workingNames hs chats tree := by
  sorry

/-- 分割の印が無く、作業中でもない本体のスペックは、一覧に出る(進めている会話が終了したスペックも含む)。
    `main` の `s` の名前が `splitNames` にも `workingNames` にも無ければ、`mainRow s` が一覧にある。 -/
theorem main_shown (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat)
    (s : Spec) (hm : s ∈ main) (hn : s.name ∉ splitNames main tree)
    (hw : s.name ∉ workingNames hs chats tree) : mainRow s ∈ rows main tree hs chats := by
  sorry

end SpecHolders
