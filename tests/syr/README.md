# Tests of the `syr` tools

The tests of level L1 of the evaluation specification (`soc-fpga-engineering/agent/syr/evaluation.md` §3): one or more tests per test case, named `test_tc_<NN>_…`. Every fixture is made up and written by the tests (`conftest.py`): a small HTML source, two issues files, a product tree, guide lists, three PDFs with outlines and their derived Markdown copies. No test starts a process or calls a model: the calls run on the fake and replay backends, and the cli backend runs on a stub process runner (TC-29).

Run:

```sh
cd tools/syr && uv run pytest ../../tests/syr -q
```

`test_meta.py` fails when an L1 case (TC-1 to TC-65, TC-70, TC-72 to TC-75) has no test. TC-0 is not a case of the evaluation: it checks that the base graph of the check tests passes every check.

## Test cases and their tests

| Case | Tests |
|---|---|
| TC-0 | `test_checks.py::test_tc_00_base_graph_passes` |
| TC-1 | `test_checks.py::test_tc_01_graph_schema` |
| TC-2 | `test_checks.py::test_tc_02_apply_and_verification_on_parameter_and_decision` |
| TC-3 | `test_checks.py::test_tc_03_graph_vocabulary` |
| TC-4 | `test_checks.py::test_tc_04_graph_link_kind` |
| TC-5 | `test_checks.py::test_tc_05_graph_direction` |
| TC-6 | `test_checks.py::test_tc_06_graph_dangling` |
| TC-7 | `test_checks.py::test_tc_07_graph_cycle` |
| TC-8 | `test_checks.py::test_tc_08_graph_quote`, `test_checks.py::test_tc_08_graph_quote_new_source_version` |
| TC-9 | `test_checks.py::test_tc_09_graph_coverage` |
| TC-10 | `test_checks.py::test_tc_10_graph_tree_ref` |
| TC-11 | `test_checks.py::test_tc_11_graph_information` |
| TC-12 | `test_checks.py::test_tc_12_held_by_open_issue` |
| TC-13 | `test_checks.py::test_tc_13_tree_schema_and_id` |
| TC-14 | `test_checks.py::test_tc_14_tree_soi_and_parent` |
| TC-15 | `test_checks.py::test_tc_15_tree_ends` |
| TC-16 | `test_checks.py::test_tc_16_tree_owner` |
| TC-17 | `test_checks.py::test_tc_17_tree_document` |
| TC-18 | `test_checks.py::test_tc_18_tree_source` |
| TC-19 | `test_checks.py::test_tc_19_tree_lists` |
| TC-20 | `test_checks.py::test_tc_20_areas_mapped_and_used` |
| TC-21 | `test_checks.py::test_tc_21_areas_basis_and_name` |
| TC-22 | `test_checks.py::test_tc_22_call_triage` |
| TC-23 | `test_checks.py::test_tc_23_call_candidates` |
| TC-24 | `test_checks.py::test_tc_24_call_comparison`, `test_checks.py::test_tc_24_new_only_forms` |
| TC-25 | `test_chapter.py::test_tc_25_full_run_twice_byte_identical` |
| TC-26 | `test_chapter.py::test_tc_26_identifiers` |
| TC-27 | `test_chapter.py::test_tc_27_configuration_refused` |
| TC-28 | `test_chapter.py::test_tc_28_migrate_status` |
| TC-29 | `test_adapter.py::test_tc_29_cli_flags_and_message` |
| TC-30 | `test_adapter.py::test_tc_30_log_entry` |
| TC-31 | `test_adapter.py::test_tc_31_run_bound_refuses_next_call`, `test_adapter.py::test_tc_31_border_bound_over_builds` |
| TC-32 | `test_adapter.py::test_tc_32_call_bound_and_run_bound` |
| TC-33 | `test_adapter.py::test_tc_33_failed_call_issued_once_more` |
| TC-34 | `test_adapter.py::test_tc_34_cut_reply_not_issued_again` |
| TC-35 | `test_adapter.py::test_tc_35_replay` |
| TC-36 | `test_adapter.py::test_tc_36_exit_statuses` |
| TC-37 | `test_chapter.py::test_tc_37_stage_order_and_inputs` |
| TC-38 | `test_chapter.py::test_tc_38_corrective_call_of_items` |
| TC-39 | `test_chapter.py::test_tc_39_corrective_never_changes_kind_or_type` |
| TC-40 | `test_chapter.py::test_tc_40_failures_left_become_issues` |
| TC-41 | `test_chapter.py::test_tc_41_stub_issue` |
| TC-42 | `test_chapter.py::test_tc_42_issue_numbers` |
| TC-43 | `test_chapter.py::test_tc_43_assembly` |
| TC-44 | `test_chapter.py::test_tc_44_without_item` |
| TC-45 | `test_chapter.py::test_tc_45_area_of_the_section` |
| TC-46 | `test_chapter.py::test_tc_46_resume` |
| TC-47 | `test_adapter.py::test_tc_47_stop_and_summary_written`, `test_adapter.py::test_tc_47_summary_ignores_project_graph` |
| TC-48 | `test_chapter.py::test_tc_48_dry_run` |
| TC-49 | `test_views.py::test_tc_49_views` |
| TC-50 | `test_views.py::test_tc_50_review_page` |
| TC-51 | `test_views.py::test_tc_51_doubts_ranked` |
| TC-52 | `test_views.py::test_tc_52_sampled_section` |
| TC-53 | `test_views.py::test_tc_53_questions` |
| TC-54 | `test_answers.py::test_tc_54_refused_answers` |
| TC-55 | `test_answers.py::test_tc_55_rejection` |
| TC-56 | `test_answers.py::test_tc_56_ruling_amendment` |
| TC-57 | `test_answers.py::test_tc_57_approved_and_baselined` |
| TC-58 | `test_answers.py::test_tc_58_q0` |
| TC-59 | `test_answers.py::test_tc_59_rulings_and_issue_rows` |
| TC-60 | `test_answers.py::test_tc_60_supersede` |
| TC-61 | `test_border.py::test_tc_61_selection_and_outline` |
| TC-62 | `test_border.py::test_tc_62_pin_mismatch` |
| TC-63 | `test_border.py::test_tc_63_build` |
| TC-64 | `test_border.py::test_tc_64_same_prompts` |
| TC-65 | `test_border.py::test_tc_65_compare_and_diff` |
| TC-70 | `test_chapter.py::test_tc_70_unclosed_element_refused` |
| TC-72 | `test_answers.py::test_tc_72_amend_and_issue_options` |
| TC-73 | `test_answers.py::test_tc_73_order` |
| TC-74 | `test_answers.py::test_tc_74_ruling_adds_items_to_approved` |
| TC-75 | `test_answers.py::test_tc_75_answers_file_applied_once`, `test_answers.py::test_tc_75_stopped_run_resumed`, `test_answers.py::test_tc_75_changed_answer_after_stop`, `test_answers.py::test_tc_75_stop_on_corrective_restores` |

TC-47 (`stop.md` and `summary.md` at each stop) is also asserted in the tests of TC-31 to TC-34.

## Where a test departs from the words of a case

- TC-51: the case seeds a parameter doubt with 0 dependent items. A parameter becomes a doubt of SYRA.R36 only when a decision uses it, so it has at least one dependent item; the test seeds it with 1 (a tie with the corrective change, broken by the method's order). Reported as a finding of increment I2.
- TC-56: the checks of §3.3 are shown to run on the amendment by a first reply that fails a check and the corrective call `amendment-Q3-fix` it causes (SYRA.R21).
