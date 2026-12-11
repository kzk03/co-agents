#!/bin/sh
# 派生データと図を、依存の順にすべて作り直す(pipeline の後)。サーバーのリポジトリ直下で:
#   sh run_all.sh            # すべて
#   sh run_all.sh labels     # ラベルとその直後の集計だけ
# 各スクリプトの出力は data/derived/logs/<名前>.log に残す。
# 前提(pipeline、この順。data/swe-chat と data/repos が要る): pipeline/download.py → tool_calls.py → permission_mode.py → conditions.py(tool_calls_cond.parquet)、
#   clone_repos.py → defs_at_session.py(session_defs.parquet)→ settings_at_session.py(session_settings.parquet)、def_additions.py(def_additions.parquet)。
#   file_attr.py は下の run に入っている。
set -u
run() { n=$(basename "$1" .py); docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python "$@" > "data/derived/logs/$n.log" 2>&1 && echo "ok   $1" || echo "FAIL $1"; }
mkdir -p data/derived/logs
# 1. ラベル(止めた場面・聞いた場面)
run analyses/followthrough/followthrough.py  # ask_2x2.py が読む followthrough.parquet を作る(2026-12-03 に入れ忘れを足した)
run analyses/labels/veto_labels.py
run analyses/labels/split_stop.py
run analyses/ask/ask_2x2.py
run analyses/ask/ask_timing.py
run analyses/ask/thinking_ask.py
run analyses/ask/requested_v2.py
[ "${1:-all}" = labels ] && exit 0
# 2. 規則の抜き出し(定義ファイル)
run analyses/rules/def_rules.py
# 3. 行為ごとの比較と確かめ
run analyses/rq1/rq1.py
run analyses/viz_summary.py
run analyses/labels/split_mix.py
run analyses/labels/requested_mix.py
run analyses/labels/pushback_check.py
run analyses/sensitivity/sens_labels.py
run analyses/sensitivity/sens_split.py
run analyses/sensitivity/skew.py
run analyses/sensitivity/by_model_check.py
# 4. 理由・聞いた場面・計画・中断
run analyses/reasons/reason_types.py
run analyses/ask/ask_content.py
run analyses/ask/prior_prohibition.py
run analyses/ask/question_rejects.py
run analyses/ask/prompt_estimate.py
run analyses/plans/plan_rejects.py
run analyses/plans/plan_decisions.py
run analyses/interrupts/turn_interrupts.py
run analyses/labels/interrupt_labels.py
run analyses/sensitivity/assoc_interrupts.py
run analyses/interrupts/interrupt_target.py
run analyses/interrupts/interrupt_wait.py
# 5. 時間・要因
run analyses/trends/trends.py
run analyses/trends/position.py
run analyses/trends/tenure.py
run analyses/trends/by_model.py
run analyses/context/project_context.py
# 6. 繰り返しと持ち越し
run analyses/repeat/repeat_veto.py
run analyses/repeat/repeat_veto_known.py
run analyses/repeat/repeat_strata.py
run analyses/repeat/repeat_strata_model.py
run analyses/repeat/repeat_kind.py
run analyses/repeat/repeat_gap.py
run analyses/repeat/repeat_content.py
run analyses/repeat/repeat_repo.py
run analyses/repeat/repeat_fine.py
run analyses/repeat/repeat_fine_check.py
run analyses/repeat/cmd_features.py
run analyses/repeat/cmd_features_within.py
run analyses/repeat/ask_after_stop.py
run analyses/repeat/within_session.py
run analyses/repeat/yes_repeat.py
run analyses/repeat/program_profile.py
# 7. 規則の効き目・先取り・手間・コード
run analyses/rules/rule_effect.py
run analyses/rules/rule_effect_did.py
run analyses/rules/rule_effect_v2.py
run analyses/rq3/rq3_rules.py
run analyses/rq2/rq2.py
run analyses/rq3/rq3_interventions.py
run analyses/ask/ask_policy_eval.py
run analyses/cost/stop_cost.py
run analyses/cost/ask_cost.py
run analyses/code/change_diff.py
run analyses/labels/codex_labels.py
# 8. Human.md の試作
run analyses/humanmd/draft_humanmd.py
run analyses/humanmd/draft_humanmd_filtered.py
run analyses/humanmd/draft_humanmd.py
run analyses/humanmd/decision_types.py
run analyses/humanmd/decision_talk.py
run analyses/humanmd/human_lines_within.py
run analyses/humanmd/draft_v2.py
run analyses/humanmd/draft_v3.py
run analyses/humanmd/draft_v4.py
run analyses/humanmd/draft_v5.py
run analyses/humanmd/carryover_items.py
run analyses/humanmd/churn_common.py
run tools/make_humanmd.py --top 3
run analyses/repeat/repeat_interrupts.py
run analyses/repeat/repeat_interrupts_quick.py
run analyses/cost/saved_cost.py
run analyses/ask/announce.py
run analyses/repeat/repeat_interrupts_check.py
run analyses/repeat/ask_after_stop_model.py
run analyses/repeat/write_down.py
run analyses/repeat/write_down_actual.py
run analyses/repeat/write_content.py
run analyses/repeat/repeat_gap_filter.py
run analyses/repeat/signature.py
run analyses/undo/undo.py
run analyses/aidev/pr_outcomes.py
run analyses/aidev/review_reasons.py
run analyses/aidev/review_repeat.py
run analyses/sensitivity/assoc.py
run analyses/rules/has_def.py
run analyses/trends/no_intervention.py
run analyses/reasons/explain.py
run analyses/trends/session_index.py
run analyses/repeat/write_did.py
run analyses/sensitivity/within_user_action.py
run analyses/plans/plan_then_stops.py
run analyses/plans/plan_repeat.py
run analyses/plans/plan_standing.py
run analyses/reasons/preconditions.py
run analyses/reasons/precondition_carry.py
run analyses/reasons/push_target.py
run analyses/reasons/risk_markers.py
run analyses/humanmd/self_commit.py
run analyses/humanmd/self_commit_users.py
run pipeline/file_attr.py
run analyses/humanmd/self_files.py
run analyses/humanmd/self_files_strict.py
run analyses/humanmd/self_commit_check.py
run analyses/humanmd/self_commit_repo.py
run analyses/generalize/person_vs_repo.py  # 約 1 時間
run analyses/carry/coauthor.py
run analyses/carry/concrete_rules.py
run analyses/carry/coauthor_rule_file.py
run analyses/carry/rule_file_compliance.py
run analyses/rules/context_file_contents.py
run analyses/humanmd/md_writes.py
run analyses/humanmd/md_writes_before.py
run analyses/humanmd/md_rule_effect.py
run analyses/humanmd/md_sources_compare.py
run analyses/taxonomy/decision_kinds.py
run analyses/taxonomy/allocation_enforcement.py
run analyses/taxonomy/allocation_recall.py
run analyses/carry/violation_stops.py
run analyses/carry/violation_timing.py
run analyses/rules/checkable_reasons.py
run analyses/carry/ask_rule_file.py
run analyses/carry/ask_rule_file_v2.py
run analyses/ask/ask_recount_v2.py
run analyses/hooks/hook_blocks.py
run analyses/hooks/classifier_followup.py
run analyses/hooks/classifier_retry.py
run analyses/hooks/classifier_vs_human.py
run analyses/settings/screen_infer.py
run analyses/settings/screen_rates.py
run analyses/undo/undo_by_mode.py
run analyses/ask/ask_vs_interrupts.py
run analyses/humanmd/self_push.py
run analyses/humanmd/self_merge.py
run analyses/humanmd/self_commit_from_log.py
run analyses/humanmd/draft_v7.py
run analyses/humanmd/push_when.py
run analyses/humanmd/commit_when.py
run analyses/humanmd/keeper_rules.py
run analyses/humanmd/keeper_sensitivity.py
run analyses/humanmd/item_stability.py
run analyses/humanmd/case_studies.py
run analyses/understanding/comprehension.py
run analyses/understanding/rework_mixed.py
run analyses/understanding/items_first_half.py
run analyses/understanding/review_remarks.py
run analyses/understanding/debt_churn.py
run analyses/understanding/debt_vs_effort.py
run analyses/understanding/attention_after_debt.py
run analyses/humanmd/case_studies_v2.py
run analyses/method/humanmd_method.py
run analyses/method/humanmd_eval.py
run analyses/method/avoidable_stops.py
run analyses/method/silent_cleanup.py
run analyses/method/cross_repo_items.py
run analyses/method/familiarity.py
run analyses/method/boundary_familiarity.py
run analyses/method/action_profile.py
run analyses/method/gate_relocation.py
run analyses/method/handover.py
run analyses/method/items_recency.py
run analyses/method/merge_rule_written.py
run analyses/taxonomy/rule_units.py  # JJJ4。decision_kinds.py・allocation_recall.py・self_merge.py・merge_rule_written.py の後
run analyses/method/cases_v4.py
run analyses/method/merge_request.py
run analyses/method/push_request.py
run analyses/method/push_procedure.py
# 2026-12-04 査読への対応・人のやり方と後の結果(この順。merge_by_github.py・merge_ci.py は外部 API を使うので入れない。集計だけは NO_FETCH=1 で手で流す)
run analyses/method/familiarity_confounds.py
run analyses/method/habit_vs_judgment.py
run analyses/method/review_checks_a.py
run analyses/method/review_checks_b.py
run analyses/method/strong_baselines.py
run analyses/method/calendar_split.py
run analyses/method/persistence_baseline.py
run analyses/validation/push_capability.py  # HHH4。self_merge.py・familiarity.py・persistence_baseline.py の後
run analyses/merge/pr_merge_time.py  # SSS4。self_merge.py・merge_ci.py(NO_FETCH=1 で出した merge_ci_prs.csv)の後
# YYY4。GitHub API(トークン)。run_all では既定で NO_FETCH=1(data/raw/github_pr/ のキャッシュだけ、ネットワークに出ない)。取りに行くなら NO_FETCH=0 sh run_all.sh
docker compose run --rm -T -e NO_FETCH="${NO_FETCH:-1}" app python analyses/merge/fetch_pr_timeline.py > data/derived/logs/fetch_pr_timeline.log 2>&1 && echo "ok   analyses/merge/fetch_pr_timeline.py" || echo "FAIL analyses/merge/fetch_pr_timeline.py"
run analyses/merge/pr_survival.py  # YYY4。fetch_pr_timeline.py・pr_merge_time.py の後
run analyses/method/command_timed.py  # QQQ4。humanmd_method.py・self_push.py の前提(load())
run analyses/method/shared_push.py  # ZZZ4。humanmd_method.py・self_push.py の前提(load()、self_push.py を runpy・出力は書き換えない)
run analyses/outcome/practice_vs_debt.py
run analyses/outcome/runaway_outcomes.py
run analyses/outcome/screen_commit_debt.py
run analyses/outcome/testfail_outcomes.py
run analyses/outcome/merge_reverse.py
run analyses/outcome/outcome_power.py
run analyses/outcome/required_n.py
run analyses/validation/artifact_checks.py
run analyses/validation/relabel_agreement.py
run analyses/method/humanmd_eval_v2.py
run analyses/method/case_items_v3.py
run analyses/humanmd/self_commit_agents.py
run analyses/humanmd/keeper_profile.py
run analyses/settings/mode_after_stop.py
run analyses/settings/mode_switch_in_session.py
run analyses/humanmd/draft_v6.py
run analyses/validation/screen_denominator.py
run analyses/method/familiarity_permutation.py
run analyses/outcome/file_rework.py
run analyses/outcome/file_rework_compare.py
run analyses/outcome/file_rework_validity.py
run analyses/codequality/code_bloat.py  # XXX4。file_rework.py の後(file_rework_items.parquet を読み、前半を exec)。約 7 分
run analyses/files/git_history.py  # RRR4。data/repos の git の履歴(約 8 分)
run analyses/files/file_importance.py  # RRR4。tool_calls_cond と git_history の後
run analyses/files/link_behavior.py  # RRR4。file_importance・screen_infer・veto_labels・turn_interrupts・file_attr・file_rework.py の後
run analyses/outcome/within_session_outcomes.py
run analyses/outcome/within_session_by_kind.py
run analyses/outcome/within_session_posctrl.py
run analyses/hazard/oversight_hazard.py  # WWW4。within_session_outcomes.py の源を exec(出力の csv は読まない)。約 30 分
run analyses/hazard/hazard_files.py  # BBB5。oversight_hazard.py の源を exec + file_importance.py の後(file_importance_calls.parquet)
run analyses/outcome/stop_kind_overlap.py  # KKK4。within_session_outcomes.py・within_session_by_kind.py の後(その出力の csv を読む)
run analyses/outcome/restop.py  # LLL4。stop_kind_overlap.py・within_session_by_kind.py の源を exec(出力の csv は読まない)
run analyses/outcome/nextsession_posctrl.py
run analyses/outcome/practice_within_session.py  # outcome_power.py・required_n.py・ask_2x2.py の後
run analyses/outcome/strict_request_v2.py  # FFF4。outcome_power.py・practice_within_session.py の後(lib/strict_request.py)
run analyses/generalize/other_agents.py
run analyses/settings/screen_habituation.py
run analyses/causal/auto_switch.py  # VVV4。screen_infer.py・turn_interrupts.py・ask_2x2.py・self_merge.py の後
run analyses/causal/model_switch.py  # UUU4b。within_session_outcomes.py の前半を exec。veto_labels・turn_interrupts・ask_2x2(ask_units)・screen_infer.py の後
run analyses/validation/push_merge_bang_check.py  # TTT4。self_push.py・self_merge.py を runpy(出力は書き換えない)
run analyses/deterrence/within_session_deterrence.py  # DDD5。requested_v2.py・turn_interrupts.py の後
run analyses/parallel/parallel_oversight.py  # CCC5。tool_calls_cond・ask_units・turn_interrupts の後。約 35 分
run analyses/parallel/parallel_consequences.py  # CCC5b。parallel_oversight.py(parallel_calls.parquet)・file_rework.py の後。約 25 分
run analyses/parallel/parallel_fanout.py  # CCC5 の確かめ。parallel_oversight.py の後。約 2 分
run analyses/parallel/parallel_audit.py  # CCC5 の読んだ例。parallel_oversight.py の後
run analyses/parallel/parallel_mechanisms.py  # CCC6。parallel_oversight.py・turn_interrupts.py の後。約 3 分
run analyses/parallel/parallel_gap.py  # CCC7。parallel_oversight.py・turn_interrupts.py の後。約 5 分
run analyses/parallel/parallel_whodoes.py  # CCC8。parallel_oversight.py・self_commit.py の後。約 1 分
# 9. 図
run analyses/viz/fig_freq_meaning.py
run analyses/viz/fig_repeat.py
run analyses/viz/slide_figures.py  # paper_figures.py が読む data/derived/slide_figures/*.json
run analyses/viz/paper_figures.py  # 論文の図 thesis/fig/*.pdf
run analyses/parallel/parallel_figures.py  # CCC5 の図 docs/figs/paper/fig_parallel_*.png
