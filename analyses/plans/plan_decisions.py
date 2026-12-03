"""X4: 計画の拒否の理由の文に、決定権に触れる言い回しがどれくらいあるか(draft_v3.py の DEC と同じ語)。
あわせて、同じセッションで計画を拒否したかどうかで、その後の行為の止められる率が違うか。
出力: data/derived/plan_decisions.csv
実行: docker compose run --rm -T app python analyses/plans/plan_decisions.py
"""
import re

import duckdb
import pandas as pd

DEC = {"自分でやる": r"(?i)\b(myself|i'?ll (do|run|handle|commit|push|merge|deploy|test|check)|i will|manually)\b|自分で",
       "まだ・待って": r"(?i)\bnot yet\b|(^|[.!?]\s*)(wait|hold on|hold up)\b|\bwait,|まだ|待って|まって|後で|あとで",
       "しないで": r"(?i)\b(don'?t|do not|never)\s+(\w+\s+){0,2}(commit|push|merge|deploy|install|delete|run|touch|add|create|publish|change)\b|しないで|やらないで|するな",
       "不要": r"(?i)\b(no need|don'?t need|unnecessary|already (done|did|have|merged|pushed|committed|installed|published|exists))\b|不要|いらない",
       "聞いて": r"(?i)\b(ask me|ask before|answer me|check with me)\b|聞いて",
       "公開・外部への配慮": r"(?i)\b(public|publicly|secret|credential|password|api key|token|production|prod)\b|公開|本番|パスワード|秘密"}
r = pd.read_csv("data/derived/plan_rejects.csv")
for k, v in DEC.items():
    r[k] = r.text.fillna("").map(lambda s: bool(re.search(v, s)))
cols = list(DEC)
r["どれか"] = r[cols].any(axis=1)
print(f"計画の拒否 {len(r)} 件の理由の文で、決定権・外部への配慮に触れる割合(%):")
print((r[cols + ["どれか"]].mean() * 100).round(1).to_string())
for k in cols:
    ex = r[r[k] & r.text.str.len().between(15, 140)].text
    if len(ex):
        print(f"  [{k}]", [re.sub(r"\s+", " ", x)[:100] for x in ex.sample(min(2, len(ex)), random_state=1)])
c = duckdb.sql("""select session_id, action, outcome from 'data/derived/tool_calls_cond.parquet'
                  where not is_entireio and action not in ('plan_approval','question')""").df()
c["veto"] = c.outcome.isin(["rejected", "interrupted"])
pr = set(r.session_id)
pa = set(duckdb.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where action = 'plan_approval'").df().session_id)
c["plan"] = c.session_id.map(lambda s: "計画を拒否したセッション" if s in pr else "計画が通っただけ" if s in pa else "計画なし")
t = c.groupby("plan").agg(呼び出し=("veto", "size"), 止める率=("veto", "mean"))
t["止める率"] *= 1000
t.round(2).to_csv("data/derived/plan_decisions.csv")
print("\n行為の止める率(‰):")
print(t.round(2).to_string())
