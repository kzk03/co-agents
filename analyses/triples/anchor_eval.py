"""A1(tasks_overnight.md): 取り出し方を、比べる相手(言葉だけ・差だけ)と同じ標本で比べる(2026-12-14 夜)。

なぜ
  研究の芯を「言葉と差の突き合わせ」に置いた(direction_triples.md 10 節)。手法の主張にするには、
  単独のやり方(言葉だけ・差だけ)より良いことを同じ標本で数で示す必要がある。

標本と参照
  却下のコマンドの対 485(triples_judgment_sort.parquet)から seed 0 で 60 件(anchor_eval_ids.tsv)。
  Claude が各対を読み、人の言葉が指している差の要素の集合(受け入れる要素)を決めた(下の REF。2026-12-14 に 1 回だけ決め、方法の出力を見る前に書いた)。
  人の言葉が差のどの要素も指していない対は空集合。参照は印の確かめ用で、主張の正解ではない(読み手は Claude 1 人)。

比べる方法(どれも人や LLM の判定を使わない)
  (1) 言葉だけ: 理由文からコードらしい語を取る(`...` の中身・記号 . _ / - や数字・camelCase を含む語・データ中のプログラム名)。
      語が受け入れる要素の名前(または区切った部分)と一致すれば正しい。
  (2) 差だけ: 却下案と通った案の差の要素すべて(汎用のプログラムを除く)。
  (3) 突き合わせ: 差の要素のうち名前が言葉に出るもの(prompt_corrections_lib.anchor = word_diff_anchor2 の段 1・2)。
指標
  精度 = 出力した要素(語)のうち受け入れる要素に当たる割合(出力の総数で割る、要素単位)
  再現率 = 参照が空でない対のうち、出力が受け入れる要素に 1 つでも当たった対の割合(対単位)
  空振り = 参照が空の対で何かを出力した割合
  区間は人を単位の bootstrap 2,000 回・seed 0。

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/anchor_eval.py
"""
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/triples")
from prompt_corrections_lib import GENERIC, STOP, anchor, name  # noqa: E402

REF = {
    0: [], 1: ["S:git rm", "T:TEST_PLAN_TYPEAHEAD_BUGS.md"], 2: ["T:master", "S:git merge-base", "F:git --is-ancestor"], 3: [],
    4: ["P:uv", "S:uv run", "F:uv -v", "P:python", "S:python pytest", "F:python -m"], 5: [], 6: ["T:assembleDebug", "T:assembleRelease"],
    7: ["T:reviewRequests"], 8: [], 9: ["T:list-jobs", "T:stop-job", "T:ray-run-kevin-exp3896_eval_ota_released-20260320-042420"],
    10: ["S:ollama pull", "S:ollama search", "T:gemma4", "F:ollama --version"], 11: ["T:/tmp/workflow_4821.py"], 12: [],
    13: ["T:conductor.json"], 14: ["S:claude mcp", "P:claude", "S:npm root", "F:npm -g"], 15: [], 16: ["T:scarb"],
    17: ["S:npm install"], 18: [], 19: ["S:dotnet build", "P:dotnet", "T:review", "S:spec-kitty agent"], 20: ["F:git --no-verify"],
    21: [], 22: [], 23: ["T:installDebug", "T:assembleDebug"], 24: [], 25: ["T:chore/consolidate-python-deps", "T:feature/week3-kind-dispatch"],
    26: [], 27: ["S:git branch", "T:refs/heads", "S:git for-each-ref"], 28: [], 29: [], 30: ["S:git stash", "S:git apply", "T:HEAD"],
    31: [], 32: ["T:/Users/d.wenzel/projekt/zug13/app/vendor/cpsit/quality-tools/docs/issues/020-di-configuration-inconsistency.md",
                 "T:/Users/d.wenzel/projekt/zug13/app/vendor/cpsit/quality-tools/docs/plan/issue/021-di-configuration-inconsistency.md",
                 "T:/Users/d.REDACTED.md"],
    33: [], 34: [], 35: [], 36: ["P:python", "P:python3", "T:.venv/bin/activate", "S:which python", "F:python --version"],
    37: ["T:AGENTS.md"], 38: [], 39: ["F:ps -Ao", "F:ps -r", "T:pid,%cpu,etime,args", "P:uptime"], 40: [],
    41: ["S:claude mcp", "T:remove", "T:project", "T:gemini-bridge"], 42: [], 43: ["T:close", "T:comment"],
    44: ["T:http://localhost:3000/api/sessions/spawn"], 45: ["P:tmux", "S:tmux capture-pane"], 46: ["S:git log", "F:git --all", "F:git --decorate"],
    47: [], 48: ["T:README", "T:main"], 49: ["T:send-command", "T:get-command-invocation"], 50: [], 51: [],
    52: ["T:graphql", "S:gh api", "T:state,mergedAt"], 53: ["S:scarb test", "S:scarb build", "T:falcon", "T:falcon_account"],
    54: ["T:src/kimi_cli/config.py"], 55: [], 56: ["T:ls", "T:cp", "T:s3://sandbox-openclaw-openclaw-config/openclaw"],
    57: [], 58: ["T:repos/entireio/cli/releases", "S:entire configure", "S:entire enable"], 59: [],
}

s = pd.read_parquet("data/derived/triples_judgment_sort.parquet")
z = s.sample(60, random_state=0).reset_index(drop=True)
ids = pd.read_csv("data/derived/audit_samples/anchor_eval_ids.tsv", sep="\t", index_col=0)
assert (ids.session_id.values == z.session_id.values).all() and (ids.tool_call_id.values == z.tool_call_id.values).all()
PROGS = {x[2:] for L in s.R.tolist() + s.A.tolist() + s.C.tolist() for x in L if x.startswith("P:")} - GENERIC


def parts(n):
    return {n} | {p for p in re.split(r"[-_./=:@,]+", n) if len(p) >= 4 and not p.isdigit() and p not in STOP}


def words_only(txt):
    t = str(txt)
    toks = set(re.findall(r"`([^`\n]{2,80})`", t))
    for w in re.findall(r"[A-Za-z0-9_./@:~-]{3,}", t):
        w = w.strip(".:,")
        if re.search(r"[_./@\d-]", w) or re.search(r"[a-z][A-Z]", w) or w.lower() in PROGS:
            toks.add(w)
    return {x.lower() for x in toks}


rows = []
for i, r in z.iterrows():
    acc = set(REF[i])
    diff = {v for v in list(r.R) + list(r.A) if not (v.startswith("P:") and v[2:] in GENERIC)}
    an = {a[1:] for a in anchor(str(r.norm_reason), set(r.R), set(r.A))}
    wo = words_only(r.norm_reason)
    acc_names = set().union(*[parts(name(v)) for v in acc]) if acc else set()
    wo_ok = {w for w in wo if w in acc_names or any(p in acc_names for p in parts(w.split()[-1].split("/")[-1].lstrip("-")))}
    rows.append({"user_id": r.user_id, "has_ref": bool(acc),
                 "wo_n": len(wo), "wo_ok": len(wo_ok), "wo_hit": bool(wo_ok),
                 "df_n": len(diff), "df_ok": len(diff & acc), "df_hit": bool(diff & acc),
                 "an_n": len(an), "an_ok": len(an & acc), "an_hit": bool(an & acc)})
e = pd.DataFrame(rows)
e.to_parquet("data/derived/triples_anchor_eval.parquet", index=False)
rng = np.random.default_rng(0)


def boot(f):
    us = e.user_id.unique()
    IX = {u: np.flatnonzero(e.user_id.values == u) for u in us}
    v = [f(e.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f"{f(e):.0%} [{np.nanpercentile(v, 2.5):.0%}, {np.nanpercentile(v, 97.5):.0%}]"


print(f"標本 60・人 {e.user_id.nunique()}・言葉が差の要素を指す対 {e.has_ref.sum()}")
for k, lab in [("wo", "言葉だけ"), ("df", "差だけ"), ("an", "突き合わせ")]:
    prec = lambda d, k=k: d[f"{k}_ok"].sum() / max(d[f"{k}_n"].sum(), 1)  # noqa: E731
    rec = lambda d, k=k: d[d.has_ref][f"{k}_hit"].mean()  # noqa: E731
    fa = lambda d, k=k: (d[~d.has_ref][f"{k}_n"] > 0).mean()  # noqa: E731
    print(f"  {lab}: 出力した要素 {int(e[f'{k}_n'].sum())}・精度 {boot(prec)}・再現率 {boot(rec)}・空振り(参照が空の対で出力){boot(fa)}")

# ---- A3(2026-12-14 夜): 段 3 = 言葉のコード片をコマンドとして要素に分けて差と突き合わせる。段 1・2 に足したときの変化
from prompt_corrections_lib import anchor_code  # noqa: E402

add = []
for i, r in z.iterrows():
    acc = set(REF[i])
    an = {a[1:] for a in anchor(str(r.norm_reason), set(r.R), set(r.A))} | {a[1:] for a in anchor_code(r.norm_reason, set(r.R), set(r.A))}
    add.append({"x_n": len(an), "x_ok": len(an & acc), "x_hit": bool(an & acc)})
e = pd.concat([e, pd.DataFrame(add)], axis=1)
print(f"  突き合わせ + コード片: 出力 {int(e.x_n.sum())}・精度 {boot(lambda d: d.x_ok.sum() / max(d.x_n.sum(), 1))}・"
      f"再現率 {boot(lambda d: d[d.has_ref].x_hit.mean())}・空振り {boot(lambda d: (d[~d.has_ref].x_n > 0).mean())}")
n3 = sum(bool(anchor_code(r.norm_reason, set(r.R), set(r.A))) for r in s.itertuples())
n12 = sum(bool(anchor(str(r.norm_reason), set(r.R), set(r.A))) for r in s.itertuples())
n123 = sum(bool(anchor(str(r.norm_reason), set(r.R), set(r.A)) or anchor_code(r.norm_reason, set(r.R), set(r.A))) for r in s.itertuples())
print(f"  485 件全体: 段 1・2 で当たる {n12}・段 3 で当たる {n3}・どれかで当たる {n123}")

# ---- 段 2b(名前の切り方を広げる)を開発用の 60 件で
from prompt_corrections_lib import anchor2  # noqa: E402

add = []
for i, r in z.iterrows():
    acc = set(REF[i])
    an = {a[1:] for a in anchor2(str(r.norm_reason), set(r.R), set(r.A))}
    add.append({"y_n": len(an), "y_ok": len(an & acc), "y_hit": bool(an & acc)})
e = pd.concat([e, pd.DataFrame(add)], axis=1)
print(f"  突き合わせ + 段 2b(開発用): 出力 {int(e.y_n.sum())}・精度 {boot(lambda d: d.y_ok.sum() / max(d.y_n.sum(), 1))}・"
      f"再現率 {boot(lambda d: d[d.has_ref].y_hit.mean())}・空振り {boot(lambda d: (d[~d.has_ref].y_n > 0).mean())}")
print(f"  485 件全体: 段 2b まで含めて当たる {sum(bool(anchor2(str(r.norm_reason), set(r.R), set(r.A))) for r in s.itertuples())}")
