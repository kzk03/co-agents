"""2026-12-10: 並べて走らせる「習慣」の違う人は、見張りの型(自分の拒否率・hook 採用)が違うか(claim #54 の次の問い)。

背景
  claims #51〜55(CCC5・CCC6)は、同じ人が並行して走らせている「その瞬間」に止める率・質問量がどう変わるかを、
  同じ人の中で比べた(その瞬間の効果)。ここでは逆に、普段からよく並べて走らせる人とそうでない人で、
  そもそもの見張りの型(全体の拒否率・hook を使うか)が違うか——という**人の間**の問いを見る
  ([[薄まった見張りを何が埋めるか]] の次の問い「並べて走らせる人は、そうでない人と見張りの型が違うか」)。
  これは CCC5 の「その瞬間」の効果とは別物(選ばれ方の違い)で、CCC5 の解釈(並行していても止めは薄まらない)が
  「そもそも並べて走らせる人は止めやすい人」という選択で説明できてしまわないかの確かめにもなる。

何をしたか
  parallel_calls.parquet(CCC5 が二点走査済み)で、人ごとに「呼び出しのうち同時に別セッションが動いていた割合」を
  出し、never(0%)/occasional(0〜6.8%)/frequent(6.8%以上、3 分位の境目)の 3 層に分けた(478 人、非補完)。
  並べて走らせる習慣の層と、全体の拒否率(plan_approval を除く、hook 自身の分は除く。hook_adoption_effect.py と
  同じ定義)の関係を、呼び出し数の 3 分位(経験の長さの代わり)× 行為の種類でそろえて比べた(人を単位の
  bootstrap 2000・seed 0)。呼び出し数は並べて走らせる人ほど多い(経験の交絡)ため、そろえないと比べられない。
  副次的に、hook を一度でも使ったことがある人の割合も層ごとに出した(件数が薄いので参考値)。
  2026-12-10 追記: 本線(非補完)は MDE が点推定の約 2 倍で決められなかったため、補った人(user_inferred)も
  含めた版を追加し、件数(478 人 → 556 人)を増やして決められるか確かめた。

使ったデータ
  data/derived/parallel_calls.parquet(キャッシュ再利用)、data/derived/tool_calls_cond.parquet、
  data/swe-chat/conversations.parquet(hook 発火の検出)

出力
  data/derived/habitual_parallelism_style_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/parallel/habitual_parallelism_style.py(数分)
"""
import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
OUT = []


def cmp(d, y, g, stratum, cluster, sec, name, ver, scale=100.0, unit="%"):
    """既存の cmp 系をそのまま写した(return_signal_busy.py と同じ)。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    if a.empty:
        return None
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
    if a.loc[used0 & (a[g].astype(int) == 1), "size"].sum() < 20 or \
       a.loc[used0 & (a[g].astype(int) == 0), "size"].sum() < 20:
        print(f"  [{sec}] {name} / {ver}: 件数が足りないので出さない", flush=True)
        return None
    ci = pd.factorize(a[cluster], sort=True)[0]
    si = pd.factorize(a[stratum], sort=True)[0]
    gi = a[g].astype(int).to_numpy() == 1
    nC, nS = ci.max() + 1, si.max() + 1
    n, s = a["size"].to_numpy(float), a["sum"].to_numpy(float)

    def est(wc):
        w = wc[ci]
        n1 = np.bincount(si[gi], (n * w)[gi], nS); s1 = np.bincount(si[gi], (s * w)[gi], nS)
        n0 = np.bincount(si[~gi], (n * w)[~gi], nS); s0 = np.bincount(si[~gi], (s * w)[~gi], nS)
        okk = (n1 > 0) & (n0 > 0)
        if not okk.any():
            return np.nan, np.nan
        ww = n1[okk] * n0[okk] / (n1[okk] + n0[okk])
        return (float((ww * (s1[okk] / n1[okk] - s0[okk] / n0[okk])).sum() / ww.sum()),
                float((ww * (s0[okk] / n0[okk])).sum() / ww.sum()))

    pt, base = est(np.ones(nC))
    if not np.isfinite(pt):
        return None
    bs = np.array([est(rng.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    bd = bs[:, 0][~np.isnan(bs[:, 0])]
    se = bd.std(ddof=1)
    au = a[used0]
    row = dict(節=sec, 比べ=name, 版=ver, 尺度=unit,
               n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
               n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
               人=int(a.loc[used0, cluster].nunique()), 層=int(a.loc[used0, stratum].nunique()),
               もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale,
               MDE相対=K_MDE * se / base if base > 0 else np.nan)
    OUT.append(row)
    print(f"  [{sec}] {name} / {ver}: もと {row['もとの率']:.3f}{unit} 差 {row['差']:+.3f} "
          f"[{row['lo95']:+.3f}, {row['hi95']:+.3f}] 比 {row['比']:.2f} MDE {row['MDE']:.3f} "
          f"n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}", flush=True)
    return row


# ---------------------------------------------------------------- 人ごとの並べて走らせる習慣(tier)
pc = pd.read_parquet("data/derived/parallel_calls.parquet")
pc = pc[~pc.user_inferred.astype(bool)]
per_user = pc.groupby("user_id").agg(n_par=("conc_back_5", "size"),
                                      par_rate=("conc_back_5", lambda s: (s >= 1).mean())).reset_index()
nonzero = per_user.loc[per_user.par_rate > 0, "par_rate"]
mid_cut = nonzero.quantile(0.5)  # 0 より大きい人をさらに半分に割り、全体をおよそ 3 分位にする
per_user["tier"] = pd.cut(per_user.par_rate, [-0.001, 0, mid_cut, 1.0], labels=["never", "occasional", "frequent"])
print("並べて走らせる習慣の層:", per_user.tier.value_counts().to_dict(), flush=True)

# ---------------------------------------------------------------- 全体の拒否率(plan_approval 除く、hook 分も除く)
hook = con.sql("""select distinct tool_call_id from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                     and content like 'PreToolUse:%hook%' """).df()
tc = con.sql("""select tool_call_id, user_id, user_inferred, action_c, outcome
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio""").df()
d = tc[(~tc.user_inferred.astype(bool)) & tc.user_id.notna()].copy()
d = d[~d.tool_call_id.isin(set(hook.tool_call_id))]
d = d[d.action_c != "plan_approval"]
d["reject"] = (d.outcome != "ok").astype(int)
print(f"比べる行為(plan_approval 除く) {len(d):,} 件・拒否 {d.reject.sum()} 件", flush=True)

n_calls = d.groupby("user_id").size().rename("n_calls")
d = d.merge(per_user[["user_id", "tier"]], on="user_id", how="inner")
d = d.merge(n_calls, on="user_id", how="left")
d = d[d.tier.isin(["never", "frequent"])].copy()  # 両端だけで比べる(occasional は除く)
d["vol_tier"] = pd.qcut(d.groupby("user_id").n_calls.transform("first"), 3, labels=["少", "中", "多"], duplicates="drop")
d["stratum"] = d.vol_tier.astype(str) + "|" + d.action_c.astype(str)
d["g"] = (d.tier == "frequent").astype(int)
print(f"両端だけ: never {d[d.tier=='never'].user_id.nunique()} 人・frequent {d[d.tier=='frequent'].user_id.nunique()} 人", flush=True)

cmp(d, "reject", "g", "stratum", "user_id", "PAR", "並べる習慣(frequent 対 never)・拒否率", "呼び出し数×行為でそろえる")

# ---------------------------------------------------------------- 副次: hook を一度でも使ったことがある人の割合(層ごと)
hc = hook.merge(tc[["tool_call_id", "user_id", "user_inferred"]].drop_duplicates("tool_call_id"), on="tool_call_id", how="left")
hc = hc[(~hc.user_inferred.astype(bool)) & hc.user_id.notna()]
hook_users = set(hc.user_id)
per_user["used_hook"] = per_user.user_id.isin(hook_users)
print("\n層ごとの hook 採用者の割合(参考値、件数薄い):")
print(per_user.groupby("tier", observed=True).agg(人=("user_id", "nunique"), hook採用=("used_hook", "sum"),
                                                    割合=("used_hook", "mean")), flush=True)

# ---------------------------------------------------------------- 2026-12-10 追記: 補った人(user_inferred)も含めて件数を増やす
pc_all = pd.read_parquet("data/derived/parallel_calls.parquet")
per_user_all = pc_all.groupby("user_id").agg(n_par=("conc_back_5", "size"),
                                              par_rate=("conc_back_5", lambda s: (s >= 1).mean())).reset_index()
nonzero_a = per_user_all.loc[per_user_all.par_rate > 0, "par_rate"]
mid_cut_a = nonzero_a.quantile(0.5)
per_user_all["tier"] = pd.cut(per_user_all.par_rate, [-0.001, 0, mid_cut_a, 1.0], labels=["never", "occasional", "frequent"])
print("\n補った人も含めた並べて走らせる習慣の層:", per_user_all.tier.value_counts().to_dict(), flush=True)

d_all = tc[tc.user_id.notna()].copy()
d_all = d_all[~d_all.tool_call_id.isin(set(hook.tool_call_id))]
d_all = d_all[d_all.action_c != "plan_approval"]
d_all["reject"] = (d_all.outcome != "ok").astype(int)
n_calls_a = d_all.groupby("user_id").size().rename("n_calls")
d_all = d_all.merge(per_user_all[["user_id", "tier"]], on="user_id", how="inner")
d_all = d_all.merge(n_calls_a, on="user_id", how="left")
d_all = d_all[d_all.tier.isin(["never", "frequent"])].copy()
d_all["vol_tier"] = pd.qcut(d_all.groupby("user_id").n_calls.transform("first"), 3, labels=["少", "中", "多"], duplicates="drop")
d_all["stratum"] = d_all.vol_tier.astype(str) + "|" + d_all.action_c.astype(str)
d_all["g"] = (d_all.tier == "frequent").astype(int)
print(f"補った人も含む両端: never {d_all[d_all.tier=='never'].user_id.nunique()} 人・"
      f"frequent {d_all[d_all.tier=='frequent'].user_id.nunique()} 人", flush=True)

cmp(d_all, "reject", "g", "stratum", "user_id", "PAR_ALL", "補った人も含む・並べる習慣(frequent 対 never)・拒否率",
    "呼び出し数×行為でそろえる")

pd.DataFrame(OUT).to_csv("data/derived/habitual_parallelism_style_cmp.csv", index=False)
print("done", flush=True)
