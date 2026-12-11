#!/bin/sh
# HTML を PDF にする(サーバーで。Mac の Chrome が無くても作れる)。2026-12-08 に足した。
# 初回だけイメージを作る: docker build -t co-agents-chrome:jp tools/chrome
# 使い方(リポジトリ直下で): sh tools/html2pdf.sh docs/explain/co-agents-full.html   → 同じ場所に .pdf
set -e
src="$1"; dir=$(cd "$(dirname "$src")" && pwd); base=$(basename "$src" .html)
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp --shm-size=1g -v "$dir":/work -w /work \
  --entrypoint /usr/lib/chromium/chromium co-agents-chrome:jp \
  --headless --no-sandbox --no-zygote --disable-gpu --disable-dev-shm-usage --no-pdf-header-footer \
  --virtual-time-budget=10000 --print-to-pdf="/work/$base.pdf" "file:///work/$base.html" 2>&1 | grep "written" || true
