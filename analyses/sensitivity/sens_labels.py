"""C5: ラベルの作り方を変えても、RQ1 の結論(止めた意味は行為で変わらない、権限モードは効く)が変わらないか。

変えるもの:
  窓 K = 1, 3(主), 5, セッションの終わりまで
  誤入力らしい拒否を除く: 止めた直後の人の発話が、短く(30 字以下)、辞書の語らしくない(英字だけの 4 語以下で、
    よく使う語を 1 つも含まない)もの
  確認してから通した を やめさせた側に入れる / 直させた側に入れる / 除く(主)
出す数字: やめさせた 対 直させた のロジスティック回帰の、重い行為・auto 系モード・サブエージェントの起動のオッズ比
出力: data/derived/sens_labels.csv
実行: docker compose run --rm -T app python analyses/sensitivity/sens_labels.py
"""
import re
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, "lib")
from plotstyle import HEAVY_GROUPS, group  # noqa: E402

COMMON = re.compile(r"(?i)\b(the|a|to|is|it|do|don'?t|no|not|yes|ok|stop|wait|please|use|this|that|why|what|how|"
                    r"you|we|i|and|or|of|in|on|for|with|instead|first|commit|push|run|test|fix|add|go|continue)\b")


def gibberish(s):
    s = (s or "").strip()
    if not s or len(s) > 30 or not re.fullmatch(r"[A-Za-z ]+", s):
        return False
    return len(s.split()) <= 4 and not COMMON.search(s)


d0 = pd.read_parquet("data/derived/veto_labels.parquet")
d0 = d0[~d0.is_entireio.fillna(False)].copy()
d0["grp"] = d0.act.map(group)
d0["heavy"] = d0.grp.isin(HEAVY_GROUPS).astype(int)
d0["sub"] = (d0.grp == "サブエージェントの起動").astype(int)
d0["mode"] = d0.perm_mode.fillna("記録なし").map(lambda m: m if m in ("default", "acceptEdits", "plan", "記録なし") else "auto系")
d0["fb"] = d0.has_fb.astype(int)
d0["gib"] = d0.reason_text.fillna("").map(gibberish)
print("誤入力らしい拒否:", int(d0.gib.sum()), "件。例:", d0[d0.gib].reason_text.head(8).tolist())

rows = []
for k in [1, 3, 5, 999]:
    for conf in ["除く", "やめさせた側", "直させた側"]:
        for drop_gib in [False, True]:
            d = d0[~d0.gib] if drop_gib else d0
            lab = d[f"label_k{k}"]
            if conf == "やめさせた側":
                y = lab.map({"やめさせた": 1, "確認してから通した": 1, "直させた": 0})
            elif conf == "直させた側":
                y = lab.map({"やめさせた": 1, "確認してから通した": 0, "直させた": 0})
            else:
                y = lab.map({"やめさせた": 1, "直させた": 0})
            x = d.assign(y=y).dropna(subset=["y"])
            m = smf.logit("y ~ heavy + sub + fb + C(mode, Treatment('記録なし'))", x).fit(
                disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(x.user_id)[0]})
            ci = np.exp(m.conf_int())
            r = dict(K=k, 確認してから通した=conf, 誤入力を除く=drop_gib, n=len(x), やめさせた割合=round(x.y.mean(), 3))
            for v, name in [("heavy", "重い行為"), ("sub", "サブエージェントの起動"),
                            ("C(mode, Treatment('記録なし'))[T.auto系]", "auto系モード")]:
                r[name] = f"{np.exp(m.params[v]):.2f} [{ci.loc[v, 0]:.2f}, {ci.loc[v, 1]:.2f}]"
            rows.append(r)
res = pd.DataFrame(rows)
res.to_csv("data/derived/sens_labels.csv", index=False)
pd.set_option("display.width", 250)
print(res.to_string(index=False))
