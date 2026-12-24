import Models.MeasureReuse.Defs

/-!
# 計測の結果の使い回しのモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace MeasureReuse

/-- 保存した結果を使うのは、入力とはかる範囲が全部同じで、確かめられた結果があるときだけである。
    `obtain1` が番号 `i` の保存した結果を使ったなら、`fresh` は偽で、その番号の `s` が残っていて、`s.job` は今の計測と等しい。 -/
theorem reuse_same_inputs (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh saved go j).how = .saved i) :
    fresh = false ∧ j.inputs.isSome = true ∧
      ∃ s ∈ saved, s.id = i ∧ s.job = j ∧ s.result.readable = true ∧ (obtain1 fresh saved go j).result = s.result := by
  sorry

/-- ファイルの中身、起動の仕方、道具の版、コマンドのコード、はかる範囲のどれか 1 つでも違えば、範囲の全部をはかり直す。
    残っているどの `s` も、入力か範囲が今の `j` と違えば、`obtain1` は `j` をそのまま(範囲を減らさずに)はかる。 -/
theorem changed_input_measures_again (fresh : Bool) (saved : List Saved) (go : Job → Result) (j : Job)
    (h : ∀ s ∈ saved, s.job.inputs ≠ j.inputs ∨ s.job.range ≠ j.range) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } := by
  sorry

/-- 保存した結果を使わない指定なら、何が残っていても、全部の計測をはかる。
    `fresh` が真の `check` の結果のどの行も、`how` が `ran` で、結果は `go` の物。 -/
theorem fresh_measures_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check true early last saved go jobs).first ++ (check true early last saved go jobs).rows) :
    r.how = .ran ∧ r.result = go r.job := by
  sorry

/-- 入力を読み取れないときは、保存した結果を使わずにはかり、その結果も保存しない。
    `inputs` が `none` なら、`obtain1` ははかり、`keep` は並びを変えない。 -/
theorem unknown_inputs_measure (fresh : Bool) (saved : List Saved) (go : Job → Result) (j a : Job) (id : Nat) (r : Result)
    (h : j.inputs = none) :
    obtain1 fresh saved go j = { job := j, how := .ran, result := go j } ∧ keep saved (.finished id j a r) = saved := by
  sorry

/-- はかっている間に入力が変わった計測、確かめられなかった計測、途中で止まった計測は、何も残さない。
    始まりと終わりの入力が違うか、`readable` が偽なら `keep` は並びを変えない。`killed` もいつも変えない。 -/
theorem unfinished_leaves_nothing (saved : List Saved) (b a j : Job) (id : Nat) (r : Result)
    (h : a ≠ b ∨ r.readable = false) :
    keep saved (.finished id b a r) = saved ∧ keep saved (.killed j) = saved := by
  sorry

/-- 終わりまではかった計測は、そのあとで何が起きても(ほかの計測が途中で止まっても)、同じ入力ならはかり直さない。
    `finished` のあとにどんな `later` が続いても、`obtain1` は残っている `s` を使う。 -/
theorem finished_is_not_repeated (earlier later : List Event) (go : Job → Result) (j : Job) (id : Nat) (r : Result)
    (hi : j.inputs.isSome = true) (hr : r.readable = true) :
    ∃ s : Saved, obtain1 false (replay (earlier ++ .finished id j j r :: later)) go j = { job := j, how := .saved s.id, result := s.result } ∧
      s.job = j := by
  sorry

/-- 使った結果は、いまと同じ入力と範囲に対して、実際に終わりまではかった物である。途中で止まった計測の結果は使われない。
    `obtain1` が番号 `i` の結果を使ったなら、始まりも終わりも `j` で、確かめられた、その番号の `finished` が `events` にある。 -/
theorem reuse_has_real_run (events : List Event) (fresh : Bool) (go : Job → Result) (j : Job) (i : Nat)
    (h : (obtain1 fresh (replay events) go j).how = .saved i) :
    ∃ r, Event.finished i j j r ∈ events ∧ r.readable = true ∧ (obtain1 fresh (replay events) go j).result = r := by
  sorry

/-- 合格になるのは、合格に要る計測の全部に、確かめられて基準を満たす結果があり、行わなかった計測が無いときだけである。
    `passed` が真なら、`rows` の計測は `jobs` と同じ並びで、どの結果も `ok`、`skipped` は空。 -/
theorem pass_needs_every_result (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).passed = true) :
    (check fresh early last saved go jobs).rows.map Row.job = jobs ∧
      (∀ r ∈ (check fresh early last saved go jobs).rows, ok r.result = true) ∧
      (check fresh early last saved go jobs).skipped = [] := by
  sorry

/-- 早く返す指定が無ければ、不合格でも、全部の計測の結果がそろう。
    `early` が偽なら、`first` と `skipped` は空で、`rows` の計測は `jobs` と同じ並び。 -/
theorem without_early_everything_is_measured (fresh : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) :
    (check fresh false last saved go jobs).first = [] ∧
      (check fresh false last saved go jobs).rows.map Row.job = jobs ∧
      (check fresh false last saved go jobs).skipped = [] := by
  sorry

/-- 先にはかるのは、直前の計測で生き残りのあった関数のうち、いまのはかる範囲に入る物の全部で、ほかの物は入らない。
    `again` が `k` を返すなら、`k` の範囲に入ることと、今の範囲に入り直前に残っていたことは同じ。返さないなら、そういう関数は無い。 -/
theorem first_is_left_in_range (last : List Left) (j : Job) (h : j.mutation = true) :
    (∀ k, again last j = some k → k.target = j.target ∧ k.inputs = j.inputs ∧
      ∀ u, u ∈ k.range ↔ u ∈ j.range ∧ u ∈ leftOf last j.target) ∧
    (again last j = none → ∀ u ∈ j.range, u ∉ leftOf last j.target) := by
  sorry

/-- 残りの計測を行わないのは、早く返す指定があって、先にはかった関数に生き残りが残っているときだけで、必ず不合格になる。
    `skipped` が空でなければ、`early` は真、`passed` は偽で、`first` に `remains` の行がある。 -/
theorem skipping_needs_survivors (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (h : (check fresh early last saved go jobs).skipped ≠ []) :
    early = true ∧ (check fresh early last saved go jobs).passed = false ∧
      ∃ r ∈ (check fresh early last saved go jobs).first, remains r = true := by
  sorry

/-- 先にはかった関数に生き残りが残っていれば、残りの計測は行わない。
    `first` に `remains` の行があれば、`rows` は空。 -/
theorem survivors_stop_the_rest (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (r : Row)
    (h : r ∈ (check fresh early last saved go jobs).first) (hr : remains r = true) :
    (check fresh early last saved go jobs).rows = [] ∧ (check fresh early last saved go jobs).passed = false := by
  sorry

/-- 合格に要る計測は、行ったか、行わなかったかのどちらかで、必ず結果に載る。
    `jobs` のどの `j` も、`first` か `rows` に行があるか、`skipped` に入っている。 -/
theorem every_job_is_listed (fresh early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job) (j : Job)
    (h : j ∈ jobs) :
    (∃ r ∈ (check fresh early last saved go jobs).first ++ (check fresh early last saved go jobs).rows, r.job = j) ∨
      j ∈ (check fresh early last saved go jobs).skipped := by
  sorry

/-- 保存した結果を使っても、早く返しても、合否は、何も使わずに全部をはかったときと同じである。
    残っている結果がはかり直した結果と同じで(`hs`)、範囲を絞ってはかって出る生き残りが、範囲の全部をはかっても出るなら(`hc`)、`passed` は等しい。 -/
theorem same_verdict_as_measuring_all (early : Bool) (last : List Left) (saved : List Saved) (go : Job → Result) (jobs : List Job)
    (hs : ∀ s ∈ saved, s.result = go s.job)
    (hc : ∀ j ∈ jobs, ∀ k, again last j = some k → (go k).readable = true → (go k).left ≠ [] → ok (go j) = false) :
    (check false early last saved go jobs).passed = (check true false last [] go jobs).passed := by
  sorry

/-- 覚えている生き残りは、その対象の、いちばん新しい確かめられたミューテーションテストの物である。ほかの計測では変わらない。
    最後の行 `r` が確かめられたミューテーションテストなら、その対象の関数は `r` の生き残り。そうでなければ、どの対象も前のまま。 -/
theorem latest_survivors_are_remembered (last : List Left) (rows : List Row) (r : Row) :
    if r.job.mutation = true ∧ r.result.readable = true then
      leftOf (remember last (rows ++ [r])) r.job.target = r.result.left
    else remember last (rows ++ [r]) = remember last rows := by
  sorry

end MeasureReuse
