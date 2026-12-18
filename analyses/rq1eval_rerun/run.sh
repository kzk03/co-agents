#!/bin/sh
# E1・E2: プロンプトを契約アカウントの claude -p に渡し、次のコマンドを出させる(ツールなし・実行しない)。
# API キーの従量課金はしない(ANTHROPIC_API_KEY が設定されていたら止まる)。出力が既にあるものは飛ばすので、途中で切れても続きから流せる。
# 再現: sh analyses/rq1eval_rerun/run.sh [モデル(既定 sonnet)] [回の札(既定 なし。2 回目は 2 → outputs_sonnet2)]
set -u
[ -n "${ANTHROPIC_API_KEY:-}" ] && { echo "ANTHROPIC_API_KEY が設定されている。契約アカウントで流すこと"; exit 1; }
ROOT=$(pwd)
MODEL=${1:-sonnet}
P=$ROOT/data/derived/rq1eval_rerun/prompts
O=$ROOT/data/derived/rq1eval_rerun/outputs_$MODEL${2:-}
SYS=$ROOT/analyses/rq1eval_rerun/system_prompt.txt
CWD=$(mktemp -d)   # プロジェクトの CLAUDE.md・メモリを読ませないため、空のディレクトリで動かす
mkdir -p "$O"
for f in "$P"/*.txt; do
  n=$(basename "$f" .txt)
  [ -s "$O/$n.json" ] && continue
  s=$(date +%s)
  (cd "$CWD" && claude -p --model "$MODEL" --tools "" --system-prompt "$(cat "$SYS")" --output-format json < "$f" > "$O/$n.json.tmp" 2> "$O/$n.err") \
    && mv "$O/$n.json.tmp" "$O/$n.json"
  echo "$n $(( $(date +%s) - s ))s" >> "$O/_times.log"
done
echo done
