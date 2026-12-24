/-!
# スペックを進めている会話のモデル: 状態と操作

スペックごとに、進めている会話を 1 つ記録し、会話がスペックを書いたときに引き継ぐかを決め、
スペック一覧の行(分割したスペックを外し、進めている会話が終了していないスペックを作業中にする)を決める規則と、
仕事の記録の担当を、この記録に一度だけ移す規則。実装は `app/plugins/kiro/backend/kiro_spec/holders.py`(規則)と、
それを呼ぶ `app/plugins/kiro/backend/spec_holders.py`(記録の読み書き)、`owner_migration.py`(担当の移し替え)。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace SpecHolders

/-- スペックを進めている会話の記録 1 つ。`spec` はスペックの名前、`session` は会話の id、`time` は記録した時刻(大きいほど新しい)。 -/
structure Holder where
  spec    : String
  session : String
  time    : Nat
  deriving DecidableEq, Repr

/-- 今ある会話 1 つ。消えた会話は並びに無い。`ended` は終了したか。 -/
structure Chat where
  id    : String
  ended : Bool
  deriving DecidableEq, Repr

/-- スペック 1 つ。`name` はスペックの名前、`updated` は最後に更新された時刻(秒)、`split` は分割の印があるか。 -/
structure Spec where
  name    : String
  updated : Nat
  split   : Bool
  deriving DecidableEq, Repr

/-- 進めている会話の作業用フォルダ(無ければプロジェクトのフォルダ)から読んだスペック。`session` はその会話の id。 -/
structure Located where
  session : String
  spec    : Spec
  deriving DecidableEq, Repr

/-- 一覧の行 1 つ。作業中の行は `session` に進めている会話の id を持ち、ほかの行は `none`。 -/
structure Row where
  name    : String
  updated : Nat
  session : Option String
  deriving DecidableEq, Repr

/-- id `id` の会話が今あるか。 -/
def present (chats : List Chat) (id : String) : Bool :=
  chats.any (fun c => c.id == id)

/-- id `id` の会話が、今あって、終了していないか。 -/
def live (chats : List Chat) (id : String) : Bool :=
  chats.any (fun c => c.id == id && !c.ended)

/-- スペック `spec` を進めている会話の記録。記録が無いか、記録の会話が消えていれば `none`。 -/
def leader (hs : List Holder) (chats : List Chat) (spec : String) : Option Holder :=
  match hs.find? (fun h => h.spec == spec) with
  | some h => if present chats h.session then some h else none
  | none => none

/-- スペックの記録を、`h` に置き換える。 -/
def put (hs : List Holder) (h : Holder) : List Holder :=
  hs.filter (fun x => !(x.spec == h.spec)) ++ [h]

/-- 会話 `h.session` がスペック `h.spec` を書いたとき、進めている会話として記録するか。進めている会話が無いか終了していれば記録する。終了していない別の会話が進めていれば、書いた会話に統括の印がある(`marked`)ときだけ引き継ぐ。すでに自分が進めていれば何も変えない。 -/
def take (hs : List Holder) (chats : List Chat) (marked : Bool) (h : Holder) : List Holder :=
  match leader hs chats h.spec with
  | some now =>
    if now.session = h.session then hs
    else if live chats now.session && !marked then hs
    else put hs h
  | none => put hs h

/-- 会話 `session` が進めているスペックの名前。 -/
def ledBy (hs : List Holder) (chats : List Chat) (session : String) : List String :=
  (hs.map (fun h => h.spec)).filter (fun n =>
    match leader hs chats n with
    | some h => decide (h.session = session)
    | none => false)

/-- 移し替えの前に、仕事の記録の担当 `o` がそのスペックを進めているか。担当の会話が今あり、ほかに進めている会話の記録が無いか、担当の会話が終了していなくて記録がその会話より古くない(同じ時刻なら担当が進める)とき。 -/
def ownerLeads (hs : List Holder) (chats : List Chat) (o : Holder) : Bool :=
  present chats o.session &&
    (match leader hs chats o.spec with
      | some h => live chats o.session && decide (h.time ≤ o.time)
      | none => true)

/-- 移し替えの前の決まりで、スペック `spec` を進めている会話。仕事の記録の担当 `owners` と、進めている会話の記録 `hs` の両方から決める。 -/
def oldLeader (owners hs : List Holder) (chats : List Chat) (spec : String) : Option Holder :=
  match owners.find? (fun o => o.spec == spec) with
  | some o => if ownerLeads hs chats o then some o else leader hs chats spec
  | none => leader hs chats spec

/-- 担当の移し替え。進めている担当を記録に入れ、そのスペックの前の記録を除く。 -/
def adopt (owners hs : List Holder) (chats : List Chat) : List Holder :=
  hs.filter (fun h => !(owners.any (fun o => o.spec == h.spec && ownerLeads hs chats o)))
    ++ owners.filter (fun o => ownerLeads hs chats o)

/-- 分割の印のあるスペックの名前(本体と、進めている会話の写しのどちらかに印があれば)。 -/
def splitNames (main : List Spec) (tree : List Located) : List String :=
  (main.filter (fun s => s.split)).map Spec.name ++ (tree.filter (fun l => l.spec.split)).map (fun l => l.spec.name)

/-- 写しから読んだスペック `l` が作業中か。その写しの会話が進めていて、終了していないときだけ。 -/
def working (hs : List Holder) (chats : List Chat) (l : Located) : Bool :=
  match leader hs chats l.spec.name with
  | some h => decide (h.session = l.session) && live chats l.session
  | none => false

/-- 作業中のスペックの名前。 -/
def workingNames (hs : List Holder) (chats : List Chat) (tree : List Located) : List String :=
  (tree.filter (working hs chats)).map (fun l => l.spec.name)

/-- 本体のスペックの行。 -/
def mainRow (s : Spec) : Row :=
  { name := s.name, updated := s.updated, session := none }

/-- 写しから読んだスペックの、作業中の行。 -/
def workRow (l : Located) : Row :=
  { name := l.spec.name, updated := l.spec.updated, session := some l.session }

/-- 一覧の行を決める。分割の印も作業中でもない本体のスペックの行と、分割の印の無い作業中の行を並べる。 -/
def rows (main : List Spec) (tree : List Located) (hs : List Holder) (chats : List Chat) : List Row :=
  (main.filter (fun s => !(decide (s.name ∈ splitNames main tree)) && !(decide (s.name ∈ workingNames hs chats tree)))).map mainRow
    ++ (tree.filter (fun l => !(decide (l.spec.name ∈ splitNames main tree)) && working hs chats l)).map workRow

end SpecHolders
