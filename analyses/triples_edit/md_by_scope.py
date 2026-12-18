"""md に無い割合を、やり方の判断(道具・サブコマンド・フラグ)とその場の対象(識別子・対象・ファイル)で分ける(2026-12-14 夜、B)。

なぜ
  主張 195・200 の「人が指した判断の 8 割は md に名前が無い」には、識別子の名前付けのような、もともと md に書かない局所の判断が混ざる。
  md に書くのが自然なのは、道具の選び方(bun・uv)・サブコマンド(uv run)・フラグ(--no-verify)のような、やり方の判断。
  当たった要素の種類で分け、やり方の判断でも md に無いかを見る。読んだ結果(判断が書かれていた)も種類ごとに数え直す。
定義
  やり方の判断 = 当たった要素に P(道具)・S(サブコマンド)・F(フラグ)を 1 つ以上含む。それ以外(T・I・D だけ)= 対象の判断。
  ※ 編集の判断は I・D しか無いので、すべて対象の判断になる。比べはコマンドの判断の中でもする(同じ種類の止めの中で)。
  md の状態・読んだ結果は judgment_map.py・judgment_map_interrupt.py と audit_samples の 判定 列から。
  区間は人を単位の bootstrap 2,000 回・seed 0。
再現手順
  docker compose run --rm -T app python analyses/triples_edit/md_by_scope.py   (judgment_map.py・judgment_map_interrupt.py の後)
"""
import numpy as np
import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下")
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断")
ra = pd.read_csv(f"{OUT}/audit_samples/triples_judgment_map_md.tsv", sep="\t")
rb = pd.read_csv(f"{OUT}/audit_samples/interrupt_judgment_map_md.tsv", sep="\t")
cols = ["src", "session_id", "user_id", "kind", "items", "md_state", "md_absent"]
d = pd.concat([a[cols], b[cols]], ignore_index=True)
d["way"] = d["items"].str.contains(r"(?:^| )[旧新][PSF]:", regex=True)
# 読んだ結果: 名前ありの行を (src, session_id, 要素) で引く
R = pd.concat([ra.assign(src="却下")[["src", "session_id", "要素", "判定"]], rb.assign(src="中断")[["src", "session_id", "要素", "判定"]]])
# 同じセッションで同じ要素に当たった判断が 2 つある行がある(同じ md の行なので判定も同じ)。判定が同じことを確かめて 1 行に寄せる
assert (R.groupby(["src", "session_id", "要素"]).判定.nunique() == 1).all()
R = R.drop_duplicates(["src", "session_id", "要素"])
n0 = len(d)
d = d.merge(R.rename(columns={"要素": "items"}), on=["src", "session_id", "items"], how="left", validate="many_to_one")
assert len(d) == n0
assert d[d.md_state == "md あり・名前あり"].判定.notna().all()
d["written"] = d.判定.eq("判断が書かれている")

rng = np.random.default_rng(0)


def ci(df, col, B=2000):
    us = df.user_id.unique()
    G = {u: df.loc[df.user_id == u, col].values.astype(float) for u in us}
    v = [np.concatenate([G[u] for u in rng.choice(us, len(us))]).mean() for _ in range(B)]
    return f"{df[col].mean()*100:.1f}% [{np.percentile(v, 2.5)*100:.1f}, {np.percentile(v, 97.5)*100:.1f}](n={len(df)}・人 {len(us)})"


for lab, z in [("全体", d), ("コマンドだけ", d[d.kind == "command"])]:
    print(f"\n== {lab} ==")
    for w, nm in [(True, "やり方の判断(P・S・F を含む)"), (False, "対象の判断(T・I・D だけ)")]:
        y = z[z.way == w]
        print(f"  {nm}: md に名前なし {ci(y, 'md_absent')}・読んで判断が書かれていた {y.written.sum()}({ci(y, 'written')})")
print("\n  判断が書かれていた判断:")
print(d[d.written][["src", "kind", "items"]].assign(items=lambda z: z["items"].str[:90]).to_string())
