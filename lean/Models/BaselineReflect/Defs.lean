/-!
# 正の要件への反映のモデル: 状態と操作

最終検証が終わったスペック(変更)の要件の差分を、機能ごとの正の要件(`.kiro/baseline/<機能>/requirements.md`)に
反映する規則。差分は、足す要件、書き換える要件、消す要件の 3 つ。反映は、スペックが始まったあとに別の変更が
同じ機能を反映していたとき、同じ要件を 2 度触るとき、無い要件を触るときに断り、何も書き換えない。
実装は `app/plugins/kiro/backend/kiro_spec/baseline.py`(`reflect`)。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace BaselineReflect

/-- 正の要件の 1 つ。`id` は機能の中で変わらない要件の番号(文書では `R-<id>`)、`body` は要件の中身(見出しの題から受け入れ条件まで)。 -/
structure Entry where
  id : Nat
  body : String
  deriving DecidableEq, Repr

/-- 1 つの機能の正の要件。`revision` はこれまでに反映した回数、`nextId` は次に足す要件に付ける番号、`entries` は要件を文書の順に並べた物。 -/
structure Baseline where
  revision : Nat
  nextId : Nat
  entries : List Entry
  deriving DecidableEq, Repr

/-- 1 つのスペックが 1 つの機能に加える差分。`base` はスペックが始まったときの機能の反映の回数、`added` は足す要件の中身(並べた順に番号を付ける)、`replaced` は書き換える要件の番号と新しい中身、`removed` は消す要件の番号。 -/
structure Change where
  base : Nat
  added : List String
  replaced : List Entry
  removed : List Nat
  deriving DecidableEq, Repr

/-- 反映を断った理由。`stale` はスペックが始まったあとに別の変更がその機能を反映していた(今の反映の回数を持つ)、`duplicate` は同じ要件を 2 度触る、`unknown` は正の要件に無い番号を触る。 -/
inductive Refusal where
  | stale (current : Nat)
  | duplicate (id : Nat)
  | unknown (id : Nat)
  deriving DecidableEq, Repr

/-- 反映の結果。`ok` は反映したあとの正の要件、`refused` は断った理由(正の要件は書き換えない)。 -/
inductive Outcome where
  | ok (b : Baseline)
  | refused (r : Refusal)
  deriving DecidableEq, Repr

/-- まだ正の要件が無い機能。反映の回数は 0、最初に足す要件の番号は 1。 -/
def empty : Baseline := { revision := 0, nextId := 1, entries := [] }

/-- 要件の並びから、番号 `i` の要件の中身を探す。同じ番号が並びに 2 つあれば前の物。 -/
def lookupEntry (es : List Entry) (i : Nat) : Option String :=
  (es.find? (fun e => e.id == i)).map (fun e => e.body)

/-- 差分が触る要件の番号。書き換える番号と消す番号を、この順につないだ物。 -/
def touched (c : Change) : List Nat :=
  c.replaced.map (fun e => e.id) ++ c.removed

/-- 並びの中で、あとにもう一度出る最初の番号。無ければ `none`。 -/
def firstDup : List Nat → Option Nat
  | [] => none
  | x :: xs => if x ∈ xs then some x else firstDup xs

/-- 差分が触る番号のうち、正の要件に無い最初の番号。無ければ `none`。 -/
def firstUnknown (b : Baseline) (c : Change) : Option Nat :=
  (touched c).find? (fun i => (lookupEntry b.entries i).isNone)

/-- 正の要件の 1 つに差分を当てる。消す番号なら落とし、書き換える番号なら中身を差し替え、どちらでもなければそのまま残す。 -/
def step (c : Change) (e : Entry) : Option Entry :=
  if e.id ∈ c.removed then none
  else match lookupEntry c.replaced e.id with
    | some s => some { id := e.id, body := s }
    | none => some e

/-- 足す要件の中身に、`start` から順に番号を付ける。 -/
def numbered (start : Nat) : List String → List Entry
  | [] => []
  | s :: ss => { id := start, body := s } :: numbered (start + 1) ss

/-- 断る理由が無いときの反映。今の要件の並びに差分を当て、末尾に足す要件を番号つきで並べ、反映の回数を 1 つ進める。 -/
def apply (b : Baseline) (c : Change) : Baseline :=
  { revision := b.revision + 1
    nextId := b.nextId + c.added.length
    entries := b.entries.filterMap (step c) ++ numbered b.nextId c.added }

/-- 反映。始まったときの回数が今と違えば `stale`、同じ番号を 2 度触れば `duplicate`、無い番号を触れば `unknown` で断る。この順に確かめ、どれにも当たらなければ反映する。 -/
def reflect (b : Baseline) (c : Change) : Outcome :=
  if c.base ≠ b.revision then .refused (.stale b.revision)
  else match firstDup (touched c) with
    | some i => .refused (.duplicate i)
    | none =>
      match firstUnknown b c with
      | some i => .refused (.unknown i)
      | none => .ok (apply b c)

/-- 正の要件が整っている。どの要件の番号も `nextId` より小さく、同じ番号が 2 つ無い。 -/
def WellFormed (b : Baseline) : Prop :=
  (∀ e ∈ b.entries, e.id < b.nextId) ∧ (b.entries.map (fun e => e.id)).Nodup

end BaselineReflect
