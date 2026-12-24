/-!
# QA の回答の保存のモデル: 状態と操作

QA の記録(`.kiro/specs/<名前>/qa/Q-NN.yaml`)の 1 問に、画面から回答を保存する操作の規則。
今の実装は `plugins/kiro/backend/kiro_spec/qa.py` の `save_answer` と、`plugins/kiro/backend/kiro_spec/qa_store.py` の
`FileQaStore.put`。分岐の順は実装に合わせる(取り下げ → 版 → 選択 → 中身が同じ → 経緯 → 状況と版)。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace QaAnswer

/-- 質問の状況。QA の記録の `status` の文字のまま。 -/
inductive Status where
  | «未回答» | «回答済» | «回答済(変更)» | «確定» | «取り下げ»
  deriving DecidableEq, Repr

/-- 保存されている質問のうち、回答の保存に関わる部分。 -/
structure Question where
  status   : Status
  /-- 複数選べる質問か(`select` が「複数可」)。 -/
  multi    : Bool
  /-- 選択肢の記号。並びの順。 -/
  choices  : List String
  version  : Nat
  selected : List String
  /-- そろえたあとの文章。 -/
  text     : String
  /-- 経緯の件数。 -/
  history  : Nat
  deriving DecidableEq, Repr

/-- 画面からの送信。 -/
structure Submission where
  /-- 画面が見ていた版。 -/
  base     : Nat
  /-- そろえたあとの文章。 -/
  text     : String
  /-- `none` は「今の選択を保つ」(選択を送らない画面からの保存)。 -/
  selected : Option (List String)
  deriving DecidableEq, Repr

/-- 保存を断る理由。 -/
inductive Rejection where
  | «取り下げ» | «版の不一致» | «選択の誤り»
  deriving DecidableEq, Repr

/-- `put` が断る理由。 -/
inductive PutError where
  /-- 保存されている版が、期待した版と違う(実装の `VersionConflict`)。 -/
  | «版の不一致»
  /-- 書き込む版が、期待した版 + 1 でない(実装の `ValueError`)。 -/
  | «版の誤り»
  deriving DecidableEq, Repr

/-- 2 つの並びが、集まりとして同じか(順と重なりを見ない)。 -/
def sameSet (a b : List String) : Bool :=
  a.all (· ∈ b) && b.all (· ∈ a)

/-- 送られた選択を確かめ、選択肢の並びの順にする。無い記号、重なり、1 つだけの質問に 2 つ以上は断る。 -/
def checkSelection (q : Question) (sel : List String) : Except Rejection (List String) :=
  if !sel.all (· ∈ q.choices) then .error .«選択の誤り»
  else if !decide sel.Nodup then .error .«選択の誤り»
  else if !q.multi && sel.length > 1 then .error .«選択の誤り»
  else .ok (q.choices.filter (· ∈ sel))

/-- 回答があるか: 文章が空でない、または選択が 1 つ以上。 -/
def answered (text : String) (selected : List String) : Bool :=
  !text.isEmpty || !selected.isEmpty

/-- 保存のあとの状況。空なら未回答、確定か回答済(変更)からなら回答済(変更)、ほかは回答済。 -/
def nextStatus (previous : Status) (isAnswered : Bool) : Status :=
  if !isAnswered then .«未回答»
  else if previous = .«確定» || previous = .«回答済(変更)» then .«回答済(変更)»
  else .«回答済»

/-- 版を確かめる書き込み。保存されている版が `expected` のときだけ `new` で置き換える。 -/
def put (stored new : Question) (expected : Nat) : Except PutError Question :=
  if new.version != expected + 1 then .error .«版の誤り»
  else if stored.version != expected then .error .«版の不一致»
  else .ok new

/-- 保存する選択。選択を送らなければ今の選択を保ち、送れば確かめる。 -/
def chosenSelection (q : Question) (s : Submission) : Except Rejection (List String) :=
  match s.selected with
  | none => .ok q.selected
  | some sel => checkSelection q sel

/-- 中身の変わる保存で書き込む質問。確定からの変更なら経緯を 1 件足し、状況と版を進める。 -/
def updated (q : Question) (s : Submission) (chosen : List String) : Question :=
  { q with
    status := nextStatus q.status (answered s.text chosen)
    selected := chosen
    text := s.text
    history := if q.status = .«確定» then q.history + 1 else q.history
    version := q.version + 1 }

/-- 1 問の回答の保存。成功すれば保存のあとの質問を返す。 -/
def save (q : Question) (s : Submission) : Except Rejection Question :=
  if q.status = .«取り下げ» then .error .«取り下げ»
  else if s.base != q.version then .error .«版の不一致»
  else
    match chosenSelection q s with
    | .error r => .error r
    | .ok chosen =>
      if s.text = q.text && sameSet chosen q.selected then .ok q
      else
        match put q (updated q s chosen) q.version with
        | .ok saved => .ok saved
        -- 1 回の保存は分けられない 1 手なので、ここには来ない(仮定)
        | .error _ => .error .«版の不一致»

/-- 1 手の結果。 -/
inductive Outcome where
  | saved
  | rejected (r : Rejection)
  deriving DecidableEq, Repr

/-- 1 手進める。断ったときは質問を変えない。 -/
def step (q : Question) (s : Submission) : Question × Outcome :=
  match save q s with
  | .ok q' => (q', .saved)
  | .error r => (q, .rejected r)

/-- 送信の列を順に進めたあとの質問。 -/
def run (q : Question) : List Submission → Question
  | [] => q
  | s :: ss => run (step q s).1 ss

end QaAnswer
