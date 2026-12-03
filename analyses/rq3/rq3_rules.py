"""C4(RQ3 目標 2): 後から定義ファイルに足された「人に確認させる規則」を、それより前の対話ログで先取りできていたか。

規則(def_additions.parquet の足された行)の絞り込み。広い版(human_rule)は技術文書の "permission" "approval" まで拾うので、
エージェントに「人に聞け・頼まれない限りするな」と命じる言い回しだけの厳しい版を主にする(2026-12-02 に固定)。
リポジトリ単位の先取り:
  後の期間(2026-05 以降)に、あるリポジトリで、ある行為(commit / push / PR / merge / deploy / publish / delete / install)
  についての厳しい規則が初めて足されたとき、その日より前に、同じリポジトリの対話ログで同じ行為について
    signal_veto : 止められた(やめさせた・確認してから通した・直させた のどれか)
    signal_dec  : 止められた、または聞いて人が決めた
  があったか → 先取り率。偶然の水準は、同じリポジトリの、規則の無い行為に同じ判定をした割合(比べる相手)。
  先回りの日数 = 最初の信号から規則が足されるまで。
出力: data/derived/rq3_rules_repo.csv、rq3_rules_summary.csv
実行: docker compose run --rm -T app python analyses/rq3/rq3_rules.py
"""
import re

import duckdb
import numpy as np
import pandas as pd

SPLIT = pd.Timestamp("2026-05-01", tz="UTC")
STRICT = re.compile(
    r"(?i)\b(ask|check with|confirm with|consult)\s+(me|the user|the human|the developer|a human|first)\b"
    r"|\bask\b[^.]{0,40}\bbefore\b"
    r"|\bwithout\s+(first\s+)?(asking|explicit|my|the user'?s?|user|human)\s*(approval|permission|confirmation|consent)?"
    r"|\bunless\s+(i|the user|the human|explicitly|you are|you're|asked|requested|told|instructed)\b"
    r"|\bonly\s+(when|if|after)\s+(i|the user|the human|explicitly|asked|requested|told|instructed|approved)\b"
    r"|\b(wait for|get|obtain|require|need)\s+(explicit\s+|user\s+|my\s+|human\s+)?(approval|confirmation|permission|sign-?off|go-ahead)\b"
    r"|\b(never|do not|don'?t)\b[^.]{0,60}\b(without|unless)\b"
    r"|確認してから|確認を(取|と)って|許可を(得|取|と)|承認を得|指示があるまで|頼まれ(ない限り|た時だけ|たときだけ)|勝手に")
ACT_MAP = {"act_git_commit": "commit", "act_git_push": "push", "act_gh_pr": "pr", "act_merge": "merge",
           "act_deploy": "deploy", "act_publish": "publish", "act_delete": "delete", "act_pkg_install": "install"}
LOG_ACT = {"git_commit": "commit", "git_push": "push", "gh_pr_create": "pr", "gh_pr_merge": "merge", "git_merge": "merge",
           "deploy": "deploy", "publish": "publish", "delete": "delete", "pkg_install": "install"}
ACTS = sorted(set(ACT_MAP.values()))

# 2026-12-03 改訂: 規則は E3 の抜き出し(analyses/rules/def_rules.py、行為の動詞に直接かかる禁止・確認)を使う。
# 引数で型を選ぶ: all(主)/ 人に聞け / するな
import sys  # noqa: E402
KIND = sys.argv[1] if len(sys.argv) > 1 else "all"
NAME2ACT = {"commit": "commit", "push": "push", "PR の作成": "pr", "merge": "merge", "deploy": "deploy",
            "publish": "publish", "削除": "delete", "依存の追加": "install"}
d = pd.read_parquet("data/derived/def_rules.parquet")
if KIND != "all":
    d = d[d.kind == KIND]
d = d.assign(act=d.act.map(NAME2ACT))
print(f"規則({KIND}): {d.text.nunique()} 行、{d.repo_id.nunique()} リポジトリ")
rules = d.groupby(["repo_id", "act"]).date.min().rename("rule_date").reset_index()

# 対話ログの信号(リポジトリ, 行為, 時刻)
ses = duckdb.sql("select session_id, repo_id from 'data/swe-chat/sessions.parquet'").df()
v = pd.read_parquet("data/derived/veto_labels.parquet", columns=["session_id", "repo_id", "act", "ts", "label_k3", "is_entireio"])
v = v[~v.is_entireio.fillna(False) & v.label_k3.isin(["やめさせた", "確認してから通した", "直させた"]) & v.act.isin(LOG_ACT)]
v = v.assign(act=v.act.map(LOG_ACT), kind="veto")[["repo_id", "act", "ts", "kind"]]
a = pd.read_parquet("data/derived/ask_units.parquet", columns=["session_id", "act", "ts", "cell", "strict", "asked"])
a = a[a.asked.astype(bool) & a.strict.astype(bool) & (a.cell == "聞いて人が決めた") & a.act.isin(LOG_ACT)]
a = a.merge(ses, on="session_id").assign(act=lambda x: x.act.map(LOG_ACT), kind="ask")[["repo_id", "act", "ts", "kind"]]
sig = pd.concat([v, a]).dropna(subset=["ts"])
sig["ts"] = pd.to_datetime(sig.ts, utc=True)
logged = set(ses.repo_id)  # 対話ログのあるリポジトリ

later = rules[(rules.rule_date >= SPLIT) & rules.repo_id.isin(logged)].copy()
print(f"\n後の期間に初めて足された (リポジトリ, 行為) の規則: {len(later)}(リポジトリ {later.repo_id.nunique()})")


def first_signal(repo, act, before, kinds):
    s = sig[(sig.repo_id == repo) & (sig.act == act) & (sig.ts < before) & sig.kind.isin(kinds)]
    return s.ts.min() if len(s) else pd.NaT


rows = []
for r in later.itertuples():
    for name, kinds in [("signal_veto", ["veto"]), ("signal_dec", ["veto", "ask"])]:
        f = first_signal(r.repo_id, r.act, r.rule_date, kinds)
        # 偶然の水準: 同じリポジトリで、規則が足されなかった行為に同じ判定(同じ日付まで)
        others = [x for x in ACTS if not ((rules.repo_id == r.repo_id) & (rules.act == x)).any()]
        base = np.mean([pd.notna(first_signal(r.repo_id, x, r.rule_date, kinds)) for x in others]) if others else np.nan
        rows.append(dict(repo_id=r.repo_id, act=r.act, rule_date=r.rule_date, signal=name, hit=pd.notna(f),
                         lead_days=(r.rule_date - f).days if pd.notna(f) else np.nan, base=base))
res = pd.DataFrame(rows)
res.to_csv(f"data/derived/rq3_rules_repo_{KIND}.csv", index=False)
summ = res.groupby("signal").agg(n=("hit", "size"), 先取り率=("hit", "mean"), 偶然の水準=("base", "mean"),
                                 先回り日数の中央値=("lead_days", "median"))
# リポジトリ単位のブートストラップで差の区間
rng = np.random.default_rng(1)
for sname in summ.index:
    s = res[res.signal == sname]
    reps = s.repo_id.unique()
    diffs = []
    for _ in range(1000):
        b = pd.concat([s[s.repo_id == x] for x in rng.choice(reps, len(reps))])
        diffs.append(b.hit.mean() - b.base.mean())
    summ.loc[sname, "差の下限"], summ.loc[sname, "差の上限"] = np.percentile(diffs, [2.5, 97.5])
summ.to_csv(f"data/derived/rq3_rules_summary_{KIND}.csv")
pd.set_option("display.width", 200)
print("\n== リポジトリ単位の先取り(規則が足される前に、同じリポジトリ・同じ行為で人の判断が出ていたか)")
print(summ.round(3).to_string())
print("\n行為ごと(signal_dec):")
print(res[res.signal == "signal_dec"].groupby("act").agg(n=("hit", "size"), 先取り率=("hit", "mean"),
                                                          偶然=("base", "mean")).round(2).to_string())
