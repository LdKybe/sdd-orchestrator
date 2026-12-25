# sdd-orchestrator

スペック駆動の開発の進め方をまとめたプラグイン **kiro** のリポジトリ。Web チャット(agent-web-developer)と Claude Code に、ここからインストールして使う。kiro の使い方と中身の説明は [`plugins/kiro/README.md`](plugins/kiro/README.md) にある。

## インストールする

- **Web チャット**: 設定の画面のプラグインの欄で、このリポジトリ(`LdKybe/sdd-orchestrator`)を指定してインストールし、再起動する。
- **Claude Code**: 会話の中で、次の 2 つを 1 行ずつ打つ。

  ```
  /plugin marketplace add LdKybe/sdd-orchestrator
  /plugin install kiro@sdd-orchestrator
  ```

### SHA を指定するとき

コミットの SHA を指定して、版を固定できる。次の版は使わない。

| 使わない版 | コミットの SHA | 理由 |
|---|---|---|
| 1.18.0 | `cc2dc4923c73b6ffe6ee58a97978a08127531cff` | `lean-tools/README.md` に、web だけにある場所への案内が残っている |
| 1.18.1 | `0d6f37b75ff2771a8e3274905c16dd4365762dd1` | 1.18.0 と同じ |
| 1.18.3 | `cebb7db065501133bb0fbba1b75d78e2f512d289` | インストールが、何も表示せずに待ち続けることがある。1.18.4 で直した |

本番の Web チャットでは、1.18.2(`a9dcb156baeffad19fb643c16050d341b9dd8b31`)と 1.18.4(`ad5513feab2afdee759fa944e97e67bc3bc18fca`)のインストールを確かめた。

- **Web チャットで更新する**: 設定の画面で、新しい SHA を指定して更新する。
- **Claude Code で更新する**: `claude plugin update` だけでは、新しい版に進まない。登録の `ref` を新しい SHA に変えて登録し直してから、更新する。違う SHA で `claude plugin marketplace add` をするだけでは、設定の `extraKnownMarketplaces` と合わないというエラーになる。

## 開発する

kiro のサーバーと画面は Web チャットの本体のモジュールを使うので、テストは、[`host.json`](host.json) で固定した web のコミットの上で走らせる。

```sh
scripts/host setup      # web を .host/ に取得し、kiro をリンクし、依存パッケージをインストールする
scripts/host test       # 全部のテストと lint。部分だけなら scripts/host test backend のように書く
```

- 要る物は git、uv、Node.js(npm)と、`LdKybe/agent-web-developer` を読める GitHub の PAT である。
- `.host/` は使い捨てである。中を直さない。`setup` のたびに、中の変更は消える。

フォルダの構成は [`.kiro/steering/structure.md`](.kiro/steering/structure.md)、作業の手順は [`.kiro/steering/workflow.md`](.kiro/steering/workflow.md) にある。

## 写した物の著作権の表示

kiro の一部は、cc-sdd と grilling(どちらも MIT License)を写した物か、元にした物である。出どころと著作権の表示は [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) にある。このリポジトリ全体のライセンスは、まだ決めていない。

## 元になった web のコミット

kiro は agent-web-developer から移した。`web-import` ブランチに、web の中身を変えずに写したコミットだけがある。これより前の変更の経緯は、web の履歴と過去のスペックで読める。

| 取り込み | web のコミット | `web-import` のコミット |
|---|---|---|
| 1 回目 | `25906d6073dfbd54afdafd1bbaba478ef00df285` | `7597dc0379729129cf6f0328fd9f8d4071634e58` |
| 2 回目 | `12f7e001a27d9510a6a0141374cef476b6ee54ea` | `cce8ae66f99a7504806342c4441932ea9ef4732a` |

**品質検査の起点**: `cce8ae66f99a7504806342c4441932ea9ef4732a`。`kiro-quality check` の `--base` には、このコミットか、それより後のコミットを渡す。
