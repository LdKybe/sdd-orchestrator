# Technology Stack

## Architecture

- `plugins/kiro/` が、Web チャットのプラグインと Claude Code の標準のプラグインを兼ねる。インストールされるのは、このフォルダだけである。
- kiro のサーバーと画面は、web の本体のモジュールを使う。使ってよい物は、web の `app/plugins/README.md` に書いてある。サーバーは `app.*`、画面は `@/components/*`(`plugin-` で始まる物を除く)・`@/lib/*`・`@/plugin-host/types` だけを使う。
- 開発とテストは、`host.json` で固定した web のコミットの上で走らせる。`scripts/host setup` が、そのコミットを `.host/` に取得する。web の変更で、sdd のテストが突然落ちることはない。
- `backend/kiro_spec/` は、本体を読み込まない純粋なパッケージである。コマンドとフックは、これだけで動く。

## Core Technologies

- **サーバー**: Python 3.12、FastAPI。依存の版は web の `uv.lock` と同じ
- **画面**: TypeScript、React。依存の版は web の `package-lock.json` と同じ
- **開発の道具**(`scripts/host`): Python の標準ライブラリと git
- **Lean**: 版は `lean/lean-toolchain` が正

sdd だけの依存パッケージは無い。

## Testing Standards

- 決まりは `plugins/kiro/rules/test-rules.md`。テストは、機能のいちばん外の関数を入口にする。実時間を待たない。
- 外との境界(プロセスの起動、ファイル、通信、時刻)を本物で確かめるテストには、`boundary` のマークを付ける。
- Lean のモデルと比べる差分テストは、Lean が無い所では失敗する。飛ばして合格にはしない。

## Common Commands

```bash
scripts/host setup                  # host.json のコミットの web を .host/ に用意する
scripts/host test                   # 全部のテストと lint
scripts/host test backend lint      # 部分を選ぶ: backend / frontend / lean / trials / scripts / lint
```

品質検査の走らせ方は `workflow.md` にある。
