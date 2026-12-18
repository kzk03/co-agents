#!/bin/sh
# (2) の書き手:writer_prompts/<pid>.txt を契約アカウントの claude -p(sonnet・ツールなし・空のディレクトリ)に渡し、メモを書かせる。
# API キーの従量課金はしない。出力が既にあるものは飛ばす。
# 再現: sh analyses/rq1eval_verbal/run_writer.sh
set -u
[ -n "${ANTHROPIC_API_KEY:-}" ] && { echo "ANTHROPIC_API_KEY が設定されている。契約アカウントで流すこと"; exit 1; }
ROOT=$(pwd)
P=$ROOT/data/derived/rq1eval_verbal/writer_prompts
O=$ROOT/data/derived/rq1eval_verbal/writer_outputs
CWD=$(mktemp -d)
mkdir -p "$O"
for f in "$P"/*.txt; do
  n=$(basename "$f" .txt)
  [ -s "$O/$n.json" ] && continue
  (cd "$CWD" && claude -p --model sonnet --tools "" --system-prompt "You write concise, accurate notes for a project's CLAUDE.md file." --output-format json < "$f" > "$O/$n.json.tmp" 2> "$O/$n.err") \
    && mv "$O/$n.json.tmp" "$O/$n.json"
done
echo done
