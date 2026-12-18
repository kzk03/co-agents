"""同じ判断を別のセッションでもう一度言わせたか(2026-12-14 夜、B)。

なぜ
  主張 195・200 で「人が名前で指した判断は md にほとんど無い」と出たが、識別子の名前付けのようにその場限りの判断は
  そもそも md に書くものではない。md に書けたはずの判断に絞って見たい。その印として、**同じ人が同じリポジトリで、
  別のセッションでも同じ要素の名前を指して止めた**判断を使う(人の行動から見て、そのセッションだけの判断ではない)。
  2 回目の止めの時点の md にその名前があったか(1 回目の後で書き足されたか)を見る。

定義
  判断 = 突き合わせで取れた判断(却下 triples_judgment_map.parquet 184 + 中断 interrupt_judgment_map.parquet 358)。
  名前 = 当たった要素の名前(judgment_map.py と同じ)、小文字。
  ありふれた名前を落とす: 判断の中で 3 人以上が指した名前(commit・push・main 等)。データから決める。
  繰り返し = 同じ user_id × repo_id で、同じ名前を指した判断が 2 つ以上の別のセッションにある。
  1 回目 = 最も早い判断、2 回目以降の各判断について、その時点の md(セッション開始時の定義ファイル)に名前があるか。
  ※ セッションのコピー(同じ止めが別の session_id に重複)を除くため、同じ発話の文は 1 回として数える。

出力
  data/derived/audit_samples/repeat_across.tsv   繰り返した判断(読む用、判定 列)

再現手順
  docker compose run --rm -T app python analyses/triples_edit/judgment_map.py
  docker compose run --rm -T app python analyses/triples_edit/judgment_map_interrupt.py
  docker compose run --rm -T app python analyses/triples_edit/repeat_across.py
"""
import pandas as pd

OUT = "data/derived"
a = pd.read_parquet(f"{OUT}/triples_judgment_map.parquet").assign(src="却下", reason=lambda z: z.norm_reason)
b = pd.read_parquet(f"{OUT}/interrupt_judgment_map.parquet").assign(src="中断")
cols = ["src", "session_id", "tool_call_id", "user_id", "repo_id", "ts", "kind", "items", "names", "reason", "md_state"]
d = pd.concat([a[cols], b[cols]], ignore_index=True)
d["ts"] = pd.to_datetime(d.ts)
d["reason_n"] = d.reason.fillna("").map(lambda s: " ".join(s.split()).lower())
print(f"判断 {len(d)}(却下 {(d.src == '却下').sum()}・中断 {(d.src == '中断').sum()})・人 {d.user_id.nunique()}")
x = d.assign(name=d.names.str.lower().str.split()).explode("name").dropna(subset=["name"])
x = x.drop_duplicates(["user_id", "repo_id", "name", "reason_n"])          # セッションのコピーを 1 回に
users_per = x.groupby("name").user_id.nunique()
common = set(users_per[users_per >= 3].index)
print(f"ありふれた名前(3 人以上が指した) {len(common)}: {sorted(common)[:40]}")
x = x[~x.name.isin(common)]
g = x.groupby(["user_id", "repo_id", "name"]).agg(n_sess=("session_id", "nunique"), n=("session_id", "size"))
rep = g[g.n_sess >= 2].reset_index()
print(f"\n名前の数(人×リポジトリ×名前) {len(g)}・うち別のセッションで 2 回以上指した {len(rep)}・人 {rep.user_id.nunique()}")
r = x.merge(rep[["user_id", "repo_id", "name"]], on=["user_id", "repo_id", "name"]).sort_values(["user_id", "repo_id", "name", "ts"])
r["order"] = r.groupby(["user_id", "repo_id", "name"]).ts.rank(method="first").astype(int)
r["first_sess"] = r.groupby(["user_id", "repo_id", "name"]).session_id.transform("first")
later = r[(r.order > 1) & (r.session_id != r.first_sess)]
print("2 回目以降(1 回目と別のセッション)の判断の md:", later.md_state.value_counts().to_dict())
r.assign(reason=r.reason.fillna("").map(lambda s: " ".join(s.split())[:200]), items=r["items"].str[:150], 判定="")[
    ["user_id", "repo_id", "name", "order", "src", "kind", "ts", "session_id", "reason", "items", "md_state", "判定"]].to_csv(
    f"{OUT}/audit_samples/repeat_across.tsv", sep="\t", index=False)
print(f"\n{len(r)} 行を audit_samples/repeat_across.tsv に")
