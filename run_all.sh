#!/bin/sh
# 派生データと図を、依存の順にすべて作り直す(pipeline の後)。サーバーのリポジトリ直下で:
#   sh run_all.sh            # すべて
#   sh run_all.sh labels     # ラベルとその直後の集計だけ
# 各スクリプトの出力は data/derived/logs/<名前>.log に残す。
set -u
run() { n=$(basename "$1" .py); docker compose run --rm -T -e MPLCONFIGDIR=/tmp/mpl app python "$@" > "data/derived/logs/$n.log" 2>&1 && echo "ok   $1" || echo "FAIL $1"; }
mkdir -p data/derived/logs
# 1. ラベル(止めた場面・聞いた場面)
run analyses/labels/veto_labels.py
run analyses/labels/split_stop.py
run analyses/ask/ask_2x2.py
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
run analyses/carry/coauthor.py
run analyses/carry/concrete_rules.py
run analyses/carry/coauthor_rule_file.py
run analyses/carry/rule_file_compliance.py
run analyses/carry/violation_stops.py
run analyses/carry/violation_timing.py
run analyses/rules/checkable_reasons.py
run analyses/carry/ask_rule_file.py
run analyses/hooks/hook_blocks.py
run analyses/hooks/classifier_followup.py
run analyses/hooks/classifier_retry.py
run analyses/hooks/classifier_vs_human.py
run analyses/undo/undo_by_mode.py
run analyses/ask/ask_vs_interrupts.py
run analyses/humanmd/self_push.py
run analyses/humanmd/draft_v7.py
run analyses/humanmd/push_when.py
run analyses/humanmd/commit_when.py
run analyses/humanmd/keeper_rules.py
run analyses/humanmd/keeper_sensitivity.py
run analyses/humanmd/item_stability.py
run analyses/humanmd/self_commit_agents.py
run analyses/humanmd/keeper_profile.py
run analyses/settings/mode_after_stop.py
run analyses/settings/mode_switch_in_session.py
run analyses/humanmd/draft_v6.py
# 9. 図
run analyses/viz/fig_freq_meaning.py
run analyses/viz/fig_repeat.py
