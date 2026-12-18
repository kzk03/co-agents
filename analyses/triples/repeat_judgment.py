"""人が同じ判断をもう一度言った場面を、対から取り出した判断どうしの照合で見つける(2026-12-14)。

なぜ
  「人が持ち続けなければならない判断」を、確認画面の有無(64.5% が分からない)に頼らず、人自身の行動で直接見たい。
  例: 「no, do not commit the TODO.md file」→ 10 分後、同じセッションで「never commit the TODO file I said」。
  言葉の正規表現(I said・again)だけで探すと、言い直しの言葉を書かない人を取りこぼし、別の意味の again も拾う。
  そこで **主の印は言葉ではなく、止めごとに取り出した判断(条件 C → 旧 R を 新 A に)の照合** にする:
  同じ人 × リポジトリの 2 つの止めで、同じ目的(条件のプログラム/サブコマンドが重なる)で同じ旧(R が重なる)を却下していれば、
  人は同じ判断をもう一度した。言葉の正規表現は **印の確かめ(言葉の側から見た精度と再現率)** にだけ使う。

定義
  止め: judgment_sort.py と同じコマンドの対(要素の差あり・重複と、セッションのコピーを除く)のうち、旧 R に汎用以外の要素があるもの。
  同じ判断の繰り返し: 同じ人 × リポジトリの止め i(先)と j(後)で
     (R_i − WIDE) ∩ (R_j − WIDE) が空でない、かつ C_i ∩ C_j に P: か S: がある。
     j が i と同じセッションなら「同じセッションで言い直した」(会話に却下が残っているのに破られた)、
     別のセッションなら「後のセッションで言い直した」。
  偽の対照: 同じ人 × リポジトリの止めの組で、j の旧を「別の人 × リポジトリの止めの旧」に入れ替えたとき重なる割合
     (道具の重なりやすさだけで起きる偶然の一致の水準。人 × リポジトリの単位で入れ替える)。
  言葉の確かめ: j の理由に言い直しの言葉(I said・again・already・told you・as I・still・言った・また・前にも)があるか。
     照合で当たった j と当たらなかった j で、その割合を比べる。

出力
  data/derived/triples_repeat.parquet(繰り返しの組)・audit_samples/triples_repeat.tsv(20 件読む用)

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/repeat_judgment.py
"""
import re

import numpy as np
import pandas as pd

OUT = "data/derived"
WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}
AGAIN = re.compile(r"\bI (already )?(said|told|asked|mentioned)\b|\bagain\b|\balready\b|told you|as I |\bstill\b|言った|また|前にも|さっき",
                   re.I)
s = pd.read_parquet(f"{OUT}/triples_judgment_sort.parquet")
s = s[s.R.map(lambda L: any(v not in WIDE for v in L))].copy()
s["Rw"] = s.R.map(lambda L: {v for v in L if v not in WIDE})
s["Cps"] = s.C.map(lambda L: {v for v in L if v[:2] in ("P:", "S:")})
s["again"] = s.norm_reason.fillna("").str.contains(AGAIN)
s = s.sort_values("ts").reset_index(drop=True)
print(f"止め {len(s)}・人 {s.user_id.nunique()}・人×リポジトリ {s.groupby(['user_id','repo_id']).ngroups}")


def pairs(df, Rcol="Rw"):
    out = []
    for _, g in df.groupby(["user_id", "repo_id"]):
        g = g.sort_values("ts")
        rows = list(g.itertuples())
        for a in range(len(rows)):
            for b in range(a + 1, len(rows)):
                i, j = rows[a], rows[b]
                if getattr(i, Rcol) & getattr(j, Rcol) and i.Cps & j.Cps:
                    out.append((i.Index, j.Index))
    return out


P = pairs(s)
rep = pd.DataFrame([{"i": a, "j": b, "same_session": s.session_id[a] == s.session_id[b],
                     "gap_min": (s.ts[b] - s.ts[a]).total_seconds() / 60,
                     "shared": sorted(s.Rw[a] & s.Rw[b]), "user_id": s.user_id[b]} for a, b in P])
js = set(rep.j) if len(rep) else set()
s["repeat_j"] = s.index.isin(js)
print(f"\n同じ判断の繰り返し(組){len(rep)}・言い直した止め {len(js)}・人 {rep.user_id.nunique() if len(rep) else 0}")
if len(rep):
    print(f"  同じセッションで言い直した組 {rep.same_session.sum()}・後のセッション {(~rep.same_session).sum()}・間隔の中央値 {rep.gap_min.median():.0f} 分")
    print("  よく出る旧:", pd.Series([x for L in rep.shared for x in L]).value_counts().head(10).to_dict())

# 偽の対照: 人×リポジトリ単位で旧 R を別の単位のものと入れ替える(束ね方を壊す)
rng = np.random.default_rng(0)
units = s.groupby(["user_id", "repo_id"]).ngroup()
null = []
for k in range(50):
    perm = rng.permutation(units.max() + 1)
    donor = {u: s.Rw[units == perm[u]].tolist() for u in range(units.max() + 1)}
    sh = s.copy()
    Rn = []
    for u, g in sh.groupby(units):
        d = donor[u]
        Rn += [(idx, d[n % len(d)]) for n, idx in enumerate(g.index)]
    sh["Rn"] = pd.Series(dict(Rn))
    null.append(len({b for _, b in pairs(sh, "Rn")}))
print(f"  偽の対照(旧を別の人×リポジトリのものと入れ替え 50 回): 言い直した止め 平均 {np.mean(null):.1f}・最大 {max(null)}(本物 {len(js)})")

# 言葉の確かめ
hit, miss = s[s.repeat_j], s[~s.repeat_j]
print(f"\n言い直しの言葉がある割合: 照合で当たった止め {hit.again.mean():.1%}({hit.again.sum()}/{len(hit)})・当たらなかった止め {miss.again.mean():.1%}({miss.again.sum()}/{len(miss)})")
rep.assign(shared=rep.shared.map(" ".join)).to_parquet(f"{OUT}/triples_repeat.parquet", index=False)
z = rep.sample(min(20, len(rep)), random_state=0) if len(rep) else rep
pd.DataFrame([{"先の理由": str(s.norm_reason[r.i])[:100], "後の理由": str(s.norm_reason[r.j])[:100], "同じセッション": r.same_session,
               "間隔(分)": round(r.gap_min), "重なった旧": " ".join(r.shared[:3]), "先の却下": str(s.rej_cmd[r.i])[:80],
               "後の却下": str(s.rej_cmd[r.j])[:80], "判定": ""} for r in z.itertuples()]).to_csv(
    f"{OUT}/audit_samples/triples_repeat.tsv", sep="\t", index=False)
