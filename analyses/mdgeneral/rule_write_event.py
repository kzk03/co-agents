"""2026-12-10: 規則が md に書かれた瞬間の前後で、その対象の「聞いてから実行する割合」は変わるか(差の差)。

なぜ
  主張 100 は**断面**の比べ(規則のある対象 対 無い対象)で、「どの対象について規則を書くかはリポジトリが選んでいる」
  という選択の偏りが残っていた。ここを消すために、**規則が書かれた瞬間**を事件にする。
  対照は**同じリポジトリの他の対象**。同じリポジトリの同じ時期なので、
  「このリポジトリは規則を書く性質だ」「この時期はみんな慎重だ」がまるごと落ちる。

やったこと
  単位は **(リポジトリ, 対象, 事件の前後)**。対象は ask_units にある 6 つ
  (commit・push・依存・削除・merge/PR・デプロイ/リリース)。
  事件: そのリポジトリの md に、その対象についての規則(P の印 ∧ 対象の語)が**初めて**足された日。
  処理群: その対象。対照群: 同じリポジトリの、**事件の前後 ±180 日に規則が書かれていない**他の対象。
  窓: 事件の前 90 日 / 後 90 日。両側に場面がある (リポジトリ, 対象) だけを使う。
  結果: 実行前に人に聞いた割合(ask_units の asked)。
  差の差 = (処理の後 − 処理の前) − (対照の後 − 対照の前)。
  区間は**人を単位**の bootstrap 2,000 回・seed 0。MDE も出す。
  偽薬: 事件の日を実際より 180 日前にずらして同じ計算をする(ここで差が出たら設計が疑わしい)。

出力
  data/derived/rule_write_event.csv

再現手順
  docker compose run --rm -T app python analyses/mdgeneral/rule_write_event.py(約 4 分)
"""
import re

import duckdb
import numpy as np
import pandas as pd

con = duckdb.connect()
con.sql("set enable_progress_bar=false")
RNG = np.random.default_rng(0)
W = pd.Timedelta(days=180)   # 2026-12-10: 90 日では処理 153 組しか取れず MDE 9.12 だったので広げた
GUARD = pd.Timedelta(days=180)

MARK = re.compile(r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+|>\s*)+")
WS = re.compile(r"\s+")
P = re.compile(
    r"(?i)\b(?:always|never|must|must not|should|should not|do not|don'?t|avoid|ensure|require[sd]?)\b"
    r"|\b(?:rule|policy|convention|standard|guideline|invariant|constraint)s?\b"
    r"|必ず|してはいけない|しないこと|原則|方針|規約")
TOPIC = {
    "commit": (re.compile(r"(?i)\bcommit(?:s|ting|ted)?\b|コミット"), ["git_commit"]),
    "push": (re.compile(r"(?i)\bpush(?:es|ing|ed)?\b|プッシュ"), ["git_push"]),
    "依存": (re.compile(r"(?i)\bdependenc(?:y|ies)\b|\b(?:npm|pip|cargo|yarn|pnpm)\s+(?:install|add)\b|依存"), ["pkg_install"]),
    "削除": (re.compile(r"(?i)\bdelete[sd]?\b|\bremov(?:e|es|ing|ed)\b|\brm -rf\b|削除"), ["delete"]),
    "merge/PR": (re.compile(r"(?i)\bmerg(?:e|es|ing|ed)\b|\bpull request\b|\bPR\b|マージ"), ["gh_pr_create", "gh_pr_merge", "git_merge"]),
    "デプロイ/リリース": (re.compile(r"(?i)\bdeploy(?:s|ing|ment)?\b|\brelease[sd]?\b|\bpublish(?:es|ing|ed)?\b|デプロイ|リリース|本番"), ["deploy", "publish"]),
}
A2T = {a: t for t, (_, acts) in TOPIC.items() for a in acts}


def norm(t):
    s = str(t).strip()
    if s.startswith("```"):
        return ""
    s = WS.sub(" ", MARK.sub("", s)).strip()
    return s if len(s) >= 15 and re.search(r"[\w぀-ヿ一-鿿]", s) else ""


print("== 規則が初めて書かれた日(リポジトリ × 対象)==")
md = con.sql("select repo_id, date, text from 'data/derived/def_additions.parquet'").df()
md["date"] = pd.to_datetime(md.date, utc=True)
md["line"] = md.text.map(norm)
md = md[(md.line != "") & md.line.str.contains(P, regex=True)].copy()
first = {}
for tp, (rx, _) in TOPIC.items():
    g = md[md.line.str.contains(rx, regex=True)]
    for r, dt in g.groupby("repo_id").date.min().items():
        first[(r, tp)] = dt
print(f"  事件の候補 {len(first):,} 組")

print("== 場面(ask_units × セッションの時刻)==")
a = con.sql(f"""
  select a.session_id, a.user_id, a.act, a.asked
  from 'data/derived/ask_units.parquet' a
  where a.act in ({",".join(repr(x) for x in A2T)}) and a.cell != '除外'
""").df()
sess = con.sql("""
  select session_id, any_value(repo_id) repo_id, min(timestamp) t0
  from 'data/derived/tool_calls_cond.parquet'
  where not is_entireio and repo_id is not null and timestamp is not null
  group by session_id
""").df()
sess["t0"] = pd.to_datetime(sess.t0, utc=True)
a = a.merge(sess, on="session_id", how="inner")
a["対象"] = a.act.map(A2T)
print(f"  場面 {len(a):,}・リポジトリ {a.repo_id.nunique():,}")


# 2026-12-11: 処理 118 組・MDE 5.57 で決められなかった。**窓と最小場面数**を緩めた版も出す
# (窓 180 → 365 日、片側 3 場面以上 → 1 場面以上)。件数が増えれば決まるかの確認。
def build(fake=False, rng=None, W_=None, MIN_=3):
    """fake=True のとき、事件の**日付はそのまま**で、処理群に割り当てる対象だけをすげ替える(偽薬)。
    2026-12-10: はじめ事件の日を 180 日前にずらす偽薬にしたが、データの範囲から外れて処理 1 組しか残らず
    偽薬として働かなかった。日付を動かさず対象をすげ替える形に直した。"""
    rows = []
    for rid, g in a.groupby("repo_id"):
        ev = {tp: first[(rid, tp)] for tp in TOPIC if (rid, tp) in first}
        if not ev:
            continue
        for tp0, t_ev in ev.items():
            if fake:
                # 同じ日付のまま、規則が書かれていない対象を 1 つ選んで「処理」に仕立てる
                cand = [tp for tp in TOPIC if tp not in ev]
                if not cand:
                    continue
                tp0 = cand[rng.integers(len(cand))]
            # この事件を基準に、処理群(tp0)と対照群(近くで規則が書かれていない他の対象)を作る
            ctrl = [tp for tp in TOPIC if tp != tp0 and (tp not in ev or abs(ev[tp] - t_ev) > GUARD)]
            if fake:
                ctrl = [tp for tp in ctrl if tp not in ev]
            for tp, grp in [(tp0, "処理")] + [(c, "対照") for c in ctrl]:
                s = g[g.対象 == tp]
                pre = s[(s.t0 >= t_ev - W) & (s.t0 < t_ev)]
                post = s[(s.t0 >= t_ev) & (s.t0 < t_ev + W)]
                if len(pre) < MIN_ or len(post) < MIN_:
                    continue
                rows.append({"repo_id": rid, "user_id": g.user_id.iloc[0], "事件": tp0, "対象": tp, "群": grp,
                             "前": pre.asked.mean() * 100, "後": post.asked.mean() * 100,
                             "前n": len(pre), "後n": len(post)})
    return pd.DataFrame(rows)


def boot(df, f, B=2000):
    us = df.user_id.dropna().unique()
    idx = {u: gg.index.values for u, gg in df.groupby("user_id")}
    out = []
    for _ in range(B):
        pick = RNG.choice(us, len(us), replace=True)
        out.append(f(df.loc[np.concatenate([idx[u] for u in pick])]))
    out = np.array(out, dtype=float)
    return np.nanpercentile(out, 2.5), np.nanpercentile(out, 97.5), np.nanstd(out)


def did(df):
    t, c = df[df.群 == "処理"], df[df.群 == "対照"]
    if not len(t) or not len(c):
        return np.nan
    return (t.後.mean() - t.前.mean()) - (c.後.mean() - c.前.mean())


rows = []
PLANS = [("本物(規則が書かれた日)", False, None, 3),
         ("[偽薬] 対象をすげ替え", True, None, 3),
         ("[緩め] 本物・片側 1 場面以上", False, None, 1),
         ("[緩め] 偽薬・片側 1 場面以上", True, None, 1)]
for nm, fake, W_, MIN_ in PLANS:
    e = build(fake, np.random.default_rng(0), W_, MIN_)
    if not len(e):
        continue
    t, c = e[e.群 == "処理"], e[e.群 == "対照"]
    lo, hi, se = boot(e, did)
    rows.append({"事件": nm, "処理の組": len(t), "対照の組": len(c), "人": e.user_id.nunique(),
                 "処理 前(%)": round(t.前.mean(), 2), "処理 後(%)": round(t.後.mean(), 2),
                 "対照 前(%)": round(c.前.mean(), 2), "対照 後(%)": round(c.後.mean(), 2),
                 "差の差(pt)": round(did(e), 2), "95%下": round(lo, 2), "95%上": round(hi, 2), "MDE": round(2.8 * se, 2)})
    print(f"\n{nm}: 処理 {len(t)} 組・対照 {len(c)} 組・人 {e.user_id.nunique()}")
t = pd.DataFrame(rows)
t.to_csv("data/derived/rule_write_event.csv", index=False)
print("\n== 差の差(前後 180 日)==")
print(t.to_string(index=False))
