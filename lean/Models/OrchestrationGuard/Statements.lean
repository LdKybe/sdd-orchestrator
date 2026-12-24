import Models.OrchestrationGuard.Defs

/-!
# 統括の役ごとの道具の制限のモデル: 守るべき条件の文

証明は `Proofs.lean` に、同じ名前・同じ文で書く(`lean/check` が `lake comparator` で同じ文であることを確かめる)。
条件ごとの日本語の説明は、各定理の直前の説明のコメントだけに書く(1 行目に意味、2 行目から式の読み方)。
設計書の式の節は、ここから `lean/formulas` が写す。モデルの仮定は `README.md` の「仮定」の節。
-/

namespace OrchestrationGuard

/-- 統括者として扱われるのは、統括を始めた印のある会話そのものからの呼び出しだけ(統括者の制限は、呼び出したエージェントの中には及ばない)。
    `actor t m` が統括者であることと、エージェントの種類が無く(`t = none`)印がある(`m = true`)ことは同じ。 -/
theorem orchestrator_is_marked_main (t : Option String) (m : Bool) :
    actor t m = .orchestrator ↔ t = none ∧ m = true := by
  sorry

/-- 統括者の会話は、どの場所のファイルも書き換えられず、コマンドも使えない。
    統括者からの書き換え(どの `p` でも)とコマンドは、どちらも道具を理由に断られる。 -/
theorem orchestrator_cannot_edit (p : List String) :
    judge .orchestrator (.write p) = .denyTool ∧ judge .orchestrator .command = .denyTool := by
  sorry

/-- 統括者の会話は、どの役のエージェントも呼び出せる。
    どの役 `r` でも、統括者からの呼び出しは通る。 -/
theorem orchestrator_calls_every_role (r : Role) :
    judge .orchestrator (.spawn (some r)) = .allow := by
  sorry

/-- スペック管理者が呼び出せる役は、設計者・実装者・最終検証者の 3 つで、ほかの役(スペック管理者、差分取込み)は呼び出せない。
    スペック管理者から役 `t` の呼び出しが通ることと、`t` が `team` に入ることは同じ。 -/
theorem manager_calls_team (t : Role) :
    judge (.role .manager) (.spawn (some t)) = .allow ↔ team t = true := by
  sorry

/-- 役のエージェントを呼び出せるのは、統括者の会話か、ふつうの会話か、設計者・実装者・最終検証者を呼ぶスペック管理者だけ。
    呼んだ側 `a` から役 `t` の呼び出しが通るなら、`a` は統括者か、ふつうの会話か、スペック管理者で `t` が `team` に入る。 -/
theorem role_called_only_from_above (a : Actor) (t : Role)
    (h : judge a (.spawn (some t)) = .allow) :
    a = .orchestrator ∨ a = .plain ∨ (a = .role .manager ∧ team t = true) := by
  sorry

/-- 設計者・実装者・最終検証者は、チェックなどのために、役でないサブエージェントを呼び出せる。
    `team` に入る役 `r` からの、役でない相手(`none`)の呼び出しは通る。 -/
theorem team_calls_helpers (r : Role) (h : team r = true) :
    judge (.role r) (.spawn none) = .allow := by
  sorry

/-- 道筋のどこかに QA の記録のフォルダがあるファイルは、どこに置いたプロジェクトでも(作業用フォルダでも)、QA の記録として扱う。
    前の並び `pre` のあとに `.kiro`・`specs`・スペックの名前 `s`・`qa` が続く道筋の種類は `qa`。 -/
theorem qa_anywhere (pre rest : List String) (s : String) :
    area (pre ++ ".kiro" :: "specs" :: s :: "qa" :: rest) = .qa := by
  sorry

/-- スペック管理者と設計者は、QA の記録を書ける。
    種類が `qa` の場所 `p` への書き換えは、スペック管理者からも設計者からも通る。 -/
theorem manager_and_designer_write_qa (p : List String) (h : area p = .qa) :
    judge (.role .manager) (.write p) = .allow ∧ judge (.role .designer) (.write p) = .allow := by
  sorry

/-- スペック管理者が書き換えられるのは、QA の記録だけ。
    スペック管理者からの `p` への書き換えが通るなら、`p` の種類は `qa`。 -/
theorem manager_writes_only_qa (p : List String)
    (h : judge (.role .manager) (.write p) = .allow) : area p = .qa := by
  sorry

/-- 実装者は、QA の記録と Lean のモデルのほかの場所だけを書き換えられる(QA の記録は自分で書けない)。
    実装者からの `p` への書き換えが通ることと、`p` の種類が `elsewhere` であることは同じ。 -/
theorem implementer_writes_elsewhere (p : List String) :
    judge (.role .implementer) (.write p) = .allow ↔ area p = .elsewhere := by
  sorry

/-- 設計者・最終検証者・差分取込みは、どの場所も書き換えられる。
    スペック管理者でも実装者でもない役 `r` からの書き換えは、どの `p` でも通る。 -/
theorem other_roles_write_anywhere (r : Role) (p : List String)
    (hm : r ≠ .manager) (hi : r ≠ .implementer) :
    judge (.role r) (.write p) = .allow := by
  sorry

/-- 書き換え・コマンド・エージェントの呼び出しのほかの道具(読む道具、スキルなど)は、だれからでも通る。
    どの呼んだ側 `a` でも、そのほかの道具の呼び出しは通る。 -/
theorem other_tools_pass (a : Actor) :
    judge a .other = .allow := by
  sorry

/-- 統括をしていないふつうの会話は、何も断られない。
    ふつうの会話からの呼び出しは、どの `c` でも通る。 -/
theorem plain_untouched (c : Call) :
    judge .plain c = .allow := by
  sorry

end OrchestrationGuard
