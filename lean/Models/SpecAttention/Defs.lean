/-!
# 利用者の操作を待つスペックのモデル: 状態と操作

スペックが承認待ちか、回答待ちかの判定と、画面からの操作(要件の承認、修正の依頼、アーカイブとその取り消し)、
QA の一覧とスペックの一覧の並び、承認待ちと回答待ちの件数、端末への通知を出すかどうか、会話の QA のボタンが開く QA を決める規則。
実装は `plugins/kiro/backend/kiro_spec/attention.py`。
ファイルの読み書き、時刻、通知の送り方、知らせる会話の決め方はモデルの外(`README.md` の「仮定」)。
-/

namespace SpecAttention

/-- スペック 1 つ。`updated` は QA が最後に更新された時刻、`hasQa` は QA があるか、`written` は要件が書かれているか、`rev` は要件の本文の版、`approved` は要件が承認済みか、`openRevision` は対処の済んでいない修正の依頼があるか、`unanswered` は未回答の質問の番号、`archived` はアーカイブ済みか。 -/
structure Spec where
  name         : String
  updated      : Nat
  hasQa        : Bool
  written      : Bool
  rev          : Nat
  approved     : Bool
  openRevision : Bool
  unanswered   : List Nat
  archived     : Bool
  deriving DecidableEq, Repr

/-- スペックへの操作。`approve r` は版 `r` の要件を読んだ利用者の承認、`revise r` は版 `r` の要件への修正の依頼、`resolve r` はエージェントが要件を直し(新しい版が `r`)、修正の依頼を対処済みにすること、`archive` と `unarchive` はアーカイブとその取り消し。 -/
inductive Act where
  | approve (r : Nat)
  | revise (r : Nat)
  | resolve (r : Nat)
  | archive
  | unarchive
  deriving DecidableEq, Repr

/-- 端末に通知した承認待ちと回答待ちの記録。`approval` は承認待ちを通知したか、`questions` は通知した未回答の質問の番号。 -/
structure Seen where
  approval  : Bool
  questions : List Nat
  deriving DecidableEq, Repr

/-- 会話の QA のボタンから開ける QA 1 つ。`unanswered` は未回答の質問の数、`own` はその会話がスペックの担当か、`revision` は QA が最後に更新された時刻。 -/
structure Panel where
  name       : String
  unanswered : Nat
  own        : Bool
  revision   : Nat
  deriving DecidableEq, Repr

/-- スペックの一覧の 1 行。`spec` はそのスペック、`changed` はスペックの書類が最後に更新された時刻(`Spec.updated` は QA だけの更新の時刻なので、別に持つ)。 -/
structure Row where
  spec    : Spec
  changed : Nat
  deriving DecidableEq, Repr

/-- 承認待ちか。要件が書かれていて未承認で、対処の済んでいない修正の依頼が無く、アーカイブ済みでない。 -/
def awaitingApproval (s : Spec) : Bool :=
  !s.archived && s.written && !s.approved && !s.openRevision

/-- 利用者の回答を待つ質問の番号。アーカイブ済みなら無い。 -/
def openQuestions (s : Spec) : List Nat :=
  if s.archived then [] else s.unanswered

/-- 回答待ちか。利用者の回答を待つ質問が 1 つ以上ある。 -/
def awaitingAnswer (s : Spec) : Bool :=
  !(openQuestions s).isEmpty

/-- 操作のあとのスペック。断るときは `none`。承認と修正の依頼は、承認待ちで、読んだ版が今の版と同じときだけ受ける。 -/
def act (s : Spec) : Act → Option Spec
  | .approve r => if awaitingApproval s && r == s.rev then some { s with approved := true } else none
  | .revise r => if awaitingApproval s && r == s.rev then some { s with openRevision := true } else none
  | .resolve r => if s.openRevision then some { s with openRevision := false, rev := r } else none
  | .archive => some { s with archived := true }
  | .unarchive => some { s with archived := false }

/-- QA の一覧で `a` を `b` より前(か同じ所)に置いてよいか。回答待ちを先に、同じなら更新の新しい方を先に。 -/
def qaBefore (a b : Spec) : Bool :=
  if awaitingAnswer a = awaitingAnswer b then decide (b.updated ≤ a.updated) else awaitingAnswer a

/-- QA の一覧。QA があってアーカイブ済みでないスペックを、`qaBefore` の順に並べる。 -/
def qaList (specs : List Spec) : List Spec :=
  (specs.filter (fun s => s.hasQa && !s.archived)).mergeSort qaBefore

/-- 承認待ちの件数。承認待ちのスペックの数。 -/
def approvalCount (specs : List Spec) : Nat :=
  (specs.filter awaitingApproval).length

/-- 回答待ちの件数。利用者の回答を待つ質問の数の、全部のスペックの合計。 -/
def answerCount (specs : List Spec) : Nat :=
  (specs.map (fun s => (openQuestions s).length)).sum

/-- 利用者の操作を待っているか。承認待ちか回答待ちのとき。 -/
def waiting (s : Spec) : Bool :=
  awaitingApproval s || awaitingAnswer s

/-- スペックの一覧で `a` を `b` より前(か同じ所)に置いてよいか。利用者の操作を待つ方を先に、同じなら書類の更新の新しい方を先に。 -/
def listBefore (a b : Row) : Bool :=
  if waiting a.spec = waiting b.spec then decide (b.changed ≤ a.changed) else waiting a.spec

/-- スペックの一覧。渡された行の全部を、`listBefore` の順に並べる。 -/
def specList (rows : List Row) : List Row :=
  rows.mergeSort listBefore

/-- 今の承認待ちと回答待ちを記録する。 -/
def remember (s : Spec) : Seen :=
  { approval := awaitingApproval s, questions := openQuestions s }

/-- 利用者が画面で操作したあとの記録。済んだ承認待ちと回答待ちだけを外し、まだ通知していない物は足さない。 -/
def settle (seen : Seen) (s : Spec) : Seen :=
  { approval := seen.approval && awaitingApproval s, questions := seen.questions.filter (fun q => (openQuestions s).contains q) }

/-- 承認待ちの通知を出すか。承認待ちで、まだ通知していないとき。 -/
def notifyApproval (seen : Seen) (s : Spec) : Bool :=
  awaitingApproval s && !seen.approval

/-- 回答待ちの通知を出すか。まだ通知していない未回答の質問があるとき。 -/
def notifyAnswer (seen : Seen) (s : Spec) : Bool :=
  (openQuestions s).any (fun q => !seen.questions.contains q)

/-- QA のボタンが開く QA の候補で `a` を `b` より前(か同じ所)に置いてよいか。未回答の質問がある QA を先に、同じならその会話が担当する QA を先に、それも同じなら更新の新しい QA を先に。 -/
def panelBefore (a b : Panel) : Bool :=
  if decide (0 < a.unanswered) = decide (0 < b.unanswered) then
    if a.own = b.own then decide (b.revision ≤ a.revision) else a.own
  else decide (0 < a.unanswered)

/-- QA のボタンが開く QA の候補の並び。ボタンは先頭の QA を開く。 -/
def panelOrder (ps : List Panel) : List Panel :=
  ps.mergeSort panelBefore

end SpecAttention
