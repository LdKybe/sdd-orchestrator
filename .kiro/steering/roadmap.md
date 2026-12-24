# Roadmap

web から移す前の計画は、web の `.kiro/steering/roadmap.md` にある。ここには、sdd で行う仕事だけを書く。

## kiro を web から移す

- [ ] kiro-plugin-repo-split -- kiro を sdd に移し、Web チャットにインストールして使い、web から外す。スペックの原本は web にあり、sdd にあるのは写しである。

## そのあとで行う仕事

- [ ] quality-check-speed -- 品質検査を速くする。要件は先に書き、設計は verification-record の設計のあとに書く。Dependencies: kiro-plugin-repo-split, verification-record
- [ ] quality-settings-screen -- カバレッジとミューテーションテストの設定を、プロジェクトの設定の画面で選べるようにする。Dependencies: kiro-plugin-repo-split
- [ ] 質問の道具(AskUserQuestion)を作業者に渡さない -- kiro のエージェントの定義を変える。スペックの名前はまだ決めていない。
