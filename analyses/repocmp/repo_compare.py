"""2026-12-10: リポジトリの性質(star・エージェント用 md の有無)で、人の止め方・後の手戻りは違うか。

なぜ
  ユーザー: 「スターの多い少ないで比較できた? 拒否とかの回数、後の手戻りの多さ、md があるかないかでも比較できそう」。
  これまで star では **md の普及率**(主張 60)と **CCC5 の感度**(主張 62)しか見ていない。
  「人目のあるリポジトリでは見張り方が違うのか」「md を持つリポジトリは後の手戻りが少ないのか」は未確認。

何をしたか(すべて記述。因果は言わない)
  単位: リポジトリ(補っていない人の呼び出しが 50 以上、entireio/cli を除く)483 本。
  分け方: star(0 / 1-9 / 10-99 / 100+。repositories.parquet の repo_github_metadata)と
          エージェント用 md の有無(def_additions にそのリポジトリの行があるか)。
  見るもの(すべてリポジトリごとの率):
    止める率        呼び出しのうち、確認画面での拒否 または その直後のすき間の中断(‰)
    拒否だけ / 中断だけ
    自動系モードの割合  perm_mode が auto・bypassPermissions・dontAsk の呼び出しの割合
    頼まれていない重い行為 重い行為のうち requested = false の割合
    後の手戻り      そのリポジトリのセッションが足した行のうち、後のセッションで直された割合(‰)
                   (file_rework_items.parquet の kind。生き残った行が分母)
  **主語を 2 つ出す**(2026-12-10 にユーザーの指摘で足した):
    リポジトリ 1 票 … 「プロジェクトの開発者が」を主語にする。リポジトリごとの率の平均。主にこちらを読む
    呼び出し単位   … 分子と分母を全リポジトリで足してから割る。大きいリポジトリが効く
  どちらも区間は**人を単位の bootstrap 2,000 回**(seed 0。1 人が複数のリポジトリを持つため)。
  あわせて「同じ人の中」の比べも出す(md の有無を両方持つ 26 人、star の区分をまたぐ 39 人)。

**交絡について(大事)**
  md を持つリポジトリは「エージェントを使い込んでいる」リポジトリで(主張 60)、star が高いリポジトリは
  公開されていて人数も多い。どちらも作業の中身・量と絡むので、**この比べは記述であって効果ではない**。
  作業量(呼び出し数の 4 分位)で層をそろえた版も出す。

出力
  data/derived/repo_compare.csv        区分 × 見るもの の値と区間
  data/derived/repo_compare_repos.csv  リポジトリごとの素の値

再現手順
  docker compose run --rm -T app python analyses/repocmp/repo_compare.py(約 3 分)
"""
import json
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "lib")
from concurrency import _ns  # noqa: E402

SEED, B = 0, 2000
OUT = os.environ.get("RC_OUT", "data/derived")
rng = np.random.default_rng(SEED)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
AUTO = ("auto", "bypassPermissions", "dontAsk")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

print("== 読む ==", flush=True)
c = con.sql("""select session_id, user_id, user_inferred, repo_id, timestamp ts, turn_number, tool_call_id,
                      action, outcome, perm_mode, requested
               from 'data/derived/tool_calls_cond.parquet'
               where not is_entireio and timestamp is not null""").df()
c = c[~c.user_inferred].sort_values(["session_id", "ts", "turn_number", "tool_call_id"]).reset_index(drop=True)
ti = con.sql("select session_id, ts from 'data/derived/turn_interrupts.parquet' where ts is not null").df()
base = c.groupby("session_id").apply(lambda g: g.index[0], include_groups=False).to_dict()
cpos = {s: _ns(g.ts) for s, g in c.groupby("session_id")}
hit = []
for s, g in ti.groupby("session_id"):
    arr = cpos.get(s)
    if arr is None:
        continue
    p = np.searchsorted(arr, _ns(g.ts), "left") - 1
    hit.extend((base[s] + p[p >= 0]).tolist())
c["中断"] = 0
c.loc[pd.Index(hit).unique(), "中断"] = 1
c["拒否"] = (c.outcome != "ok").astype(int)
c["止め"] = ((c.拒否 == 1) | (c.中断 == 1)).astype(int)
c["自動系"] = c.perm_mode.isin(AUTO).astype(int)
c["重い"] = c.action.isin(HEAVY).astype(int)
c["頼まれていない重い"] = ((c.重い == 1) & (~c.requested.fillna(False))).astype(int)
print(f"  呼び出し {len(c):,}・リポジトリ {c.repo_id.nunique()}", flush=True)

rp = con.sql("select repo_id, repo_github_metadata m from 'data/swe-chat/repositories.parquet'").df()
rp["star"] = rp.m.map(lambda x: (json.loads(x) or {}).get("stargazers_count") if isinstance(x, str) else None)
mdset = set(con.sql("select distinct repo_id from 'data/derived/def_additions.parquet'").df().repo_id)

print("== 手戻り(リポジトリごと)==", flush=True)
it = con.sql("""select session_id, kind from 'data/derived/file_rework_items.parquet'""").df()
smap = c.groupby("session_id").repo_id.first()
it["repo_id"] = it.session_id.map(smap)
it = it[it.repo_id.notna() & it.kind.isin(["生きている", "手戻り", "14日より後"])]
rw = it.groupby("repo_id").kind.agg(行="size", 手戻り=lambda x: (x == "手戻り").sum()).reset_index()

r = c.groupby("repo_id").agg(呼び出し=("止め", "size"), 人=("user_id", "nunique"),
                             user_id=("user_id", "first"),
                             止め=("止め", "sum"), 拒否=("拒否", "sum"), 中断=("中断", "sum"),
                             自動系=("自動系", "sum"), 重い=("重い", "sum"),
                             頼まれていない重い=("頼まれていない重い", "sum")).reset_index()
r = r[r.呼び出し >= 50].merge(rp[["repo_id", "star"]], on="repo_id", how="left").merge(rw, on="repo_id", how="left")
r["md"] = r.repo_id.isin(mdset)
r["sb"] = pd.cut(r.star, [-1, 0, 9, 99, 10 ** 9], labels=["0", "1-9", "10-99", "100+"])
r["q"] = pd.qcut(r.呼び出し, 4, labels=["少", "中", "多", "最多"])
r.to_csv(f"{OUT}/repo_compare_repos.csv", index=False)
print(f"  リポジトリ {len(r)}(md あり {int(r.md.sum())}・なし {int((~r.md).sum())})", flush=True)

MEAS = [("止める率", "止め", "呼び出し", 1000, "‰"), ("拒否だけ", "拒否", "呼び出し", 1000, "‰"),
        ("中断だけ", "中断", "呼び出し", 1000, "‰"), ("自動系モード", "自動系", "呼び出し", 100, "%"),
        ("頼まれていない重い行為", "頼まれていない重い", "重い", 100, "%"),
        ("後の手戻り", "手戻り", "行", 1000, "‰")]
OUTR = []


def rate(d, num, den, scale, unit="リポジトリ1票"):
    """unit='リポジトリ1票' はリポジトリごとの率の平均、'呼び出し' は合計どうしの比。
    どちらも人を単位に引き直す。"""
    d = d[d[den].fillna(0) > 0].copy()
    if len(d) < 5:
        return None
    u = pd.factorize(d.user_id, sort=True)[0]
    nU = u.max() + 1
    num_v, den_v = d[num].fillna(0).to_numpy(float), d[den].to_numpy(float)
    rate_v = num_v / den_v

    def est(w):
        ww = w[u]
        if unit == "リポジトリ1票":
            return float((rate_v * ww).sum() / ww.sum())
        return float((num_v * ww).sum() / (den_v * ww).sum())

    pt = est(np.ones(nU))
    bs = np.array([est(rng.multinomial(nU, np.ones(nU) / nU).astype(float)) for _ in range(B)])
    return dict(リポジトリ=len(d), 人=int(d.user_id.nunique()), 主語=unit, 値=pt * scale,
                lo95=np.percentile(bs, 2.5) * scale, hi95=np.percentile(bs, 97.5) * scale)


print("== 比べ ==", flush=True)
for nm, num, den, sc, unit in MEAS:
    print(f"-- {nm}({unit})", flush=True)
    for key, col in (("star", "sb"), ("md の有無", "md")):
        for v, g in r.groupby(col, observed=True):
            a = rate(g, num, den, sc, "リポジトリ1票")
            b = rate(g, num, den, sc, "呼び出し")
            if a is None:
                continue
            OUTR.append(dict(見るもの=nm, 分け方=key, 区分=str(v), 尺度=unit, **a))
            OUTR.append(dict(見るもの=nm, 分け方=key, 区分=str(v), 尺度=unit, **b))
            print(f"   {key}={str(v):6s} リポジトリ1票 {a['値']:6.2f} [{a['lo95']:5.2f},{a['hi95']:6.2f}]"
                  f"   呼び出し単位 {b['値']:6.2f} [{b['lo95']:5.2f},{b['hi95']:6.2f}]"
                  f"  ({a['リポジトリ']} repo・{a['人']} 人)", flush=True)
    # 作業量をそろえた md の比べ
    for q, g in r.groupby("q", observed=True):
        for v, gg in g.groupby("md"):
            for un in ("リポジトリ1票", "呼び出し"):
                x = rate(gg, num, den, sc, un)
                if x is None:
                    continue
                OUTR.append(dict(見るもの=nm, 分け方=f"呼び出し数 {q} の中の md", 区分=str(v), 尺度=unit, **x))
pd.DataFrame(OUTR).to_csv(f"{OUT}/repo_compare.csv", index=False)
print("== 終わり ==", flush=True)
