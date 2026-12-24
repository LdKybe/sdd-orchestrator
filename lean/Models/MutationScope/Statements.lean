import Models.MutationScope.Defs

/-!
# ミューテーションテストの範囲のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace MutationScope

/-- 足した・変えた行のある単位は、必ず範囲に入る。
    `fs` の単位 `g` の始まりから終わりまでに `added` の行があれば、`g` の番号は `select` に入る。 -/
theorem added_line_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (line : Nat) (hg : g ∈ fs) (hl : line ∈ added) (h1 : g.first ≤ line) (h2 : line ≤ g.last) :
    g.id ∈ select added cuts fs := by
  sorry

/-- 単位の中の行を消しただけでも、その単位は範囲に入る。
    消した所の前の行と次の行(`after` と `after + 1`)がどちらも `g` の中なら、足した行が無くても、`g` の番号は `select` に入る。 -/
theorem cut_inside_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after + 1 ≤ g.last) :
    g.id ∈ select added cuts fs := by
  sorry

/-- 単位の終わりの文を消しただけでも、その単位は範囲に入る。
    消した所の前の行が `g` の始まりの行から `reach` までにあり、消した行が `g` の始まりの行より深く字下げされていれば、`g` の番号は `select` に入る。 -/
theorem cut_tail_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after ≤ g.reach)
    (h3 : g.indent < c.indent) :
    g.id ∈ select added cuts fs := by
  sorry

/-- 別の単位の中だけを変えたとき、変えていない単位は範囲に入らない(範囲は、変えた単位から広がらない)。
    `reach` まで見ても行の重ならない 2 つの単位 `f` と `g` で、足した行が全部 `f` の始まりから終わりまで、消した所の前の行が全部 `f` の始まりから `reach` までにあれば、`changed` は `g` について偽。 -/
theorem other_function_out (added : List Nat) (cuts : List Cut) (f g : Fn)
    (hf : f.last ≤ f.reach) (hg : g.last ≤ g.reach)
    (hd : f.reach < g.first ∨ g.reach < f.first)
    (ha : ∀ l ∈ added, f.first ≤ l ∧ l ≤ f.last)
    (hc : ∀ c ∈ cuts, f.first ≤ c.after ∧ c.after ≤ f.reach) :
    changed added cuts g = false := by
  sorry

/-- 単位と単位の間を消しただけなら(関数を丸ごと消した、など)、その前の単位も後ろの単位も範囲に入らない。
    足した行が無く、どの消した所も `f` の終わりの行から `g` の始まりの行のすぐ前までにあり、消した行が `f` の始まりの行より深く字下げされていなければ、`changed` は `f` についても `g` についても偽。 -/
theorem cut_between_out (cuts : List Cut) (f g : Fn)
    (hc : ∀ c ∈ cuts, f.last ≤ c.after ∧ c.after < g.first ∧ c.indent ≤ f.indent) :
    changed [] cuts f = false ∧ changed [] cuts g = false := by
  sorry

/-- 範囲に入るのは、変えた単位だけである。
    `select` のどの番号にも、その番号を持ち `changed` が真の単位が `fs` にある。 -/
theorem only_changed_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (i : Nat)
    (h : i ∈ select added cuts fs) :
    ∃ g ∈ fs, g.id = i ∧ changed added cuts g = true := by
  sorry

/-- 範囲の書き換えに走らなかった物が 1 つでもあれば、確かめられなかったになる。
    範囲に属し `result` が `none` の書き換えが `ms` にあれば、`tally` は `unreadable`。 -/
theorem missing_unreadable (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hn : m.result = none) :
    tally range ms = Tally.unreadable := by
  sorry

/-- 範囲に書き換えが 1 つも無ければ、確かめられなかったにはならず、見逃しは 0 になる。
    `ms` のどの書き換えも範囲に属さなければ、`tally` は `measured 0 0`。 -/
theorem empty_range_measured (range : List Nat) (ms : List Mutant)
    (h : ∀ m ∈ ms, range.contains m.fn = false) :
    tally range ms = Tally.measured 0 0 := by
  sorry

/-- 範囲の外の書き換えは、数えた結果を変えない。
    範囲に属さない書き換え `others` を足しても、`tally` は変わらない。 -/
theorem outside_ignored (range : List Nat) (ms others : List Mutant)
    (h : ∀ m ∈ others, range.contains m.fn = false) :
    tally range (ms ++ others) = tally range ms := by
  sorry

/-- 範囲の書き換えに見逃しがあれば、確かめられなかったか、見逃しが 1 以上と数える(見逃しを 0 と数えて合格にしない)。
    範囲に属し `result` が `some missed` の書き換えがあれば、`tally` は `unreadable` か、見逃しが 1 以上の `measured`。 -/
theorem missed_counted (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hs : m.result = some Status.missed) :
    tally range ms = Tally.unreadable ∨ ∃ s k, tally range ms = Tally.measured s k ∧ 1 ≤ s := by
  sorry

end MutationScope
