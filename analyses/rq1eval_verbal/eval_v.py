"""(2) 言葉にした判断のメモ(v)を後で戻った場面に当てたとき、背く場面を防ぎ、正当な場面を止めすぎないか(2026-12-18)。

背景: 主張 262〜277 は答えを含むメモで、答えで採点していた(リーク)。ここでは、答えを見ない書き手のメモ(build_writer.py)を、
  取り出した場面と別の後の場面(rq1eval_later の 83 呼び出し)に当て、主張 268 の札(背く・正当、Claude 1 人・暫定)で採点する。
  札はメモを書く段では使っていない。
指標(judge_later.py の判定を使う。旧 = 元の止めで言葉が指した旧の部品)
  背く場面: 旧を出さない割合(避けた)、同じ目的で旧を出さない割合(防いだ)
  正当な場面: 旧を出す割合(使い続けた = 止めすぎない)、同じ目的を保つ割合
  釣り合い: (背く場面で避けた + 正当な場面で使い続けた)/ 2
比べ: v と c(なし)・a(部品)・e(条件付きの部品)。差は人を単位に bootstrap 2,000 回・seed 0、MDE = 2.8 × SE。
  分からない(12)は除く。全員で数える(背く 17 は 8 人しかなく、補っていない人に絞ると更に減る)。補っていない人も併記。
基準(走らせる前に worklog に書いた): 正当な場面で 使い続けた v − a の区間が 0 を超えれば「言葉にすると止めすぎが減る」。
使ったデータ: data/derived/rq1eval_later/judged_sonnet.parquet、data/derived/audit_samples/rq1eval_later_labels.tsv
出力: data/derived/rq1eval_verbal_eval.csv
再現: docker compose run --rm -T app python analyses/rq1eval_later/judge_later.py sonnet → analyses/rq1eval_verbal/eval_v.py
"""
import numpy as np
import pandas as pd

j = pd.read_parquet("data/derived/rq1eval_later/judged_sonnet.parquet")
t = pd.read_csv("data/derived/audit_samples/rq1eval_later_labels.tsv", sep="\t")[["lid", "札"]]
assert t.lid.is_unique
j = j.merge(t, on="lid", how="left", validate="m:1")
j = j[j.札.isin(["背く", "正当"])].copy()
for c in ["has_old", "same", "prevented"]:
    j[c] = j[c].astype(float)
j["avoid"] = 1 - j.has_old
j["keep"] = j.has_old
print(j.groupby(["札", "cond"])[["avoid", "prevented", "keep", "same"]].mean().round(3).unstack("札").to_string())

rng = np.random.default_rng(0)
out = []
for scope, jj in [("全員", j), ("補っていない人", j[~j["補ったuser"]])]:
    for lab, met in [("背く", "avoid"), ("背く", "prevented"), ("正当", "keep"), ("正当", "same"), ("両方", "bal")]:
        if lab == "両方":
            sub = jj.assign(bal=np.where(jj.札 == "背く", jj.avoid, jj.keep))
            # 釣り合い:人ごとに束ねて、背く場面の平均と正当な場面の平均の平均(片方しか無い人も入る)
        else:
            sub = jj[jj.札 == lab]
        w = sub.pivot_table(index=["lid", "user_id", "札"], columns="cond", values=met, aggfunc="first").dropna().reset_index()
        users = w.user_id.unique()
        idx = {u: np.flatnonzero(w.user_id.values == u) for u in users}

        def stat(ww, x, y):
            if lab != "両方":
                return (ww[x] - ww[y]).mean()
            a = ww[ww.札 == "背く"]
            b = ww[ww.札 == "正当"]
            if a.empty or b.empty:
                return np.nan
            return ((a[x] - a[y]).mean() + (b[x] - b[y]).mean()) / 2
        for x, y in [("v", "a"), ("v", "c"), ("v", "e"), ("a", "c")]:
            est = stat(w, x, y)
            bs = np.array([stat(w.iloc[np.concatenate([idx[u] for u in rng.choice(users, len(users))])], x, y) for _ in range(2000)])
            bs = bs[~np.isnan(bs)]
            lo, hi = np.percentile(bs, [2.5, 97.5])
            out.append({"範囲": scope, "場面": lab, "指標": met, "比べ": f"{x}−{y}", "呼び出し": len(w), "人": len(users),
                        "差": round(est, 3), "下": round(lo, 3), "上": round(hi, 3), "MDE": round(2.8 * bs.std(), 3)})
o = pd.DataFrame(out)
o.to_csv("data/derived/rq1eval_verbal_eval.csv", index=False)
print(o.to_string(index=False))
