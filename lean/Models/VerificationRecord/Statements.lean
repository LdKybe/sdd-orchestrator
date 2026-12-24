import Models.VerificationRecord.Defs

/-!
# 検査の記録のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace VerificationRecord

/-- 記録の結果を返すのは、コマンド、道具と環境の版、入力に数えるファイル、読むコミットの中身が、その記録を作ったときと全部同じときだけである。
    `start` が `reuse r` なら、`r` は残っている記録で、その鍵は今の鍵と等しい。 -/
theorem reuse_same_inputs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r ∈ records ∧ r.key = keyOf c v := by
  sorry

/-- 入力に数えるファイルが 1 つでも変わっていれば、古い記録の結果は返らない。
    `start` が `reuse r` で、`f` が範囲に入る(範囲が無いか、パスが並びにある)なら、`f` が今あることと、`r` の鍵に同じ中身の `f` があることは同じ。 -/
theorem reuse_every_counted_file (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record) (f : File)
    (h : start c fresh v running records = .reuse r) (hs : ∀ ps, c.scope = some ps → f.path ∈ ps) :
    f ∈ v.files ↔ f ∈ r.key.files := by
  sorry

/-- 範囲が書かれていなければ、全部のファイルが入力に数えられる。
    `scope` が `none` の鍵のファイルは、作業フォルダのファイルと同じ並び。 -/
theorem unscoped_counts_every_file (c : Check) (v : View) (h : c.scope = none) :
    (keyOf c v).files = v.files := by
  sorry

/-- 途中で止まった検査や、合否の判定まで進まなかった検査の結果は返らない。
    `start` が `reuse r` なら、`r` の終了コードは、判定まで進んだことを示す物である。 -/
theorem reuse_judged (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r.code ∈ c.verdicts := by
  sorry

/-- 検査が作る物が作業フォルダに残っていなければ、記録の結果で済ませない。
    `start` が `reuse r` なら、今ある作られた物は、`r` が残したときの物と同じ。 -/
theorem reuse_keeps_made (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r.made = v.made := by
  sorry

/-- 記録を使わない指定か、いつも走らせる指定があれば、記録があっても、同じ検査が走っていても、必ずすぐに走らせる。
    `fresh` か `always` が真なら、`start` は `run`。 -/
theorem forced_runs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record)
    (h : fresh = true ∨ c.always = true) :
    start c fresh v running records = .run := by
  sorry

/-- 待つのは、同じ作業フォルダで同じ検査が走っている間だけである。走っていなければ待たない。
    `start` が `wait` になるのは、どちらの指定も無く、今の鍵が `running` にあるとき、かつそのときだけ。 -/
theorem waits_iff_same_running (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) :
    start c fresh v running records = .wait ↔ fresh = false ∧ c.always = false ∧ keyOf c v ∈ running := by
  sorry

/-- 終わりまで走って判定の出た検査は、合格でも不合格でも、同じ中身への次の起動で、その結果が返る。
    始まりと終わりで鍵が同じで、`code` が判定の終了コードなら、作られた物が残っている次の起動 `now` は、その記録の `reuse`。 -/
theorem finished_is_reused (c : Check) (before after now : View) (running : List Key) (records : List Record) (id code : Nat)
    (hs : keyOf c before = keyOf c after) (hc : code ∈ c.verdicts) (ha : c.always = false)
    (hk : keyOf c now = keyOf c before) (hm : now.made = after.made) (hr : keyOf c now ∉ running) :
    start c false now running (record records (.finished id c before after code)) =
      .reuse { id := id, key := keyOf c before, code := code, made := after.made } := by
  sorry

/-- 走っている間に入力の中身が変わった検査は、記録を残さない。
    始まりと終わりで鍵が違えば、`record` は記録の並びを変えない。 -/
theorem changed_while_running_leaves_nothing (c : Check) (before after : View) (records : List Record) (id code : Nat)
    (h : keyOf c before ≠ keyOf c after) :
    record records (.finished id c before after code) = records := by
  sorry

/-- 何がどんな順番で起きても、返る結果は、今と同じ中身に対して、実際に終わりまで走った検査の終了コードである。
    `events` から作った記録を使う `start` が `reuse r` なら、始まりも終わりも今と同じ鍵で、終了コードが `r.code` の `finished` が `events` にある。 -/
theorem reuse_has_real_run (c : Check) (fresh : Bool) (v : View) (running : List Key) (events : List Event) (r : Record)
    (h : start c fresh v running (replay events) = .reuse r) :
    ∃ d before after, Event.finished r.id d before after r.code ∈ events ∧
      keyOf d before = keyOf c v ∧ keyOf d after = keyOf c v := by
  sorry

/-- 入力に数えないファイルだけが変わっても、決まる事は変わらない(書類だけの変更で、検査はやり直されない)。
    範囲に入るファイル、読むコミットの範囲に入る中身、版、作られた物が同じなら、`start` の結果は同じ。 -/
theorem outside_scope_is_ignored (c : Check) (fresh : Bool) (v w : View) (running : List Key) (records : List Record)
    (hf : inputsOf c.scope v.files = inputsOf c.scope w.files)
    (hc : v.commits.map (inputsOf c.scope) = w.commits.map (inputsOf c.scope))
    (ht : v.tools = w.tools) (hm : v.made = w.made) :
    start c fresh v running records = start c fresh w running records := by
  sorry

/-- 入力に数えられなくなるファイルがあるのに、狭めた変更として何も並ばないことは無い。
    `narrowings` が空なら、前の設定で数えていたパスは、どれも新しい設定で数える。 -/
theorem narrowing_is_reported (hit : String → String → Bool) (old new : List Range) (oldNames newNames : Option (List String)) (path : String)
    (h : narrowings old new oldNames newNames = []) (hp : counts hit old oldNames path = true) :
    counts hit new newNames path = true := by
  sorry

end VerificationRecord
