"""V5: 前の期間(2026-02〜04)のログで作った試作の項目が、後の期間(2026-05〜09)にも同じ人の止め方として現れたか。
項目 = 前の期間に 2 セッション以上で止めた (人, 行為の大分類, 特徴)。行き先は draft_v3 と同じ規則(簡略: 決定権の言い回しの多数決)。
数えるもの(件数と割合だけ):
  後の期間にも出てくる人のうち、同じ (行為, 特徴) をまた止めた項目の割合(行き先ごと)
  後の期間の止めた場面のうち、前の期間の項目に当たる場面の割合
出力: data/derived/carryover_items.csv
実行: docker compose run --rm -T app python analyses/humanmd/carryover_items.py
"""
import runpy
import sys
import io
import contextlib

import pandas as pd

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    ns = runpy.run_path("analyses/humanmd/draft_v3.py", run_name="v3")  # v(場面)と DEC・関数を流用
v = ns["v"]
DEC, RULE_TYPES = ns["DEC"], ns["RULE_TYPES"]
SPLIT = pd.Timestamp("2026-05-01", tz="UTC")
pre, post = v[v.ts < SPLIT], v[v.ts >= SPLIT]
rows = []
for (u, g, c), d in pre.groupby(["user_id", "grp", "cond"]):
    if d.session_id.nunique() < 2:
        continue
    how = d.lab4.value_counts().index[0]
    per = d[["d_" + k for k in DEC]].any(axis=1)
    rule = any(d["r_" + k].any() for k in RULE_TYPES)
    dest = ("Human.md" if (per.mean() >= 0.5 or how in ("確認してから通した", "止めたまま")) else
            "CLAUDE.md" if (how == "直させた" and rule) else "書かない")
    rows.append(dict(user_id=u, grp=g, cond=c, dest=dest))
it = pd.DataFrame(rows)
later_users = set(post.user_id)
it["後の期間にいる"] = it.user_id.isin(later_users)
hit = post.groupby(["user_id", "grp", "cond"]).size().rename("後の止め").reset_index()
it = it.merge(hit, on=["user_id", "grp", "cond"], how="left")
it["また止めた"] = it.後の止め.fillna(0) > 0
r = it[it.後の期間にいる].groupby("dest").agg(項目=("また止めた", "size"), また止めた割合=("また止めた", "mean")).round(3)
r.loc["(全体)"] = [int(it.後の期間にいる.sum()), round(it[it.後の期間にいる].また止めた.mean(), 3)]
r.to_csv("data/derived/carryover_items.csv")
pd.set_option("display.width", 200)
print(f"前の期間の項目 {len(it)} 個(人 {it.user_id.nunique()})、うち後の期間にもいる人の項目 {int(it.後の期間にいる.sum())} 個")
print(r.to_string())
key = set(map(tuple, it[["user_id", "grp", "cond"]].values))
post_key = post[["user_id", "grp", "cond"]].apply(tuple, axis=1)
print(f"\n後の期間の止めた場面 {len(post)} 件のうち、前の期間の項目に当たる: {post_key.isin(key).mean():.1%}"
      f"(後の期間にもいる人の場面に限ると {post_key[post.user_id.isin(set(it.user_id))].isin(key).mean():.1%})")
