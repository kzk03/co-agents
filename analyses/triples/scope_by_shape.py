"""計画 v3 の T5(2026-12-14、ユーザー「1 で進めて」): その場の判断と方針の判断を、対の形で機械的に分け、
方針の判断だけで「同じセッション → 後のセッション」の戻り方と、md に書かれたかを比べる。

なぜ
  judgment_sort.py(主張 191)の 20 件を読むと、対の多くは特定のファイル・テスト・ホストへの直し(その場の判断)で、
  後にも効く方針の判断(Ray → Iris、amend しない、pnpm → bun)は少数。両方を同じ扱いで追うと方針の判断が埋もれる。

定義(対の形 = 消えた要素 R と足された要素 A の種類。人や LLM の判定は使わない)
  道具が違う   … R か A にプログラム(P:)かサブコマンド(S:)がある
  使い方が違う … P/S は同じで、フラグ(F:)が違う(対象の違いが一緒にあってもよい)
  対象だけ違う … 違いが対象(T:)だけ
  道具・使い方を「方針の候補」、対象だけを「その場の候補」とする。
  戻り方: judgment_sort.py と同じ。同じ目的の場面(条件 C をすべて含み R か A を含む)の各窓の最初の 3 場面で、
  旧を選んだ割合(厳しい版 = 汎用の要素を除く)。
  md: md_and_return.py の印。止めた時点の md に新・旧の名前があったか(md_at_stop)、後のセッションの md に新たに現れたか(md_later_new)。
  区間は人を単位の bootstrap 2,000 回・seed 0。

出力
  data/derived/triples_scope_shape.parquet・audit_samples/triples_scope_shape.tsv(形ごと 10 件ずつ読む用)

再現手順
  docker compose run --rm -T app python analyses/triples/judgment_sort.py   (前提)
  docker compose run --rm -T app python analyses/triples/scope_by_shape.py
"""
import numpy as np
import pandas as pd

OUT = "data/derived"
st = pd.read_parquet(f"{OUT}/triples_judgment_sort_strict.parquet")
WIDE = {"S:git commit", "S:git add", "S:git log", "S:git status", "S:git diff", "S:git push", "F:git -m", "F:git --oneline",
        "F:git -v", "F:gh --json", "F:gh --jq", "F:python -c", "F:python -m"}


def shape(r):
    D = [v for v in list(r.R) + list(r.A) if v not in WIDE]
    if any(v[:2] in ("P:", "S:") for v in D):
        return "道具が違う"
    if any(v[:2] == "F:" for v in D):
        return "使い方が違う"
    return "対象だけ違う"


st["form"] = [shape(r) for r in st.itertuples()]
st["policy"] = st.form != "対象だけ違う"
md = pd.read_parquet(f"{OUT}/triples_md_return.parquet")[["session_id", "tool_call_id", "md_at_stop", "md_later_new", "md_exists_stop"]]
st = st.merge(md.drop_duplicates(["session_id", "tool_call_id"]), on=["session_id", "tool_call_id"], how="left")
st.to_parquet(f"{OUT}/triples_scope_shape.parquet", index=False)
print(f"厳しい版 {len(st)}・人 {st.user_id.nunique()}")
print(st.form.value_counts().to_string())

rng = np.random.default_rng(0)


def boot(b, f):
    us = b.user_id.unique()
    IX = {u: np.flatnonzero(b.user_id.values == u) for u in us}
    v = [f(b.iloc[np.concatenate([IX[u] for u in rng.choice(us, len(us))])]) for _ in range(2000)]
    return f(b), np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5), 2.8 * np.nanstd(v)


for lab, g in [("方針の候補(道具・使い方が違う)", st[st.policy]), ("その場の候補(対象だけ違う)", st[~st.policy])]:
    g = g.reset_index(drop=True)
    print(f"\n== {lab} {len(g)}・人 {g.user_id.nunique()} ==")
    for k, nm in [("same", "同じセッションの残り"), ("later", "後のセッション")]:
        y = g[g[f"{k}_k"] > 0]
        print(f"  {nm}: 場面がある {len(y)}・旧を選んだ割合 {y[f'{k}_oldshare'].mean():.1%}・人がまた止めた {int(y[f'{k}_oldrej'].sum())}・見えていて通した {int(y[f'{k}_oldvis'].sum())}")
    print(f"  後のセッションがある割合 {(g.later_k>0).mean():.1%}(その場の判断なら同じ目的の場面が後に来にくいはず)")
    b = g[(g.same_k > 0) & (g.later_k > 0)].reset_index(drop=True)
    if len(b) >= 8:
        pt, lo, hi, mde = boot(b, lambda z: z.later_oldshare.mean() - z.same_oldshare.mean())
        print(f"  両方に場面 {len(b)}(人 {b.user_id.nunique()}): {b.same_oldshare.mean():.1%} → {b.later_oldshare.mean():.1%}・差 {pt*100:+.1f}pt [{lo*100:+.1f}, {hi*100:+.1f}]・MDE {mde*100:.1f}pt")
    m = g.dropna(subset=["md_later_new"])
    print(f"  md: 止めた時点で名前が md にあった {m.md_at_stop.mean():.1%}・後の md に新たに現れた {int(m.md_later_new.sum())}/{len(m)}")

g = st[st.policy & (st.later_k > 0)].dropna(subset=["md_later_new"])
for v, nm in [(True, "後の md に名前が現れた"), (False, "現れない")]:
    y = g[g.md_later_new == v]
    print(f"  方針の候補・{nm}: {len(y)} 判断・後のセッションで旧を選んだ割合 {y.later_oldshare.mean():.1%}")

z = pd.concat([st[st.form == s].sample(min(10, (st.form == s).sum()), random_state=0) for s in ["道具が違う", "使い方が違う", "対象だけ違う"]])
z.assign(理由=z.norm_reason.str[:110], 条件=z.C.map(lambda L: " ".join(L[:3])),
         旧=z.R.map(lambda L: " ".join([v for v in L if v not in WIDE][:3])), 新=z.A.map(lambda L: " ".join(L[:3])), 判定="")[
    ["session_id", "form", "理由", "条件", "旧", "新", "same_oldshare", "later_oldshare", "判定"]].to_csv(
    f"{OUT}/audit_samples/triples_scope_shape.tsv", sep="\t", index=False)
