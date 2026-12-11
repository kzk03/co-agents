"""2026-12-10: [[会話の要約という記憶を切る衝撃]](AAA5)の次の問い「要約の後の計画の承認の拒否が増える理由
(計画を出し直す場面が増えるのか、拒否の率が上がるのか)」に答える。

背景
  AAA5 は、要約(compaction)の前後で止め(拒否・ツール中の中断)が差の差で +1.9‰ [+0.6, +3.2] 増えると示し、
  増えた止めの中心は「計画の承認の拒否」(本物: 前 43 件 → 後 135 件、偽でも 15 件 → 42 件)だと読んだ。
  この増えが (a) 計画が出される機会(plan_approval の呼び出し)そのものが増えたからか、(b) 機会あたりの
  拒否率が上がったからかは、まだ分けていなかった。

何をしたか
  AAA5 が計算済みの `compaction_windows.parquet`(要約の前後 40 呼び出しの窓、呼び出し単位で action_c・outcome・
  before/after が付いている)をそのまま再利用し(二点走査はやり直さない)、要約ごとに:
    (a) 機会率 = plan_approval の呼び出し数 / 窓内の全呼び出し数(前・後それぞれ)
    (b) 拒否率 = plan_approval の呼び出しのうち outcome <> 'ok' の割合(前・後それぞれ)
  を出し、本物の要約(auto・manual、および両方を併せた版)と偽の要約で、前後の差(差の差)を比べた。
  拒否率は auto・manual 別々だと出来事が 6〜32 件と薄く決められなかったため、2026-12-10 に auto+manual を
  併せた版を追加し、件数を増やして決められるか確かめた。区間は人を単位の bootstrap 2000・seed 0
  (compaction_shock.py の ev_diff + 人ごとの集計をそのまま複製)。

使ったデータ
  data/derived/compaction_windows.parquet(キャッシュ再利用)

出力
  data/derived/compaction_planapproval_decompose.csv

再現手順
  docker compose run --rm -T app python analyses/compaction/compaction_planapproval_decompose.py(数分)
"""
import numpy as np
import pandas as pd

SEED, B = 0, 2000
rng = np.random.default_rng(SEED)

win = pd.read_parquet("data/derived/compaction_windows.parquet")
allev = pd.read_parquet("data/derived/compaction_allevents.parquet")
print(f"窓の呼び出し {len(win):,}・出来事 {allev.eid.nunique() if 'eid' in allev else len(allev)}", flush=True)

win["opp"] = (win.action_c == "plan_approval").astype(float)
pa = win[win.action_c == "plan_approval"].copy()
pa["reject"] = (pa.outcome != "ok").astype(float)
print(f"plan_approval の呼び出し {len(pa):,}(窓全体 {len(win):,} 中)・拒否 {int(pa.reject.sum())}", flush=True)


def ev_diff(w, out, eids):
    """compaction_shock.py の ev_diff をそのまま複製(出来事ごとに後の率 − 前の率)。"""
    w = w[w.eid.isin(eids)]
    m = w.groupby(["eid", "after"])[out].mean().unstack()
    m = m.dropna()
    return (m[True] - m[False]), m


rows = []
for out, label, base_df in (("opp", "機会率(plan_approval / 全呼び出し)", win),
                             ("reject", "機会あたりの拒否率(plan_approval の中で)", pa)):
    for base in ["auto", "manual", "auto+manual"]:
        if base == "auto+manual":
            sel_real = allev[allev.kind.isin(["auto", "manual"])]
            sel_fake = allev[allev.kind.isin(["偽(auto)", "偽(manual)"])]
        else:
            sel_real = allev[allev.kind == base]
            sel_fake = allev[allev.kind == f"偽({base})"]
        dr, mr = ev_diff(base_df, out, set(sel_real.eid))
        df_, mf = ev_diff(base_df, out, set(sel_fake.eid))
        if len(dr) == 0 or len(df_) == 0:
            print(f"  [{label}/{base}] 出来事が足りないので出さない(本物 {len(dr)}・偽 {len(df_)})", flush=True)
            continue
        er = allev.set_index("eid").loc[dr.index, "user_id"]
        ef = allev.set_index("eid").loc[df_.index, "user_id"]
        users = np.array(sorted(set(er) | set(ef)))

        def agg(d, e):
            t = pd.DataFrame({"d": d.values, "u": e.values}).groupby("u").d.agg(["sum", "count"])
            return t.reindex(users).fillna(0)

        ar, af = agg(dr, er), agg(df_, ef)
        est = ar["sum"].sum() / ar["count"].sum() - af["sum"].sum() / af["count"].sum()
        bs = []
        for _ in range(B):
            ii = rng.integers(len(users), size=len(users))
            a, f = ar.iloc[ii], af.iloc[ii]
            if a["count"].sum() == 0 or f["count"].sum() == 0:
                continue
            bs.append(a["sum"].sum() / a["count"].sum() - f["sum"].sum() / f["count"].sum())
        row = dict(印=label, 要約=base, 本物_出来事=len(dr), 本物_人=er.nunique(), 偽_出来事=len(df_), 偽_人=ef.nunique(),
                   本物_前=mr[False].mean() * 1000, 本物_後=mr[True].mean() * 1000,
                   偽_前=mf[False].mean() * 1000, 偽_後=mf[True].mean() * 1000,
                   差の差_permille=est * 1000, lo=np.percentile(bs, 2.5) * 1000, hi=np.percentile(bs, 97.5) * 1000)
        rows.append(row)
        print(f"  [{label}/{base}] 本物 {row['本物_前']:.2f}->{row['本物_後']:.2f}‰ 偽 {row['偽_前']:.2f}->{row['偽_後']:.2f}‰ "
              f"差の差 {row['差の差_permille']:+.2f} [{row['lo']:+.2f}, {row['hi']:+.2f}] "
              f"(出来事 本物{row['本物_出来事']}・偽{row['偽_出来事']})", flush=True)

pd.DataFrame(rows).to_csv("data/derived/compaction_planapproval_decompose.csv", index=False)
print("done", flush=True)
