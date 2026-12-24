import Models.BehaviorKeep.Defs

/-!
# 既存の動きを勝手に消さないための検査のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace BehaviorKeep

/-- 合格したなら、前にあった現行仕様の条件は、今もあるか、新しく書いた条件に移っているか、根拠があり、承認か回答もある削除の対象になっている。
    `judge` が空のとき、前の条件 `x` は、同じ文が今もあるか、行き先が新しい条件を指す `moved` か、根拠があり承認か回答もある項目を指す `removed`。 -/
theorem criterion_never_lost (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ before) (hk : x.kind = .criterion) :
    (∃ y ∈ now, y.name = x.name) ∨
      (∃ t, fateOf claims x.key = some (.moved t) ∧ ∃ y ∈ fresh before now, y.key = t) ∨
      (∃ r ∈ removals, fateOf claims x.key = some (.removed r.id) ∧ r.sourced = true ∧ r.agreed = true) := by
  sorry

/-- 合格したなら、無くなった物には必ず行き先が書かれている(黙って消えた物は無い)。
    `judge` が空のとき、前にあって今は無い物 `x` の行き先は `none` ではない。 -/
theorem no_silent_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ missing before now) :
    fateOf claims x.key ≠ none := by
  sorry

/-- 現行仕様の条件を、「利用者から見える動きではない」という理由で片付けることはできない。
    無くなった物 `x` が条件で、行き先が `internal` なら、`judge` は空にならない。 -/
theorem criterion_never_internal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hx : x ∈ missing before now) (hk : x.kind = .criterion) (hf : fateOf claims x.key = some .internal) :
    judge before now hunks claims removals ≠ [] := by
  sorry

/-- 合格したなら、語が消えた行を含むまとまりには、必ず行き先が書かれている(残ったファイルの中から、黙って消えた行は無い)。
    `judge` が空のとき、まとまり `p` に、行き先を調べる行 `l` があり、`l` の語が全部残る行が同じ場所に足されていなければ、`p` の行き先は `none` ではない。 -/
theorem no_silent_line_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (p : Piece) (l : Line)
    (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks) (hp : p ∈ h.pieces) (hl : l ∈ p.lines)
    (hm : matters l = true) (hn : ∀ a ∈ h.added, covers l.words a = false) :
    fateOf claims p.key ≠ none := by
  sorry

/-- 1 つの足された行を、いくつもの消えた行の書き換えた先として使うことはできない。
    `judge` が空で、差分の 1 か所で、行き先を調べる行の数が足された行の数より多ければ、行き先の書かれたまとまりが、そこに 1 つはある。 -/
theorem one_added_line_answers_once (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks)
    (hc : h.added.length < countMatters h.pieces) :
    ∃ p ∈ h.pieces, fateOf claims p.key ≠ none := by
  sorry

/-- 根拠の無い削除か、承認も回答も無い削除が 1 つでもあれば、合格しない。
    項目 `r` の `sourced` か `agreed` が `false` なら、`judge` は空にならない。 -/
theorem refuses_unfounded_removal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (r : Removal)
    (hr : r ∈ removals) (hb : r.sourced = false ∨ r.agreed = false) :
    judge before now hunks claims removals ≠ [] := by
  sorry

/-- 同じ名前の物がいくつもあるとき、減った数だけ「無くなった」と数える。
    名前が `n` の、無くなった物の数は、前の数から今の数を引いた値(今の方が多ければ 0)。 -/
theorem counts_every_loss (before now : List Item) (n : String) :
    countName n (missing before now) = countName n before - countName n now := by
  sorry

/-- 既存の物を残したまま足すだけの変更は、何も書かなくても合格する。
    今ある物の並びが、前にあった物をすべて並べたあとに、新しく足した物を並べた形で、差分のどこにも消えた行が無ければ、行き先も削除も無しで `judge` は空。 -/
theorem adding_only_passes (before added : List Item) (hunks : List Hunk) (hp : ∀ h ∈ hunks, h.pieces = []) :
    judge before (before ++ added) hunks [] [] = [] := by
  sorry

end BehaviorKeep
