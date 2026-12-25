# 消す試験が実行していた関数の一覧

消す試験 4 個が、中身の行を 1 行でも実行した、kiro の本体の関数の全部である。タスク 4 で、この一覧の関数を名前で指定して、ミューテーションテストを走らせる(要件 4.2)。

## 作り方

- 作ったときのコミット: `9270975`。`origin/main` の `357e61e` までを取り込んだあとで、試験はまだ 1 つも消していない。
- 走らせたフォルダ: `.host/app/backend`
- 走らせたコマンド(`tests` は `../plugins/kiro/backend/tests` の略):

  ```sh
  COVERAGE_FILE=/tmp/cov/.coverage uv run pytest -q -c pyproject.toml \
    "tests/test_kiro_boundary_quality_tools.py::test_hung_tool_is_stopped_at_the_timeout" \
    "tests/test_kiro_boundary_behavior.py::test_command_that_takes_too_long" \
    "tests/test_kiro_boundary_behavior.py::test_git_that_takes_too_long" \
    "tests/test_kiro_boundary_behavior.py::test_time_limit_of_the_real_clock" \
    --cov=../plugins/kiro/backend/kiro_spec --cov-report=json:/tmp/cov/coverage.json
  ```

- 結果: 7 件が合格した。`test_kiro_boundary_behavior.py` の 3 個は、それぞれ 2 通りのプロジェクトで走るので、試験 4 個で 7 件になる。
- レポートの `executed_lines` を、`kiro_spec.quality.functions` の `python_units` が返す関数の表と照らし合わせた。関数の中身の最初の文から終わりの行までのどれかが実行されていれば、一覧に入れた。`def` の行、引数の行、デコレータの行は数えていない。
- mutmut に渡す名前は、下の表の名前のあとに `__mutmut_*` を付けた物である。

## ミューテーションテストの結果

試験を書き直したあと、一覧の全部の関数を、1 回の `mutmut run` に並べて渡した。

- 走らせたときの試験: コミット `8a31234` の版。本体は、一覧を作ったときと同じである。
- 走らせたフォルダ: `plugins/kiro/backend`。初めに、前の写し `plugins/kiro/backend-mutants/` を消した。
- 走らせたコマンド(`<名前>` は、下の表の 137 個の全部):

  ```sh
  PYTHONPATH=../../../.host/app/backend \
    uv run --project ../../../.host/app/backend mutmut run "<名前>__mutmut_*" …
  ```

- 結果: 関数 137 個、書き換え 2174 個。2174 個のすべてに試験が気づき、生き残りは 0 だった。時間切れになった書き換えと、試験で試されなかった書き換えも 0 だった。
- 書き換えの対象が 1 つも無い関数は 9 個ある。表の「書き換え」の欄に「なし」と書いた。
- 数え方は、品質検査(`kiro_spec/quality/runner.py`)と同じである。どの試験も実行しない書き換えも、生き残りに数える。

1 回目は、`behavior_tests._target` に生き残りが 1 個あった(`x__target__mutmut_60`。上限の秒数を、1 以上から 2 以上に限る書き換え)。消した試験 `test_command_that_takes_too_long` だけが、上限 1 秒の設定を使っていたためである。`test_kiro_behavior.py` に `test_the_shortest_limit_of_a_command_is_one_second` を足し、全部の関数を走らせ直した。上の結果は、走らせ直した 2 回目の物である。

## 一覧(137 個)

ファイルは、`plugins/kiro/backend/` からの相対の場所である。「書き換え」は、mutmut が作った書き換えの数である。

| ファイル | 関数 | mutmut に渡す名前 | 書き換え | 生き残り |
|---|---|---|---|---|
| `kiro_spec/baseline.py` | `_spec_dir` | `kiro_spec.baseline.x__spec_dir` | 8 | 0 |
| `kiro_spec/baseline.py` | `load_spec_json` | `kiro_spec.baseline.x_load_spec_json` | 13 | 0 |
| `kiro_spec/behavior_check.py` | `Spec.path` | `kiro_spec.behavior_check.xǁSpecǁpath` | なし | — |
| `kiro_spec/behavior_check.py` | `git` | `kiro_spec.behavior_check.x_git` | 16 | 0 |
| `kiro_spec/behavior_check.py` | `Runner.__init__` | `kiro_spec.behavior_check.xǁRunnerǁ__init__` | 2 | 0 |
| `kiro_spec/behavior_check.py` | `Runner.left` | `kiro_spec.behavior_check.xǁRunnerǁleft` | 10 | 0 |
| `kiro_spec/behavior_check.py` | `Runner.tick` | `kiro_spec.behavior_check.xǁRunnerǁtick` | なし | — |
| `kiro_spec/behavior_check.py` | `Runner.__call__` | `kiro_spec.behavior_check.xǁRunnerǁ__call__` | 18 | 0 |
| `kiro_spec/behavior_check.py` | `open_repo` | `kiro_spec.behavior_check.x_open_repo` | 22 | 0 |
| `kiro_spec/behavior_check.py` | `_as_data` | `kiro_spec.behavior_check.x__as_data` | 4 | 0 |
| `kiro_spec/behavior_check.py` | `Past.__init__` | `kiro_spec.behavior_check.xǁPastǁ__init__` | 18 | 0 |
| `kiro_spec/behavior_check.py` | `Past._data` | `kiro_spec.behavior_check.xǁPastǁ_data` | 2 | 0 |
| `kiro_spec/behavior_check.py` | `Past._versions` | `kiro_spec.behavior_check.xǁPastǁ_versions` | 2 | 0 |
| `kiro_spec/behavior_check.py` | `Past.problems` | `kiro_spec.behavior_check.xǁPastǁproblems` | 24 | 0 |
| `kiro_spec/behavior_check.py` | `open_history` | `kiro_spec.behavior_check.x_open_history` | 23 | 0 |
| `kiro_spec/behavior_check.py` | `_run_tests` | `kiro_spec.behavior_check.x__run_tests` | 90 | 0 |
| `kiro_spec/behavior_check.py` | `time_limit` | `kiro_spec.behavior_check.x_time_limit` | 1 | 0 |
| `kiro_spec/behavior_check.py` | `examine` | `kiro_spec.behavior_check.x_examine` | 10 | 0 |
| `kiro_spec/behavior_check.py` | `_examine` | `kiro_spec.behavior_check.x__examine` | 64 | 0 |
| `kiro_spec/behavior_check.py` | `_drop_record` | `kiro_spec.behavior_check.x__drop_record` | 7 | 0 |
| `kiro_spec/behavior_check.py` | `_open_past` | `kiro_spec.behavior_check.x__open_past` | 16 | 0 |
| `kiro_spec/behavior_check.py` | `command` | `kiro_spec.behavior_check.x_command` | 46 | 0 |
| `kiro_spec/behavior_check.py` | `_printable` | `kiro_spec.behavior_check.x__printable` | 3 | 0 |
| `kiro_spec/behavior_check.py` | `main` | `kiro_spec.behavior_check.x_main` | 28 | 0 |
| `kiro_spec/behavior_diff.py` | `Version.exists` | `kiro_spec.behavior_diff.xǁVersionǁexists` | なし | — |
| `kiro_spec/behavior_diff.py` | `decode` | `kiro_spec.behavior_diff.x_decode` | 3 | 0 |
| `kiro_spec/behavior_diff.py` | `_versions` | `kiro_spec.behavior_diff.x__versions` | 9 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.__init__` | `kiro_spec.behavior_diff.xǁRepoǁ__init__` | 9 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.local` | `kiro_spec.behavior_diff.xǁRepoǁlocal` | 5 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.changes` | `kiro_spec.behavior_diff.xǁRepoǁchanges` | 16 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.resolve` | `kiro_spec.behavior_diff.xǁRepoǁresolve` | 2 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.uncommitted` | `kiro_spec.behavior_diff.xǁRepoǁuncommitted` | 9 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.tree` | `kiro_spec.behavior_diff.xǁRepoǁtree` | なし | — |
| `kiro_spec/behavior_diff.py` | `Repo.tree_at` | `kiro_spec.behavior_diff.xǁRepoǁtree_at` | 4 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo._versions` | `kiro_spec.behavior_diff.xǁRepoǁ_versions` | 14 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.load` | `kiro_spec.behavior_diff.xǁRepoǁload` | 31 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.text` | `kiro_spec.behavior_diff.xǁRepoǁtext` | 4 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.read` | `kiro_spec.behavior_diff.xǁRepoǁread` | 8 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.commits` | `kiro_spec.behavior_diff.xǁRepoǁcommits` | 24 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo.diff` | `kiro_spec.behavior_diff.xǁRepoǁdiff` | 23 | 0 |
| `kiro_spec/behavior_diff.py` | `Repo._read_patch` | `kiro_spec.behavior_diff.xǁRepoǁ_read_patch` | 35 | 0 |
| `kiro_spec/behavior_diff.py` | `_path_in` | `kiro_spec.behavior_diff.x__path_in` | 14 | 0 |
| `kiro_spec/behavior_diff.py` | `_take` | `kiro_spec.behavior_diff.x__take` | 6 | 0 |
| `kiro_spec/behavior_diff.py` | `History.__init__` | `kiro_spec.behavior_diff.xǁHistoryǁ__init__` | 22 | 0 |
| `kiro_spec/behavior_diff.py` | `History.ancestors` | `kiro_spec.behavior_diff.xǁHistoryǁancestors` | 5 | 0 |
| `kiro_spec/behavior_diff.py` | `History.origins` | `kiro_spec.behavior_diff.xǁHistoryǁorigins` | 31 | 0 |
| `kiro_spec/behavior_diff.py` | `History.ours` | `kiro_spec.behavior_diff.xǁHistoryǁours` | 1 | 0 |
| `kiro_spec/behavior_diff.py` | `History._on_branch` | `kiro_spec.behavior_diff.xǁHistoryǁ_on_branch` | 5 | 0 |
| `kiro_spec/behavior_diff.py` | `History.touched` | `kiro_spec.behavior_diff.xǁHistoryǁtouched` | 5 | 0 |
| `kiro_spec/behavior_diff.py` | `History.rounds` | `kiro_spec.behavior_diff.xǁHistoryǁrounds` | 6 | 0 |
| `kiro_spec/behavior_diff.py` | `Origin.__init__` | `kiro_spec.behavior_diff.xǁOriginǁ__init__` | 8 | 0 |
| `kiro_spec/behavior_diff.py` | `Origin.lines` | `kiro_spec.behavior_diff.xǁOriginǁlines` | 19 | 0 |
| `kiro_spec/behavior_diff.py` | `Origin.written_by_us` | `kiro_spec.behavior_diff.xǁOriginǁwritten_by_us` | 14 | 0 |
| `kiro_spec/behavior_diff.py` | `counted` | `kiro_spec.behavior_diff.x_counted` | 2 | 0 |
| `kiro_spec/behavior_diff.py` | `is_test` | `kiro_spec.behavior_diff.x_is_test` | 2 | 0 |
| `kiro_spec/behavior_doc.py` | `_lines_as_git` | `kiro_spec.behavior_doc.x__lines_as_git` | 9 | 0 |
| `kiro_spec/behavior_doc.py` | `_python_tests` | `kiro_spec.behavior_doc.x__python_tests` | 33 | 0 |
| `kiro_spec/behavior_doc.py` | `readable_tests` | `kiro_spec.behavior_doc.x_readable_tests` | 1 | 0 |
| `kiro_spec/behavior_doc.py` | `tests_in` | `kiro_spec.behavior_doc.x_tests_in` | 27 | 0 |
| `kiro_spec/behavior_tests.py` | `run` | `kiro_spec.behavior_tests.x_run` | 27 | 0 |
| `kiro_spec/behavior_tests.py` | `_need` | `kiro_spec.behavior_tests.x__need` | 2 | 0 |
| `kiro_spec/behavior_tests.py` | `_is_texts` | `kiro_spec.behavior_tests.x__is_texts` | 2 | 0 |
| `kiro_spec/behavior_tests.py` | `_text` | `kiro_spec.behavior_tests.x__text` | 12 | 0 |
| `kiro_spec/behavior_tests.py` | `_texts` | `kiro_spec.behavior_tests.x__texts` | 15 | 0 |
| `kiro_spec/behavior_tests.py` | `_entries` | `kiro_spec.behavior_tests.x__entries` | 17 | 0 |
| `kiro_spec/behavior_tests.py` | `_target` | `kiro_spec.behavior_tests.x__target` | 120 | 0 |
| `kiro_spec/behavior_tests.py` | `_settings` | `kiro_spec.behavior_tests.x__settings` | 72 | 0 |
| `kiro_spec/behavior_tests.py` | `read_settings` | `kiro_spec.behavior_tests.x_read_settings` | 18 | 0 |
| `kiro_spec/behavior_tests.py` | `_pattern` | `kiro_spec.behavior_tests.x__pattern` | なし | — |
| `kiro_spec/behavior_tests.py` | `matches` | `kiro_spec.behavior_tests.x_matches` | 3 | 0 |
| `kiro_spec/behavior_tests.py` | `pair_tests` | `kiro_spec.behavior_tests.x_pair_tests` | 65 | 0 |
| `kiro_spec/behavior_tests.py` | `Old.changed` | `kiro_spec.behavior_tests.xǁOldǁchanged` | なし | — |
| `kiro_spec/behavior_tests.py` | `_span` | `kiro_spec.behavior_tests.x__span` | 7 | 0 |
| `kiro_spec/behavior_tests.py` | `_body` | `kiro_spec.behavior_tests.x__body` | 28 | 0 |
| `kiro_spec/behavior_tests.py` | `rewritten` | `kiro_spec.behavior_tests.x_rewritten` | 72 | 0 |
| `kiro_spec/behavior_tests.py` | `source_value` | `kiro_spec.behavior_tests.x_source_value` | 7 | 0 |
| `kiro_spec/behavior_tests.py` | `Copy.reset` | `kiro_spec.behavior_tests.xǁCopyǁreset` | 1 | 0 |
| `kiro_spec/behavior_tests.py` | `Copy.bring` | `kiro_spec.behavior_tests.xǁCopyǁbring` | 2 | 0 |
| `kiro_spec/behavior_tests.py` | `Copy.drop` | `kiro_spec.behavior_tests.xǁCopyǁdrop` | 2 | 0 |
| `kiro_spec/behavior_tests.py` | `Bench.__init__` | `kiro_spec.behavior_tests.xǁBenchǁ__init__` | 28 | 0 |
| `kiro_spec/behavior_tests.py` | `Bench.copy` | `kiro_spec.behavior_tests.xǁBenchǁcopy` | 21 | 0 |
| `kiro_spec/behavior_tests.py` | `Bench._launch` | `kiro_spec.behavior_tests.xǁBenchǁ_launch` | 29 | 0 |
| `kiro_spec/behavior_tests.py` | `Bench.setup` | `kiro_spec.behavior_tests.xǁBenchǁsetup` | 16 | 0 |
| `kiro_spec/behavior_tests.py` | `Bench.attempt` | `kiro_spec.behavior_tests.xǁBenchǁattempt` | 54 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination.__init__` | `kiro_spec.behavior_tests.xǁExaminationǁ__init__` | 10 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination._left` | `kiro_spec.behavior_tests.xǁExaminationǁ_left` | 1 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination._attempt` | `kiro_spec.behavior_tests.xǁExaminationǁ_attempt` | 8 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination._bring_helpers` | `kiro_spec.behavior_tests.xǁExaminationǁ_bring_helpers` | 26 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination._try` | `kiro_spec.behavior_tests.xǁExaminationǁ_try` | 23 | 0 |
| `kiro_spec/behavior_tests.py` | `Examination.run` | `kiro_spec.behavior_tests.xǁExaminationǁrun` | 24 | 0 |
| `kiro_spec/behavior_tests.py` | `sort_out` | `kiro_spec.behavior_tests.x_sort_out` | 30 | 0 |
| `kiro_spec/behavior_tests.py` | `_run_group` | `kiro_spec.behavior_tests.x__run_group` | 33 | 0 |
| `kiro_spec/behavior_tests.py` | `run_old_tests` | `kiro_spec.behavior_tests.x_run_old_tests` | 34 | 0 |
| `kiro_spec/files.py` | `_kind_of` | `kiro_spec.files.x__kind_of` | 11 | 0 |
| `kiro_spec/files.py` | `_kind_of_entry` | `kiro_spec.files.x__kind_of_entry` | 10 | 0 |
| `kiro_spec/files.py` | `OsFiles.__init__` | `kiro_spec.files.xǁOsFilesǁ__init__` | 6 | 0 |
| `kiro_spec/files.py` | `OsFiles.read_bytes` | `kiro_spec.files.xǁOsFilesǁread_bytes` | 1 | 0 |
| `kiro_spec/files.py` | `OsFiles.stat` | `kiro_spec.files.xǁOsFilesǁstat` | 18 | 0 |
| `kiro_spec/files.py` | `OsFiles.write_atomic` | `kiro_spec.files.xǁOsFilesǁwrite_atomic` | 58 | 0 |
| `kiro_spec/files.py` | `OsFiles.scan_dir` | `kiro_spec.files.xǁOsFilesǁscan_dir` | 11 | 0 |
| `kiro_spec/files.py` | `OsFiles.make_dir` | `kiro_spec.files.xǁOsFilesǁmake_dir` | 7 | 0 |
| `kiro_spec/files.py` | `OsFiles.cwd` | `kiro_spec.files.xǁOsFilesǁcwd` | なし | — |
| `kiro_spec/files.py` | `OsFiles.remove` | `kiro_spec.files.xǁOsFilesǁremove` | 1 | 0 |
| `kiro_spec/files.py` | `OsFiles.remove_tree` | `kiro_spec.files.xǁOsFilesǁremove_tree` | 8 | 0 |
| `kiro_spec/files.py` | `OsFiles.make_temp_dir` | `kiro_spec.files.xǁOsFilesǁmake_temp_dir` | 2 | 0 |
| `kiro_spec/files.py` | `_absolute` | `kiro_spec.files.x__absolute` | 5 | 0 |
| `kiro_spec/files.py` | `read_bytes` | `kiro_spec.files.x_read_bytes` | 2 | 0 |
| `kiro_spec/files.py` | `read_text` | `kiro_spec.files.x_read_text` | 18 | 0 |
| `kiro_spec/files.py` | `stat` | `kiro_spec.files.x_stat` | 6 | 0 |
| `kiro_spec/files.py` | `write_atomic` | `kiro_spec.files.x_write_atomic` | 13 | 0 |
| `kiro_spec/files.py` | `make_dir` | `kiro_spec.files.x_make_dir` | 6 | 0 |
| `kiro_spec/files.py` | `cwd` | `kiro_spec.files.x_cwd` | なし | — |
| `kiro_spec/files.py` | `remove` | `kiro_spec.files.x_remove` | 4 | 0 |
| `kiro_spec/files.py` | `remove_tree` | `kiro_spec.files.x_remove_tree` | 6 | 0 |
| `kiro_spec/files.py` | `make_temp_dir` | `kiro_spec.files.x_make_temp_dir` | 1 | 0 |
| `kiro_spec/files.py` | `_stat_or_none` | `kiro_spec.files.x__stat_or_none` | 3 | 0 |
| `kiro_spec/files.py` | `is_file` | `kiro_spec.files.x_is_file` | 7 | 0 |
| `kiro_spec/files.py` | `is_dir` | `kiro_spec.files.x_is_dir` | 7 | 0 |
| `kiro_spec/files.py` | `walk` | `kiro_spec.files.x_walk` | 10 | 0 |
| `kiro_spec/qa_yaml.py` | `_engine` | `kiro_spec.qa_yaml.x__engine` | 2 | 0 |
| `kiro_spec/qa_yaml.py` | `load` | `kiro_spec.qa_yaml.x_load` | 7 | 0 |
| `kiro_spec/quality/adapters/base.py` | `Launch.cwd` | `kiro_spec.quality.adapters.base.xǁLaunchǁcwd` | なし | — |
| `kiro_spec/quality/adapters/base.py` | `spawn_tool` | `kiro_spec.quality.adapters.base.x_spawn_tool` | 23 | 0 |
| `kiro_spec/screen_routes.py` | `ScreenRoutes.__init__` | `kiro_spec.screen_routes.xǁScreenRoutesǁ__init__` | 1 | 0 |
| `kiro_spec/screen_routes.py` | `build_router` | `kiro_spec.screen_routes.x_build_router` | 53 | 0 |
| `kiro_spec/screens.py` | `ScreenService.__init__` | `kiro_spec.screens.xǁScreenServiceǁ__init__` | 2 | 0 |
| `kiro_spec/yaml_engine.py` | `load` | `kiro_spec.yaml_engine.x_load` | 40 | 0 |
| `kiro_spec/yaml_engine.py` | `_read` | `kiro_spec.yaml_engine.x__read` | 24 | 0 |
| `kiro_spec/yaml_engine.py` | `_reader_name` | `kiro_spec.yaml_engine.x__reader_name` | 7 | 0 |
| `kiro_spec/yaml_engine.py` | `_deeper_than` | `kiro_spec.yaml_engine.x__deeper_than` | 13 | 0 |
| `kiro_spec/yaml_engine.py` | `_new_yaml` | `kiro_spec.yaml_engine.x__new_yaml` | 7 | 0 |
| `kiro_spec/yaml_engine.py` | `_refuse_unicode_line_breaks` | `kiro_spec.yaml_engine.x__refuse_unicode_line_breaks` | 15 | 0 |
| `kiro_spec/yaml_engine.py` | `_refuse_unsafe_tokens` | `kiro_spec.yaml_engine.x__refuse_unsafe_tokens` | 42 | 0 |
| `kiro_spec/yaml_engine.py` | `_walk` | `kiro_spec.yaml_engine.x__walk` | 13 | 0 |
| `kiro_spec/yaml_engine.py` | `_check_loaded` | `kiro_spec.yaml_engine.x__check_loaded` | 25 | 0 |
| `kiro_spec/yaml_packages.py` | `ensure` | `kiro_spec.yaml_packages.x_ensure` | 32 | 0 |
| `kiro_spec/yaml_packages.py` | `_loads` | `kiro_spec.yaml_packages.x__loads` | 5 | 0 |

## インストールの試験 2 個が実行する関数(68 個)

タスク 5 で直す `test_kiro_boundary_yaml_packages.py` の `test_qa_check_installs_the_packages_and_checks` と `test_a_child_left_by_a_killed_install_keeps_the_lock` が、中身を実行する本体の関数の全部である。

- 一覧を作ったときのコミット: `5e6ca3d`。設計のときに、直したあとの形の試作で作った。
- 作り方: 2 個は、本体を子プロセスの中で動かすので、カバレッジには出ない。子プロセスの Python で `sys.setprofile` を使い、呼び出された `kiro_spec` の関数を記録した。それを、`python_units` が返す関数の表と照らし合わせた。関数の中で作られる関数は、外側の関数として数えた。
- 1 個目の試験が、子プロセスの外で呼ぶ `qa_yaml.load` の先の関数も、すべてこの一覧に入っている。
- 「書き換え」と「生き残り」は、タスク 5 で走らせたあとに書く。

| ファイル | 関数 | mutmut に渡す名前 | 書き換え | 生き残り |
|---|---|---|---|---|
| `kiro_spec/files.py` | `_kind_of` | `kiro_spec.files.x__kind_of` | | |
| `kiro_spec/files.py` | `_try_flock` | `kiro_spec.files.x__try_flock` | | |
| `kiro_spec/files.py` | `OsFiles.__init__` | `kiro_spec.files.xǁOsFilesǁ__init__` | | |
| `kiro_spec/files.py` | `OsFiles.read_bytes` | `kiro_spec.files.xǁOsFilesǁread_bytes` | | |
| `kiro_spec/files.py` | `OsFiles.stat` | `kiro_spec.files.xǁOsFilesǁstat` | | |
| `kiro_spec/files.py` | `OsFiles.resolve` | `kiro_spec.files.xǁOsFilesǁresolve` | | |
| `kiro_spec/files.py` | `OsFiles.read_regular` | `kiro_spec.files.xǁOsFilesǁread_regular` | | |
| `kiro_spec/files.py` | `OsFiles.list_dir` | `kiro_spec.files.xǁOsFilesǁlist_dir` | | |
| `kiro_spec/files.py` | `OsFiles.make_dir` | `kiro_spec.files.xǁOsFilesǁmake_dir` | | |
| `kiro_spec/files.py` | `OsFiles.cwd` | `kiro_spec.files.xǁOsFilesǁcwd` | | |
| `kiro_spec/files.py` | `OsFiles.remove_tree` | `kiro_spec.files.xǁOsFilesǁremove_tree` | | |
| `kiro_spec/files.py` | `OsFiles.rename` | `kiro_spec.files.xǁOsFilesǁrename` | | |
| `kiro_spec/files.py` | `OsFiles.lock_polling` | `kiro_spec.files.xǁOsFilesǁlock_polling` | | |
| `kiro_spec/files.py` | `OsFiles._thread_lock` | `kiro_spec.files.xǁOsFilesǁ_thread_lock` | | |
| `kiro_spec/files.py` | `_absolute` | `kiro_spec.files.x__absolute` | | |
| `kiro_spec/files.py` | `read_bytes` | `kiro_spec.files.x_read_bytes` | | |
| `kiro_spec/files.py` | `read_regular` | `kiro_spec.files.x_read_regular` | | |
| `kiro_spec/files.py` | `resolve` | `kiro_spec.files.x_resolve` | | |
| `kiro_spec/files.py` | `list_dir` | `kiro_spec.files.x_list_dir` | | |
| `kiro_spec/files.py` | `make_dir` | `kiro_spec.files.x_make_dir` | | |
| `kiro_spec/files.py` | `cwd` | `kiro_spec.files.x_cwd` | | |
| `kiro_spec/files.py` | `remove_tree` | `kiro_spec.files.x_remove_tree` | | |
| `kiro_spec/files.py` | `rename` | `kiro_spec.files.x_rename` | | |
| `kiro_spec/files.py` | `lock_polling` | `kiro_spec.files.x_lock_polling` | | |
| `kiro_spec/files.py` | `_stat_or_none` | `kiro_spec.files.x__stat_or_none` | | |
| `kiro_spec/files.py` | `is_dir` | `kiro_spec.files.x_is_dir` | | |
| `kiro_spec/qa_check.py` | `main` | `kiro_spec.qa_check.x_main` | | |
| `kiro_spec/qa_check.py` | `_run` | `kiro_spec.qa_check.x__run` | | |
| `kiro_spec/qa_check.py` | `format_problem` | `kiro_spec.qa_check.x_format_problem` | | |
| `kiro_spec/qa_check.py` | `errors_of` | `kiro_spec.qa_check.x_errors_of` | | |
| `kiro_spec/qa_check.py` | `_parser` | `kiro_spec.qa_check.x__parser` | | |
| `kiro_spec/qa_check.py` | `command` | `kiro_spec.qa_check.x_command` | | |
| `kiro_spec/qa_check.py` | `_check_one` | `kiro_spec.qa_check.x__check_one` | | |
| `kiro_spec/qa_model.py` | `parse` | `kiro_spec.qa_model.x_parse` | | |
| `kiro_spec/qa_store.py` | `FileQaStore.__init__` | `kiro_spec.qa_store.xǁFileQaStoreǁ__init__` | | |
| `kiro_spec/qa_store.py` | `FileQaStore.list` | `kiro_spec.qa_store.xǁFileQaStoreǁlist` | | |
| `kiro_spec/qa_store.py` | `FileQaStore.directory` | `kiro_spec.qa_store.xǁFileQaStoreǁdirectory` | | |
| `kiro_spec/qa_store.py` | `_relative` | `kiro_spec.qa_store.x__relative` | | |
| `kiro_spec/qa_store.py` | `_error` | `kiro_spec.qa_store.x__error` | | |
| `kiro_spec/qa_store.py` | `_load` | `kiro_spec.qa_store.x__load` | | |
| `kiro_spec/qa_store.py` | `_read_interview` | `kiro_spec.qa_store.x__read_interview` | | |
| `kiro_spec/qa_store.py` | `_collect` | `kiro_spec.qa_store.x__collect` | | |
| `kiro_spec/qa_store.py` | `_mark_overlaps` | `kiro_spec.qa_store.x__mark_overlaps` | | |
| `kiro_spec/qa_yaml.py` | `YamlProblem.__init__` | `kiro_spec.qa_yaml.xǁYamlProblemǁ__init__` | | |
| `kiro_spec/qa_yaml.py` | `_engine` | `kiro_spec.qa_yaml.x__engine` | | |
| `kiro_spec/qa_yaml.py` | `reader_in_use` | `kiro_spec.qa_yaml.x_reader_in_use` | | |
| `kiro_spec/qa_yaml.py` | `load` | `kiro_spec.qa_yaml.x_load` | | |
| `kiro_spec/yaml_engine.py` | `load` | `kiro_spec.yaml_engine.x_load` | | |
| `kiro_spec/yaml_engine.py` | `_read` | `kiro_spec.yaml_engine.x__read` | | |
| `kiro_spec/yaml_engine.py` | `_reader_name` | `kiro_spec.yaml_engine.x__reader_name` | | |
| `kiro_spec/yaml_engine.py` | `_deeper_than` | `kiro_spec.yaml_engine.x__deeper_than` | | |
| `kiro_spec/yaml_engine.py` | `_new_yaml` | `kiro_spec.yaml_engine.x__new_yaml` | | |
| `kiro_spec/yaml_engine.py` | `_refuse_unicode_line_breaks` | `kiro_spec.yaml_engine.x__refuse_unicode_line_breaks` | | |
| `kiro_spec/yaml_engine.py` | `_refuse_unsafe_tokens` | `kiro_spec.yaml_engine.x__refuse_unsafe_tokens` | | |
| `kiro_spec/yaml_engine.py` | `_located` | `kiro_spec.yaml_engine.x__located` | | |
| `kiro_spec/yaml_engine.py` | `_problem_from` | `kiro_spec.yaml_engine.x__problem_from` | | |
| `kiro_spec/yaml_engine.py` | `_mark_of` | `kiro_spec.yaml_engine.x__mark_of` | | |
| `kiro_spec/yaml_engine.py` | `_walk` | `kiro_spec.yaml_engine.x__walk` | | |
| `kiro_spec/yaml_engine.py` | `_check_loaded` | `kiro_spec.yaml_engine.x__check_loaded` | | |
| `kiro_spec/yaml_packages.py` | `tools_dir` | `kiro_spec.yaml_packages.x_tools_dir` | | |
| `kiro_spec/yaml_packages.py` | `run_to_end` | `kiro_spec.yaml_packages.x_run_to_end` | | |
| `kiro_spec/yaml_packages.py` | `install_lock` | `kiro_spec.yaml_packages.x_install_lock` | | |
| `kiro_spec/yaml_packages.py` | `_waiter` | `kiro_spec.yaml_packages.x__waiter` | | |
| `kiro_spec/yaml_packages.py` | `succeed` | `kiro_spec.yaml_packages.x_succeed` | | |
| `kiro_spec/yaml_packages.py` | `ensure` | `kiro_spec.yaml_packages.x_ensure` | | |
| `kiro_spec/yaml_packages.py` | `_loads` | `kiro_spec.yaml_packages.x__loads` | | |
| `kiro_spec/yaml_packages.py` | `_loads_from` | `kiro_spec.yaml_packages.x__loads_from` | | |
| `kiro_spec/yaml_packages.py` | `_install` | `kiro_spec.yaml_packages.x__install` | | |
