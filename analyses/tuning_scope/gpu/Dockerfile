# 調整の試し(2026-12-17)用の GPU イメージ。co-agents-gpu に LoRA と 4bit を足しただけ(元のイメージは変えない)。
# 作り方: docker build -t co-agents-gpu-train analyses/tuning_scope/gpu
FROM co-agents-gpu
RUN pip install --no-cache-dir "peft==0.13.2" "bitsandbytes==0.45.0"
