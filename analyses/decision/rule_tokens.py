"""2026-12-12: 繰り返しから規則を取り出す —— 「前もって書けない」判断も、後からなら書けるか。

なぜ
  主張 105 で「人が止めた場面の 3 分の 2 は**前もって**規則として書けない」と分かった。
  主張 172 で「半分の人には**いつも同じ軸を直させる**癖がある」と分かった。
  この 2 つは矛盾しない —— **前もっては書けないが、繰り返しを見れば後からなら書けるかもしれない**。
  ユーザーの言う「暗黙知は持ち続けている軸でよい」に乗るなら、
  次に要るのは**その軸を読める規則の形にすること**。

やったこと
  止めたコマンドと、その後に通ったコマンドの対 719 件(`change_diff` の母集団)について、
  **消えたトークン**(止めた側にあり通った側に無い)と**足されたトークン**を取り出す。
  トークンは 3 種に限る(規則として書ける粒度):
    プログラム名(先頭の語)/ フラグ(`--x` `-x`)/ サブコマンド(2 番目の語)
  人ごとに、**2 つ以上の対で繰り返すトークン**を探す。これが規則の候補。
    例: いつも `gh` が消えて `git` が足されるなら「gh CLI は使わない」

  **偶然の水準**: 対を人の間で割り直す(400 回・seed 0)。
  `git` のようによく出るトークンは偶然でも繰り返すので、これを引かないと読み誤る。

  あわせて、繰り返しトークンのある人について、**その人の対の何割をそのトークンが覆うか**も出す
  (規則 1 本でどれだけ説明できるか)。

出力
  data/derived/rule_tokens.csv
  data/derived/audit_samples/rule_tokens.tsv  規則の候補を読む用

再現手順
  docker compose run --rm -T app python analyses/decision/rule_tokens.py(約 4 分)
"""
import os
import re
from collections import Counter

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived"
os.makedirs(f"{OUT}/audit_samples", exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")

d = con.sql("select tool_call_id from 'data/derived/change_diff.parquet'").df()
v = con.sql("""select tool_call_id, user_id, act, command, follow_cmd_k3, reason_text
               from 'data/derived/veto_labels.parquet' where not is_entireio""").df().drop_duplicates("tool_call_id")
m = d.merge(v, on="tool_call_id", how="inner")
m = m[m.command.notna() & m.follow_cmd_k3.notna() & m.user_id.notna()].copy()
# 2026-12-12: 同じ(人・止めたコマンド・通ったコマンド)の組が 15 通り・38 対あった
# (エージェントが同じコマンドを出し直して同じように止められた)。
# **1 つの決定**なので落とす。残さないと「繰り返すトークン」を水増しする。
_n0 = len(m)
m = m.drop_duplicates(subset=["user_id", "command", "follow_cmd_k3"]).reset_index(drop=True)
print(f"  同じ組の重複を {_n0 - len(m)} 対落とした")
print(f"== 対 {len(m):,}・人 {m.user_id.nunique():,} ==")

WORD = re.compile(r"[A-Za-z][\w.\-/]*|--?[A-Za-z][\w-]*")


def toks(s):
    """規則として書ける粒度のトークン: プログラム名・サブコマンド・フラグ。"""
    out = set()
    for part in re.split(r"&&|\|\||;|\|", str(s)):
        w = WORD.findall(part.strip())
        if not w:
            continue
        out.add(f"prog:{w[0].lower()}")
        if len(w) > 1 and not w[1].startswith("-"):
            out.add(f"sub:{w[0].lower()} {w[1].lower()}")
        out |= {f"flag:{x.lower()}" for x in w if x.startswith("-") and len(x) > 1}
    return out


m["消えた"] = [toks(a) - toks(b) for a, b in zip(m.command, m.follow_cmd_k3)]
m["足された"] = [toks(b) - toks(a) for a, b in zip(m.command, m.follow_cmd_k3)]
m["動いた"] = [{f"−{x}" for x in a} | {f"+{x}" for x in b} for a, b in zip(m.消えた, m.足された)]
print(f"  1 対あたり動いたトークン 中央 {int(np.median([len(x) for x in m.動いた]))}")


# 2026-12-12: はじめ「2 対以上で繰り返す」だけで拾ったら、本物 72.1% 対 偶然 65.5% [57.4, 73.8] で
# **偶然の幅の中**だった。`echo`・`grep`・`sleep` のような**配管の語**を拾っていたため。
# **その人に偏っているか**で絞り直す —— 全体での出やすさから期待される回数を超えているトークンだけ残す。
def _global_rate(x):
    tot = len(x)
    cnt = Counter()
    for s in x.動いた:
        cnt.update(s)
    return {t: k / tot for t, k in cnt.items()}


def repeated(x, minpair=4, minrep=2, excess=3.0):
    """人ごとに minrep 対以上で繰り返し、かつ全体の出やすさの excess 倍を超えるトークン。"""
    gr = _global_rate(x)
    n = x.groupby("user_id").size()
    y = x[x.user_id.isin(n[n >= minpair].index)]
    res = []
    for u, g in y.groupby("user_id"):
        cnt = Counter()
        for s in g.動いた:
            cnt.update(s)
        top = [(t, k) for t, k in cnt.most_common()
               if k >= minrep and k / len(g) >= excess * gr.get(t, 1.0)]
        res.append({"user_id": u, "対": len(g), "繰り返しトークン": len(top),
                    "いちばん多い": top[0][0] if top else "",
                    "覆う対": top[0][1] if top else 0,
                    "覆う割合": round(top[0][1] / len(g), 3) if top else 0.0})
    return pd.DataFrame(res)


r = repeated(m)
print(f"\n== 4 対以上の人 {len(r)} 人 ==")
print(f"  繰り返すトークンが 1 つ以上ある人: {int((r.繰り返しトークン > 0).sum())}"
      f"({(r.繰り返しトークン > 0).mean()*100:.1f}%)")
print(f"  いちばん多いトークンが覆う対の割合 中央 {r[r.繰り返しトークン>0].覆う割合.median():.2f}")

rng = np.random.default_rng(0)
sh = []
for _ in range(400):
    z = m.copy()
    z["user_id"] = rng.permutation(z.user_id.values)
    rr = repeated(z)
    if len(rr):
        sh.append((rr.繰り返しトークン > 0).mean())
print(f"  対を人の間で割り直すと {np.mean(sh)*100:.1f}% "
      f"[{np.percentile(sh,2.5)*100:.1f}, {np.percentile(sh,97.5)*100:.1f}]")

t = pd.DataFrame([{"指標": "繰り返しトークンのある人の割合(%)",
                   "本物": round((r.繰り返しトークン > 0).mean() * 100, 1),
                   "偶然": round(float(np.mean(sh)) * 100, 1),
                   "偶然95%下": round(float(np.percentile(sh, 2.5)) * 100, 1),
                   "偶然95%上": round(float(np.percentile(sh, 97.5)) * 100, 1),
                   "人": len(r)}])
print("\n" + t.to_string(index=False))

print("\n== 規則の候補(覆う対が多い順に 15 人)==")
top = r[r.繰り返しトークン > 0].sort_values(["覆う対", "覆う割合"], ascending=False).head(15)
print(top[["対", "繰り返しトークン", "いちばん多い", "覆う対", "覆う割合"]].to_string(index=False))

a = []
for u in top.user_id.head(10):
    g = m[m.user_id == u]
    tk = top[top.user_id == u].いちばん多い.iloc[0]
    for row in g[[tk in s for s in g.動いた]].head(3).itertuples():
        a.append({"候補": tk, "対": len(g), "止めた": str(row.command)[:120].replace("\n", " "),
                  "通った": str(row.follow_cmd_k3)[:120].replace("\n", " "),
                  "人の言葉": " ".join(str(row.reason_text).split())[:110]})
pd.DataFrame(a).to_csv(f"{OUT}/audit_samples/rule_tokens.tsv", sep="\t", index=False)
t.to_csv(f"{OUT}/rule_tokens.csv", index=False)
print(f"\n{OUT}/rule_tokens.csv と 読む用 {len(a)} 件を書いた")
