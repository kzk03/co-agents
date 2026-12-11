"""2026-12-11: 「止める癖」は人に張り付いているか(主張 107 と同じ型を、止めに当てる)。

なぜ
  主張 107 で「md に誰が決めるかを書くかどうかは人の習慣」(同じ著者の中の一致 90.2% 対 偶然 68.2%)と分かった。
  **止めるかどうか**も人の癖なら、「人がやるべきこと」は**人によって違う**ことになり、
  仕組みの側は「一般の人」を仮定できない。処方の書き方が変わる。
  主張 108 で**確認モードで止める率がほぼ決まる**と分かっているので、モードを必ずそろえる。

やったこと
  人ごとにセッションを**奇数番目 / 偶数番目**に割り、それぞれの止める率を出す
  (split-half。同じ人の中で時期も混ざるように、時刻順に並べて交互に割る)。
  率は**確認モードと行為をそろえた**もの(主張 108 の交絡を落とす)。
  2 つの半分の**順位相関(Spearman)**を人をまたいで取る。
  **偶然の水準**: セッションを人の間でシャッフルして同じことをする(200 回)。
  比べる対象として、判断でない指標(**read の割合**)でも同じことをする ——
  これは習慣として安定するはずなので、「安定する = 判断だから」とは言えないことの確認になる。

出力
  data/derived/stop_is_personal.csv

再現手順
  docker compose run --rm -T app python analyses/mdstop/stop_is_personal.py(約 5 分)
"""
import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

calls = con.sql("""select session_id, user_id, tool_call_id, action, perm_mode, timestamp as ts
                   from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and timestamp is not null and user_id is not null""").df()
calls["ts"] = pd.to_datetime(calls.ts, utc=True).dt.tz_localize(None)
stop = con.sql("""select distinct session_id, tool_call_id from 'data/derived/veto_labels.parquet'
                  where not is_entireio and label_k3 is not null""").df()
calls["止め"] = calls.set_index(["session_id", "tool_call_id"]).index.isin(
    stop.set_index(["session_id", "tool_call_id"]).index).astype(float)
calls["read率"] = (calls.action == "read").astype(float)
ses = (calls.groupby(["user_id", "session_id"])
       .agg(開始=("ts", "min"), 呼び出し=("ts", "size")).reset_index())
ses = ses[ses.呼び出し >= 20].copy()
n = ses.groupby("user_id").size()
keep = n[n >= 4].index
ses = ses[ses.user_id.isin(keep)].copy()
calls = calls[calls.session_id.isin(set(ses.session_id))].copy()
print(f"== 人 {ses.user_id.nunique():,}・セッション {len(ses):,}(20 呼び出し以上・1 人 4 セッション以上)==")
print(f"  止め {int(calls.止め.sum()):,}")

ses = ses.sort_values(["user_id", "開始"])
ses["半分"] = ses.groupby("user_id").cumcount() % 2
H = dict(zip(ses.session_id, ses.半分))
calls["半分"] = calls.session_id.map(H)

# 確認モードと行為をそろえた率
WT = calls.groupby(["action", "perm_mode"]).size()
WT = WT / WT.sum()


def rate(d, col):
    g = d.groupby(["user_id", "半分", "action", "perm_mode"], observed=True)[col].agg(["sum", "count"])
    g["w"] = WT.reindex(pd.MultiIndex.from_arrays(
        [g.index.get_level_values("action"), g.index.get_level_values("perm_mode")])).values
    g["w"] = g.w.fillna(0)
    g["r"] = g["sum"] / g["count"]
    o = (g.groupby(level=["user_id", "半分"]).apply(
        lambda x: (x.r * x.w).sum() / x.w.sum() if x.w.sum() > 0 else np.nan))
    return o.unstack().dropna()


rows = []
for col, nm in [("止め", "止める率"), ("read率", "[比べ] read の割合")]:
    w = rate(calls, col)
    rho = spearmanr(w[0], w[1]).statistic
    # 偶然の水準: 半分のラベルを人の間でシャッフル
    # 2026-12-11 直し: はじめ user_id を**付け替えて**いたが、それは名前を変えるだけで
    # 束ね方が変わらず、値がまったく同じになっていた(本物 0.450・偽 0.450)。
    # **セッションを人の間で割り直す**(人ごとのセッション数は保つ)のが正しい偶然の水準。
    rng = np.random.default_rng(0)
    sh = []
    sess_owner = ses[["session_id", "user_id"]].copy()
    owners = sess_owner.user_id.values.copy()
    for _ in range(200):
        o2 = rng.permutation(owners)
        m = dict(zip(sess_owner.session_id.values, o2))
        c2 = calls.copy()
        c2["user_id"] = c2.session_id.map(m)
        # 半分の割り当ても新しい人の中で付け直す
        s2 = pd.DataFrame({"session_id": sess_owner.session_id.values, "user_id": o2})
        s2 = s2.merge(ses[["session_id", "開始"]], on="session_id").sort_values(["user_id", "開始"])
        s2["半分"] = s2.groupby("user_id").cumcount() % 2
        c2["半分"] = c2.session_id.map(dict(zip(s2.session_id, s2.半分)))
        try:
            w2 = rate(c2, col)
            if len(w2) >= 20:
                sh.append(spearmanr(w2[0], w2[1]).statistic)
        except Exception:
            continue
    # 人の中のばらつきと人の間のばらつき
    v_between = w.mean(axis=1).var()
    v_within = ((w[0] - w[1]) ** 2 / 2).mean()
    print(f"\n== {nm} ==")
    print(f"  半分どうしの順位相関 rho = {rho:.3f}(人 {len(w):,})")
    print(f"  人をシャッフルしたとき {np.mean(sh):.3f} [{np.percentile(sh,2.5):.3f}, {np.percentile(sh,97.5):.3f}]")
    print(f"  人の間のばらつき {v_between:.3e} ・ 人の中のばらつき {v_within:.3e} "
          f"(比 {v_between/v_within:.2f})")
    rows.append({"指標": nm, "rho": round(rho, 3), "人": len(w),
                 "偶然": round(float(np.mean(sh)), 3),
                 "偶然95%下": round(float(np.percentile(sh, 2.5)), 3),
                 "偶然95%上": round(float(np.percentile(sh, 97.5)), 3),
                 "人の間/人の中": round(float(v_between / v_within), 2)})
t = pd.DataFrame(rows)
print("\n" + t.to_string(index=False))
t.to_csv(f"{OUT}/stop_is_personal.csv", index=False)
print(f"\n{OUT}/stop_is_personal.csv を書いた")
