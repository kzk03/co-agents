"""2026-12-12: 「人が何を変えさせたか」は人ごとに決まっているか(主張 171 の次)。

なぜ
  主張 171 で、却下案と採択案を対にすると**人が動かした軸**が取り出せると分かった。
  だが編集側 276 対・26 人では、人ごとの一貫性が **0.654 対 偶然の上限 0.639** ときわどく、
  「この人はこういう規則で判断している」までは言えなかった。
  **コマンド側には既に 723 対ある**(`analyses/code/change_diff.py` の 7 軸)。
  同じ問いをそちらで測れば、件数が 2.6 倍になる。さらに**両方に共通する軸**でまとめれば約 1,000 対。

やったこと
  (1) **コマンド側だけ**(723 対・7 軸: program/subcmd/flags/targets/message/steps/work_before)で、
      人ごとに対を半分に割り、軸の内訳の似かた(コサイン)を見る。
      偶然の水準は**対を人の間で割り直す**(400 回・seed 0)。主張 157・171 と同じ型。
  (2) **両方に共通する 4 軸**にそろえて合わせる(約 1,000 対):
        やめた / 対象を変えた / 中身を変えた / そのまま通した
      コマンド側: targets → 対象、message → 中身、変化なし → そのまま、follow 無し → やめた
      編集側: 対象を変えた・場所を変えた → 対象、中身を変えた → 中身、残りはそのまま
      **「やり方」(program/subcmd/flags/steps)は編集側に対応する軸が無いので、共通版では落とす**。
  (3) 人ごとに「いちばん多い軸」が半分どうしで一致するかも見る(いちばん素朴な『規則』の形)。

出力
  data/derived/person_rule.csv

再現手順
  docker compose run --rm -T app python analyses/decision/person_rule.py(約 4 分)
"""
import os

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

AX = ["program", "subcmd", "flags", "targets", "message", "steps", "work_before"]
d = con.sql("select * from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, session_id, user_id, act, ts, label_k3
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
c = d.merge(v, on="tool_call_id", how="inner")
c["ts"] = pd.to_datetime(c.ts, utc=True).dt.tz_localize(None)
print(f"== コマンド側 {len(c):,} 対・人 {c.user_id.nunique():,} ==")
print((c[AX].mean() * 100).round(1).rename("当たった割合(%)").to_frame().to_string())


def half_sim(x, cols, minpair=4, B=400, seed=0):
    """人ごとに対を半分に割り、軸の内訳の似かた(コサイン)。偶然は対を人の間で割り直す。"""
    def sim(z):
        s = []
        for _, g in z.groupby("user_id"):
            g = g.sort_values("ts")
            m = g[cols].astype(float).values
            a, b = m[0::2].sum(axis=0), m[1::2].sum(axis=0)
            if a.sum() < 1 or b.sum() < 1:
                continue
            s.append(float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))))
        return (float(np.mean(s)), len(s)) if s else (np.nan, 0)

    n = x.groupby("user_id").size()
    y = x[x.user_id.isin(n[n >= minpair].index)].copy().reset_index(drop=True)
    real, k = sim(y)
    rng = np.random.default_rng(seed)
    sh = []
    for _ in range(B):
        z = y.copy()
        z["user_id"] = rng.permutation(z.user_id.values)
        a, _ = sim(z)
        if np.isfinite(a):
            sh.append(a)
    return {"人": k, "対": len(y), "本物": round(real, 3),
            "偶然": round(float(np.mean(sh)), 3),
            "偶然95%下": round(float(np.percentile(sh, 2.5)), 3),
            "偶然95%上": round(float(np.percentile(sh, 97.5)), 3)}


print("\n== (1) コマンド側 7 軸: 人ごとに同じ軸を繰り返すか ==")
r1 = half_sim(c, AX)
print(pd.DataFrame([r1]).to_string(index=False))

# ---- (2) 共通 4 軸 ----
C4 = ["やめた", "対象を変えた", "中身を変えた", "そのまま通した"]
cc = pd.DataFrame(0, index=c.index, columns=C4)
cc["対象を変えた"] = c.targets.astype(int)
cc["中身を変えた"] = c.message.astype(int)
cc["そのまま通した"] = ((~c[AX].any(axis=1))).astype(int)
cm = pd.concat([c[["user_id", "ts"]], cc], axis=1)
cm["媒体"] = "コマンド"

ed = con.sql("""select session_id, user_id, tool_call_id, ts from 'data/derived/veto_labels.parquet'
                where not is_entireio and label_k3 is not null and act='file_edit'""").df()
ax = pd.read_csv(f"{OUT}/rejected_vs_accepted.csv")
# 編集側は主張 171 のスクリプトを読み直すのが確実なので、軸だけ作り直す
import subprocess  # noqa: E402
if not os.path.exists(f"{OUT}/rejected_vs_accepted_items.csv"):
    print("\n(編集側の 1 件ごとの軸が無いので、主張 171 のスクリプトに書き出しを足す必要がある)")
    raise SystemExit
e = pd.read_csv(f"{OUT}/rejected_vs_accepted_items.csv")
e["ts"] = pd.to_datetime(e.ts)
em = pd.DataFrame(0, index=e.index, columns=C4)
em["やめた"] = (e.軸 == "やめた").astype(int)
em["対象を変えた"] = e.軸.isin(["対象を変えた", "場所を変えた"]).astype(int)
em["中身を変えた"] = (e.軸 == "中身を変えた").astype(int)
em["そのまま通した"] = (e.軸 == "そのまま通した").astype(int)
em = pd.concat([e[["user_id", "ts"]], em], axis=1)
em["媒体"] = "編集"
both = pd.concat([cm, em], ignore_index=True)
print(f"\n== (2) 共通 4 軸で合わせる: {len(both):,} 対・人 {both.user_id.nunique():,} ==")
print((both[C4].mean() * 100).round(1).rename("当たった割合(%)").to_frame().to_string())
r2 = half_sim(both, C4)
print(pd.DataFrame([r2]).to_string(index=False))

print("\n== (3) 『いちばん多い軸』が半分どうしで一致するか(コマンド側 7 軸)==")
# 2026-12-12: はじめ偶然の水準を 1/7 = 14.3% と書いたが、**軸の出現が偏っている**ので誤り
# (steps 52.4%・program 46.6%)。偶然でも一致しやすい。**対を人の間で割り直す**並べ替えで出す。
n = c.groupby("user_id").size()
y = c[c.user_id.isin(n[n >= 4].index)].copy().reset_index(drop=True)


def _argmax_agree(z):
    hit, tot = 0, 0
    for _, g in z.groupby("user_id"):
        g = g.sort_values("ts")
        m = g[AX].astype(float).values
        a, b = m[0::2].sum(axis=0), m[1::2].sum(axis=0)
        if a.sum() < 1 or b.sum() < 1:
            continue
        tot += 1
        hit += int(np.argmax(a) == np.argmax(b))
    return (hit / tot, hit, tot) if tot else (np.nan, 0, 0)


rate, hit, tot = _argmax_agree(y)
rng = np.random.default_rng(0)
sh3 = []
for _ in range(400):
    z = y.copy()
    z["user_id"] = rng.permutation(z.user_id.values)
    a, _, _ = _argmax_agree(z)
    if np.isfinite(a):
        sh3.append(a)
print(f"  一致 {hit}/{tot}({rate*100:.1f}%)")
print(f"  対を人の間で割り直すと {np.mean(sh3)*100:.1f}% "
      f"[{np.percentile(sh3,2.5)*100:.1f}, {np.percentile(sh3,97.5)*100:.1f}]"
      "(偶然を 1/7 = 14.3% と置くのは誤り。軸の出現が偏っているため)")

_r3 = {"表": "いちばん多い軸の一致", "人": tot, "対": len(y), "本物": round(rate, 3),
       "偶然": round(float(np.mean(sh3)), 3),
       "偶然95%下": round(float(np.percentile(sh3, 2.5)), 3),
       "偶然95%上": round(float(np.percentile(sh3, 97.5)), 3)}
pd.DataFrame([{"表": "コマンド 7 軸", **r1}, {"表": "共通 4 軸", **r2}, _r3]
             ).to_csv(f"{OUT}/person_rule.csv", index=False)
print(f"\n{OUT}/person_rule.csv を書いた")
