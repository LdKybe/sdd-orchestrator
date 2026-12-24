import Lean.Data.Json

/-!
# モデルとのやり取りの共通の繰り返し

テスト(`app/backend/tests/lean_oracle.py`)は、モデルの実行ファイルと 1 行に 1 つの JSON でやり取りする。

- 標準入力から 1 行に 1 つの JSON のオブジェクトを読み、標準出力に 1 行に 1 つの JSON のオブジェクトを返す。1 行ごとに flush する。入力の終わりで終わる。
- 入力は `{"op": "<操作の名前>", ...}`。`{"op": "reset"}` は状態を最初に戻し、`{"ok": true}` を返す。
- 読めない行、`op` の無い行、知らない操作には `{"error": "<理由>"}` を返す。
- 数は整数だけを使う。

モデルごとの `Oracle.lean` は、操作の名前と入力の JSON から、次の状態と返事を作る関数を渡す。
-/

namespace OracleLib

open Lean

/-- モデルの操作の扱い。知らない操作や入力の誤りは `.error` で返す。 -/
abbrev Handler (σ : Type) := σ → String → Json → Except String (σ × Json)

/-- エラーの返事。 -/
def errorReply (msg : String) : Json :=
  Json.mkObj [("error", Json.str msg)]

/-- 1 行を処理して、次の状態と返事を返す。 -/
def handleLine {σ : Type} (init : σ) (handle : Handler σ) (st : σ) (line : String) : σ × Json :=
  match Json.parse line with
  | .error e => (st, errorReply s!"JSON として読めない行: {e}")
  | .ok j =>
    match j.getObjValAs? String "op" with
    | .error _ => (st, errorReply "op がありません")
    | .ok "reset" => (init, Json.mkObj [("ok", Json.bool true)])
    | .ok op =>
      match handle st op j with
      | .ok r => r
      | .error e => (st, errorReply e)

/-- 標準入力が終わるまで、1 行ずつ読んで返す。 -/
partial def loop {σ : Type} (init : σ) (handle : Handler σ) (st : σ)
    (stdin : IO.FS.Stream) (stdout : IO.FS.Stream) : IO Unit := do
  let line ← stdin.getLine
  if line.isEmpty then return
  let line := line.trimAscii.toString
  if line.isEmpty then
    loop init handle st stdin stdout
  else
    let (st', reply) := handleLine init handle st line
    stdout.putStrLn reply.compress
    stdout.flush
    loop init handle st' stdin stdout

/-- モデルの実行ファイルの `main` から呼ぶ。 -/
def run {σ : Type} (init : σ) (handle : Handler σ) : IO Unit := do
  loop init handle init (← IO.getStdin) (← IO.getStdout)

end OracleLib
