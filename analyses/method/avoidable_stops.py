"""VVV1: 前半だけから作った Human.md(行動の項目)にエージェントが従っていたら、後半の止め(確認画面での拒否)のうちいくつが
起きずに済み、代わりにいくつ聞く手間が増えるか。手間の見積もりで、人のラベルは使わない。

何をするか:
  humanmd_method.load() と build()(分け目 0.5、X 0.8、M 5)をそのまま使う。項目は method="行動" のもの。
  後半のセッションで、重い 6 行為(commit・push・PR 作成・merge・deploy/publish・削除)について:
    止め   = veto_labels のエージェントの呼び出しへの拒否(label_k3 が 除外 でないもの)の件数
    黙って通った = ask_units の「聞かずに通った」の件数(silent)
  人・行為(条件 main・master の項目は main のセッションだけ)に「人がやる」「聞いてから」の項目があれば「覆われる」とする。
    覆われる止め: 項目に従えばエージェントは実行しない(人がやる)か先に聞く(聞いてから)ので、拒否は起きずに済む(上限の見積もり)。
    増える聞き: 覆われる行為で黙って通った回数(人がやる 項目では、エージェントが実行しない代わりに人がやる手間)。
  比べる基準(全員に同じ規則):
    全行為を聞いてから: 後半のすべての止めが覆われ、すべての黙って通った回数が聞きに変わる
    全員 push は人がやる: push だけ
  「任せる」の項目がある行為の止め(項目に従うと止めが残る)も数える。
  手間の換算: 止め 1 回 = 止めてから再開までの中央値 1.6 分(前の分析 effort)、聞き 1 回 = 「はい」だけの問いに答えるまで 0.66 分。
使ったデータ: humanmd_method.load() と同じ(tool_calls_cond・veto_labels・ask_units・requested_v2・checkpoints・commits)。
出力: data/derived/avoidable_stops.csv(方法 × 行為の 覆われる止め・増える聞き)
再現: humanmd_method.py と同じ前提で docker compose run --rm -T app python analyses/method/avoidable_stops.py(乱数なし)
結果(2026-12-03): 行動の項目 370(人がやる 120・聞いてから 118・任せる 132)。後半 3,907 セッション・415 人の重い行為の止めは 102 件(41 人)。
  そのうち前半の「人がやる・聞いてから」の項目に覆われるのは 1 件(push)。覆われる行為で黙って通ったのは 1,001 回。
  全員 全行為を聞いてから なら 102 件すべて覆うが、黙って通った 24,043 回が聞きに変わる(止め 1 件あたり 236 回)。
  2026-12-04 追加: 中断 71 件(覆われる 8)。後半にエージェントが実行しようとしたときの止め(拒否+中断)の率(‰、人の平均 [95%])は
  前半の型 人がやる 4.3 [1.4, 8.0](52 人)、聞いてから 3.5 [0.8, 7.5](76)、任せる 6.1 [2.2, 10.8](80)、項目なし 13.5 [8.6, 19.1](364)。
  まとめた率では 人がやる 13.0 が最も高いが少数の人による。出力 avoidable_stops_friction.csv。
"""
import sys

import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import ACT_ORDER, HUMAN, build, load  # noqa: E402

STOP_MIN, ASK_MIN = 1.6, 0.66
ses, t, v = load()
it, users1, late = build(ses, t, v)
B = it[it.method == "行動"].copy()
print("行動の項目:", len(B), " 型:", B["どう確認するか"].value_counts().to_dict(), " 条件:", B["条件"].fillna("なし").value_counts().to_dict())
t2 = t[t.session_id.map(late).astype(bool) & t.user_id.isin(users1)].copy()
print("後半(前半にもセッションのある人):", t2.session_id.nunique(), "セッション /", t2.user_id.nunique(), "人")


def cond_ok(cond, main):
    c = "" if pd.isna(cond) else str(cond)
    return (not c or c in ("なし", "-")) or bool(main)


def covered(df, items, types):
    it2 = items[items["どう確認するか"].isin(types)]
    keys = {}
    for r in it2.itertuples():
        keys.setdefault((r.user_id, r.何を), []).append(r.条件)
    return [any(cond_ok(c, m) for c in keys.get((u, a), [])) if (u, a) in keys else False
            for u, a, m in zip(df.user_id, df.A, df.main)]


# 2026-12-03 追加: 中断(ターンの途中で人が止めた。直前の呼び出しの行為が重い 6 行為のもの)も数える。turn_interrupts.parquet の action
from humanmd_method import ACTS  # noqa: E402
ti = pd.read_parquet("data/derived/turn_interrupts.parquet", columns=["session_id", "action"])
ti["A"] = ti.action.map(ACTS)
ti = ti[ti.A.notna()].groupby(["session_id", "A"]).size().rename("interrupted").reset_index()
t2 = t2.merge(ti, on=["session_id", "A"], how="left")
t2["interrupted"] = t2.interrupted.fillna(0)
print("後半の中断(重い行為の直後):", int(t2.interrupted.sum()), "件 /", t2[t2.interrupted > 0].user_id.nunique(), "人(t に行為の行があるものだけ)")
t2["cov_h"] = covered(t2, B, HUMAN)
t2["cov_d"] = covered(t2, B, {"任せる"})
rows = []
for name, cov in [("行動の Human.md", t2.cov_h), ("全員 全行為を聞いてから", pd.Series(True, index=t2.index)),
                  ("全員 push は人がやる", t2.A == "push"), ("(参考)任せる の項目", t2.cov_d)]:
    for a in ACT_ORDER + ["計"]:
        m = (t2.A == a) if a != "計" else pd.Series(True, index=t2.index)
        rows.append({"method": name, "action": a, "stops_all": int(t2[m].stopped.sum()), "stops_cov": int(t2[m & cov].stopped.sum()),
                     "ints_all": int(t2[m].interrupted.sum()), "ints_cov": int(t2[m & cov].interrupted.sum()),
                     "silent_cov": int(t2[m & cov].silent.sum()), "users_cov": int(t2[m & cov & (t2.stopped > 0)].user_id.nunique())})
R = pd.DataFrame(rows)
R["stop_share"] = R.stops_cov / R.stops_all.where(R.stops_all > 0)
R["min_saved"] = R.stops_cov * STOP_MIN
R["min_added"] = R.silent_cov * ASK_MIN
R["asks_per_stop"] = R.silent_cov / R.stops_cov.where(R.stops_cov > 0)
R.to_csv("data/derived/avoidable_stops.csv", index=False)
pd.set_option("display.width", 220)
print(R.round(2).to_string(index=False))

# ---- 2026-12-04 追加: 項目の型ごとに、後半にエージェントが実行しようとしたときの止め(拒否+中断)の率 ----
# 前半の項目が「人がやる・聞いてから」の人・行為で、エージェントが手を出すと止められやすいか(項目は摩擦を予測するか)。
# 単位: 後半の (セッション, 行為) でエージェントの呼び出しがあるもの。率 = (拒否 + 中断) ÷ 呼び出し。人ごとの率の平均と人を単位にした bootstrap(seed 0)。
import numpy as np  # noqa: E402

typ = {}
for r in B.itertuples():
    typ.setdefault((r.user_id, r.何を), set()).add(r.どう確認するか)


def item_type(u, a):
    s = typ.get((u, a), set())
    return "人がやる" if "人がやる" in s else "聞いてから" if "聞いてから" in s else "任せる" if "任せる" in s else "項目なし"


x = t2[t2.attempt > 0].copy()
x["type"] = [item_type(u, a) for u, a in zip(x.user_id, x.A)]
x["fr"] = x.stopped + x.interrupted
pu = x.groupby(["type", "user_id"]).agg(fr=("fr", "sum"), n_at=("attempt", "sum")).reset_index()
pu["rate"] = pu.fr / pu.n_at
rng = np.random.default_rng(0)
out = []
for ty, g in pu.groupby("type"):
    v = g.rate.to_numpy()
    bs = [rng.choice(v, len(v)).mean() for _ in range(2000)]
    out.append({"type": ty, "users": len(v), "attempts": int(g.n_at.sum()), "stops": int(g.fr.sum()),
                "pooled_permille": g.fr.sum() / g.n_at.sum() * 1000, "user_mean_permille": v.mean() * 1000,
                "lo": np.percentile(bs, 2.5) * 1000, "hi": np.percentile(bs, 97.5) * 1000})
F = pd.DataFrame(out)
F.to_csv("data/derived/avoidable_stops_friction.csv", index=False)
print("\n後半にエージェントが重い行為を実行しようとしたときの止め(拒否+中断)の率(‰)、前半の項目の型ごと:")
print(F.round(1).to_string(index=False))
