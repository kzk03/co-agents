"""2026-12-10: hook を書いた(使い始めた)後、その人自身が確認画面で拒否する率は下がるか(hook は人の手の代わりになるか)。

背景
  claims #54(hook 検出の訂正)・#64(hook の中身の分類)で、本物の hook(信頼できる検出 `PreToolUse:%hook%`)は
  58.8% が file_edit を止め、31/51 人が同じ 1 つのセキュリティ指導プラグインを広く使っていると分かった。
  [[書いた決まりの効き目]](md に書いた規則)は「人に判断を残す規則」は効かないと示したが、hook(機械的に実行で
  止める仕組み)についてはまだ確かめていない([[決まりの 3 種]]・[[hook検出の誤検出を直した]] の次の問い)。
  仕組みに任せた分だけ、その人自身の手での拒否(確認画面での reject)は減るのか——「薄まった見張りを何が
  埋めるか」(WWW4 の次の問い)への直接の答えになる。

何をしたか
  信頼できる hook 検出(`PreToolUse:` で始まり `hook` を含む)で、hook が初めて発火した時刻を人ごとに取り
  (`hook_start`)、以後その人がどれだけ自分で拒否するかを比べた。
  比べる行為は plan_approval(計画の承認・やり直し。拒否率が元々 6〜7 割と別種の判断で、hook が止める対象
  とは重ならない)を除いた全行為。拒否 = outcome <> 'ok'(hook_content.py と同じ定義)、hook 自身が止めた
  呼び出しは拒否から除く(二重に数えない)。
  (A) 実物: hook_start を境にした、その人自身の中の前後比べ(人を単位の bootstrap、cluster=stratum=user_id)。
  (B) 偽の対照: hook を一度も使っていない人で、同じ行為の集合を自分の呼び出しの時刻の中央値で前後に割り、
      同じ比べをする(hook が無くても「使い込むほど拒否が減る」という一般の慣れが起きていないかを見る)。
  (C) 差の差: (A) − (B) を、2 つの独立な bootstrap 系列を要素ごとに引いて出す(2 群は別人なので独立)。
  2026-12-10 追記: (A)(B)(C) は MDE が点推定と同程度で決められなかったため、「補った人(user_inferred)も
  含めた版も併記する」という既存の決まりに沿い、(D)(E)(F) として同じ比べを user_inferred を外さずに
  やり直した(hook 採用者 39 人 → 51 人、全体 479 人 → 557 人)。

使ったデータ
  data/swe-chat/conversations.parquet(hook の発火検出)、data/derived/tool_calls_cond.parquet

出力
  data/derived/hook_adoption_effect_cmp.csv

再現手順
  docker compose run --rm -T app python analyses/hooks/hook_adoption_effect.py(数分)
"""
import duckdb
import numpy as np
import pandas as pd

SEED, B, K_MDE = 0, 2000, 1.96 + 0.84
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
OUT = []


def boot_diff(d, y, g, stratum, cluster, rng_local):
    """g=1-g=0 の層の中の差を返す。(点推定, 元の率, 2000回のbootstrap系列)。cmp 系のコピー。"""
    d = d[d[y].notna() & d[g].notna() & d[stratum].notna() & d[cluster].notna()].copy()
    if stratum == cluster:
        d["_s"] = d[stratum]
        stratum = "_s"
    d = d.sort_values([cluster, stratum, g])
    a = d.groupby([cluster, stratum, g])[y].agg(["size", "sum"]).reset_index()
    used0 = a.groupby(stratum)[g].transform("nunique") == 2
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
    bs = np.array([est(rng_local.multinomial(nC, np.ones(nC) / nC).astype(float)) for _ in range(B)])
    au = a[used0]
    meta = dict(n_1=int(au[au[g].astype(int) == 1]["size"].sum()), k_1=int(au[au[g].astype(int) == 1]["sum"].sum()),
                n_0=int(au[au[g].astype(int) == 0]["size"].sum()), k_0=int(au[au[g].astype(int) == 0]["sum"].sum()),
                人=int(a.loc[used0, cluster].nunique()))
    return pt, base, bs[:, 0], meta


def report(name, pt, base, bd, meta, scale=100.0, unit="pt(%)"):
    bd = bd[~np.isnan(bd)]
    se = bd.std(ddof=1)
    row = dict(比べ=name, 尺度=unit, **meta, もとの率=base * scale, 差=pt * scale,
               lo95=np.percentile(bd, 2.5) * scale, hi95=np.percentile(bd, 97.5) * scale,
               比=1 + pt / base if base > 0 else np.nan, SE=se * scale, MDE=K_MDE * se * scale)
    OUT.append(row)
    print(f"  {name}: もと {row['もとの率']:.3f}{unit} 差 {row['差']:+.3f} [{row['lo95']:+.3f}, {row['hi95']:+.3f}] "
          f"比 {row['比']:.2f} MDE {row['MDE']:.3f} n {row['k_1']}/{row['n_1']} 対 {row['k_0']}/{row['n_0']} 人 {row['人']}",
          flush=True)
    return row


# ---------------------------------------------------------------- hook の発火と、拒否のもと
hook = con.sql("""select distinct tool_call_id, timestamp from 'data/swe-chat/conversations.parquet'
                   where agent = 'Claude Code' and turn_type = 'tool_result' and tool_call_id is not null
                     and content like 'PreToolUse:%hook%' and timestamp is not null""").df()
tc = con.sql("""select tool_call_id, user_id, user_inferred, action_c, timestamp, outcome
                from 'data/derived/tool_calls_cond.parquet' where not is_entireio and timestamp is not null""").df()
tcd_full = tc.drop_duplicates("tool_call_id")
hc = hook.merge(tcd_full[["tool_call_id", "user_id", "user_inferred"]], on="tool_call_id", how="left")
assert len(hc) == len(hook), "join で hook の行数が増えた"
hc = hc[(~hc.user_inferred.astype(bool)) & hc.user_id.notna()]
hook_start = hc.groupby("user_id").timestamp.min().rename("hook_start")
hook_users = set(hc.user_id)
print(f"hook(信頼できる検出) {len(hook):,} 件・補っていない採用者 {len(hook_start)} 人", flush=True)

d = tc[(~tc.user_inferred.astype(bool)) & tc.user_id.notna()].copy()
d = d[~d.tool_call_id.isin(set(hook.tool_call_id))]  # hook 自身による reject は人の拒否から除く
d = d[d.action_c != "plan_approval"]  # 別種の判断(承認/やり直し)。拒否率が別次元なので除く
d["reject"] = (d.outcome != "ok").astype(int)
print(f"比べる行為(plan_approval 除く) {len(d):,} 件・拒否 {d.reject.sum()} 件", flush=True)

# ---------------------------------------------------------------- (A) 実物: hook 採用者の前後
real = d.merge(hook_start, on="user_id", how="inner")
real["after"] = (real.timestamp > real.hook_start).astype(int)
pt_r, base_r, bd_r, meta_r = boot_diff(real, "reject", "after", "user_id", "user_id", rng)
report("(A) hook 採用者・自分の中の前後(hook_start 境)", pt_r, base_r, bd_r, meta_r)

# ---------------------------------------------------------------- (B) 偽の対照: hook 無しの人・自分の時刻の中央値で前後
no_hook = d[~d.user_id.isin(hook_users)].copy()
mid = no_hook.groupby("user_id").timestamp.median().rename("mid")
no_hook = no_hook.merge(mid, on="user_id")
no_hook["after"] = (no_hook.timestamp > no_hook.mid).astype(int)
pt_p, base_p, bd_p, meta_p = boot_diff(no_hook, "reject", "after", "user_id", "user_id", rng)
report("(B) 偽の対照・hook 無しの人・自分の時刻の中央値で前後", pt_p, base_p, bd_p, meta_p)

# ---------------------------------------------------------------- (C) 差の差
did = bd_r - bd_p
row = dict(比べ="(C) (A) − (B)(差の差)", 尺度="pt(%)", n_1=meta_r["n_1"], k_1=meta_r["k_1"],
           n_0=meta_p["n_1"], k_0=meta_p["k_1"], 人=meta_r["人"] + meta_p["人"],
           もとの率=np.nan, 差=(pt_r - pt_p) * 100,
           lo95=np.percentile(did, 2.5) * 100, hi95=np.percentile(did, 97.5) * 100,
           比=np.nan, SE=did.std(ddof=1) * 100, MDE=K_MDE * did.std(ddof=1) * 100)
OUT.append(row)
print(f"  (C) 差の差: {row['差']:+.3f} [{row['lo95']:+.3f}, {row['hi95']:+.3f}] (pt%) MDE {row['MDE']:.3f}", flush=True)

# ---------------------------------------------------------------- (D)(E)(F) 2026-12-10 追記: 補った人(user_inferred)も含めて件数を増やす
hook_all = hook.merge(tcd_full[["tool_call_id", "user_id"]], on="tool_call_id", how="left")
assert len(hook_all) == len(hook), "join で hook の行数が増えた(補った人を含む版)"
hook_start_all = hook_all[hook_all.user_id.notna()].groupby("user_id").timestamp.min().rename("hook_start")
hook_users_all = set(hook_start_all.index)
print(f"\n補った人も含めた hook 採用者 {len(hook_start_all)} 人(非補完は {len(hook_start)} 人)", flush=True)

d_all = tc[tc.user_id.notna()].copy()
d_all = d_all[~d_all.tool_call_id.isin(set(hook.tool_call_id))]
d_all = d_all[d_all.action_c != "plan_approval"]
d_all["reject"] = (d_all.outcome != "ok").astype(int)

real_all = d_all.merge(hook_start_all, on="user_id", how="inner")
real_all["after"] = (real_all.timestamp > real_all.hook_start).astype(int)
pt_ra, base_ra, bd_ra, meta_ra = boot_diff(real_all, "reject", "after", "user_id", "user_id", rng)
report("(D) 補った人も含む・hook 採用者・自分の中の前後", pt_ra, base_ra, bd_ra, meta_ra)

no_hook_all = d_all[~d_all.user_id.isin(hook_users_all)].copy()
mid_all = no_hook_all.groupby("user_id").timestamp.median().rename("mid")
no_hook_all = no_hook_all.merge(mid_all, on="user_id")
no_hook_all["after"] = (no_hook_all.timestamp > no_hook_all.mid).astype(int)
pt_pa, base_pa, bd_pa, meta_pa = boot_diff(no_hook_all, "reject", "after", "user_id", "user_id", rng)
report("(E) 補った人も含む・偽の対照・hook 無しの人", pt_pa, base_pa, bd_pa, meta_pa)

did_a = bd_ra - bd_pa
row = dict(比べ="(F) 補った人も含む・(D) − (E)(差の差)", 尺度="pt(%)", n_1=meta_ra["n_1"], k_1=meta_ra["k_1"],
           n_0=meta_pa["n_1"], k_0=meta_pa["k_1"], 人=meta_ra["人"] + meta_pa["人"],
           もとの率=np.nan, 差=(pt_ra - pt_pa) * 100,
           lo95=np.percentile(did_a, 2.5) * 100, hi95=np.percentile(did_a, 97.5) * 100,
           比=np.nan, SE=did_a.std(ddof=1) * 100, MDE=K_MDE * did_a.std(ddof=1) * 100)
OUT.append(row)
print(f"  (F) 補った人も含む・差の差: {row['差']:+.3f} [{row['lo95']:+.3f}, {row['hi95']:+.3f}] (pt%) MDE {row['MDE']:.3f}", flush=True)

pd.DataFrame(OUT).to_csv("data/derived/hook_adoption_effect_cmp.csv", index=False)
print("done", flush=True)
