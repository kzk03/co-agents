"""リポジトリの群(md の有無・スター数・データ内の開発者数)ごとに、止め・取れた判断・md に名前があるかを並べる(2026-12-14 午後、A)。

背景: 12/9 の MTG で「スター数・開発者数・エージェント用 md の有無で、判断をちゃんとしているか・明文化されているかを比べよう」と話した。
     止めの場面から判断を取り出す仕組み(triples_judgments_all、729 対)ができたので、群ごとに並べる。負債は有効な印が無いので扱わない。
何をしたか:
  - 母数: Bash の呼び出し(tool_calls_cond、entireio を除く)。セッションの群は session_defs(開始時に定義ファイルがあるか n_def>0)と
    repositories(stargazers_count・num_contributors_in_dataset)から付ける。
  - 止め = outcome が rejected / interrupted。取れた判断 = triples_judgments_all の対(言葉が差の要素の名前を指したもの)。
  - 率は 1,000 呼び出しあたり。「止めのうち判断が取れた割合」も出す。区間は人を単位の bootstrap 2,000 回・seed 0(プールの率の差)。
  - md の有無は同じ人の中でも比べる(両方の群のセッションがある人。人ごとの率の差の平均)。
  - 明文化: 却下(triples_judgment_map の md_state)と中断(triples_md_return の md_at_stop、開始時に md があるものだけ)で、
    指した要素の名前が止めた時点の md にあった割合を群ごとに出す(名前があっても判断が書かれているとは限らない。主張 220)。
使ったデータ: data/derived/tool_calls_cond.parquet・session_defs.parquet・triples_judgments_all.parquet・triples_judgment_map.parquet・
     triples_md_return.parquet、data/swe-chat/repositories.parquet
出力: data/derived/repo_groups_judgment.csv
再現: docker compose run --rm -T app python analyses/repo_groups/judgment_by_repo.py
"""
import json

import duckdb
import numpy as np
import pandas as pd

c = duckdb.sql("""select session_id, user_id, repo_id, user_inferred, outcome from 'data/derived/tool_calls_cond.parquet'
                  where tool_name = 'Bash' and not coalesce(is_entireio, false)""").df()
sd = pd.read_parquet("data/derived/session_defs.parquet", columns=["session_id", "n_def"])
assert sd.session_id.is_unique
r = pd.read_parquet("data/swe-chat/repositories.parquet", columns=["repo_id", "repo_github_metadata", "num_contributors_in_dataset"])
r["star"] = r.repo_github_metadata.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
n0 = len(c)
c = c.merge(sd, on="session_id", how="left").merge(r[["repo_id", "star", "num_contributors_in_dataset"]], on="repo_id", how="left")
assert len(c) == n0
c["stop"] = c.outcome.isin(["rejected", "interrupted"])

# 取れた判断: セッションごとの件数(呼び出しには結べないものがあるので、セッション単位で数えて足す)
j = pd.read_parquet("data/derived/triples_judgments_all.parquet", columns=["session_id", "source"])
jn = j.groupby("session_id").size()

c["md"] = np.where(c.n_def.isna(), None, np.where(c.n_def > 0, "md あり", "md なし"))
c["スター"] = pd.cut(c.star, [-1, 0, 9, np.inf], labels=["0", "1-9", "10 以上"]).astype(object)
c["開発者"] = np.where(c.num_contributors_in_dataset.isna(), None, np.where(c.num_contributors_in_dataset >= 2, "2 人以上", "1 人"))

rng0 = 0


def per_person(d):
    s = d.groupby(["user_id", "session_id"]).agg(呼び出し=("stop", "size"), 止め=("stop", "sum")).reset_index()
    s["判断"] = s.session_id.map(jn).fillna(0)
    return s.groupby("user_id")[["呼び出し", "止め", "判断"]].sum()


def boot_rate(p, B=2000, seed=0):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(p), (B, len(p)))
    a = p.to_numpy()
    s = a[idx].sum(1)
    return s  # (B, 3)


rows = []
for g in ["md", "スター", "開発者"]:
    for main_only in [True, False]:
        d = c[c[g].notna()]
        if main_only:
            d = d[~d.user_inferred.fillna(False)]
        levels = sorted(d[g].unique())
        bs = {}
        for lv in levels:
            p = per_person(d[d[g] == lv])
            tot = p.sum()
            b = boot_rate(p)
            bs[lv] = b
            rows.append(dict(群=g, 主な集計=main_only, 区分=lv, 人=len(p), セッション=d[d[g] == lv].session_id.nunique(),
                             呼び出し=int(tot.呼び出し), 止め=int(tot.止め), 判断=int(tot.判断),
                             止め率=1000 * tot.止め / tot.呼び出し,
                             止め率_lo=np.percentile(1000 * b[:, 1] / b[:, 0], 2.5), 止め率_hi=np.percentile(1000 * b[:, 1] / b[:, 0], 97.5),
                             判断率=1000 * tot.判断 / tot.呼び出し,
                             判断率_lo=np.percentile(1000 * b[:, 2] / b[:, 0], 2.5), 判断率_hi=np.percentile(1000 * b[:, 2] / b[:, 0], 97.5),
                             止めのうち判断=tot.判断 / tot.止め,
                             止めのうち判断_lo=np.percentile(b[:, 2] / b[:, 1], 2.5), 止めのうち判断_hi=np.percentile(b[:, 2] / b[:, 1], 97.5)))
t = pd.DataFrame(rows)
pd.set_option("display.width", 250)
show = t[t.主な集計].copy()
for k in ["止め率", "判断率"]:
    show[k] = show.apply(lambda x: f"{x[k]:.2f} [{x[k+'_lo']:.2f}, {x[k+'_hi']:.2f}]", axis=1)
show["止めのうち判断"] = show.apply(lambda x: f"{100*x['止めのうち判断']:.1f}% [{100*x['止めのうち判断_lo']:.1f}, {100*x['止めのうち判断_hi']:.1f}]", axis=1)
print("■ 群ごと(補っていない人だけ。率は 1,000 Bash 呼び出しあたり)")
print(show[["群", "区分", "人", "セッション", "呼び出し", "止め", "判断", "止め率", "判断率", "止めのうち判断"]].to_string(index=False))
alt = t[~t.主な集計]
print("\n■ 補った人も入れた版(率だけ)")
print(alt.assign(止め率=alt.止め率.round(2), 判断率=alt.判断率.round(2), 止めのうち判断=(100 * alt.止めのうち判断).round(1))[
    ["群", "区分", "人", "止め", "判断", "止め率", "判断率", "止めのうち判断"]].to_string(index=False))

# 同じ人の中: md あり/なし
d = c[c.md.notna() & ~c.user_inferred.fillna(False)]
pp = {lv: per_person(d[d.md == lv]) for lv in ["md あり", "md なし"]}
both = pp["md あり"].index.intersection(pp["md なし"].index)
print(f"\n■ 同じ人の中(md あり・なし両方のセッションがある {len(both)} 人。人ごとの率の差 あり − なし の平均)")
rng = np.random.default_rng(0)
for k in ["止め", "判断"]:
    dd = (1000 * pp["md あり"].loc[both, k] / pp["md あり"].loc[both, "呼び出し"]) - (1000 * pp["md なし"].loc[both, k] / pp["md なし"].loc[both, "呼び出し"])
    b = [dd.iloc[rng.integers(0, len(dd), len(dd))].mean() for _ in range(2000)]
    print(f"  {k}率の差 {dd.mean():+.2f}‰ [{np.percentile(b, 2.5):+.2f}, {np.percentile(b, 97.5):+.2f}]  (中央値 {dd.median():+.2f})")

# 明文化: 指した名前が止めた時点の md にあったか
jm = pd.read_parquet("data/derived/triples_judgment_map.parquet", columns=["session_id", "user_id", "md_state"])
jm = jm[jm.md_state != "md なし"].assign(名前あり=lambda x: x.md_state == "md あり・名前あり", 種類="却下")
mr = pd.read_parquet("data/derived/triples_md_return.parquet", columns=["session_id", "user_id", "md_exists_stop", "md_at_stop"])
mr = mr[mr.md_exists_stop].assign(名前あり=lambda x: x.md_at_stop, 種類="中断")
mm = pd.concat([jm[["session_id", "user_id", "名前あり", "種類"]], mr[["session_id", "user_id", "名前あり", "種類"]]])
srep = c.drop_duplicates("session_id").set_index("session_id")[["スター", "開発者"]]
mm = mm.join(srep, on="session_id")
print("\n■ 止めた時点に md があった判断で、指した名前が md にあった割合(却下 + 中断)")
out2 = []
for g in ["スター", "開発者"]:
    for lv, x in mm[mm[g].notna()].groupby(g):
        pu = x.groupby("user_id").名前あり.agg(["sum", "size"])
        rng = np.random.default_rng(0)
        b = [pu.iloc[i].sum() for i in [rng.integers(0, len(pu), len(pu)) for _ in range(2000)]]
        b = [s["sum"] / s["size"] for s in b]
        out2.append(dict(群=g, 区分=lv, 判断=len(x), 人=len(pu), 名前あり=int(x.名前あり.sum()),
                         割合=f"{100*x.名前あり.mean():.1f}% [{100*np.percentile(b, 2.5):.1f}, {100*np.percentile(b, 97.5):.1f}]"))
print(pd.DataFrame(out2).to_string(index=False))
t.to_csv("data/derived/repo_groups_judgment.csv", index=False)

# 差の区間: 止めのうち判断が取れた割合(スター 10 以上 − 0、開発者 2 人以上 − 1 人、md あり − なし)。人を単位に群ごとに独立に引き直す
print("\n■ 止めのうち判断が取れた割合の差(人を単位の bootstrap)")
d = c[~c.user_inferred.fillna(False)]
for g, a, b_ in [("スター", "10 以上", "0"), ("スター", "1-9", "0"), ("開発者", "2 人以上", "1 人"), ("md", "md あり", "md なし")]:
    pa, pb = per_person(d[d[g] == a]), per_person(d[d[g] == b_])
    ba, bb = boot_rate(pa, seed=1), boot_rate(pb, seed=2)
    diff = ba[:, 2] / ba[:, 1] - bb[:, 2] / bb[:, 1]
    pt = pa.判断.sum() / pa.止め.sum() - pb.判断.sum() / pb.止め.sum()
    print(f"  {g} {a} − {b_}: {100*pt:+.1f}pt [{100*np.percentile(diff, 2.5):+.1f}, {100*np.percentile(diff, 97.5):+.1f}]")

# 交絡の確かめ: 止めの直後の人の言葉が英語以外(かな・漢字・ハングル)か。名前の一致は英語以外で取りにくい(主張 225)
v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["session_id", "reason_text"]).rename(columns={"reason_text": "norm_reason"})
v = v[v.norm_reason.notna()]
v["非英語"] = v.norm_reason.str.contains(r"[぀-ヿ一-鿿가-힯]")
v = v.join(srep, on="session_id").merge(c.drop_duplicates("session_id")[["session_id", "md"]], on="session_id", how="left")
print("\n■ 却下の理由の言葉が英語以外の割合(群ごと)")
for g in ["スター", "開発者", "md"]:
    print("  ", g, v[v[g].notna()].groupby(g).非英語.agg(["size", "mean"]).assign(mean=lambda x: (100 * x["mean"]).round(1)).to_dict("index"))

# 英語以外の言葉を一度でも書いた人(却下の理由・中断の後の発話)を除いて、差を出し直す
ic = pd.read_parquet("data/derived/interrupt_corrections.parquet", columns=["user_id", "norm_reason"])
vu = pd.read_parquet("data/derived/veto_labels.parquet", columns=["user_id", "reason_text"]).rename(columns={"reason_text": "norm_reason"})
w = pd.concat([ic, vu]).dropna()
nonen = set(w[w.norm_reason.str.contains(r"[぀-ヿ一-鿿가-힯]")].user_id)
print(f"\n■ 英語以外の言葉を書いたことのある {len(nonen)} 人を除いた版")
d = c[~c.user_inferred.fillna(False) & ~c.user_id.isin(nonen)]
for g, a, b_ in [("スター", "10 以上", "0"), ("スター", "1-9", "0"), ("開発者", "2 人以上", "1 人"), ("md", "md あり", "md なし")]:
    pa, pb = per_person(d[d[g] == a]), per_person(d[d[g] == b_])
    ba, bb = boot_rate(pa, seed=1), boot_rate(pb, seed=2)
    diff = ba[:, 2] / ba[:, 1] - bb[:, 2] / bb[:, 1]
    ra, rb = pa.判断.sum() / pa.止め.sum(), pb.判断.sum() / pb.止め.sum()
    print(f"  {g} {a}({len(pa)} 人・止め {int(pa.止め.sum())}) {100*ra:.1f}% − {b_}({len(pb)} 人・止め {int(pb.止め.sum())}) {100*rb:.1f}%: "
          f"{100*(ra-rb):+.1f}pt [{100*np.percentile(diff, 2.5):+.1f}, {100*np.percentile(diff, 97.5):+.1f}]")
