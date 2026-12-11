"""OOO3 (1): 表 eval(時期をずらした評価)の項目の当たりを、同じ人・同じ行為の上で、より強い基準と対で比べる。

何をしたか
  項目: humanmd_method.behavior_items(前半の全場面、X 0.8・M 5、表 eval の「行動」)と、items_recency.py の B(前半の人×行為の
    最後の 5 場面だけ、M 3)。分け方は humanmd_method.split(人ごとにセッションの真ん中)。主は Human.md の項目(人がやる・聞いてから)、
    任せる項目も別に出す。
  後半の場面 S2 = 後半のその人×行為の「起きた」場面(条件 main・master の項目は main のセッションだけ)。S2 が 1 つ以上の項目だけ。
  同じ項目(同じ人・同じ行為・同じ S2)の上で、次の予測を並べる。予測はどれも型(人がやる・聞いてから・任せる)にして、
  当たりは humanmd_eval と同じ決まり(THR: 人がやる h2 ≥ 0.8、聞いてから h2 ≥ 0.5、任せる h2 ≤ 0.2)。
    型にする写し方 cat(r, 行為): commit・push で r ≥ 0.8 → 人がやる、r ≥ 0.5 → 聞いてから、それ以外 → 任せる。
    項目          : 項目の型そのもの
    (a) 前半の率  : その人×行為の前半すべての場面の人が持った割合 h1(条件を見ない、M・持った場面 2 以上の条件もなし)を cat で型に
    (b) 直近 k    : その人×行為の前半の最後の k 場面(k = 3, 5、開始時刻・session_id で並べる)の割合を cat で型に(多数決。k 場面に
                    足りなければあるだけ)
    (c) 多数派    : 行為ごとの前半の全員の場面の割合(humanmd_method.build の多数派と同じ数)を cat で型に。
    (c') 多数派(表 eval の写し方): 同じ数が 0.5 以上なら commit・push は人がやる・ほかは聞いてから、未満なら任せる(表 eval の基準と同じ)
  対の差: 項目ごとに 当たり(項目) − 当たり(基準) を出し、人ごとに平均してから人の平均。人を単位の bootstrap 95% 区間(2000 回、seed 0)。
    正 = 項目が勝つ。予測が食い違う項目の数も出す。
  場面ごとの指標(補い): 後半の各場面の「人が持ったか」を当てる。型が人がやる・聞いてから → 持つと予測、任せる → 持たないと予測した
    正解率(項目ごと → 人ごと → 人の平均)。率を閾値にかけずにそのまま確率として使う Brier(項目は 0/1、基準は h1・直近 k の割合・多数派の割合)。
    差はどちらも「正 = 項目が勝つ」(正解率は 項目 − 基準、Brier は 基準 − 項目)。
使ったデータ: humanmd_method.load() の入力(data/derived/tool_calls_cond.parquet、veto_labels.parquet、ask_units.parquet、
  requested_v2.parquet、data/swe-chat/checkpoints.parquet・commits.parquet)。
出力
  data/derived/strong_baselines.csv        項目の組 × 基準ごとの要約(当たり・対の差と区間・食い違い・場面の正解率・Brier)
  data/derived/strong_baselines_items.csv  項目ごとの予測と当たり
再現(リポジトリ直下。humanmd_method.py の前提がそろっていること)
  docker compose run --rm -T app python analyses/method/strong_baselines.py
  乱数は numpy default_rng(0)、bootstrap は人を単位に 2000 回。場面は (user_id, st, session_id) で並べてから最後の k を取る。
結果(2026-12-04)
  行動の Human.md 項目 234(148 人。表 eval と同じ)。当たり 60.0%。対の差(項目 − 基準、pt [95%]):
    (a) 前半の率 0.0 [0, 0](食い違い 2 項目だけ。行動の項目は人×行為の率を閾値にかけたものなので、型にすれば率と同じ予測になる)、
    (b) 直近 3 −0.6 [−5.7, +4.8]、直近 5 +3.2 [−1.5, +7.6]、(c) 多数派(cat)+8.3 [+0.8, +15.6]、(c') 表 eval の写し方 +20.0 [+13.5, +26.7]。
    場面の正解率: 項目 65.8%、直近 3 は 70.7% で項目が −4.9 [−8.2, −1.7] 負け、多数派には +8.0 [+2.9, +13.0] 勝つ。
    Brier(率をそのまま確率に): 前半の率・直近 k が項目(0/1)より 0.12 小さい(どれも区間は 0 をまたがない)。
  最近 5 場面の項目(300・179 人)58.6%: (a) −0.9 [−3.6, +1.6]、直近 3 −1.3 [−4.9, +2.2]、多数派 +4.9 [−2.4, +11.9](c' +13.8)。
  任せる項目(131・79 人)64.3%: 多数派に +10.9 [+4.7, +17.9]、率・直近 k とは同じ。
  読み: 項目は多数派には勝つが、同じ人の率・直近の多数決と同じ当たりで、それ以上の予測の力は無い(項目は率を読める形にしたもの)。
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import HUMAN, SELF_ACTS, behavior_items, load, split  # noqa: E402

THR = {"人がやる": ("ge", 0.8), "聞いてから": ("ge", 0.5), "任せる": ("le", 0.2)}
NB = 2000
BASES = ["(a) 前半の率", "(b) 直近 3", "(b) 直近 5", "(c) 多数派", "(c') 多数派(表 eval の写し方)"]


def cat(r, A):
    if A in SELF_ACTS and r >= 0.8:
        return "人がやる"
    return "聞いてから" if r >= 0.5 else "任せる"


def cat_eval(r, A):
    return ("人がやる" if A in SELF_ACTS else "聞いてから") if r >= 0.5 else "任せる"


def hit(c, h2):
    op, th = THR[c]
    return float(h2 >= th) if op == "ge" else float(h2 <= th)


def paired_items(items, t1, t2, maj):
    """項目ごとに、項目と基準の予測・当たり・場面の正解率・Brier を出す。t1・t2 は (user_id, st, session_id) で並べておくこと。"""
    g1 = {k: d for k, d in t1.groupby(["user_id", "A"], sort=True)}
    g2 = {k: d for k, d in t2.groupby(["user_id", "A"], sort=True)}
    rows = []
    for r in items.sort_values(["user_id", "何を", "条件"]).itertuples():
        d2 = g2.get((r.user_id, r.何を))
        if d2 is not None and r.条件 == "main・master":
            d2 = d2[d2.main]
        if d2 is None or len(d2) == 0:
            continue
        d1 = g1[(r.user_id, r.何を)]
        y = d2.owned.to_numpy().astype(float)
        h2 = y.mean()
        rates = {"(a) 前半の率": d1.owned.mean(), "(b) 直近 3": d1.owned.tail(3).mean(), "(b) 直近 5": d1.owned.tail(5).mean(),
                 "(c) 多数派": maj[r.何を], "(c') 多数派(表 eval の写し方)": maj[r.何を]}
        preds = {"項目": r.どう確認するか}
        for b, x in rates.items():
            preds[b] = cat_eval(x, r.何を) if b.startswith("(c')") else cat(x, r.何を)
        row = dict(user_id=r.user_id, act=r.何を, cond=r.条件, type=r.どう確認するか, n1=len(d1), n2=len(y), h2=h2)
        for p, c in preds.items():
            ph = 1.0 if c in HUMAN else 0.0
            row[f"pred_{p}"] = c
            row[f"hit_{p}"] = hit(c, h2)
            row[f"acc_{p}"] = (y == ph).mean()
            prob = ph if p == "項目" else rates[p]
            row[f"brier_{p}"] = ((y - prob) ** 2).mean()
            if p != "項目":
                row[f"rate_{p}"] = rates[p]
        rows.append(row)
    return pd.DataFrame(rows)


def boot_users(x, rng):
    x = np.asarray(x, float)
    b = x[rng.integers(0, len(x), (NB, len(x)))].mean(axis=1)
    return x.mean() * 100, np.percentile(b, 2.5) * 100, np.percentile(b, 97.5) * 100


def summarize(P, rng, label):
    """P: paired_items の出力(1 つの項目の組)。基準ごとに対の差。"""
    out = []
    pu = P.groupby("user_id")
    hi_item = pu["hit_項目"].mean()
    acc_item = pu["acc_項目"].mean()
    m_item = boot_users(hi_item, rng)
    for b in BASES:
        dh = pu.apply(lambda g: (g["hit_項目"] - g[f"hit_{b}"]).mean())
        da = pu.apply(lambda g: (g["acc_項目"] - g[f"acc_{b}"]).mean())
        dbr = pu.apply(lambda g: (g[f"brier_{b}"] - g["brier_項目"]).mean())
        hb = pu[f"hit_{b}"].mean()
        m_b = boot_users(hb, rng)
        d = boot_users(dh, rng)
        a = boot_users(da, rng)
        br = boot_users(dbr, rng)
        out.append(dict(組=label, 基準=b, 項目=len(P), 人=P.user_id.nunique(),
                        項目の当たり=m_item[0], 項目lo=m_item[1], 項目hi=m_item[2], 基準の当たり=m_b[0], 基準lo=m_b[1], 基準hi=m_b[2],
                        差=d[0], 差lo=d[1], 差hi=d[2], 食い違い=int((P["pred_項目"] != P[f"pred_{b}"]).sum()),
                        項目だけ当たり=int(((P["hit_項目"] == 1) & (P[f"hit_{b}"] == 0)).sum()),
                        基準だけ当たり=int(((P["hit_項目"] == 0) & (P[f"hit_{b}"] == 1)).sum()),
                        場面正解_項目=acc_item.mean() * 100, 場面正解_基準=pu[f"acc_{b}"].mean().mean() * 100, 場面正解差=a[0], 場面正解差lo=a[1], 場面正解差hi=a[2],
                        Brier_項目=pu["brier_項目"].mean().mean(), Brier_基準=pu[f"brier_{b}"].mean().mean(),
                        Brier差x100=br[0], Brier差lo=br[1], Brier差hi=br[2]))
    return out


def item_sets(t1):
    """表 eval の項目(行動)と items_recency B(最近 5 場面、M 3)。t1 は並べてあること。"""
    a = behavior_items(t1)
    b = behavior_items(t1.groupby(["user_id", "A"]).tail(5), M=3)
    return {"行動(表 eval)": a, "最近 5 場面(items_recency B)": b}


def run_all(t1, t2, rng, prefix=""):
    maj = t1.groupby("A").owned.mean().to_dict()
    S, I = [], []
    for name, it in item_sets(t1).items():
        for sub, sel in [("Human.md の項目", it.どう確認するか.isin(HUMAN)), ("任せる", it.どう確認するか == "任せる")]:
            P = paired_items(it[sel], t1, t2, maj)
            label = f"{prefix}{name}・{sub}"
            I.append(P.assign(組=label))
            S += summarize(P, rng, label)
    return pd.DataFrame(S), pd.concat(I, ignore_index=True), maj


def sort_t(t):
    t = t.copy()
    t["st"] = pd.to_datetime(t.st, utc=True)
    return t.sort_values(["user_id", "A", "st", "session_id"], kind="stable").reset_index(drop=True)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    ses, t, v = load()
    late = split(ses)
    t = sort_t(t)
    t["late"] = t.session_id.map(late).astype(bool)
    t1, t2 = t[~t.late], t[t.late]
    rng = np.random.default_rng(0)
    S, I, maj = run_all(t1, t2, rng)
    S.to_csv("data/derived/strong_baselines.csv", index=False)
    I.to_csv("data/derived/strong_baselines_items.csv", index=False)
    print("前半の多数派の割合:", {k: round(x, 3) for k, x in maj.items()})
    print(S[["組", "基準", "項目", "人", "項目の当たり", "基準の当たり", "差", "差lo", "差hi", "食い違い", "項目だけ当たり", "基準だけ当たり",
             "場面正解_項目", "場面正解_基準", "場面正解差", "場面正解差lo", "場面正解差hi", "Brier差x100", "Brier差lo", "Brier差hi"]].round(1).to_string(index=False))
