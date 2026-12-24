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

## 一覧(137 個)

ファイルは、`plugins/kiro/backend/` からの相対の場所である。

| ファイル | 関数 | mutmut に渡す名前 |
|---|---|---|
| `kiro_spec/baseline.py` | `_spec_dir` | `kiro_spec.baseline.x__spec_dir` |
| `kiro_spec/baseline.py` | `load_spec_json` | `kiro_spec.baseline.x_load_spec_json` |
| `kiro_spec/behavior_check.py` | `Spec.path` | `kiro_spec.behavior_check.xǁSpecǁpath` |
| `kiro_spec/behavior_check.py` | `git` | `kiro_spec.behavior_check.x_git` |
| `kiro_spec/behavior_check.py` | `Runner.__init__` | `kiro_spec.behavior_check.xǁRunnerǁ__init__` |
| `kiro_spec/behavior_check.py` | `Runner.left` | `kiro_spec.behavior_check.xǁRunnerǁleft` |
| `kiro_spec/behavior_check.py` | `Runner.tick` | `kiro_spec.behavior_check.xǁRunnerǁtick` |
| `kiro_spec/behavior_check.py` | `Runner.__call__` | `kiro_spec.behavior_check.xǁRunnerǁ__call__` |
| `kiro_spec/behavior_check.py` | `open_repo` | `kiro_spec.behavior_check.x_open_repo` |
| `kiro_spec/behavior_check.py` | `_as_data` | `kiro_spec.behavior_check.x__as_data` |
| `kiro_spec/behavior_check.py` | `Past.__init__` | `kiro_spec.behavior_check.xǁPastǁ__init__` |
| `kiro_spec/behavior_check.py` | `Past._data` | `kiro_spec.behavior_check.xǁPastǁ_data` |
| `kiro_spec/behavior_check.py` | `Past._versions` | `kiro_spec.behavior_check.xǁPastǁ_versions` |
| `kiro_spec/behavior_check.py` | `Past.problems` | `kiro_spec.behavior_check.xǁPastǁproblems` |
| `kiro_spec/behavior_check.py` | `open_history` | `kiro_spec.behavior_check.x_open_history` |
| `kiro_spec/behavior_check.py` | `_run_tests` | `kiro_spec.behavior_check.x__run_tests` |
| `kiro_spec/behavior_check.py` | `time_limit` | `kiro_spec.behavior_check.x_time_limit` |
| `kiro_spec/behavior_check.py` | `examine` | `kiro_spec.behavior_check.x_examine` |
| `kiro_spec/behavior_check.py` | `_examine` | `kiro_spec.behavior_check.x__examine` |
| `kiro_spec/behavior_check.py` | `_drop_record` | `kiro_spec.behavior_check.x__drop_record` |
| `kiro_spec/behavior_check.py` | `_open_past` | `kiro_spec.behavior_check.x__open_past` |
| `kiro_spec/behavior_check.py` | `command` | `kiro_spec.behavior_check.x_command` |
| `kiro_spec/behavior_check.py` | `_printable` | `kiro_spec.behavior_check.x__printable` |
| `kiro_spec/behavior_check.py` | `main` | `kiro_spec.behavior_check.x_main` |
| `kiro_spec/behavior_diff.py` | `Version.exists` | `kiro_spec.behavior_diff.xǁVersionǁexists` |
| `kiro_spec/behavior_diff.py` | `decode` | `kiro_spec.behavior_diff.x_decode` |
| `kiro_spec/behavior_diff.py` | `_versions` | `kiro_spec.behavior_diff.x__versions` |
| `kiro_spec/behavior_diff.py` | `Repo.__init__` | `kiro_spec.behavior_diff.xǁRepoǁ__init__` |
| `kiro_spec/behavior_diff.py` | `Repo.local` | `kiro_spec.behavior_diff.xǁRepoǁlocal` |
| `kiro_spec/behavior_diff.py` | `Repo.changes` | `kiro_spec.behavior_diff.xǁRepoǁchanges` |
| `kiro_spec/behavior_diff.py` | `Repo.resolve` | `kiro_spec.behavior_diff.xǁRepoǁresolve` |
| `kiro_spec/behavior_diff.py` | `Repo.uncommitted` | `kiro_spec.behavior_diff.xǁRepoǁuncommitted` |
| `kiro_spec/behavior_diff.py` | `Repo.tree` | `kiro_spec.behavior_diff.xǁRepoǁtree` |
| `kiro_spec/behavior_diff.py` | `Repo.tree_at` | `kiro_spec.behavior_diff.xǁRepoǁtree_at` |
| `kiro_spec/behavior_diff.py` | `Repo._versions` | `kiro_spec.behavior_diff.xǁRepoǁ_versions` |
| `kiro_spec/behavior_diff.py` | `Repo.load` | `kiro_spec.behavior_diff.xǁRepoǁload` |
| `kiro_spec/behavior_diff.py` | `Repo.text` | `kiro_spec.behavior_diff.xǁRepoǁtext` |
| `kiro_spec/behavior_diff.py` | `Repo.read` | `kiro_spec.behavior_diff.xǁRepoǁread` |
| `kiro_spec/behavior_diff.py` | `Repo.commits` | `kiro_spec.behavior_diff.xǁRepoǁcommits` |
| `kiro_spec/behavior_diff.py` | `Repo.diff` | `kiro_spec.behavior_diff.xǁRepoǁdiff` |
| `kiro_spec/behavior_diff.py` | `Repo._read_patch` | `kiro_spec.behavior_diff.xǁRepoǁ_read_patch` |
| `kiro_spec/behavior_diff.py` | `_path_in` | `kiro_spec.behavior_diff.x__path_in` |
| `kiro_spec/behavior_diff.py` | `_take` | `kiro_spec.behavior_diff.x__take` |
| `kiro_spec/behavior_diff.py` | `History.__init__` | `kiro_spec.behavior_diff.xǁHistoryǁ__init__` |
| `kiro_spec/behavior_diff.py` | `History.ancestors` | `kiro_spec.behavior_diff.xǁHistoryǁancestors` |
| `kiro_spec/behavior_diff.py` | `History.origins` | `kiro_spec.behavior_diff.xǁHistoryǁorigins` |
| `kiro_spec/behavior_diff.py` | `History.ours` | `kiro_spec.behavior_diff.xǁHistoryǁours` |
| `kiro_spec/behavior_diff.py` | `History._on_branch` | `kiro_spec.behavior_diff.xǁHistoryǁ_on_branch` |
| `kiro_spec/behavior_diff.py` | `History.touched` | `kiro_spec.behavior_diff.xǁHistoryǁtouched` |
| `kiro_spec/behavior_diff.py` | `History.rounds` | `kiro_spec.behavior_diff.xǁHistoryǁrounds` |
| `kiro_spec/behavior_diff.py` | `Origin.__init__` | `kiro_spec.behavior_diff.xǁOriginǁ__init__` |
| `kiro_spec/behavior_diff.py` | `Origin.lines` | `kiro_spec.behavior_diff.xǁOriginǁlines` |
| `kiro_spec/behavior_diff.py` | `Origin.written_by_us` | `kiro_spec.behavior_diff.xǁOriginǁwritten_by_us` |
| `kiro_spec/behavior_diff.py` | `counted` | `kiro_spec.behavior_diff.x_counted` |
| `kiro_spec/behavior_diff.py` | `is_test` | `kiro_spec.behavior_diff.x_is_test` |
| `kiro_spec/behavior_doc.py` | `_lines_as_git` | `kiro_spec.behavior_doc.x__lines_as_git` |
| `kiro_spec/behavior_doc.py` | `_python_tests` | `kiro_spec.behavior_doc.x__python_tests` |
| `kiro_spec/behavior_doc.py` | `readable_tests` | `kiro_spec.behavior_doc.x_readable_tests` |
| `kiro_spec/behavior_doc.py` | `tests_in` | `kiro_spec.behavior_doc.x_tests_in` |
| `kiro_spec/behavior_tests.py` | `run` | `kiro_spec.behavior_tests.x_run` |
| `kiro_spec/behavior_tests.py` | `_need` | `kiro_spec.behavior_tests.x__need` |
| `kiro_spec/behavior_tests.py` | `_is_texts` | `kiro_spec.behavior_tests.x__is_texts` |
| `kiro_spec/behavior_tests.py` | `_text` | `kiro_spec.behavior_tests.x__text` |
| `kiro_spec/behavior_tests.py` | `_texts` | `kiro_spec.behavior_tests.x__texts` |
| `kiro_spec/behavior_tests.py` | `_entries` | `kiro_spec.behavior_tests.x__entries` |
| `kiro_spec/behavior_tests.py` | `_target` | `kiro_spec.behavior_tests.x__target` |
| `kiro_spec/behavior_tests.py` | `_settings` | `kiro_spec.behavior_tests.x__settings` |
| `kiro_spec/behavior_tests.py` | `read_settings` | `kiro_spec.behavior_tests.x_read_settings` |
| `kiro_spec/behavior_tests.py` | `_pattern` | `kiro_spec.behavior_tests.x__pattern` |
| `kiro_spec/behavior_tests.py` | `matches` | `kiro_spec.behavior_tests.x_matches` |
| `kiro_spec/behavior_tests.py` | `pair_tests` | `kiro_spec.behavior_tests.x_pair_tests` |
| `kiro_spec/behavior_tests.py` | `Old.changed` | `kiro_spec.behavior_tests.xǁOldǁchanged` |
| `kiro_spec/behavior_tests.py` | `_span` | `kiro_spec.behavior_tests.x__span` |
| `kiro_spec/behavior_tests.py` | `_body` | `kiro_spec.behavior_tests.x__body` |
| `kiro_spec/behavior_tests.py` | `rewritten` | `kiro_spec.behavior_tests.x_rewritten` |
| `kiro_spec/behavior_tests.py` | `source_value` | `kiro_spec.behavior_tests.x_source_value` |
| `kiro_spec/behavior_tests.py` | `Copy.reset` | `kiro_spec.behavior_tests.xǁCopyǁreset` |
| `kiro_spec/behavior_tests.py` | `Copy.bring` | `kiro_spec.behavior_tests.xǁCopyǁbring` |
| `kiro_spec/behavior_tests.py` | `Copy.drop` | `kiro_spec.behavior_tests.xǁCopyǁdrop` |
| `kiro_spec/behavior_tests.py` | `Bench.__init__` | `kiro_spec.behavior_tests.xǁBenchǁ__init__` |
| `kiro_spec/behavior_tests.py` | `Bench.copy` | `kiro_spec.behavior_tests.xǁBenchǁcopy` |
| `kiro_spec/behavior_tests.py` | `Bench._launch` | `kiro_spec.behavior_tests.xǁBenchǁ_launch` |
| `kiro_spec/behavior_tests.py` | `Bench.setup` | `kiro_spec.behavior_tests.xǁBenchǁsetup` |
| `kiro_spec/behavior_tests.py` | `Bench.attempt` | `kiro_spec.behavior_tests.xǁBenchǁattempt` |
| `kiro_spec/behavior_tests.py` | `Examination.__init__` | `kiro_spec.behavior_tests.xǁExaminationǁ__init__` |
| `kiro_spec/behavior_tests.py` | `Examination._left` | `kiro_spec.behavior_tests.xǁExaminationǁ_left` |
| `kiro_spec/behavior_tests.py` | `Examination._attempt` | `kiro_spec.behavior_tests.xǁExaminationǁ_attempt` |
| `kiro_spec/behavior_tests.py` | `Examination._bring_helpers` | `kiro_spec.behavior_tests.xǁExaminationǁ_bring_helpers` |
| `kiro_spec/behavior_tests.py` | `Examination._try` | `kiro_spec.behavior_tests.xǁExaminationǁ_try` |
| `kiro_spec/behavior_tests.py` | `Examination.run` | `kiro_spec.behavior_tests.xǁExaminationǁrun` |
| `kiro_spec/behavior_tests.py` | `sort_out` | `kiro_spec.behavior_tests.x_sort_out` |
| `kiro_spec/behavior_tests.py` | `_run_group` | `kiro_spec.behavior_tests.x__run_group` |
| `kiro_spec/behavior_tests.py` | `run_old_tests` | `kiro_spec.behavior_tests.x_run_old_tests` |
| `kiro_spec/files.py` | `_kind_of` | `kiro_spec.files.x__kind_of` |
| `kiro_spec/files.py` | `_kind_of_entry` | `kiro_spec.files.x__kind_of_entry` |
| `kiro_spec/files.py` | `OsFiles.__init__` | `kiro_spec.files.xǁOsFilesǁ__init__` |
| `kiro_spec/files.py` | `OsFiles.read_bytes` | `kiro_spec.files.xǁOsFilesǁread_bytes` |
| `kiro_spec/files.py` | `OsFiles.stat` | `kiro_spec.files.xǁOsFilesǁstat` |
| `kiro_spec/files.py` | `OsFiles.write_atomic` | `kiro_spec.files.xǁOsFilesǁwrite_atomic` |
| `kiro_spec/files.py` | `OsFiles.scan_dir` | `kiro_spec.files.xǁOsFilesǁscan_dir` |
| `kiro_spec/files.py` | `OsFiles.make_dir` | `kiro_spec.files.xǁOsFilesǁmake_dir` |
| `kiro_spec/files.py` | `OsFiles.cwd` | `kiro_spec.files.xǁOsFilesǁcwd` |
| `kiro_spec/files.py` | `OsFiles.remove` | `kiro_spec.files.xǁOsFilesǁremove` |
| `kiro_spec/files.py` | `OsFiles.remove_tree` | `kiro_spec.files.xǁOsFilesǁremove_tree` |
| `kiro_spec/files.py` | `OsFiles.make_temp_dir` | `kiro_spec.files.xǁOsFilesǁmake_temp_dir` |
| `kiro_spec/files.py` | `_absolute` | `kiro_spec.files.x__absolute` |
| `kiro_spec/files.py` | `read_bytes` | `kiro_spec.files.x_read_bytes` |
| `kiro_spec/files.py` | `read_text` | `kiro_spec.files.x_read_text` |
| `kiro_spec/files.py` | `stat` | `kiro_spec.files.x_stat` |
| `kiro_spec/files.py` | `write_atomic` | `kiro_spec.files.x_write_atomic` |
| `kiro_spec/files.py` | `make_dir` | `kiro_spec.files.x_make_dir` |
| `kiro_spec/files.py` | `cwd` | `kiro_spec.files.x_cwd` |
| `kiro_spec/files.py` | `remove` | `kiro_spec.files.x_remove` |
| `kiro_spec/files.py` | `remove_tree` | `kiro_spec.files.x_remove_tree` |
| `kiro_spec/files.py` | `make_temp_dir` | `kiro_spec.files.x_make_temp_dir` |
| `kiro_spec/files.py` | `_stat_or_none` | `kiro_spec.files.x__stat_or_none` |
| `kiro_spec/files.py` | `is_file` | `kiro_spec.files.x_is_file` |
| `kiro_spec/files.py` | `is_dir` | `kiro_spec.files.x_is_dir` |
| `kiro_spec/files.py` | `walk` | `kiro_spec.files.x_walk` |
| `kiro_spec/qa_yaml.py` | `_engine` | `kiro_spec.qa_yaml.x__engine` |
| `kiro_spec/qa_yaml.py` | `load` | `kiro_spec.qa_yaml.x_load` |
| `kiro_spec/quality/adapters/base.py` | `Launch.cwd` | `kiro_spec.quality.adapters.base.xǁLaunchǁcwd` |
| `kiro_spec/quality/adapters/base.py` | `spawn_tool` | `kiro_spec.quality.adapters.base.x_spawn_tool` |
| `kiro_spec/screen_routes.py` | `ScreenRoutes.__init__` | `kiro_spec.screen_routes.xǁScreenRoutesǁ__init__` |
| `kiro_spec/screen_routes.py` | `build_router` | `kiro_spec.screen_routes.x_build_router` |
| `kiro_spec/screens.py` | `ScreenService.__init__` | `kiro_spec.screens.xǁScreenServiceǁ__init__` |
| `kiro_spec/yaml_engine.py` | `load` | `kiro_spec.yaml_engine.x_load` |
| `kiro_spec/yaml_engine.py` | `_read` | `kiro_spec.yaml_engine.x__read` |
| `kiro_spec/yaml_engine.py` | `_reader_name` | `kiro_spec.yaml_engine.x__reader_name` |
| `kiro_spec/yaml_engine.py` | `_deeper_than` | `kiro_spec.yaml_engine.x__deeper_than` |
| `kiro_spec/yaml_engine.py` | `_new_yaml` | `kiro_spec.yaml_engine.x__new_yaml` |
| `kiro_spec/yaml_engine.py` | `_refuse_unicode_line_breaks` | `kiro_spec.yaml_engine.x__refuse_unicode_line_breaks` |
| `kiro_spec/yaml_engine.py` | `_refuse_unsafe_tokens` | `kiro_spec.yaml_engine.x__refuse_unsafe_tokens` |
| `kiro_spec/yaml_engine.py` | `_walk` | `kiro_spec.yaml_engine.x__walk` |
| `kiro_spec/yaml_engine.py` | `_check_loaded` | `kiro_spec.yaml_engine.x__check_loaded` |
| `kiro_spec/yaml_packages.py` | `ensure` | `kiro_spec.yaml_packages.x_ensure` |
| `kiro_spec/yaml_packages.py` | `_loads` | `kiro_spec.yaml_packages.x__loads` |
