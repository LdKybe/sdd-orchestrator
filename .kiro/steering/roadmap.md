# Roadmap

web から移す前の計画は、web の `.kiro/steering/roadmap.md` にある。ここには、sdd で行う仕事だけを書く。

## kiro を web から移す

- [x] kiro-plugin-repo-split -- kiro を sdd に移し、Web チャットにインストールして使い、web から外す。スペックは web の `.kiro/specs/kiro-plugin-repo-split/` にある(アーカイブ済み)。sdd にあった写しは消した。読み方は `docs/web-requests.md` の初めにある。

## そのあとで行う仕事

web に頼んでいること、`main` に入れる順、web から求められた直し、kiro の小さな直しの候補は、`docs/web-requests.md` にある。

- [ ] quality-check-speed -- 品質検査を速くする。要件は先に書き、設計は verification-record の設計のあとに書く。Dependencies: kiro-plugin-repo-split, verification-record
- [ ] quality-settings-screen -- カバレッジとミューテーションテストの設定を、プロジェクトの設定の画面で選べるようにする。Dependencies: kiro-plugin-repo-split
- [ ] 質問の道具(AskUserQuestion)を作業者に渡さない -- kiro のエージェントの定義を変える。スペックの名前はまだ決めていない。
- [ ] pending-approval-notice -- 承認待ちと回答待ちの件数を数えて Web チャットの本体に渡し、スペックの一覧で承認待ちや回答待ちのスペックを上に並べる。件数を画面に出す仕組みは、web の別のスペックで作る。main に入れるのは kiro-plugin-repo-split のタスク 7 のあと。Dependencies: kiro-plugin-repo-split
- [ ] verification-record -- 検査を走らせた記録を残し、同じ入力に対する同じ検査は、役が替わっても走らせ直さずに、記録の結果を使う。main に入れるのは kiro-plugin-repo-split のタスク 7 のあと。Dependencies: kiro-plugin-repo-split
- [ ] real-time-test-removal -- 試験の決まりから、実時間を待ってよい例外をなくし、本物の時間切れに頼る kiro の試験を、実時間を待たない試験に替える。web の試験は、web の別のスペックで直す。main に入れるのは kiro-plugin-repo-split のタスク 7 と、web の試験の直しのあと。Dependencies: kiro-plugin-repo-split
