/-!
# 品質の確かめのモデル: 状態と操作

カバレッジ・ミューテーションテスト・関数の大きさ・除外コメントについて、設定と、道具ではかった結果から、
検証の合否と不合格の理由を決める規則。設定の前と後を比べて、基準を緩めた変更を挙げる規則も含む。
実装は `app/plugins/kiro/backend/kiro_spec/quality/gate.py`。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace QualityGate

/-- はかる範囲。`all` は全体、`diff` は差分(その検証の対象の変更で変えたコード)、`skip` は「なし」(はからない)。 -/
inductive Scope where
  | all
  | diff
  | skip
  deriving DecidableEq, Repr

/-- 検証の種類。`task` はタスクの検証、`final` は最終の検証。 -/
inductive Phase where
  | task
  | final
  deriving DecidableEq, Repr

/-- 除外コメントの種類。`coverage` はカバレッジの対象から外す物、`mutation` はミューテーションテストの対象から外す物、`lint` は関数の大きさの検査を止める物。 -/
inductive Kind where
  | coverage
  | mutation
  | lint
  deriving DecidableEq, Repr

/-- 設定で有効・無効を選べる 4 つの決まり。`exclusionReason` は理由の無い除外コメントを不合格にする、`lintSuppression` は関数の大きさの検査を止めるコメントを除外コメントと同じに扱う、`loosenedSettings` は基準を緩めた変更を報告に出す、`functionSizeTool` は関数の大きさをはかる道具が無いときに不合格にする。 -/
structure Rules where
  exclusionReason : Bool
  lintSuppression : Bool
  loosenedSettings : Bool
  functionSizeTool : Bool
  deriving DecidableEq, Repr

/-- 関数の大きさの上限。分岐の多さ、文の数、引数、入れ子の深さ。 -/
structure Limits where
  complexity : Nat
  statements : Nat
  arguments : Nat
  nesting : Nat
  deriving DecidableEq, Repr

/-- プロジェクトごとの設定。カバレッジとミューテーションテストの、タスクの検証と最終の検証の範囲、カバレッジの合格の基準(百分率の整数)、関数の大きさの上限、4 つの決まり。 -/
structure Settings where
  covTask : Scope
  covFinal : Scope
  mutTask : Scope
  mutFinal : Scope
  threshold : Nat
  limits : Limits
  rules : Rules
  deriving DecidableEq, Repr

/-- 道具が調べた 1 つの関数。`changed` はその検証の対象の変更で変えた関数か、`over` は上限を超えた指標の数。 -/
structure Fn where
  changed : Bool
  over : Nat
  deriving DecidableEq, Repr

/-- 1 つの除外コメント。`kind` は種類、`isNew` はその検証の対象の変更で新しく足された物か、`hasReason` は理由が書いてあるか。 -/
structure Exclusion where
  kind : Kind
  isNew : Bool
  hasReason : Bool
  deriving DecidableEq, Repr

/-- 1 つの対象(コードのまとまり)について、道具ではかった結果。`covTool`・`mutTool`・`sizeTool` は道具が入っているか。`covUnreadable`・`mutUnreadable`・`sizeUnreadable` は道具の結果から確かめられなかった(結果が無い・読めない、対象のファイルが結果に載っていない)。`covered` と `total` は、その検証の範囲で試験が通った行の数と数えられる行の数。`survivors` は、その検証の範囲の見逃しの数。 -/
structure Facts where
  covTool : Bool
  mutTool : Bool
  sizeTool : Bool
  covUnreadable : Bool
  mutUnreadable : Bool
  sizeUnreadable : Bool
  covered : Nat
  total : Nat
  survivors : Nat
  fns : List Fn
  exclusions : List Exclusion
  deriving DecidableEq, Repr

/-- 不合格の理由。道具が無い(カバレッジ・ミューテーションテスト・関数の大きさ)、結果から確かめられなかった(カバレッジ・ミューテーションテスト・関数の大きさ)、カバレッジが基準を下回った、見逃しがある、変えた関数が上限を超えた、理由の無い除外コメントが足された。 -/
inductive Reason where
  | coverageToolMissing
  | mutationToolMissing
  | sizeToolMissing
  | coverageUnreadable
  | mutationUnreadable
  | sizeUnreadable
  | coverageBelow
  | survivors
  | functionTooLarge
  | exclusionWithoutReason
  deriving DecidableEq, Repr

/-- 基準を緩めた変更の種類。範囲を弱めた(4 つ)、カバレッジの基準を下げた、関数の大きさの上限を上げた(4 つ)、決まりを無効にした(4 つ)。 -/
inductive Change where
  | coverageTask
  | coverageFinal
  | mutationTask
  | mutationFinal
  | threshold
  | complexity
  | statements
  | arguments
  | nesting
  | ruleExclusionReason
  | ruleLintSuppression
  | ruleLoosenedSettings
  | ruleFunctionSizeTool
  deriving DecidableEq, Repr

/-- 設定に書かれていないときの値。ミューテーションテストはタスクの検証が「なし」で最終の検証が差分、カバレッジはタスクの検証が「なし」で最終の検証が全体、基準は 90、上限は 10・50・5・5、4 つの決まりは有効。 -/
def defaults : Settings :=
  { covTask := Scope.skip, covFinal := Scope.all, mutTask := Scope.skip, mutFinal := Scope.diff,
    threshold := 90,
    limits := { complexity := 10, statements := 50, arguments := 5, nesting := 5 },
    rules := { exclusionReason := true, lintSuppression := true, loosenedSettings := true,
               functionSizeTool := true } }

/-- その範囲ではかるか。「なし」だけが偽。 -/
def measured (x : Scope) : Bool :=
  match x with
  | Scope.skip => false
  | _ => true

/-- その検証でのカバレッジの範囲。 -/
def covScope (s : Settings) (p : Phase) : Scope :=
  match p with
  | Phase.task => s.covTask
  | Phase.final => s.covFinal

/-- その検証でのミューテーションテストの範囲。 -/
def mutScope (s : Settings) (p : Phase) : Scope :=
  match p with
  | Phase.task => s.mutTask
  | Phase.final => s.mutFinal

/-- カバレッジについての不合格の理由。どちらの検証でも「なし」なら何も見ない。どちらかではかる設定なのに道具が無ければ不合格。この検証が「なし」ならはからない。結果から確かめられなければ不合格。通った行の割合が基準を下回れば不合格(割り算をせず、`covered * 100 < threshold * total` で比べる)。 -/
def covReasons (s : Settings) (p : Phase) (f : Facts) : List Reason :=
  if !(measured s.covTask || measured s.covFinal) then []
  else if !f.covTool then [Reason.coverageToolMissing]
  else if !measured (covScope s p) then []
  else if f.covUnreadable then [Reason.coverageUnreadable]
  else if f.covered * 100 < s.threshold * f.total then [Reason.coverageBelow]
  else []

/-- ミューテーションテストについての不合格の理由。道具と「なし」の扱いはカバレッジと同じ。見逃しが 1 つでもあれば、割合を見ずに不合格。 -/
def mutReasons (s : Settings) (p : Phase) (f : Facts) : List Reason :=
  if !(measured s.mutTask || measured s.mutFinal) then []
  else if !f.mutTool then [Reason.mutationToolMissing]
  else if !measured (mutScope s p) then []
  else if f.mutUnreadable then [Reason.mutationUnreadable]
  else if 0 < f.survivors then [Reason.survivors]
  else []

/-- 不合格にする関数か。変えた関数で、上限を超えた指標が 1 つでもある。 -/
def tooLarge (fn : Fn) : Bool :=
  fn.changed && decide (0 < fn.over)

/-- 関数の大きさについての不合格の理由。道具が無ければ、決まりが有効なときだけ不合格。道具があって、結果から確かめられなければ不合格(決まりの有効・無効によらない)。確かめられたら、変えた関数が上限を超えていれば不合格。 -/
def sizeReasons (s : Settings) (f : Facts) : List Reason :=
  if !f.sizeTool then (if s.rules.functionSizeTool then [Reason.sizeToolMissing] else [])
  else if f.sizeUnreadable then [Reason.sizeUnreadable]
  else if f.fns.any tooLarge then [Reason.functionTooLarge]
  else []

/-- 除外コメントとして数えるか。関数の大きさの検査を止めるコメントは、決まりが有効なときだけ数える。 -/
def counted (r : Rules) (e : Exclusion) : Bool :=
  match e.kind with
  | Kind.lint => r.lintSuppression
  | _ => true

/-- 理由の無い、新しく足された、数える除外コメントか。 -/
def unexplained (r : Rules) (e : Exclusion) : Bool :=
  e.isNew && !e.hasReason && counted r e

/-- 除外コメントについての不合格の理由。決まりが有効で、理由の無い新しい除外コメントが 1 つでもあれば不合格。 -/
def exclusionReasons (s : Settings) (f : Facts) : List Reason :=
  if s.rules.exclusionReason && f.exclusions.any (unexplained s.rules) then
    [Reason.exclusionWithoutReason]
  else []

/-- 結果の一覧に載せる除外コメント。新しく足された、数える物だけ。 -/
def listed (r : Rules) (es : List Exclusion) : List Exclusion :=
  es.filter (fun e => e.isNew && counted r e)

/-- 1 つの対象の判定。不合格の理由を、カバレッジ・ミューテーションテスト・関数の大きさ・除外コメントの順に並べる。 -/
def judge (s : Settings) (p : Phase) (f : Facts) : List Reason :=
  covReasons s p f ++ mutReasons s p f ++ sizeReasons s f ++ exclusionReasons s f

/-- 1 つの対象が合格か。不合格の理由が 1 つも無い。 -/
def passed (s : Settings) (p : Phase) (f : Facts) : Bool :=
  (judge s p f).isEmpty

/-- 全部の対象を合わせた合否。どの対象も合格のときだけ合格。 -/
def passedAll (s : Settings) (p : Phase) (fs : List Facts) : Bool :=
  fs.all (passed s p)

/-- 範囲が弱くなったか。全体から差分か「なし」へ、差分から「なし」へ。 -/
def weaker (o n : Scope) : Bool :=
  match o, n with
  | Scope.all, Scope.diff => true
  | Scope.all, Scope.skip => true
  | Scope.diff, Scope.skip => true
  | _, _ => false

/-- 条件が真のときだけ、その変更を 1 つ挙げる。 -/
def note (b : Bool) (c : Change) : List Change :=
  if b then [c] else []

/-- 前の設定 `o` から今の設定 `n` へ、基準を緩めた変更を挙げる。前の設定で「基準を緩めた変更を報告に出す」決まりが無効なら何も挙げない。 -/
def loosened (o n : Settings) : List Change :=
  if !o.rules.loosenedSettings then []
  else
    note (weaker o.covTask n.covTask) Change.coverageTask ++
    note (weaker o.covFinal n.covFinal) Change.coverageFinal ++
    note (weaker o.mutTask n.mutTask) Change.mutationTask ++
    note (weaker o.mutFinal n.mutFinal) Change.mutationFinal ++
    note (decide (n.threshold < o.threshold)) Change.threshold ++
    note (decide (o.limits.complexity < n.limits.complexity)) Change.complexity ++
    note (decide (o.limits.statements < n.limits.statements)) Change.statements ++
    note (decide (o.limits.arguments < n.limits.arguments)) Change.arguments ++
    note (decide (o.limits.nesting < n.limits.nesting)) Change.nesting ++
    note (o.rules.exclusionReason && !n.rules.exclusionReason) Change.ruleExclusionReason ++
    note (o.rules.lintSuppression && !n.rules.lintSuppression) Change.ruleLintSuppression ++
    note (o.rules.loosenedSettings && !n.rules.loosenedSettings) Change.ruleLoosenedSettings ++
    note (o.rules.functionSizeTool && !n.rules.functionSizeTool) Change.ruleFunctionSizeTool

end QualityGate
