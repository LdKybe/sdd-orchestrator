import Models.VerificationRecord.Defs

/-!
# 検査の記録のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace VerificationRecord

/-- 記録の結果を返すのは、コマンド、道具と環境の版、入力に数えるファイル、読むコミットの中身が、その記録を作ったときと全部同じで、判定まで進んでいて、作った物も残っているときだけである。
    `start` が `reuse r` なら、`r` は残っている記録で、鍵が今と等しく、`judged` が真で、`made` が今と同じ。 -/
theorem reuse_same_inputs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record)
    (h : start c fresh v running records = .reuse r) :
    r ∈ records ∧ keyOf c v = some r.key ∧ r.judged = true ∧ r.made = v.made := by
  sorry

/-- 入力に数えるファイルが 1 つでも増えるか、消えるか、変わっていれば、古い記録の結果は返らない。
    `start` が `reuse r` で、`f` のパスが範囲に入るなら、`f` が今あることと、`r` の鍵に同じ中身の `f` があることは同じ。 -/
theorem reuse_every_counted_file (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) (r : Record) (f : File)
    (h : start c fresh v running records = .reuse r) (hs : c.scope f.path = true) :
    f ∈ v.files ↔ f ∈ r.key.files := by
  sorry

/-- 範囲の名前が 1 つも書かれていなければ、全部のファイルが入力に数えられる。
    範囲を `counts … none` で決めた検査の鍵のファイルは、作業フォルダのファイルと同じ並び。 -/
theorem unscoped_counts_every_file (hit : String → String → Bool) (ranges : List Range) (c : Check) (v : View) (k : Key)
    (hs : c.scope = counts hit ranges none) (hk : keyOf c v = some k) :
    k.files = v.files := by
  sorry

/-- 記録を使わない指定か、いつも走らせる指定があれば、記録があっても、同じ検査が走っていても、必ずすぐに走らせる。
    `fresh` か `always` が真なら、`start` は `run`。 -/
theorem forced_runs (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record)
    (h : fresh = true ∨ c.always = true) :
    start c fresh v running records = .run := by
  sorry

/-- 入力や版を読み取れないときは、待たず、記録も使わずに走らせ、記録も残さない。
    `known` が偽なら、`start` は `run` で、その状態で始まった検査を `record` に渡しても、記録の並びは変わらない。 -/
theorem unknown_inputs_run (c : Check) (fresh : Bool) (v after : View) (running : List Key) (records : List Record) (id code : Nat) (judged : Bool)
    (h : v.known = false) :
    start c fresh v running records = .run ∧ record records (.finished id c v after code judged) = records := by
  sorry

/-- 待つのは、同じ作業フォルダで同じ検査が走っている間だけである。走っていなければ待たない。
    `start` が `wait` になるのは、どちらの指定も無く、今の鍵が `running` にあるとき、かつそのときだけ。 -/
theorem waits_iff_same_running (c : Check) (fresh : Bool) (v : View) (running : List Key) (records : List Record) :
    start c fresh v running records = .wait ↔ fresh = false ∧ c.always = false ∧ ∃ k ∈ running, keyOf c v = some k := by
  sorry

/-- 待ったあとも、同じ検査がほかにまだ走っている間は、もう一度待つ。使える記録がもう残っていても待つ。走っていなければ待たない。
    待つ前とあとで鍵が同じか、`always` が偽なら、`resume` が `wait` になるのは、待ったあとの鍵が `running` にあるとき、かつそのときだけ。 -/
theorem resume_waits_iff_same_running (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (h : keyOf c v = keyOf c w ∨ c.always = false) :
    resume c v w seen running records = .wait ↔ ∃ k ∈ running, keyOf c w = some k := by
  sorry

/-- 先に走っていた検査が、使える記録を残して終わり、同じ検査がほかに走っていなければ、合格でも不合格でも、その結果が返る。
    待つ前とあとで鍵が同じで、その鍵が `running` に無く、待っている間の `finished` が今と同じ鍵で始まって終わり、`judged` が真で、番号が新しければ、`resume` はその記録の `reuse`。 -/
theorem waited_result_is_returned (c : Check) (v w b a : View) (seen : List Nat) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hv : keyOf c v = some k) (hw : keyOf c w = some k) (hb : keyOf c b = some k) (ha : keyOf c a = some k)
    (hm : a.made = w.made) (hi : id ∉ seen) (hr : k ∉ running) :
    resume c v w seen running (record records (.finished id c b a code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := a.made } := by
  sorry

/-- 先に走っていた検査が、使える記録を残さずに終わり、同じ検査がほかに走っていなければ、前からあった記録に頼らずに走らせる。
    待つ前とあとで鍵が同じで、待ったあとの鍵が `running` に無く、残っている記録がどれも、待つ前からの物か、今の鍵では使えない物なら、`resume` は `run`。 -/
theorem waited_without_result_runs (c : Check) (v w : View) (seen : List Nat) (running : List Key) (records : List Record)
    (hk : keyOf c v = keyOf c w) (hs : ∀ r ∈ records, r.id ∈ seen ∨ usable c w r = false)
    (hr : ∀ k ∈ running, keyOf c w ≠ some k) :
    resume c v w seen running records = .run := by
  sorry

/-- 終わりまで走って判定の出た検査は、合格でも不合格でも、同じ中身への次の起動で、その結果が返る。
    始まりと終わりの鍵が `k` で `judged` が真なら、鍵が `k` で、作られた物が残っている次の起動 `now` は、その記録の `reuse`。 -/
theorem finished_is_reused (c : Check) (before after now : View) (running : List Key) (records : List Record) (id code : Nat) (k : Key)
    (hb : keyOf c before = some k) (he : keyOf c after = some k) (ha : c.always = false)
    (hk : keyOf c now = some k) (hm : now.made = after.made) (hr : k ∉ running) :
    start c false now running (record records (.finished id c before after code true)) =
      .reuse { id := id, key := k, code := code, judged := true, made := after.made } := by
  sorry

/-- 走っている間に、範囲に入るファイルが 1 つでも増えるか、消えるか、変わった検査は、記録を残さない。
    範囲に入る `f` が、始まりと終わりの片方にだけあれば、`record` は記録の並びを変えない。 -/
theorem changed_while_running_leaves_nothing (c : Check) (before after : View) (records : List Record) (id code : Nat) (judged : Bool) (f : File)
    (hs : c.scope f.path = true) (h : ¬(f ∈ before.files ↔ f ∈ after.files)) :
    record records (.finished id c before after code judged) = records := by
  sorry

/-- 何がどんな順番で起きても、返る結果は、今と同じ中身に対して、実際に終わりまで走って判定の出た検査の終了コードである。
    `events` から作った記録を使う `start` が `reuse r` なら、始まりも終わりも今と同じ鍵で、終了コードが `r.code` の、判定の出た `finished` が `events` にある。 -/
theorem reuse_has_real_run (c : Check) (fresh : Bool) (v : View) (running : List Key) (events : List Event) (r : Record)
    (h : start c fresh v running (replay events) = .reuse r) :
    ∃ d before after, Event.finished r.id d before after r.code true ∈ events ∧
      keyOf d before = keyOf c v ∧ keyOf d after = keyOf c v := by
  sorry

/-- 入力に数えないファイルだけが変わっても、走らせるか、待つか、記録の結果を返すかの判断は変わらない(書類だけの変更で、検査はやり直されない)。
    範囲に入るファイル、読むコミットの範囲に入る中身、版、作られた物が同じなら、`start` の結果は同じ。 -/
theorem outside_scope_is_ignored (c : Check) (fresh : Bool) (v w : View) (running : List Key) (records : List Record)
    (hf : v.files.filter (fun f => c.scope f.path) = w.files.filter (fun f => c.scope f.path))
    (hc : v.commits.map (inputsOf c.scope) = w.commits.map (inputsOf c.scope))
    (ht : v.tools = w.tools) (hm : v.made = w.made) (hn : v.known = w.known) :
    start c fresh v running records = start c fresh w running records := by
  sorry

/-- 入力に数えられなくなるファイルがあるのに、狭めた変更として何も並ばないことは無い。
    `narrowings` が空なら、前の設定で数えていたパスは、どれも新しい設定で数える。 -/
theorem narrowing_is_reported (hit : String → String → Bool) (old new : List Range) (oldNames newNames : Option (List String)) (path : String)
    (h : narrowings old new oldNames newNames = []) (hp : counts hit old oldNames path = true) :
    counts hit new newNames path = true := by
  sorry

end VerificationRecord
