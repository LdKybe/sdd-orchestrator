# 時間の内訳を測った道具

品質の確かめにかかる時間を、会話の記録から測るのに使った道具。結果は `../research.md` にある。

| ファイル | すること |
|---|---|
| `extract.js` | 会話の記録(`~/.claude/projects/<フォルダ>/*.jsonl` と、その下の `subagents/*.jsonl`)から、コマンドの呼び出しごとの始まりと終わり、会話ごとの動いていた区間、合否、スキルの呼び出しを取り出す |
| `analyze.js` | 仕事ごとに、段階(実装、最終検証)と種類(品質の計測、テスト、点検役)に分けて、時間を区間の和集合で数える |
| `summary.js` | 仕事ごとの表と合計を出す |
| `gates.js` | 最終検証の計測(`kiro-quality check --phase final`)の 1 回ごとの時間と、同じコミットでの測り直しを出す |
| `between.js` | 最終検証の計測どうしの間に、何が変わったか(何も無い、書類だけ、テストだけ、ソースも)を、コミットから数える |
| `repeats.js` | 検査(テストの全件、画面のビルド、品質の確かめ、Lean の検査)ごとに、役ごとの回数と、同じ中身への繰り返しを数える(verification-record の `research.md` で使う) |

```sh
mkdir -p /tmp/qcs/out
node extract.js /tmp/qcs/out ~/.claude/projects/-workspace--worktrees-agent-web-developer-*
node analyze.js /tmp/qcs/out > /tmp/qcs/all.json
node summary.js /tmp/qcs/all.json 2026-12-18T02:05:00Z
node gates.js /tmp/qcs/out 2026-12-22T18:18:00Z
node between.js /tmp/qcs/out <リポジトリのフォルダ> 2026-12-22T18:18:00Z
node repeats.js /tmp/qcs/out 2026-12-22T15:00:00Z
```

数え方の決まり(くわしくは `../research.md` の「測り方」):

- 時間は、区間の和集合で数える。並んで動いた会話やコマンドを、二重に数えない。
- 「動いていた時間」は、会話のターンが進んでいた区間と、バックグラウンドで走らせた計測・テスト・ビルドの区間を合わせた物。利用者の返事や、ほかの仕事を待っていた時間は入らない。
- 「品質の計測」は、コマンドの文で分ける: `kiro-quality check`、`mutmut run`・`stryker run`、カバレッジ付きのテスト、それらの終わりを待つ `sleep` の繰り返し。
