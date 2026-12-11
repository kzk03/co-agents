"""2026-12-11: 止めの中身と「前もって書けたか」を、新しい 60 件で確かめ直す(主張 105・109)。

なぜ
  主張 109(前もって書けない止めの中身は「成果物の中身への判断」が 40.7%)は、
  主張 105 で読んだ 80 件のうち C と判定した **54 件**を分けたもの。§6 のいちばん重い数字なのに標本が小さい。
  **新しく 60 件**を読んで確かめる。同じ 60 件に「前もって書けたか」も付けて、主張 105 も広げる。

やったこと
  母集団は `veto_labels` の止めのうち **理由の文が 10 文字以上**あるもの。
  **主張 105 で読んだ 80 件を除いて** 1,647 件。行為の重さで層化して **60 件**(重い 30・軽い 30、seed 1)。
  seed は 105 と変えて、別の標本であることをはっきりさせる。

  列 1「事前」= 前もって md に規則として書けたか
     書 … 規則として書ける性質のもの(「ビルドは不要」「rebase でなく merge」「頼まれるまで push しない」)
     無 … その場の中身・状態への反応で、規則にならないもの
     不 … 言葉が短すぎて判定できない(「continue with the rest」)
     **主張 105 との違い: あちらは候補の md 行を見ながら判定した。ここは md を見ずに「書ける性質か」だけで判定する。**
     そのため「既に書いてある(105 の A)」は分けられず、書ける側に混ざる。

  列 2「判定」= 止めの中身(主張 109 と同じ 5 つ + F)
     A 成果物の中身への判断 … この UI / コード / 設計はこうあるべき(命名・依存の選択も含めた)
     B 方向・範囲のずれ     … やろうとしていることが違う・そこまでやるな
     C 進み方への反応       … 遅い・止まって見える
     D 事実・状態の伝達     … バグ報告・環境の説明・端末出力の貼り付け
     E 次の作業の指示       … 次にやることの指示・質問
     F 判定できない
     109 と同じく **「無(前もって書けない)」と判定したものだけ**を数え、109 の 54 件と併せた値も出す。

出力
  data/derived/audit_samples/content_mix_large.tsv  読んだ 60 件(判定入り)
  data/derived/content_mix_large.csv                集計

再現手順
  docker compose run --rm -T app python analyses/mdstop/content_mix_large.py
  (第 1 段で TSV を書き、判定・事前 を埋めてもう一度流す)
"""
import os

import duckdb
import numpy as np
import pandas as pd

OUT = "data/derived/audit_samples"
os.makedirs(OUT, exist_ok=True)
con = duckdb.connect()
con.sql("set enable_progress_bar=false")
HEAVY = ("git_commit", "git_push", "gh_pr_create", "gh_pr_merge", "delete", "pkg_install", "deploy", "publish")

v = con.sql("""select session_id, user_id, tool_call_id, act, label_k3, reason_text
               from 'data/derived/veto_labels.parquet'
               where not is_entireio and label_k3 is not null
                 and length(coalesce(reason_text,'')) >= 10""").df()
old = pd.read_csv("data/derived/audit_samples/stop_vs_md_2026-12-10.csv")
v = v[~v.tool_call_id.isin(set(old.tool_call_id))].copy()
v["重い"] = v.act.isin(HEAVY)
N = v.重い.value_counts()
W = {h: N[h] / len(v) for h in [True, False]}
print(f"母集団 {len(v):,}(主張 105 の 80 件を除いた)・重い {N[True]:,}({W[True]*100:.1f}%)")

f = f"{OUT}/content_mix_large.tsv"
if not os.path.exists(f):
    s = pd.concat([g.sort_values("tool_call_id").sample(min(30, len(g)), random_state=1)
                   for _, g in v.groupby("重い")], ignore_index=True)
    s["本文"] = s.reason_text.map(lambda t: " ".join(str(t).split())[:260])
    s["判定"], s["事前"] = "", ""
    s[["session_id", "tool_call_id", "act", "label_k3", "重い", "本文", "判定", "事前"]].to_csv(f, sep="\t", index=False)
    raise SystemExit(f"{f} に 60 件を書いた。判定(A〜F)・事前(書/無/不)を埋めてもう一度流す。")

j = pd.read_csv(f, sep="\t")


def strat(d, col, val):
    """層(重い/軽い)で重みを戻した割合と 95% 区間。"""
    p = se = 0.0
    for h in [True, False]:
        g = d[d.重い == h]
        if len(g) == 0:
            continue
        m = (g[col] == val).mean()
        p += W[h] * m
        se += W[h] ** 2 * m * (1 - m) / len(g)
    se = np.sqrt(se)
    return p * 100, max(0, p - 1.96 * se) * 100, min(1, p + 1.96 * se) * 100


print("\n== (1) 前もって書けたか(新しい 60 件・母数 1,647 件に戻した)==")
rows = [{"判定": k, "件数(60 中)": int((j.事前 == k).sum()),
         "割合(%)": round(strat(j, "事前", k)[0], 1),
         "95%下": round(strat(j, "事前", k)[1], 1), "95%上": round(strat(j, "事前", k)[2], 1)}
        for k in ["書", "無", "不"]]
t1 = pd.DataFrame(rows).replace({"書": "書ける性質", "無": "前もって書けない", "不": "判定できない"})
print(t1.to_string(index=False))
print("  参考 主張 105(80 件・md の候補行を見ながら判定): 書ける(A+B) 25.0%・書けない 65.9%・判定できない 9.1%")

print("\n== (2) 前もって書けない止めの中身(新しい標本)==")
c = j[j.事前 == "無"].copy()
NAME = {"A": "A 成果物の中身への判断", "B": "B 方向・範囲のずれ", "C": "C 進み方への反応",
        "D": "D 事実・状態の伝達", "E": "E 次の作業の指示", "F": "F 判定できない"}
rows = []
for k in "ABCDE":
    p, lo, hi = strat(c, "判定", k)
    rows.append({"分類": NAME[k], f"件数({len(c)} 中)": int((c.判定 == k).sum()),
                 "そのままの割合(%)": round((c.判定 == k).mean() * 100, 1),
                 "重み戻し(%)": round(p, 1), "95%下": round(lo, 1), "95%上": round(hi, 1)})
t2 = pd.DataFrame(rows)
print(t2.to_string(index=False))

print("\n== (3) 主張 109 の 54 件と併せる(重みは戻さない・109 がそうしているため)==")
OLD = {"A": 22, "B": 8, "C": 2, "D": 9, "E": 13}  # 主張 109 の内訳(54 件)
rows = []
for k in "ABCDE":
    n = OLD[k] + int((c.判定 == k).sum())
    tot = 54 + len(c)
    p = n / tot
    se = np.sqrt(p * (1 - p) / tot)
    rows.append({"分類": NAME[k], "109 の 54 件": OLD[k], f"新しい {len(c)} 件": int((c.判定 == k).sum()),
                 f"併せて({tot} 件、%)": round(p * 100, 1),
                 "95%下": round(max(0, p - 1.96 * se) * 100, 1), "95%上": round(min(1, p + 1.96 * se) * 100, 1)})
t3 = pd.DataFrame(rows).sort_values(f"併せて({54+len(c)} 件、%)", ascending=False)
print(t3.to_string(index=False))

pd.concat([t1.assign(表="(1) 前もって書けたか"), t2.assign(表="(2) 中身・新しい標本"), t3.assign(表="(3) 中身・併合")],
          ignore_index=True).to_csv("data/derived/content_mix_large.csv", index=False)
print("\ndata/derived/content_mix_large.csv を書いた")

# ---- 2026-12-11 追記: 主張 109 の 54 件も層の重みを戻して、2 つの標本を合わせる ----
# 109 は層の重みを戻していない(重い 40・軽い 40 の標本をそのまま数えた)。
# 実際には重い行為は母数の 15.3% しかないので、重い側に多い分類は過大に出る。
o = pd.read_csv("data/derived/audit_samples/stop_vs_md_2026-12-10.csv")
o = o[(o.judge == "C") & o.C分類.notna()].copy()
o["判定"] = o.C分類.astype(str).str[0]
o = o[o.判定.isin(list("ABCDE"))]
print(f"\n== (4) 主張 109 の {len(o)} 件を層の重みで戻す ==")
print(f"  標本の重い割合 {o.重い.mean()*100:.0f}% に対し、母数の重い割合は {W[True]*100:.1f}%")
rows = []
for k in "ABCDE":
    p0, lo0, hi0 = strat(o, "判定", k)
    both = pd.concat([o[["重い", "判定"]], c[["重い", "判定"]]], ignore_index=True)
    p1, lo1, hi1 = strat(both, "判定", k)
    rows.append({"分類": NAME[k], "109 そのまま(%)": round((o.判定 == k).mean() * 100, 1),
                 "109 重み戻し(%)": round(p0, 1),
                 f"2 標本 {len(both)} 件 重み戻し(%)": round(p1, 1),
                 "95%下": round(lo1, 1), "95%上": round(hi1, 1)})
t4 = pd.DataFrame(rows).sort_values(f"2 標本 {len(o)+len(c)} 件 重み戻し(%)", ascending=False)
print(t4.to_string(index=False))
t4.to_csv("data/derived/content_mix_pooled.csv", index=False)
print("data/derived/content_mix_pooled.csv を書いた")
