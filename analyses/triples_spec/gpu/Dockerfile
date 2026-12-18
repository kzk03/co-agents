# 対抗馬(埋め込み・ローカル LLM)用の GPU イメージ(2026-12-14、A)。
# 作り方: docker build -t co-agents-gpu analyses/triples_spec/gpu
# 使い方: docker run --rm --gpus all -u 1038:1038 -e HF_HOME=/hf -v /mnt/data1/kazuki-h/hf_cache:/hf -v $PWD:/work -w /work co-agents-gpu python ...
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
RUN pip install --no-cache-dir "transformers==4.46.3" "sentence-transformers==3.3.1" "accelerate==1.1.1" pandas pyarrow scikit-learn
