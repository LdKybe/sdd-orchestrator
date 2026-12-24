/-!
# 統括の役ごとの道具の制限のモデル: 状態と操作

kiro のプラグインのフックが、道具の 1 回の呼び出しを通すか断るかを決める規則。
呼んだ側(統括者の会話、ふつうの会話、役のエージェント、そのほかのサブエージェント)と、
道具の種類(書き換え、コマンド、エージェントの呼び出し、そのほか)と、書き換える場所から決まる。
実装は `app/plugins/kiro/backend/kiro_spec/guard.py`。

モデルの仮定(モデルの外に置いたこと)は `README.md` の「仮定」の節に書く。
-/

namespace OrchestrationGuard

/-- プラグインがエージェントの定義を持つ役。スペック管理者、設計者、実装者、最終検証者、差分取込み。 -/
inductive Role where
  | manager | designer | implementer | validator | reflector
  deriving DecidableEq, Repr

/-- 道具を呼んだ側。統括者の会話、統括をしていないふつうの会話、役のエージェント、役でないサブエージェント(チェックなどに使う物)。 -/
inductive Actor where
  | orchestrator
  | plain
  | role (r : Role)
  | helper
  deriving DecidableEq, Repr

/-- 書き換える場所の種類。QA の記録、Lean のモデルのフォルダ、そのほか。 -/
inductive Area where
  | qa | model | elsewhere
  deriving DecidableEq, Repr

/-- 道具の 1 回の呼び出し。書き換え(`path` は書き換えるファイルの、フォルダやファイルの名前の並び)、コマンド、エージェントの呼び出し(`target` は呼ぶ相手の役。役でない相手は `none`)、そのほかの道具。 -/
inductive Call where
  | write (path : List String)
  | command
  | spawn (target : Option Role)
  | other
  deriving DecidableEq, Repr

/-- 判定の結果。通す、道具を理由に断る、場所を理由に断る、呼ぶ相手を理由に断る。 -/
inductive Verdict where
  | allow | denyTool | denyPath | denyTarget
  deriving DecidableEq, Repr

/-- エージェントの種類の名前から役を決める。プラグインのエージェントの名前でなければ `none`。 -/
def roleOf (t : String) : Option Role :=
  if t = "kiro:spec-manager" then some .manager
  else if t = "kiro:designer" then some .designer
  else if t = "kiro:implementer" then some .implementer
  else if t = "kiro:validator" then some .validator
  else if t = "kiro:reflector" then some .reflector
  else none

/-- 呼んだ側を決める。`agentType` はフックの入力にあるエージェントの種類(会話そのものからの呼び出しでは `none`)、`marked` はその会話が統括を始めた印を持つか。 -/
def actor (agentType : Option String) (marked : Bool) : Actor :=
  match agentType with
  | none => if marked then .orchestrator else .plain
  | some t =>
    match roleOf t with
    | some r => .role r
    | none => .helper

/-- 名前の並びの頭が、QA の記録のフォルダ(`.kiro/specs/<スペック>/qa`)か。 -/
def qaHead : List String → Bool
  | a :: b :: _ :: d :: _ => decide (a = ".kiro") && decide (b = "specs") && decide (d = "qa")
  | _ => false

/-- 名前の並びの頭が、Lean のモデルのフォルダ(`lean/Models`)か。 -/
def modelHead : List String → Bool
  | a :: b :: _ => decide (a = "lean") && decide (b = "Models")
  | _ => false

/-- 名前の並びのどこかから先が、`head` の形で始まるか。 -/
def scan (head : List String → Bool) : List String → Bool
  | [] => false
  | x :: rest => head (x :: rest) || scan head rest

/-- 書き換える場所の種類を決める。道筋のどこかに QA の記録のフォルダがあれば QA の記録、無くて Lean のモデルのフォルダがあれば Lean のモデル、どちらも無ければそのほか。 -/
def area (path : List String) : Area :=
  if scan qaHead path then .qa
  else if scan modelHead path then .model
  else .elsewhere

/-- スペック管理者が呼び出せる役か。設計者、実装者、最終検証者。 -/
def team : Role → Bool
  | .designer | .implementer | .validator => true
  | _ => false

/-- 役のエージェントの書き換えの判定。スペック管理者は QA の記録だけ、実装者は QA の記録と Lean のモデルのほか、残りの役はどこでも書き換えられる。 -/
def writeVerdict : Role → Area → Verdict
  | .manager, .qa => .allow
  | .manager, _ => .denyPath
  | .implementer, .qa => .denyPath
  | .implementer, .model => .denyPath
  | _, _ => .allow

/-- 役のエージェントが、役でないサブエージェントを呼び出せるか。スペック管理者だけは呼び出せない。 -/
def helpers : Role → Bool
  | .manager => false
  | _ => true

/-- 道具を使う前の判定。そのほかの道具と、ふつうの会話の呼び出しは、いつも通す。統括者の会話は、書き換えとコマンドを断り、役のエージェントだけを呼び出せる。役のエージェントは、書き換えを場所で判定し、役のエージェントを呼び出せるのはスペック管理者が設計者・実装者・最終検証者を呼ぶときだけ。役でないサブエージェントは、役のエージェントを呼び出せない。 -/
def judge (a : Actor) (c : Call) : Verdict :=
  match a, c with
  | _, .other => .allow
  | .plain, _ => .allow
  | .orchestrator, .write _ => .denyTool
  | .orchestrator, .command => .denyTool
  | .orchestrator, .spawn (some _) => .allow
  | .orchestrator, .spawn none => .denyTarget
  | .helper, .spawn (some _) => .denyTarget
  | .helper, _ => .allow
  | .role r, .write p => writeVerdict r (area p)
  | .role _, .command => .allow
  | .role r, .spawn none => if helpers r then .allow else .denyTarget
  | .role r, .spawn (some t) => if r = .manager ∧ team t = true then .allow else .denyTarget

end OrchestrationGuard
