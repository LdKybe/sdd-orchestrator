# sdd-orchestrator

スペック駆動の開発の進め方をまとめたプラグイン **kiro** のリポジトリ。Web チャット(agent-web-developer)と Claude Code に、ここからインストールして使う。kiro の使い方と中身の説明は [`plugins/kiro/README.md`](plugins/kiro/README.md) にある。

## インストールする

- **Web チャット**: 設定の画面のプラグインの欄で、このリポジトリ(`LdKybe/sdd-orchestrator`)を指定してインストールし、再起動する。
- **Claude Code**: 会話の中で、次の 2 つを 1 行ずつ打つ。

  ```
  /plugin marketplace add LdKybe/sdd-orchestrator
  /plugin install kiro@sdd-orchestrator
  ```

## 開発する

kiro のサーバーと画面は Web チャットの本体のモジュールを使うので、テストは、[`host.json`](host.json) で固定した web のコミットの上で走らせる。

```sh
scripts/host setup      # web を .host/ に取得し、kiro をリンクし、依存パッケージをインストールする
scripts/host test       # 全部のテストと lint。部分だけなら scripts/host test backend のように書く
```

- 要る物は git、uv、Node.js(npm)と、`LdKybe/agent-web-developer` を読める GitHub の PAT である。
- `.host/` は使い捨てである。中を直さない。`setup` のたびに、中の変更は消える。

フォルダの構成は [`.kiro/steering/structure.md`](.kiro/steering/structure.md)、作業の手順は [`.kiro/steering/workflow.md`](.kiro/steering/workflow.md) にある。

## 元になった web のコミット

kiro は agent-web-developer から移した。`web-import` ブランチに、web の中身を変えずに写したコミットだけがある。これより前の変更の経緯は、web の履歴と過去のスペックで読める。

| 取り込み | web のコミット | `web-import` のコミット |
|---|---|---|
| 1 回目 | `25906d6073dfbd54afdafd1bbaba478ef00df285` | `7597dc0379729129cf6f0328fd9f8d4071634e58` |
| 2 回目 | `12f7e001a27d9510a6a0141374cef476b6ee54ea` | `cce8ae66f99a7504806342c4441932ea9ef4732a` |

**品質検査の起点**: `cce8ae66f99a7504806342c4441932ea9ef4732a`。`kiro-quality check` の `--base` には、このコミットか、それより後のコミットを渡す。
