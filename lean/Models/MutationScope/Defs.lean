/-!
# ミューテーションテストの範囲のモデル: 状態と操作

品質の確かめ(`kiro-quality check`)のミューテーションテストで、範囲が「差分」のときに、
書き換えて試す関数の集まり(範囲)を決める規則と、範囲の書き換えの結果を数える規則。
実装は `app/plugins/kiro/backend/kiro_spec/quality/scope.py`。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace MutationScope

/-- 範囲を決める単位(関数)。`id` は単位の番号、`first` と `last` は変更のあとのファイルでの始まりの行と終わりの行、`indent` は始まりの行の字下げの深さ、`reach` は、終わりの行のあとに続く、空の行と `indent` より深く字下げした行(関数の終わりのコメントなど)の最後の行の番号(無ければ `last`)。TypeScript の関数の外の続いた変えた行も、1 つの単位として渡す。 -/
structure Fn where
  id : Nat
  first : Nat
  last : Nat
  indent : Nat
  reach : Nat
  deriving DecidableEq, Repr

/-- 行を消した所。`after` は、変更のあとのファイルで、消した所のすぐ前にある行の番号(ファイルの頭なら 0)、`indent` は、消した行のうち空でない初めの行の字下げの深さ(空の行だけを消したなら 0)。 -/
structure Cut where
  after : Nat
  indent : Nat
  deriving DecidableEq, Repr

/-- 書き換え 1 つの結果。`caught` は試験が気づいた(時間切れを含む)、`missed` は見逃し(生き残った、どの試験も通らない)、`other` は数えない物(作れなかった、除外コメントで外した)。 -/
inductive Status where
  | caught
  | missed
  | other
  deriving DecidableEq, Repr

/-- 書き換え 1 つ。`fn` は書き換えが属する単位の番号、`result` は結果で、走らなかった物は `none`。 -/
structure Mutant where
  fn : Nat
  result : Option Status
  deriving DecidableEq, Repr

/-- 範囲の書き換えを数えた結果。`unreadable` は範囲の書き換えに結果の無い物があった(確かめられなかった)、`measured` は見逃しの数と気づいた数。 -/
inductive Tally where
  | unreadable
  | measured (survived : Nat) (killed : Nat)
  deriving DecidableEq, Repr

/-- 行 `line` が単位 `g` の中にあるか。 -/
def holds (g : Fn) (line : Nat) : Bool :=
  decide (g.first ≤ line) && decide (line ≤ g.last)

/-- 消した所 `c` が単位 `g` の中か。前の行も次の行も `g` の中なら、中とみなす。前の行が `g` の終わりの行か、そのあとの `reach` までの行のときは、消した行が `g` の始まりの行より深く字下げされていたときだけ、中とみなす(関数の終わりの文を消した)。 -/
def cutIn (g : Fn) (c : Cut) : Bool :=
  decide (g.first ≤ c.after) &&
    (decide (c.after < g.last) || (decide (c.after ≤ g.reach) && decide (g.indent < c.indent)))

/-- 単位 `g` を変えたか。足した・変えた行 `added` か、消した所 `cuts` のどれかが `g` の中にある。どちらも、`g` のあるファイルの物。 -/
def changed (added : List Nat) (cuts : List Cut) (g : Fn) : Bool :=
  added.any (holds g) || cuts.any (cutIn g)

/-- 1 つのファイルの単位の表 `fs` から選んだ範囲(変えた単位の番号の並び)。 -/
def select (added : List Nat) (cuts : List Cut) (fs : List Fn) : List Nat :=
  (fs.filter (changed added cuts)).map Fn.id

/-- 結果 `s` を持つ書き換えか。 -/
def hasResult (s : Status) (m : Mutant) : Bool :=
  m.result == some s

/-- 範囲 `range` の書き換えを数える。範囲の外の書き換えは見ない。範囲の書き換えに走らなかった物が 1 つでもあれば確かめられなかった。そうでなければ、見逃しと気づいた数を数える。範囲に書き換えが 1 つも無ければ、どちらも 0。 -/
def tally (range : List Nat) (ms : List Mutant) : Tally :=
  let inside := ms.filter (fun m => range.contains m.fn)
  if inside.any (fun m => m.result.isNone) then Tally.unreadable
  else Tally.measured (inside.countP (hasResult Status.missed)) (inside.countP (hasResult Status.caught))

end MutationScope
