#!/bin/sh
# (1) 時間で分けた評価の claude -p(契約アカウント・sonnet・ツールなし・空のディレクトリ)。出力が既にあるものは飛ばす。
# 再現: sh analyses/rq1eval_temporal/run.sh writer   (書き手:writer_prompts → writer_outputs)
#       sh analyses/rq1eval_temporal/run.sh judge    (判定役:judge_prompts → judge_outputs)
set -u
[ -n "${ANTHROPIC_API_KEY:-}" ] && { echo "ANTHROPIC_API_KEY が設定されている。契約アカウントで流すこと"; exit 1; }
ROOT=$(pwd)
MODE=${1:-writer}
P=$ROOT/data/derived/rq1eval_temporal/${MODE}_prompts
O=$ROOT/data/derived/rq1eval_temporal/${MODE}_outputs
if [ "$MODE" = writer ]; then SYS="You write concise, accurate notes for a project's CLAUDE.md file."
else SYS="You predict how a software developer will respond to an AI coding agent's proposed shell command."; fi
CWD=$(mktemp -d)
mkdir -p "$O"
for f in "$P"/*.txt; do
  n=$(basename "$f" .txt)
  [ -s "$O/$n.json" ] && continue
  rm -f "$O/$n.json.tmp"
  (cd "$CWD" && claude -p --model sonnet --tools "" --system-prompt "$SYS" --output-format json < "$f" > "$O/$n.json.tmp" 2> "$O/$n.err") \
    && mv "$O/$n.json.tmp" "$O/$n.json"
done
echo done
