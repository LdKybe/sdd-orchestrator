---
name: reflect
description: 済んだスペックを、変えた機能の現行仕様(.kiro/baseline/)に取り込み、アーカイブ済みにする。最終の検証が GO になり、spec.json の phase が implementation-complete になったあとに使う。
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
argument-hint: <feature-name>
---

# kiro:reflect

済んだスペック `$ARGUMENTS` の差分を、変えた機能の現行の要件と設計(`.kiro/baseline/<機能>/`)に取り込み、スペックをアーカイブ済みにする。手順の正は `${CLAUDE_PLUGIN_ROOT}/rules/baseline.md` の「Reflecting a spec」にある。始める前に読む。

## いつも守ること

- 取り込むのは、`spec.json` の `phase` が `implementation-complete` のスペックだけ。違えば何も書かず、最終の検証(`/kiro:validate-impl`)が先だと伝えて終わる。
- 現行仕様の `requirements.md` と `baseline.json` は、手で書かない。書くのは `kiro-baseline apply` だけ。
- スペックの要件・設計・タスク・コードは直さない。
- 利用者が決めることは、`${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` の「Who writes the questions」のとおりに扱う。差分取込みのエージェント(`kiro:reflector`)は QA の記録に書かず、【質問】として呼んだ側に返す。

## 手順

`spec.json` を読み、場合を分ける。利用者は取り込みの前でも画面からアーカイブできるので、`archived_at` があるだけでは、取り込みが済んだと見なさない。取り込むために、利用者のアーカイブを取り消すこともしない。

- `"baseline": true` があり、`baseline_reflected` が無い: アーカイブ済みでも、手順 1 から。
- `"baseline": true` と `baseline_reflected` があり、`archived_at` が無い(取り込みが途中まで済んでいるか、利用者がアーカイブを取り消した): 1 と 2 は飛ばし、3 から。3〜5 は、済んでいる物を確かめ、足りない物だけを直す。
- `"baseline": true` と `baseline_reflected` と `archived_at` がある: 取り込みのコミットを `git log --oneline --fixed-strings --grep='docs(baseline): <スペック> を反映'` で探す。あれば済んでいる。そう伝えて終わる。無ければ、取り込みが途中で止まったあとに利用者がアーカイブした物なので、上と同じく 3 から。
- `"baseline": true` が無い(現行仕様の対象でない): 7 だけ。`archived_at` があれば済んでいる。そう伝えて終わる。

1. **計画と種**: `kiro-baseline plan <スペック>` を走らせる。種が要ると出た機能(現行仕様がまだ無い)は、その機能を作った前のスペックの `requirements.md` と `design.md` を読み、`.kiro/specs/<スペック>/baseline-seed/<機能>.md` を書く。書くのは、このスペックの前に効いていた要件だけ。1 つずつ `### Requirement N: <題>` の見出しと `_From: <前のスペック> 要件 <N>_` の行を付ける。あとのスペックが置き換えた要件と、このスペックが置き換える要件は書かない。
2. **反映**: `kiro-baseline apply <スペック>`。
   - 終了コード 1 は、断られて何も書かれていない。`stale`(ほかの変更が先に入った)なら、間に入ったスペックの変更を読む。このスペックの差分がそのまま当てはまるなら、`spec.json` の `baseline_acknowledged` に今の版を書いて、もう一度走らせる。当てはまらないなら、利用者が決めることとして扱い、取り込みを止める。`duplicate` と `unknown` は、決まりの文のとおりに伝える。
   - 終了コード 2 は、読めない物がある。言われた物(多くは種の不足)を直して、もう一度走らせる。
3. **現行の設計**: 取り込んだ機能ごとに `.kiro/baseline/<機能>/design.md` を直す(無ければ `${CLAUDE_PLUGIN_ROOT}/templates/baseline/design.md` から作る)。書くのは、このスペックの設計が境界・構成・決めたことについて変えた所だけ。`small` のスペックは、要件・`implementation.md`・変えたコードから取る。決めたことには `_From: <スペック>_` を付ける。Lean のモデルを持つ機能は、`## Lean Model` にモデルごとの枠を置き、`lean/formulas sync .kiro/baseline/<機能>/design.md` を走らせる。
4. **差分の確かめ**: `git diff -- .kiro/baseline/` を読む。このスペックが変えていない文が変わっていたら、元に戻す。
5. **検査**: `kiro-baseline check <取り込んだ機能> …` が終了コード 0 になるまで、現行の設計を直す。
6. **コミット**: 現行仕様、種、`spec.json` を、道筋を指定して 1 つのコミットにする。文は `docs(baseline): <スペック> を反映`。
7. **アーカイブ**: `kiro-baseline archive <スペック>`。終了コード 0 で `spec.json` に `archived_at` が付く(すでにあれば何も変わらない)。1 は断られていて、何も書かれていない(完了していないか、取り込みの済んでいない機能がある)。理由を読み、残った手順に戻る。`spec.json` に変更が残っていれば、`spec.json` だけを `docs(<スペック>): アーカイブ` でコミットする。

## 伝えること

- `- BASELINE:` に続けて、取り込んだ機能と版(`<機能>@<版>`)。現行仕様の対象でないスペックは「対象外」。断られたら、機能と理由
- コミットの短い SHA
- アーカイブ済みにしたか。していなければ、その理由と、次に要ること
