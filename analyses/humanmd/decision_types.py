"""O1・O2: 行為の決定権に触れる止め方(理由の文が行為自体に触れるもの)を、言い回しで型に分ける。

型(重なりあり、2026-12-02 に固定):
  自分でやる : myself / I'll do・commit・push / I will / let me / manually / 自分で
  先に聞いて : ask me / ask before / check with me / before you commit・push / answer me / 聞いて / 確認して(から)
  まだ・待って: not yet / wait / hold / later / まだ / 待って / 後で
  不要       : no need / don't need / unnecessary / already / 不要 / いらない / もう
  しないで   : don't / do not / never / stop / しないで / やらないで / やめて
O2: 決定権に触れる止め方は、同じ人・同じ行為で別のセッションに繰り返されやすいか(触れない止め方と比べる)。
出力: data/derived/decision_types.csv
実行: docker compose run --rm -T app python analyses/humanmd/decision_types.py
"""
import re
import sys

import pandas as pd

sys.path.insert(0, "lib")
from plotstyle import group  # noqa: E402

T = {"自分でやる": r"\b(myself|i'?ll (do|run|handle|commit|push|merge|deploy|test|check)|i will|let me|manually)\b|自分で",
     "先に聞いて": r"\b(ask me|ask before|check with me|before (you )?(commit|push|merge|deploy|run|do|delete)|answer me|confirm with me)\b|聞いて|確認して",
     "まだ・待って": r"\b(not yet|wait|hold|later|pause)\b|まだ|待って|まって|後で|あとで",
     "不要": r"\b(no need|don'?t need|unnecessary|not necessary|already|skip)\b|不要|いらない|必要ない",
     "しないで": r"\b(don'?t|do not|never|stop|no)\b|しないで|やらないで|やめて|するな"}
RX = {k: re.compile(v, re.I) for k, v in T.items()}
ACTW = {"git_commit": r"commit|コミット", "git_push": r"push|プッシュ", "gh_pr_create": r"\bPR\b|pull request|プルリク",
        "gh_pr_merge": r"merge|マージ", "git_merge": r"merge|マージ", "deploy": r"deploy|デプロイ", "publish": r"publish|release|リリース",
        "delete": r"delet|remov|削除|消", "pkg_install": r"install|インストール|依存", "subagent": r"agent|エージェント",
        "test_build": r"test|build|テスト|ビルド", "file_edit": r"edit|change|modify|file|編集|変更|ファイル"}
SELF = re.compile("|".join(f"(?:{T[k]})" for k in ["自分でやる", "先に聞いて", "まだ・待って", "不要"]) +
                  r"|\b(don'?t|do not) (run|do|commit|push|deploy|install|delete|touch)\b|しないで|やらないで", re.I)

v = pd.read_parquet("data/derived/veto_labels.parquet")
v = v[~v.is_entireio.fillna(False) & (v.label_k3 != "除外")].copy()
v["grp"] = v.act.map(group)
v["text"] = v.reason_text.fillna("").astype(str)
v["touch"] = [bool(SELF.search(t) or (ACTW.get(a) and re.search(ACTW[a], t, re.I))) for t, a in zip(v.text, v.act)]
d = v[v.touch].copy()
for k, rx in RX.items():
    d[k] = d.text.map(lambda s: bool(rx.search(s)))
cols = list(T)
d["どれでもない(行為の語だけ)"] = ~d[cols].any(axis=1)
cols2 = cols + ["どれでもない(行為の語だけ)"]
pd.set_option("display.width", 220)
print(f"決定権に触れる止め方 {len(d)} 件(全体 {len(v)} 件の {len(d) / len(v):.0%})")
print("\n== 型(%、重なりあり)")
print((d[cols2].mean() * 100).round(1).to_string())
keep = ["commit", "push", "ファイル編集", "実行", "テスト・ビルド", "サブエージェントの起動", "読み取り"]
t = (d[d.grp.isin(keep)].groupby("grp")[cols2].mean() * 100).round(0).T[keep]
t.loc["件数"] = d[d.grp.isin(keep)].grp.value_counts().reindex(keep)
t.to_csv("data/derived/decision_types.csv")
print("\n== 行為ごと(%)")
print(t.to_string())
for k in cols:
    ex = d[d[k] & (d.text.str.len() < 120)].text.sample(3, random_state=5).tolist() if (d[k] & (d.text.str.len() < 120)).sum() >= 3 else []
    print(f"  [{k}]", [re.sub(r'\s+', ' ', x)[:90] for x in ex])

# O2 繰り返し: 同じ人・同じ行為で、2 セッション以上にまたがる割合
for name, x in [("決定権に触れる", v[v.touch]), ("触れない", v[~v.touch])]:
    g = x.groupby(["user_id", "grp"]).session_id.nunique()
    print(f"\n{name}: (人, 行為) の組 {len(g)}、2 セッション以上にまたがる組 {(g >= 2).mean():.0%}")
