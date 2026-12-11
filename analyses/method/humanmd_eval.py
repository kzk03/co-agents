"""NNN3: 前半だけから作った Human.md の項目(humanmd_method.py の手順)を、後半の行動だけで評価する。人のラベルも LLM のラベルも使わない。

何をするか:
  項目と同じ分け方で後半のセッションを取り、セッション × 行為の印(humanmd_method.load の表: 自分で・止めた・聞いて決めた・起きた・人が持った)を使う。
  当たり(精度): 項目 (人, 行為, 条件) ごとに、後半でその行為が「起きた」セッション(条件 main・master なら main のセッションだけ)が
    MIN_N(既定 1)以上あれば評価できる項目とし、人が持ったセッションの割合 h2 を出す。
      人がやる  : h2 ≥ 0.8 なら当たり(commit・push では「人が自分でやった」だけの割合 self2 も別に出す)
      聞いてから: h2 ≥ 0.5 なら当たり(止めた・聞いて人が決めた が、黙って通ったより多い)
      任せる    : h2 ≤ 0.2 なら当たり
    人ごとに Human.md の項目(人がやる・聞いてから)の当たりの割合を出し、人の平均と、人を単位にしたブートストラップの 95% 区間
    (2000 回、seed 0)。項目単位の当たり、h2 の平均、任せる項目の当たりも出す。
  カバー率: 後半の「人が持った」(セッション, 行為)(人が自分で commit・push した/エージェントの重い行為を止めた/聞かれて人が決めた)のうち、
    同じ人・同じ行為に前半から Human.md の項目がある割合(条件 main・master の項目は main のセッションだけを覆う)。
    人ごとの割合の平均(後半に人が持った場面が 1 つ以上ある人)と、ブートストラップ区間、全体をまとめた割合。
  比べる方法: 行動・止めの言葉・合わせる・両方一致・基準 3 つ(全員 push は人がやる/全員 全行為を人に/多数派)。
  感度: X ∈ {0.7, 0.8, 0.9} × M ∈ {3, 5, 8}(分け目 0.5)、分け目 ∈ {1/3, 1/2, 2/3}(X 0.8, M 5)、MIN_N 3、
    止めの言葉の最小セッション 1、頼まれた呼び出し(requested_v2)を人が持ったに含める版。当たりの閾値(0.8 / 0.5 / 0.2)は固定。
  行為ごと・項目の型ごと(人がやる・聞いてから・条件 main・master・条件なし)の内訳(既定の設定)も出す。
使ったデータ: humanmd_method.load() と同じ(tool_calls_cond・veto_labels・ask_units・requested_v2・checkpoints・commits)。
出力: data/derived/humanmd_eval.csv(1 行 = 設定 × 方法 × 行為。列 config, split, X, M, min_n, variant, method, action, ...)
再現: 先に humanmd_method.py と同じ入力を作っておき(項目の parquet は使わず、同じ関数で作り直す)
  docker compose run --rm -T app python analyses/method/humanmd_eval.py
  ブートストラップの seed 0。
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/method")
from humanmd_method import ACT_ORDER, HUMAN, SELF_ACTS, build, load  # noqa: E402

THR = {"人がやる": ("ge", 0.8), "聞いてから": ("ge", 0.5), "任せる": ("le", 0.2)}


def boot(x, B=2000, seed=0):
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    rng = np.random.default_rng(seed)
    m = x[rng.integers(0, len(x), (B, len(x)))].mean(axis=1)
    return x.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)


def evaluate(it, t2, min_n=1):
    """項目に後半の結果をつける。"""
    g = {k: d for k, d in t2.groupby(["user_id", "A"])}
    rows = []
    for r in it.itertuples():
        d = g.get((r.user_id, r.何を))
        if d is not None and r.条件 == "main・master":
            d = d[d.main]
        n2 = 0 if d is None else len(d)
        if n2 < min_n:
            rows.append((n2, np.nan, np.nan, np.nan))
            continue
        h2 = d.owned.mean()
        op, th = THR[r.どう確認するか]
        hold = h2 >= th if op == "ge" else h2 <= th
        rows.append((n2, h2, d.self.mean() if r.何を in SELF_ACTS else np.nan, float(hold)))
    e = it.copy()
    e[["n2", "h2", "self2", "hold"]] = pd.DataFrame(rows, index=it.index)
    return e


def coverage(it, t2):
    h = it[it.どう確認するか.isin(HUMAN)]
    allc = set(zip(h[h.条件 == "—"].user_id, h[h.条件 == "—"].何を))
    mainc = set(zip(h[h.条件 == "main・master"].user_id, h[h.条件 == "main・master"].何を))
    o = t2[t2.owned].copy()
    k = list(zip(o.user_id, o.A))
    o["cov"] = [(x in allc) or ((x in mainc) and m) for x, m in zip(k, o.main)]
    return o


def summarize(e, o, users_eval=None):
    hi = e[e.どう確認するか.isin(HUMAN) & e.hold.notna()]
    pu = hi.groupby("user_id").hold.mean()
    p, plo, phi = boot(pu.values)
    de = e[(e.どう確認するか == "任せる") & e.hold.notna()]
    cu = o.groupby("user_id")["cov"].mean()
    c, clo, chi = boot(cu.values)
    return dict(human_items=int(e.どう確認するか.isin(HUMAN).sum()), human_item_users=e[e.どう確認するか.isin(HUMAN)].user_id.nunique(),
                eval_items=len(hi), eval_users=len(pu), precision_user=p, precision_lo=plo, precision_hi=phi,
                precision_item=hi.hold.mean() if len(hi) else np.nan, h2_mean=hi.h2.mean() if len(hi) else np.nan,
                self2_mean=hi[hi.どう確認するか == "人がやる"].self2.mean() if len(hi) else np.nan,
                delegate_items_eval=len(de), delegate_precision=de.hold.mean() if len(de) else np.nan,
                cov_users=len(cu), owned_events=len(o), coverage_user=c, coverage_lo=clo, coverage_hi=chi,
                coverage_pooled=o["cov"].mean() if len(o) else np.nan)


def run(ses, t, v, config, frac=0.5, X=0.8, M=5, min_n=1, sw_min=2, variant="—", by_action=False):
    it, users1, late = build(ses, t, v, frac, X, M, sw_min)
    tt = t.copy()
    if variant == "頼まれたも人が持った":
        tt["owned"] = tt.owned | tt.req
    t2 = tt[tt.session_id.map(late).astype(bool)]
    out = []
    for m, im in it.groupby("method", sort=False):
        e = evaluate(im, t2, min_n)
        o = coverage(im, t2)
        acts = ["全体"] + (ACT_ORDER if by_action else [])
        for A in acts:
            ee, oo = (e, o) if A == "全体" else (e[e.何を == A], o[o.A == A])
            out.append(dict(config=config, split=frac, X=X, M=M, min_n=min_n, sw_min=sw_min, variant=variant, method=m, action=A,
                            **summarize(ee, oo)))
        if by_action:  # 項目の型ごと(カバー率はその型の項目だけで覆った割合)
            for name, sel in [("型: 人がやる", e.どう確認するか == "人がやる"), ("型: 聞いてから", e.どう確認するか == "聞いてから"),
                              ("型: 条件 main・master", e.条件 == "main・master"), ("型: 条件なし", e.条件 == "—")]:
                out.append(dict(config=config, split=frac, X=X, M=M, min_n=min_n, sw_min=sw_min, variant=variant, method=m, action=name,
                                **summarize(e[sel], coverage(im[sel.values], t2))))
    return pd.DataFrame(out)


if __name__ == "__main__":
    ses, t, v = load()
    res = [run(ses, t, v, "既定", by_action=True)]
    for X in [0.7, 0.8, 0.9]:
        for M in [3, 5, 8]:
            if (X, M) != (0.8, 5):
                res.append(run(ses, t, v, "閾値", X=X, M=M))
    for f in [1 / 3, 2 / 3]:
        res.append(run(ses, t, v, "分け目", frac=f))
    res.append(run(ses, t, v, "評価 MIN_N 3", min_n=3))
    res.append(run(ses, t, v, "止めの言葉 1 セッション", sw_min=1))
    res.append(run(ses, t, v, "頼まれた", variant="頼まれたも人が持った"))
    r = pd.concat(res, ignore_index=True)
    r.to_csv("data/derived/humanmd_eval.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    f = lambda x: f"{x * 100:.0f}" if pd.notna(x) else "—"  # noqa: E731
    show = r.assign(精度=[f"{f(a)} [{f(b)}, {f(c)}]" for a, b, c in zip(r.precision_user, r.precision_lo, r.precision_hi)],
                    カバー=[f"{f(a)} [{f(b)}, {f(c)}]" for a, b, c in zip(r.coverage_user, r.coverage_lo, r.coverage_hi)],
                    項目精度=r.precision_item.map(f), h2=r.h2_mean.map(f), self2=r.self2_mean.map(f), 任せる精度=r.delegate_precision.map(f),
                    カバー全体=r.coverage_pooled.map(f))
    cols = ["method", "human_items", "human_item_users", "eval_items", "eval_users", "精度", "項目精度", "h2", "self2",
            "delegate_items_eval", "任せる精度", "cov_users", "owned_events", "カバー", "カバー全体"]
    d = show[(show.config == "既定")]
    print("== 既定(分け目 0.5, X 0.8, M 5, MIN_N 1)全体")
    print(d[d.action == "全体"][cols].to_string(index=False))
    for m in ["行動", "合わせる", "基準: 多数派", "基準: 全員 全行為を人に"]:
        print(f"== 既定 行為ごと・型ごと: {m}")
        print(d[(d.method == m) & (d.action != "全体")][["action"] + cols[1:]].to_string(index=False))
    for c in ["閾値", "分け目", "評価 MIN_N 3", "止めの言葉 1 セッション", "頼まれた"]:
        print(f"== 感度: {c}")
        dd = show[(show.config == c) & show.method.isin(["行動", "止めの言葉", "合わせる", "基準: 全員 push は人がやる", "基準: 多数派"])]
        print(dd[["split", "X", "M", "method", "human_items", "eval_items", "eval_users", "精度", "h2", "カバー", "カバー全体"]].to_string(index=False))
