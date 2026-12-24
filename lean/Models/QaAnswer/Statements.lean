import Models.QaAnswer.Defs

/-!
# QA の回答の保存のモデル: 守るべき条件の文

利用者が承認する文。証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が
`lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
文の中では、モデルの補助の関数(`nextStatus` など)を使わず、意味をその場に書く。モデルの関数で条件を書くと、
モデルの写しを写しで確かめることになり、条件が独立しないため。
-/

namespace QaAnswer

/-- 保存を断ったとき、質問は変わらない。
    1 手(`step`)が断り(`.rejected r`)で終わったなら、あとの質問 `q'` は元の `q` と同じ。 -/
theorem rejected_unchanged (q q' : Question) (s : Submission) (r : Rejection)
    (h : step q s = (q', .rejected r)) : q' = q := by
  sorry

/-- 取り下げた質問は、何を送っても変わらない。
    状況が取り下げなら、どの送信 `s` でも、1 手のあとの質問は `q` のまま。 -/
theorem withdrawn_fixed (q : Question) (s : Submission)
    (h : q.status = .«取り下げ») : (step q s).1 = q := by
  sorry

/-- 中身の変わらない送信では、何も変わらない(取り下げでなく、版が合い、選択が正しいとき)。
    取り下げでなく、版が合い、文章が同じで、選択を送るならそれが正しく(選択肢の記号だけ・重なりなし・1 つだけの質問では 1 つ以下)今の選択と集まりとして同じなら、`save` は `q` をそのまま返す。選択を送らないときは今の選択を保つので、選択の条件はない。 -/
theorem same_content_noop (q : Question) (s : Submission)
    (hs : q.status ≠ .«取り下げ») (hb : s.base = q.version) (ht : s.text = q.text)
    (hsel : ∀ sel, s.selected = some sel →
      (∀ x ∈ sel, x ∈ q.choices) ∧ sel.Nodup ∧ (q.multi = false → sel.length ≤ 1) ∧
      (∀ x, x ∈ sel ↔ x ∈ q.selected)) :
    save q s = .ok q := by
  sorry

/-- 中身の変わる保存が成功したら、版はちょうど 1 増える。
    `save` が `q'` を返し、`q'` が `q` と違うなら、`q'` の版は `q` の版 + 1。 -/
theorem version_plus_one (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) : q'.version = q.version + 1 := by
  sorry

/-- 保存のあとの状況は、空なら未回答、確定か回答済(変更)からなら回答済(変更)、ほかは回答済。
    `save` が `q` と違う `q'` を返したら、`q'` の文章が空で選択も空なら未回答、そうでなく元の状況が確定か回答済(変更)なら回答済(変更)、ほかは回答済。 -/
theorem status_after_save (q q' : Question) (s : Submission)
    (h : save q s = .ok q') (hne : q' ≠ q) :
    q'.status =
      if q'.text = "" ∧ q'.selected = [] then .«未回答»
      else if q.status = .«確定» ∨ q.status = .«回答済(変更)» then .«回答済(変更)»
      else .«回答済» := by
  sorry

/-- 経緯は、確定の回答を変えたときにちょうど 1 件増え、ほかでは増えない。
    `save` が `q'` を返したら、経緯の件数は、`q'` が `q` と違い元の状況が確定のときだけ 1 増え、ほかは同じ。 -/
theorem history_growth (q q' : Question) (s : Submission)
    (h : save q s = .ok q') :
    q'.history = q.history + (if q' ≠ q ∧ q.status = .«確定» then 1 else 0) := by
  sorry

/-- 保存された選択は、選択肢の記号だけで、重なりが無く、並びの順で、1 つだけの質問では 1 つ以下。
    選択肢に重なりが無い質問で、選択を送った保存が `q` と違う `q'` を返したら、`q'` の選択は選択肢の部分列(`Sublist`。記号だけ・並びの順を一度に表す)で、重なりが無く、1 つだけの質問では長さ 1 以下。 -/
theorem selection_wellformed (q q' : Question) (s : Submission)
    (hc : q.choices.Nodup) (h : save q s = .ok q') (hne : q' ≠ q) (hsel : s.selected.isSome) :
    q'.selected.Sublist q.choices ∧ q'.selected.Nodup ∧
      (q.multi = false → q'.selected.length ≤ 1) := by
  sorry

/-- 保存を何度重ねても、版は減らない。
    どんな送信の列 `ss` を順に進めても(`run`)、あとの版は元の版以上。 -/
theorem version_monotone (q : Question) (ss : List Submission) :
    (run q ss).version ≥ q.version := by
  sorry

end QaAnswer
