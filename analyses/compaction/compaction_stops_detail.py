"""AAA5 の続き: 自動の要約の後に人の止め(拒否・ツール中の中断)が増える(+1.9‰)のは本当か、何が止められるか。

compaction_shock.py が書いた窓の表(data/derived/compaction_windows.parquet)と出来事の表(compaction_allevents.parquet)を読む。
  1. 読むだけの呼び出し(Read・Grep・Glob・LS・read_only・git_read)を除いた止めの率で差の差(要約の後の読み直しで分母が膨らむのを除く)
  2. 前の傾き(偽の検定): 要約の前の [−40, −20) 対 [−20, 0) で差の差。前から上がっているなら、要約の効果とは言えない
  3. 近い窓: [−20, 0) 対 [0, 20) だけ
  4. 出来事の多い上位 5 人を除く
  5. 確認画面の出うるモード(default・acceptEdits・plan・記録なし)だけ / auto・bypassPermissions だけ
  6. 止められた呼び出しの action_c の頭の内訳(前・後、本物・偽)
すべて差の差は 要約ごとの(後の率 − 前の率)の平均を本物と偽で引き、人を単位に 2000 回の bootstrap(seed 0)。
出力: data/derived/compaction_stops_detail.csv、compaction_stops_kinds.csv
再現: compaction_shock.py の後に docker compose run --rm -T app python analyses/compaction/compaction_stops_detail.py
"""
import numpy as np
import pandas as pd

B = 2000
w = pd.read_parquet("data/derived/compaction_windows.parquet")
ev = pd.read_parquet("data/derived/compaction_allevents.parquet")
READ = w.tool_name.isin(["Read", "Grep", "Glob", "LS"]) | w.action_c.isin(["read_only", "git_read", "read"])
SCREEN = w.perm_mode.isna() | w.perm_mode.isin(["default", "acceptEdits", "plan"])


def did(w, out, real, fake, pre_side, post_side):
    """pre_side/post_side: rel の範囲 (lo, hi)。要約ごとに post − pre の平均を本物と偽で引く。"""
    def per_event(kind):
        x = w[w.kind == kind]
        a = x[(x.rel >= post_side[0]) & (x.rel < post_side[1])].groupby("eid")[out].mean()
        b = x[(x.rel >= pre_side[0]) & (x.rel < pre_side[1])].groupby("eid")[out].mean()
        d = (a - b).dropna()
        return pd.DataFrame({"d": d, "u": ev.set_index("eid").loc[d.index, "user_id"].values})
    r, f = per_event(real), per_event(fake)
    users = np.array(sorted(set(r.u) | set(f.u)))
    ar = r.groupby("u").d.agg(["sum", "count"]).reindex(users).fillna(0).to_numpy()
    af = f.groupby("u").d.agg(["sum", "count"]).reindex(users).fillna(0).to_numpy()
    est = ar[:, 0].sum() / ar[:, 1].sum() - af[:, 0].sum() / af[:, 1].sum()
    rng = np.random.default_rng(0)
    bs = []
    for _ in range(B):
        ii = rng.integers(len(users), size=len(users))
        a, f_ = ar[ii].sum(0), af[ii].sum(0)
        if a[1] and f_[1]:
            bs.append(a[0] / a[1] - f_[0] / f_[1])
    return dict(本物_出来事=len(r), 本物_人=r.u.nunique(), 偽_出来事=len(f), 差の差_permille=est * 1000,
                lo=np.percentile(bs, 2.5) * 1000, hi=np.percentile(bs, 97.5) * 1000)


rows = []
top5 = ev[ev.kind == "auto"].user_id.value_counts().index[:5]
specs = [
    ("基本(全呼び出し、[−40,0) 対 [0,40))", w, (-40, 0), (0, 40)),
    ("読むだけを除く", w[~READ], (-40, 0), (0, 40)),
    ("前の傾き [−40,−20) 対 [−20,0)", w, (-40, -20), (-20, 0)),
    ("前の傾き・読むだけを除く", w[~READ], (-40, -20), (-20, 0)),
    ("近い窓 [−20,0) 対 [0,20)", w, (-20, 0), (0, 20)),
    ("近い窓・読むだけを除く", w[~READ], (-20, 0), (0, 20)),
    ("すぐ後を飛ばす [−20,0) 対 [10,30)", w, (-20, 0), (10, 30)),
    ("上位 5 人を除く", w[~w.user_id.isin(top5)], (-40, 0), (0, 40)),
    ("確認画面の出うるモードだけ", w[SCREEN], (-40, 0), (0, 40)),
    ("auto・bypass だけ", w[~SCREEN], (-40, 0), (0, 40)),
]
for name, ww, pre, post in specs:
    for base in ["auto", "manual"]:
        rows.append(dict(見方=name, 要約=base, **did(ww, "stop", base, f"偽({base})", pre, post)))
res = pd.DataFrame(rows)
res.to_csv("data/derived/compaction_stops_detail.csv", index=False)
pd.set_option("display.width", 250)
print("止め(拒否・ツール中の中断)の率の差の差(‰)")
print(res.round(2).to_string(index=False))
print("上位 5 人の自動の要約の数:", ev[ev.kind == "auto"].user_id.value_counts().iloc[:5].tolist(), "/", (ev.kind == "auto").sum())

# 止められた呼び出しの内訳
s = w[w.stop == 1].copy()
s["head"] = s.action_c.fillna("?").str.split("|").str[0]
s["側"] = np.where(s.after, "後", "前")
k = s.groupby(["kind", "側", "head"]).size().rename("止め").reset_index()
k.to_csv("data/derived/compaction_stops_kinds.csv", index=False)
for kind in ["auto", "偽(auto)"]:
    t = k[k.kind == kind].pivot_table(index="head", columns="側", values="止め", fill_value=0)
    t = t.sort_values("後", ascending=False)
    print(f"\n{kind}: 止められた呼び出しの種類(前・後の件数)")
    print(t.head(12).to_string())
x = s[s.kind == "auto"]
print("\n自動の要約の後の止め: 止められた人", x[x.after].user_id.nunique(), "、出来事", x[x.after].eid.nunique(),
      "/ 前:", x[~x.after].user_id.nunique(), "人", x[~x.after].eid.nunique(), "出来事")
print("後の止めのうち拒否/中断:", x[x.after].outcome.value_counts().to_dict(), "モード:", x[x.after].perm_mode.fillna("記録なし").value_counts().to_dict())
