# 作業の手順

## 開発を始める

1. `scripts/host setup` で、`host.json` のコミットの web を `.host/` に用意する。`LdKybe/agent-web-developer` を読める PAT が要る。
2. kiro を直す。直すのは `plugins/kiro/` の物で、`.host/` の中は直さない(次の `setup` で消える)。
3. `scripts/host test` を通す。
4. `main` にコミットして push する。

`host.json` のコミットを変えたら、`scripts/host setup` を走らせ直す。

`lean/check` を手で走らせるときは、`PATH=$PWD/plugins/kiro/bin:$PATH` を付ける。付けないと、インストールしてある版の `kiro-lean` で走る(`scripts/host` は、これを付けて走らせる)。

## 品質検査

比較の起点は、`web-import` の最新のコミットか、それより後にする。それより前を起点にすると、kiro の全部の関数が「変えた関数」になり、前からある大きな関数で不合格になる。今の起点は `README.md` に書いてある。

## 利用者に届ける

- 利用者は、Web チャットの設定の画面か、Claude Code の `/plugin` で、`main` から kiro をインストールして更新する。
- kiro の中身を変えて届けるときは、`plugins/kiro/plugin.json` と `plugins/kiro/.claude-plugin/plugin.json` の `version` を、同じ値に上げる。
- 問題のある版を届けたときは、利用者が Web チャットの設定の画面で前の版に戻せる。

## してはいけないこと

- `web-import` に、web の写しでないコミットを置く
- web のファイルを、`.host/` から sdd にコミットする(取り込みの手順を除く)
- 鍵や個人の情報をコミットする
