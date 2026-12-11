"""C0 の評価: 前の期間で作った「聞く基準」(Human.md)は、後の期間で
  (1) 聞かずに止められた場面を、どれだけ前もって拾えるか(聞く割合 X をそろえた再現率)
  (2) エージェントが実際に聞いた場面のうち、人が決めた場面と「はい」だけの場面を見分けられるか(AUC)
を見る。どちらも後の行動だけで決まる(人の判定も LLM も使わない)。

反実仮想の注意: 聞かずに通った場面で、聞いていたら人が何か決めたかは分からない。そのため「全体の再現率」は出さず、
観察できる 2 つ(聞かずに止められた場面の拾い方、聞いた場面の中の見分け)に分けて評価する。
入力: data/derived/ask_units.parquet(厳しい版の「聞いた」+ 聞かずに呼んだ重い行為)
基準(前の期間 2026-01〜04 で作る。点数 = 人が決めた割合):
  rule_action : 行為だけの規則(すべての重い行為を同じ点数に。順番はでたらめ)
  act         : 行為ごとの、人が決めた割合
  act_req     : 行為 × 頼まれたか(行為の割合に縮める)
  act_req_mode: 行為 × 頼まれたか × 権限モード
  act_req_user: act_req × その人の決めやすさ(前の期間にいた人のみ)
出力: data/derived/ask_policy_eval.csv
実行: docker compose run --rm -T app python analyses/ask/ask_policy_eval.py
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

SPLIT = pd.Timestamp("2026-05-01", tz="UTC")
PRIOR = 20
B = 500
BUDGETS = [0.01, 0.02, 0.05, 0.10]
rng = np.random.default_rng(13)

u = pd.read_parquet("data/derived/ask_units.parquet")
u = u[u.strict.astype(bool) & (u.cell != "除外") & u.ts.notna()].copy()
u["y"] = u.cell.isin(["聞いて人が決めた", "聞かずに止められた"]).astype(int)  # 人が決めた
u["req"] = u.requested.astype("boolean").fillna(False).astype(str)
u["mode"] = u.mode_group.fillna("記録なし")
u["train"] = u.ts < SPLIT
tr, te = u[u.train], u[~u.train].copy()
te = te.sort_values(["session_id", "t_unit", "act"], kind="stable").reset_index(drop=True)  # 2026-12-03: 入力の並びを固定(DuckDB の結果の順は実行ごとに変わり、乱数の当たり方が変わっていた)
print(f"前の期間 {len(tr):,}(人が決めた {tr.y.sum()})、後の期間 {len(te):,}(人が決めた {te.y.sum()}、"
      f"うち聞かずに止められた {(te.cell == '聞かずに止められた').sum()}、聞いた {te.asked.sum()})")

base = tr.y.mean()
r_act = tr.groupby("act").y.agg(["sum", "size"])
r_act = (r_act["sum"] + PRIOR * base) / (r_act["size"] + PRIOR)


def cell_rate(keys):
    g = tr.groupby(keys).y.agg(["sum", "size"])
    prior = g.index.get_level_values(0).map(r_act).fillna(base).to_numpy()
    return (g["sum"] + PRIOR * prior) / (g["size"] + PRIOR)


te["rule_action"] = rng.random(len(te))
te["act"] = te.act.map(r_act).fillna(base) if False else te["act"]
te["s_act"] = te.act.map(r_act).fillna(base)
cr = cell_rate(["act", "req"])
te["s_act_req"] = [cr.get((a, r), np.nan) for a, r in zip(te.act, te.req)]
te["s_act_req"] = te.s_act_req.fillna(te.s_act)
cm = cell_rate(["act", "req", "mode"])
te["s_act_req_mode"] = [cm.get((a, r, m), np.nan) for a, r, m in zip(te.act, te.req, te["mode"])]
te["s_act_req_mode"] = te.s_act_req_mode.fillna(te.s_act_req)
tr2 = tr.assign(e=[cr.get((a, r), base) for a, r in zip(tr.act, tr.req)])
gu = tr2.groupby("user_id").agg(o=("y", "sum"), e=("e", "sum"))
te["s_act_req_user"] = te.s_act_req * te.user_id.map((gu.o + 1) / (gu.e + 1)).fillna(1.0)
# 聞かずに止められやすさ(前の期間の、聞かずに呼んだ場面のうち止められた割合。行為 × 頼まれたか × モード)
nt = tr[~tr.asked.astype(bool)].assign(z=lambda x: (x.cell == "聞かずに止められた").astype(int))
zb = nt.z.mean()
za = nt.groupby("act").z.agg(["sum", "size"])
za = (za["sum"] + PRIOR * zb) / (za["size"] + PRIOR)
zc = nt.groupby(["act", "req", "mode"]).z.agg(["sum", "size"])
zc = (zc["sum"] + PRIOR * zc.index.get_level_values(0).map(za).fillna(zb).to_numpy()) / (zc["size"] + PRIOR)
te["s_miss"] = [zc.get((a, r, m), za.get(a, zb)) for a, r, m in zip(te.act, te.req, te["mode"])]
ntu = nt.assign(e=[zc.get((a, r, m), zb) for a, r, m in zip(nt.act, nt.req, nt["mode"])]).groupby("user_id").agg(
    o=("z", "sum"), e=("e", "sum"))
te["s_miss_user"] = te.s_miss * te.user_id.map((ntu.o + 1) / (ntu.e + 1)).fillna(1.0)
M = {"rule_action": "行為だけの規則(でたらめの順)", "s_miss": "聞かずに止められやすさ(行為×頼まれたか×モード)",
     "s_miss_user": "聞かずに止められやすさ×個人", "s_act": "Human.md(行為)", "s_act_req": "Human.md(行為×頼まれたか)",
     "s_act_req_mode": "Human.md(行為×頼まれたか×モード)", "s_act_req_user": "Human.md(行為×頼まれたか×個人)"}

users = np.sort(te.user_id.unique())
idx = {x: np.flatnonzero(te.user_id.to_numpy() == x) for x in users}
tie = rng.random(len(te))


def recall_missed(s, cell, budgets):
    """点数の上位 X% を聞いたときに、聞かずに止められた場面のうち拾えた割合"""
    o = np.lexsort((tie_cur, -s))
    hit = np.cumsum((cell[o] == "聞かずに止められた"))
    tot = hit[-1]
    return [hit[max(1, int(round(b * len(s)))) - 1] / tot if tot else np.nan for b in budgets]


rows = []
cell = te.cell.to_numpy()
asked = te.asked.to_numpy().astype(bool)
yv = te.y.to_numpy()
for m in M:
    s = te[m].to_numpy()
    tie_cur = tie
    rec = recall_missed(s, cell, BUDGETS)
    auc = roc_auc_score(yv[asked], s[asked]) if m != "rule_action" else 0.5
    bs_rec, bs_auc = [], []
    for _ in range(B):
        ii = np.concatenate([idx[x] for x in rng.choice(users, len(users))])
        tie_cur = tie[ii]
        bs_rec.append(recall_missed(s[ii], cell[ii], BUDGETS))
        aa = asked[ii]
        if m != "rule_action" and len(set(yv[ii][aa])) == 2:
            bs_auc.append(roc_auc_score(yv[ii][aa], s[ii][aa]))
    bs_rec = np.array(bs_rec)
    for j, b in enumerate(BUDGETS):
        rows.append(dict(method=m, name=M[m], budget=b, recall_missed=rec[j],
                         lo=np.nanpercentile(bs_rec[:, j], 2.5), hi=np.nanpercentile(bs_rec[:, j], 97.5),
                         auc_asked=auc, auc_lo=np.percentile(bs_auc, 2.5) if bs_auc else np.nan,
                         auc_hi=np.percentile(bs_auc, 97.5) if bs_auc else np.nan))
res = pd.DataFrame(rows)
res.to_csv("data/derived/ask_policy_eval.csv", index=False)
pd.set_option("display.width", 220)
w = res.assign(v=[f"{100*r:.1f} [{100*l:.1f},{100*h:.1f}]" for r, l, h in zip(res.recall_missed, res.lo, res.hi)])
print("\n== (1) 聞かずに止められた場面のうち、聞く基準で拾えた割合(%)。X = 重い行為の場面のうち聞く割合")
print(w.pivot(index="name", columns="budget", values="v").reindex([M[m] for m in M]).to_string())
print(f"   参考: 実際のエージェントが聞いた割合 = {100 * te.asked.mean():.1f}%(聞かずに止められた場面は定義上 0% 拾う)")
print("\n== (2) 実際に聞いた場面で、人が決めた / 「はい」だけ を見分ける AUC")
a = res.groupby("name").first()[["auc_asked", "auc_lo", "auc_hi"]].reindex([M[m] for m in M]).round(3)
print(a.to_string())
print(f"   後の期間の聞いた場面 {asked.sum()}、うち「はい」だけ {(cell == '聞きすぎ候補').sum()}")

# ---- (2) の使い道: 点数の低い問いから順にやめたら、「はい」だけをどれだけ減らし、人が決めた場面をどれだけ失うか ----
ak = te[te.asked.astype(bool)]
print("\n== 聞いた場面のうち、Human.md(行為×頼まれたか×モード)の点数が低い順に聞くのをやめた場合")
rows2 = []
for drop in [0.1, 0.2, 0.3, 0.5]:
    k = int(round(drop * len(ak)))
    o = ak.sort_values("s_act_req_mode", kind="stable").head(k)
    yes_cut = (o.cell == "聞いたが「はい」だけ").sum() / (ak.cell == "聞いたが「はい」だけ").sum()
    dec_lost = (o.cell == "聞いて人が決めた").sum() / (ak.cell == "聞いて人が決めた").sum()
    rows2.append({"やめる問いの割合": drop, "減るはいだけの問い%": round(100 * yes_cut, 1), "失う人が決めた場面%": round(100 * dec_lost, 1)})
    print(f"  問いの {int(drop*100)}% をやめる → 「はい」だけの問いが {100*yes_cut:.1f}% 減り、人が決めた場面を {100*dec_lost:.1f}% 失う")
pd.DataFrame(rows2).to_csv("data/derived/ask_drop_tradeoff.csv", index=False)
print("  どの行為の問いが先にやめられるか:", ak.sort_values("s_act_req_mode").head(int(0.2 * len(ak))).act.value_counts().to_dict())
