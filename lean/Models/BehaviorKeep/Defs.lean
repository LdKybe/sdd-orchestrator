/-!
# 既存の動きを勝手に消さないための検査のモデル: 状態と操作

スペックを始める前にあった物(現行仕様の条件、テスト、ファイル、ソースの行)と、今ある物を比べ、
無くなった物の 1 つずつに行き先が書かれているかを確かめる規則。行き先が無い物、行き先が正しくない物、
利用者の言葉か回答を根拠に持たない削除があれば、理由を並べて不合格にする。
実装は `app/plugins/kiro/backend/kiro_spec/behavior.py`(`judge`)。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace BehaviorKeep

/-- 物の種類。`criterion` は現行仕様の条件、`code` はテスト、ファイル、ソースの行のまとまり。 -/
inductive Kind where
  | criterion
  | code
  deriving DecidableEq, Repr

/-- 比べる物の 1 つ。`key` は物を指す名前(重ならない)、`name` は前と今で同じ物かを見分ける文字列(条件の文、テストの名前、ファイルの場所)。 -/
structure Item where
  kind : Kind
  key : String
  name : String
  deriving DecidableEq, Repr

/-- 無くなった物の行き先。`moved` は書き換えた先か移した先の物、`internal` は利用者から見える動きではない、`foreign` は別の変更が消した(`true` はそのコミットを確かめられたこと)、`removed` は消すと決めた項目の番号。 -/
inductive Fate where
  | moved (target : String)
  | internal
  | foreign (confirmed : Bool)
  | removed (id : Nat)
  deriving DecidableEq, Repr

/-- 行き先の記録の 1 行。`key` は無くなった物の名前。 -/
structure Claim where
  key : String
  fate : Fate
  deriving DecidableEq, Repr

/-- 消すと決めた項目の 1 つ。`sourced` は根拠(利用者の言葉の引用か、確定した質問の回答)があること、`agreed` は承認された要件にあるか、回答を根拠に持つこと。 -/
structure Removal where
  id : Nat
  sourced : Bool
  agreed : Bool
  deriving DecidableEq, Repr

/-- 不合格の理由。`noFate` は行き先が無い、`badTarget` は移した先が正しくない、`notInternal` は条件を内部の物として扱った、`notForeign` は別の変更が消したと確かめられない、`noRemoval` は消すと決めた項目が無い、`unsourced` は根拠が無い、`notAgreed` は承認も回答も無い。 -/
inductive Problem where
  | noFate (key : String)
  | badTarget (key : String)
  | notInternal (key : String)
  | notForeign (key : String)
  | noRemoval (key : String)
  | unsourced (id : Nat)
  | notAgreed (id : Nat)
  deriving DecidableEq, Repr

/-- 開始時点のソースにあって、今は無い行。`words` は行の中の語、`elsewhere` は同じ行が、まとまって別の場所に移っていること、`others` は、消したのが別のスペックのコミットだけであること。 -/
structure Line where
  words : List String
  elsewhere : Bool
  others : Bool
  deriving DecidableEq, Repr

/-- 続けて消えた行を、空行で区切ったまとまり。行き先は、このまとまりごとに書く。 -/
structure Piece where
  key : String
  lines : List Line
  deriving DecidableEq, Repr

/-- 差分の 1 か所。`pieces` は消えた行のまとまり、`added` は、同じ場所に足された行の 1 つずつの語。 -/
structure Hunk where
  pieces : List Piece
  added : List (List String)
  deriving DecidableEq, Repr

/-- 並びから、名前が `n` の最初の物を 1 つ取り除く。 -/
def dropName (n : String) : List Item → List Item
  | [] => []
  | x :: xs => if x.name = n then xs else x :: dropName n xs

/-- 前にあって今は無い物。名前が同じ物を 1 つずつ組にして、組にならなかった前の物を、前の順に並べる。 -/
def missing : List Item → List Item → List Item
  | [], _ => []
  | x :: xs, now =>
    if now.any (fun y => y.name = x.name) then missing xs (dropName x.name now)
    else x :: missing xs now

/-- 今あって前には無かった物。名前が同じ物を 1 つずつ組にして、組にならなかった今の物。 -/
def fresh (before now : List Item) : List Item :=
  before.foldl (fun rest x => dropName x.name rest) now

/-- 無くなった物の行き先を探す。同じ物の行き先が 2 つあれば、先に書かれている方を使う。 -/
def fateOf (claims : List Claim) (key : String) : Option Fate :=
  (claims.find? (fun c => c.key == key)).map (fun c => c.fate)

/-- 移した先として正しいか。条件の移した先は、このスペックで新しく書いた条件に限る(前からそのままある条件を指すと、無くなったことが隠れる)。ほかの物の移した先は、今ある物ならよい。 -/
def targetOk (before now : List Item) (kind : Kind) (target : String) : Bool :=
  match kind with
  | .criterion => (fresh before now).any (fun y => y.key == target)
  | _ => now.any (fun y => y.key == target)

/-- 無くなった物の 1 つを確かめる。正しい行き先があれば `none`、無ければ不合格の理由。 -/
def examine (before now : List Item) (claims : List Claim) (removals : List Removal) (x : Item) : Option Problem :=
  match fateOf claims x.key with
  | none => some (.noFate x.key)
  | some (.moved t) => if targetOk before now x.kind t then none else some (.badTarget x.key)
  | some .internal => if x.kind = .code then none else some (.notInternal x.key)
  | some (.foreign ok) => if x.kind ≠ .criterion ∧ ok = true then none else some (.notForeign x.key)
  | some (.removed i) => if removals.any (fun r => r.id == i) then none else some (.noRemoval x.key)

/-- 消すと決めた項目の 1 つを確かめる。根拠が無ければ `unsourced`、承認も回答も無ければ `notAgreed`。 -/
def examineRemoval (r : Removal) : Option Problem :=
  if r.sourced = false then some (.unsourced r.id)
  else if r.agreed = false then some (.notAgreed r.id)
  else none

/-- 足された行 `added` に、消えた行の語 `words` が全部残っているか。 -/
def covers (words added : List String) : Bool :=
  words.all (fun w => added.contains w)

/-- 消えた行の語が全部残っている最初の足された行を、書き換えた先として使う。使った行は取り除く。無ければ `none`。 -/
def takeCover (words : List String) : List (List String) → Option (List (List String))
  | [] => none
  | a :: rest => if covers words a then some rest else (takeCover words rest).map (a :: ·)

/-- 行き先を調べる行か。語の無い行(記号だけの行)、別の場所に移った行、別のスペックだけが消した行は調べない。 -/
def matters (l : Line) : Bool :=
  !l.words.isEmpty && !l.elsewhere && !l.others

/-- まとまりの行を順に見て、消えた行(書き換えた先の無い行)があるかと、残った足された行を返す。 -/
def scanLines : List (List String) → List Line → Bool × List (List String)
  | pool, [] => (false, pool)
  | pool, l :: ls =>
    if matters l then
      match takeCover l.words pool with
      | some pool' => scanLines pool' ls
      | none => (true, (scanLines pool ls).2)
    else scanLines pool ls

/-- 差分の 1 か所から、消えた行のあるまとまりを、無くなった物として取り出す。足された行は、1 か所の中で 1 度しか使わない。 -/
def scanPieces : List (List String) → List Piece → List Item
  | _, [] => []
  | pool, p :: ps =>
    let r := scanLines pool p.lines
    if r.1 then { kind := .code, key := p.key, name := p.key } :: scanPieces r.2 ps else scanPieces r.2 ps

/-- 差分の全部から、消えた行のあるまとまりを取り出す。 -/
def lostPieces (hunks : List Hunk) : List Item :=
  hunks.flatMap (fun h => scanPieces h.added h.pieces)

/-- 検査。無くなった物、消えた行のあるまとまり、消すと決めた項目の 1 つずつを確かめ、不合格の理由を並べる。空なら合格。 -/
def judge (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) : List Problem :=
  (missing before now ++ lostPieces hunks).filterMap (examine before now claims removals) ++ removals.filterMap examineRemoval

/-- 物 `x` の名前が、並びに出る回数。 -/
def countName (n : String) (xs : List Item) : Nat :=
  xs.countP (fun y => y.name = n)

/-- まとまりの並びにある、行き先を調べる行の数。 -/
def countMatters (ps : List Piece) : Nat :=
  (ps.flatMap (fun p => p.lines)).countP matters

end BehaviorKeep
