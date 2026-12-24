import Models.BaselineReflect.Defs

/-!
# 正の要件への反映のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace BaselineReflect

/-- 反映は、差分が触らない正の要件の中身を変えない。
    反映できたとき、前に番号 `i` の中身が `s` で、`i` を差分が触らなければ、あとも番号 `i` の中身は `s`。 -/
theorem keeps_untouched (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry b.entries i = some s) (ht : i ∉ touched c) :
    lookupEntry b'.entries i = some s := by
  sorry

/-- 書き換える要件は、反映のあと新しい中身になる。
    反映できたとき、差分が番号 `i` を中身 `s` に書き換えるなら、あとの番号 `i` の中身は `s`。 -/
theorem applies_replaced (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry c.replaced i = some s) :
    lookupEntry b'.entries i = some s := by
  sorry

/-- 消す要件は、反映のあと正の要件に残らない。
    整った正の要件に反映できたとき、差分が消す番号 `i` の要件は、あとの並びに無い。 -/
theorem drops_removed (b b' : Baseline) (c : Change) (i : Nat)
    (hw : WellFormed b) (hr : reflect b c = .ok b') (hi : i ∈ c.removed) :
    lookupEntry b'.entries i = none := by
  sorry

/-- 足す要件は、前に使っていない番号で、反映のあと正の要件に入る。
    整った正の要件に反映できたとき、足す要件の `k` 番目(0 から)の中身 `s` は、番号 `nextId + k` の中身になる。 -/
theorem adds_with_fresh_ids (b b' : Baseline) (c : Change) (k : Nat) (s : String)
    (hw : WellFormed b) (hr : reflect b c = .ok b') (hs : c.added[k]? = some s) :
    lookupEntry b'.entries (b.nextId + k) = some s := by
  sorry

/-- 反映のあとの要件は、触らずに残った物、書き換えた物、足した物のどれかで、ほかの中身は現れない。
    反映できたとき、あとの番号 `i` の中身が `s` なら、前の中身が `s` で `i` を触らないか、`i` を `s` に書き換えたか、`i` が `nextId + k` で足す要件の `k` 番目が `s`。 -/
theorem nothing_else_appears (b b' : Baseline) (c : Change) (i : Nat) (s : String)
    (hr : reflect b c = .ok b') (hs : lookupEntry b'.entries i = some s) :
    (lookupEntry b.entries i = some s ∧ i ∉ touched c) ∨ lookupEntry c.replaced i = some s ∨
      (∃ k, i = b.nextId + k ∧ c.added[k]? = some s) := by
  sorry

/-- 反映できたなら、差分が触った要件は、前の正の要件にあった(無い要件を触る差分は黙って通らない)。
    反映できたとき、差分が触る番号 `i` には、前の正の要件の中身がある。 -/
theorem touched_existed (b b' : Baseline) (c : Change) (i : Nat)
    (hr : reflect b c = .ok b') (hi : i ∈ touched c) :
    (lookupEntry b.entries i).isSome = true := by
  sorry

/-- スペックが始まったあとに別の変更がその機能を反映していたら、反映を断る。
    差分の始まったときの回数 `base` が今の回数と違えば、どの正の要件にもならない。 -/
theorem refuses_stale (b b' : Baseline) (c : Change)
    (h : c.base ≠ b.revision) : reflect b c ≠ .ok b' := by
  sorry

/-- 反映できたら、反映の回数が 1 つ進む(次に同じ回数から始まった差分を断れる)。
    反映できたとき、あとの回数は前の回数に 1 を足した物。 -/
theorem advances_revision (b b' : Baseline) (c : Change)
    (hr : reflect b c = .ok b') : b'.revision = b.revision + 1 := by
  sorry

/-- 整った正の要件に反映すると、あとも整っている(番号は重ならず、次に足す番号より小さい)。
    `WellFormed b` で反映できたとき、`WellFormed b'`。 -/
theorem keeps_well_formed (b b' : Baseline) (c : Change)
    (hw : WellFormed b) (hr : reflect b c = .ok b') : WellFormed b' := by
  sorry

/-- まだ正の要件が無い機能は整っている(最初の反映をここから始める)。
    `empty` は `WellFormed`。 -/
theorem empty_well_formed : WellFormed empty := by
  sorry

end BaselineReflect
