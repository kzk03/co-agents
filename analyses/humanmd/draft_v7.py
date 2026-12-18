"""DDD10: Human.md の試作 第 7 版。第 6 版(止めの言葉 + 行動の「commit は人がやる」)に、行動の「push は人がやる」(self_push.py と同じ判定)を足す。
commit を持つ人は push も持つので、push の項目は「commit は任せてよいが push は人がやる」として書く。
出力: docs/archive/humanmd/humanmd_draft_v7.md、data/derived/humanmd_v7_items.parquet
実行: docker compose run --rm -T app python analyses/humanmd/draft_v7.py(先に draft_v6.py・self_push.py を流しておく)
"""
import contextlib
import io
import runpy

import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
u = ns["u"]
v6 = pd.read_parquet("data/derived/humanmd_v6_items.parquet")
ck = set(v6[(v6.出どころ == "行動") & (v6.何を == "commit")].user_id)
pk = u[(u.自分で >= 0.8)]
rows = [dict(user_id=k, 何を="push", どんなときに="—", 行き先="Human.md",
             どう確認するか="人がやる(エージェントはしない)" if k not in ck else "人がやる(commit と同じ)", 人の止め方="(行動)自分で push",
             決定権の言い回し="—", 規則の型="—", セッション=int(r.セッション), 期間="—",
             例=f"push が起きた {int(r.セッション)} セッションのうち {r.自分で * 100:.0f}% を人が push", 出どころ="行動") for k, r in pk.iterrows()]
it = pd.concat([v6, pd.DataFrame(rows)], ignore_index=True)
it.to_parquet("data/derived/humanmd_v7_items.parquet", index=False)
h = it[it.行き先 == "Human.md"]
by = h.groupby("user_id").出どころ.agg(lambda x: "・".join(sorted(set(x))))
print(f"Human.md の項目を持つ人 {h.user_id.nunique()} 人:", by.value_counts().to_dict())
print("項目の数:", h.groupby(["出どころ", "何を"]).size().to_dict())
only_push = set(pk.index) - ck
lines = ["# Human.md の試作 第 7 版(ログから機械的に作った例)", "",
         "第 6 版(止めの言葉の項目 + 行動の「commit は人がやる」)に、行動の「push は人がやる」を足した。",
         "push の判定: commit が GitHub で見つかるのに、結びつくどのセッションでもエージェントが push していない(粗い。PR の merge なども含む)。", "",
         f"- Human.md の項目を持つ人: {h.user_id.nunique()} 人(" + "、".join(f"{k} {n}" for k, n in by.value_counts().items()) + ")",
         f"- 「commit は任せて push は人がやる」人: {len(only_push)} 人", "",
         "## 行動から取った項目の例(push だけ持つ人)", "", "| 人 | 何を | どう確認するか | 根拠 |", "|---|---|---|---|"]
for i, r in enumerate(pd.DataFrame(rows).query("user_id in @only_push").sort_values("セッション", ascending=False).head(15).itertuples()):
    lines.append(f"| Q{i + 1} | {r.何を} | {r.どう確認するか} | {r.例} |")
open("docs/archive/humanmd/humanmd_draft_v7.md", "w").write("\n".join(lines))
print("書き出し: docs/archive/humanmd/humanmd_draft_v7.md")
