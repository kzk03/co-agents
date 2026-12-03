"""FFF1: 「共著者表記(Co-Authored-By: Claude)を入れるな」は持ち越されるか。具体的で、設定(includeCoAuthoredBy)や CLAUDE.md で直せる規則の例。
エージェントの git_commit の呼び出し(コマンドの文)に共著者表記・Generated with があるかを見る。
共著者表記に触れて止めた・注文した人(止めた理由の文か、人の発話に co-author・coauthor・共著 などの言葉がある)について、
最初にそう言った時刻の前・後で、エージェントの commit に表記が入る割合を比べる。同じセッションの残り と 後のセッション に分ける。
出力: data/derived/coauthor.csv
実行: docker compose run --rm -T app python analyses/carry/coauthor.py
"""
import duckdb
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, "lib")
from ban_detect import banned as _banned  # noqa: E402

TR = r"(?i)co-authored-by|generated with \[?claude"
SAY = r"(?i)co-?author|coautherd|coauthored|共著|generated with claude"
NEG = r"(?i)\b(don.?t|do not|dont|no|not|without|remove|never|stop|drop|delete|exclude)\b|いらない|不要|入れない|消して|外して|しないで|不需要|不要|删除|去掉"
con = duckdb.connect()
c = con.sql(f"""select user_id, session_id, timestamp ts, regexp_matches(command, '{TR}') tr
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio and action = 'git_commit' and command is not null""").df()
up = con.sql(f"""select c.session_id, c.timestamp ts, s.user_id, c.content from 'data/swe-chat/conversations.parquet' c
                 join (select distinct session_id, user_id from 'data/derived/tool_calls_cond.parquet' where not is_entireio) s using (session_id)
                 where c.agent = 'Claude Code' and c.turn_type = 'user_prompt' and regexp_matches(c.content, '{SAY}') and regexp_matches(c.content, '{NEG}')
                   and c.content not like '<%' and length(c.content) < 2000""").df()
v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & v.reason_text.fillna("").str.contains(SAY) & v.reason_text.fillna("").str.contains(NEG)][["session_id", "ts", "user_id", "reason_text"]].rename(columns={"reason_text": "content"})
said = pd.concat([up, v])
said = said[said.content.map(lambda t: _banned(str(t), SAY))].sort_values("ts")  # 2026-12-02: 打ち消しが共著者表記に直接かかるものだけ(lib/ban_detect.py)
first = said.groupby("user_id").agg(s0=("session_id", "first"), t0=("ts", "first"))
print(f"共著者表記に触れた人 {len(first)} 人(発話 {len(up)}・止めの理由 {len(v)})。エージェントの commit {len(c)} 件、表記あり {c.tr.mean() * 100:.1f}%")
rows = []
for u, (s0, t0) in first.iterrows():
    cu = c[c.user_id == u]
    b = cu[cu.ts < t0]
    same = cu[(cu.session_id == s0) & (cu.ts > t0)]
    later = cu[(cu.session_id != s0) & (cu.ts > t0)]
    rows.append(dict(user_id=u, 前_n=len(b), 前=b.tr.mean(), 同じ_n=len(same), 同じ=same.tr.mean(), 後_n=len(later), 後=later.tr.mean()))
d = pd.DataFrame(rows)
out = []
for k in ["同じ", "後"]:
    x = d[(d.前_n >= 2) & (d[k + "_n"] >= 2)]
    diff = (x[k] - x.前) * 100
    rng = np.random.default_rng(71)
    bs = [diff.sample(len(diff), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)] if len(x) else [np.nan]
    out.append(dict(比べる先="同じセッションの残り" if k == "同じ" else "後のセッション", 人数=len(x), 前=round(x.前.mean() * 100, 1),
                    後=round(x[k].mean() * 100, 1), 差=round(diff.mean(), 1), 下限=round(np.nanpercentile(bs, 2.5), 1), 上限=round(np.nanpercentile(bs, 97.5), 1)))
res = pd.DataFrame(out)
res.to_csv("data/derived/coauthor.csv", index=False)
print("\n共著者表記に最初に触れた前と後で、エージェントの commit に表記が入る割合(%、人ごとの平均、前後とも 2 件以上)")
print(res.to_string(index=False))
x = d[(d.前_n >= 2) & (d.後_n >= 2) & (d.前 >= 0.5)]
print(f"\n前は表記を入れていた人(前 50% 以上、{len(x)} 人)のうち、後のセッションで表記が 0 になった人: {(x.後 == 0).sum()}、半分未満に減った人: {(x.後 < 0.5).sum()}")
# 対照: 共著者表記に一度も触れていない人を、その人の commit の時刻の真ん中で前後に分けた変化(時期の流れ)
ctl = []
for u, cu in c[~c.user_id.isin(first.index)].groupby("user_id"):
    ss = cu.groupby("session_id").ts.min().sort_values()
    if len(ss) < 4:
        continue
    cut = ss.iloc[len(ss) // 2]
    b, a = cu[cu.ts < cut], cu[cu.ts >= cut]
    if len(b) >= 2 and len(a) >= 2:
        ctl.append((a.tr.mean() - b.tr.mean()) * 100)
ctl = pd.Series(ctl)
rng = np.random.default_rng(72)
bs = [ctl.sample(len(ctl), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
print(f"\n対照(触れていない {len(ctl)} 人、セッションの真ん中で前後): 差 {ctl.mean():+.1f} [{np.percentile(bs, 2.5):+.1f}, {np.percentile(bs, 97.5):+.1f}]")
ex = con.sql(f"""select content from 'data/swe-chat/conversations.parquet' where agent = 'Claude Code' and turn_type = 'user_prompt'
                 and regexp_matches(content, '{SAY}') and content not like '<%' and length(content) < 300""").df()
print("触れた発話の例:")
for t in ex.content.sample(min(8, len(ex)), random_state=3):
    print("  ", " ".join(t.split())[:110])
