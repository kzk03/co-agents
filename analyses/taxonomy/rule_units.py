"""JJJ4(査読 F7 単位): 「誰がやるか(人に残す)」の決まりを 1 つでも持つリポジトリ・人の割合。
文の割合(判断の文の 0.1〜1.6%、補って 1.4〜5.6%)は単位が文なので、「1 行でも効く」決まりの広がりが分からない、という指摘に答える。

何をしたか:
  1. 定義ファイルの文(行)を 3 つの出どころから、単位(リポジトリ・人)つきで集める。行の切り方は decision_kinds.py と同じ(改行で切って strip、空を除く)。
     F1 書き足し : md_writes.parquet(エージェントが CLAUDE.md・AGENTS.md・メモリに書き足した行)。単位 = 書いたセッションのリポジトリ(最頻の repo_id)と人(user_id)
     F2 git 履歴 : def_additions.parquet(リポジトリの git 履歴で定義ファイルに足された行)。単位 = そのリポジトリ、人 = そのリポジトリでセッションのある人全員
     F3 読み込み : conversations の nested_memory の attachment(作業中に読み込まれた定義ファイル)。単位 = 読み込んだセッションのリポジトリと人
     entireio のセッションと entireio/cli は除く。
  2. 判定は作り直さない: 各行の種類は decision_kinds.py の出力 decision_kinds_texts.parquet の (出どころ, 文) → kind を引く
     (無い文だけ kinds_lib.classify(文, 'file') で判定。decision_kinds.py は出どころの中で同じ文を 1 つにしたので、同じ文の kind は同じ)。
     「誰がやるか」= kind が b_keep。行為は kinds_lib.heavy_targets で、commit / push / merge・PR(merge か pr)/ deploy・publish(deploy か publish_release)/ delete。
     参考に b_delegate(任せる向き)も同じ形で数える。
  3. 単位ごとに「b_keep の文が 1 つでもあるか」を、全体(行為を問わない)・重い行為のどれか・行為ごとに出す。
     分母 = その出どころ(か、どれか)の定義ファイルの文が 1 行でもある単位。
     信頼区間: 人のブートストラップ(seed 0、2,000 回)。リポジトリの割合は、リポジトリを最も多くセッションのある人(同数は user_id の順)に属させ、人を復元抽出する。
  4. 見落としの補い(allocation_recall.py の 15% を単位に当てる): allocation_recall.py を runpy で動かして(同じ出力を書き直す)候補の正規表現 ACT・WHO と
     見落としの割合 rate(読んだ 40 文中 6 = 15%)を受け取る。b_keep の無い単位に、候補(20〜300 字、重い行為の語と人・禁止・承認の語を両方含み、b_keep でない、
     重複を除いた文)が k 文あるとき、その単位に見落としの規則が 1 つ以上ある確率を
       独立: 1 − (1 − rate)^k(候補が互いに無関係とみなす。上側)
       一括: k ≥ 1 なら rate(単位の中の候補はみな同じ性質とみなす。下側)
     として足し、補った割合 = (b_keep のある単位 + Σ 確率) ÷ 分母 とする。行為ごとは、その行為に触れる候補だけで k を数える
     (delete・PR は候補の語(ACT)に入っていないので補えない。merge・PR は merge の候補だけ)。
     補った割合の区間は、ブートストラップの各回で rate も 40 文から二項で引き直す(rate* = Binomial(40, 0.15)/40)。
  5. ふるまいとの比べ(リポジトリ単位): その行為を人が持つリポジトリのうち、その行為の b_keep の文があるリポジトリの割合。
     commit: lib/self_commit.sessions(人が自分で commit したセッション)。push: analyses/humanmd/self_push.py を runpy で動かした s(人が push したセッション)。
       セッションのリポジトリ(最頻の repo_id)ごとに、その行為が起きたセッションが 3 以上のリポジトリで、人がやった割合 ≥ 0.8 を「人が持つ」、≤ 0.2 を「任せる」、ほかを「分け合う」。
     merge: merge_rule_written.csv の group(self_merge_prs で PR 6 本以上、前半に人が merge した割合 ≥ 0.8 = 人が持つ。論文の「20 リポジトリ中 2」と同じ分け方)。
     定義ファイルの文があるリポジトリだけを分母にする(F1+F2+F3。論文の 20 と同じ F1+F2 だけの版も出す)。deploy・delete はふるまいの判定が無いので比べない。
  6. 確かめ: b_keep と判定された文(単位に付いたもの、重複を除く)から 15 文(seed 0)と、merge を人が持つリポジトリで当たった文を全部読む(結果は下と PREC)。
     読んだ文は data/derived/audit_samples/rule_units_2026-12-07.csv。

使ったデータ:
  data/derived/decision_kinds_texts.parquet(taxonomy/decision_kinds.py)、data/derived/md_writes.parquet、data/derived/def_additions.parquet、
  data/swe-chat/conversations.parquet(nested_memory)、data/derived/tool_calls_cond.parquet(session → user・repo)、
  data/derived/merge_rule_written.csv(method/merge_rule_written.py)、lib/self_commit.py、analyses/humanmd/self_push.py、
  analyses/taxonomy/allocation_recall.py(rate・候補の正規表現)
出力:
  data/derived/rule_units.csv          : level(repo / person)× source × act ごとの 単位数・b_keep のある単位数・割合・区間・補った割合(独立・一括)と区間、b_delegate の割合
  data/derived/rule_units_behavior.csv : act × ふるまいの群 × 文の範囲 ごとの リポジトリ数・規則のあるリポジトリ数・割合
  data/derived/audit_samples/rule_units_2026-12-07.csv : 読んだ文と判定
再現: decision_kinds.py・allocation_recall.py・self_merge.py・merge_rule_written.py の後に
  docker compose run --rm -T app python analyses/taxonomy/rule_units.py(約数分。乱数: ブートストラップ seed 0、例の抜き出し seed 0)
結果(2026-12-07、出どころ all = F1+F2+F3):
  リポジトリ(定義ファイルの文あり 502、人 410): b_keep が 1 つでも 16.3%(13.0〜20.0)、重い行為のどれか 12.0%(9.1〜15.1)、
    commit 5.6%、push 5.0%、merge・PR 6.0%、deploy・publish 2.4%、delete 0.2%。人(487): 17.0%(13.8〜20.3)、重い行為 12.7%、commit 5.7%、merge・PR 6.8%。
  見落としを補うと(一括〜独立): 全体 23.6〜41.2%、重い行為 19.8〜39.3%、commit 12.1〜25.4%、push 10.0〜16.6%、merge・PR 8.8〜12.8%、deploy・publish 7.1〜13.3%。
  正しさ(読んだ 15 文): 人に残す割り振りの規則は 7(「NEVER commit unless user asks」「PR のマージは必ずユーザーの承認」「Do not merge without explicit …」
    「Ask the user before touching; do not decide unilaterally」など)。外れは秘密を commit しない・checks が通るまで push しない等のやり方、表の行、任せる向き、ユーザー指示の記録。
    重い行為に触れる 7 文では 3。→ 判定の割合は正しさで約半分に、見落としで上に動く。
  ふるまいとの比べ(文のあるリポジトリのうち、その行為の b_keep があるもの): commit を人が持つ 33 のうち 3(任せる 250 のうち 16)、push を人が持つ 83 のうち 3(任せる 128 のうち 7)、
    merge を人が持つ 20 のうち 3(任せる 7 のうち 2)。merge を人が持つ 20 の 3 当たりを読むと merge を人に残す規則は 0(2 つは「Never commit or push without explicit user approval」
    が merged PR の語で当たったもの、1 つは行が切れて中身不明)。論文の 2/20 は読んで見つけたもので、判定はどちらも拾えていない(「The human merges every pull request by hand」)。
"""
import contextlib
import io
import json
import runpy
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, "analyses/taxonomy")
sys.path.insert(0, "lib")
from kinds_lib import classify, heavy_targets  # noqa: E402
from self_commit import sessions as commit_sessions  # noqa: E402

pd.set_option("display.width", 250)
B, SEED = 2000, 0
ACTS = {"commit": {"commit"}, "push": {"push"}, "merge_pr": {"merge", "pr"}, "deploy_publish": {"deploy", "publish_release"}, "delete": {"delete"}}
CAND_ACTS = {"commit": {"commit"}, "push": {"push"}, "merge_pr": {"merge"}, "deploy_publish": {"deploy", "publish_release"}}  # 候補の語(ACT)にあるものだけ

# ---- 見落としの割合と候補の正規表現(allocation_recall.py をそのまま動かして受け取る) ----
with contextlib.redirect_stdout(io.StringIO()):
    ar = runpy.run_path("analyses/taxonomy/allocation_recall.py", run_name="ar")
RATE, NREAD, CACT, CWHO = float(ar["rate"]), len(ar["x"]), ar["ACT"], ar["WHO"]
print(f"見落としの割合(allocation_recall.py): {RATE:.3f}({NREAD} 文中 {int(round(RATE * NREAD))})")

con = duckdb.connect()
ent = set(con.sql("select distinct session_id from 'data/derived/tool_calls_cond.parquet' where is_entireio or repo_id = 'entireio/cli'").df().session_id)
srepo = con.sql("""with c as (select session_id, repo_id, count(*) n from 'data/derived/tool_calls_cond.parquet'
                              where repo_id is not null and not is_entireio and repo_id <> 'entireio/cli' group by 1, 2)
                   select session_id, repo_id from (select *, row_number() over (partition by session_id order by n desc, repo_id) r from c) where r = 1""").df().set_index("session_id").repo_id
suser = con.sql("""select session_id, any_value(user_id) user_id from 'data/derived/tool_calls_cond.parquet'
                   where not is_entireio and repo_id <> 'entireio/cli' group by 1""").df().set_index("session_id").user_id
ur = con.sql("""select user_id, repo_id, count(distinct session_id) n from 'data/derived/tool_calls_cond.parquet'
                where not is_entireio and repo_id is not null and repo_id <> 'entireio/cli' and user_id is not null group by 1, 2""").df()
owner = ur.sort_values(["repo_id", "n", "user_id"], ascending=[True, False, True]).drop_duplicates("repo_id").set_index("repo_id").user_id
repo_users = ur.groupby("repo_id").user_id.apply(sorted)

dk = pd.read_parquet("data/derived/decision_kinds_texts.parquet", columns=["source", "text", "kind"])
KIND = {s: dict(zip(g.text, g.kind)) for s, g in dk[dk.source.isin(["F1 md_writes", "F2 git 履歴", "F3 読み込まれた"])].groupby("source")}


def lines(df, body, keys):
    x = df[keys + [body]].copy()
    x["text"] = x[body].astype(str).str.split("\n")
    x = x.explode("text")
    x["text"] = x.text.str.strip()
    return x[x.text.str.len() > 0][keys + ["text"]]


rows = []  # 列: src, repo, user, text
w = pd.read_parquet("data/derived/md_writes.parquet")
w = w[~w.session_id.isin(ent)]
f1 = lines(w, "text", ["session_id"])
rows.append(pd.DataFrame({"src": "F1", "repo": f1.session_id.map(srepo), "user": f1.session_id.map(suser), "text": f1.text}))
d = pd.read_parquet("data/derived/def_additions.parquet", columns=["repo_id", "file", "text"])
d = d[d.repo_id != "entireio/cli"]
d = d.assign(text=d.text.astype(str).str.strip()).query("text.str.len() > 0").drop_duplicates(["repo_id", "text"])
rows.append(pd.DataFrame({"src": "F2", "repo": d.repo_id, "user": None, "text": d.text}))
att = con.sql("""select session_id, content from 'data/swe-chat/conversations.parquet'
                 where agent = 'Claude Code' and turn_type = 'attachment' and content like '%"nested_memory"%'""").df()
rr = []
for s, c in zip(att.session_id, att.content):
    if s in ent:
        continue
    try:
        x = json.loads(c)["attachment"]
        body = x["content"]["content"] if isinstance(x.get("content"), dict) else x.get("content")
        rr.append(dict(session_id=s, path=x.get("path"), body=str(body)))
    except Exception:
        continue
f = pd.DataFrame(rr)
f["bid"] = f.groupby(["path", "body"], sort=True).ngroup()
fb = lines(f.drop_duplicates("bid"), "body", ["bid"])
fs = f[["bid", "session_id"]].drop_duplicates().merge(fb, on="bid")
rows.append(pd.DataFrame({"src": "F3", "repo": fs.session_id.map(srepo).values, "user": fs.session_id.map(suser).values, "text": fs.text.values}))
L = pd.concat(rows, ignore_index=True).drop_duplicates()
SRCNAME = {"F1": "F1 md_writes", "F2": "F2 git 履歴", "F3": "F3 読み込まれた"}

# ---- 文ごとの判定(既存の kind を引く。無いものだけ classify) ----
u = L[["src", "text"]].drop_duplicates().copy()
u["kind"] = [KIND[SRCNAME[s]].get(t) for s, t in zip(u.src, u.text)]
miss = u.kind.isna()
print(f"文(出どころ × 文で重複を除く){len(u):,}、decision_kinds_texts に無く classify した文 {int(miss.sum()):,}")
u.loc[miss, "kind"] = [classify(t, "file")[0] for t in u.text[miss]]
ut = pd.DataFrame({"text": u.text.unique()})
ut["ht"] = ut.text.map(lambda t: set(heavy_targets(t)))
ut["cand"] = ut.text.str.len().between(20, 300) & ut.text.map(lambda t: bool(CACT.search(t) and CWHO.search(t)))
u = u.merge(ut, on="text")
L = L.merge(u, on=["src", "text"])
for a, ks in ACTS.items():
    L["k_" + a] = (L.kind == "b_keep") & L.ht.map(lambda h, ks=ks: bool(h & ks))
    L["d_" + a] = (L.kind == "b_delegate") & L.ht.map(lambda h, ks=ks: bool(h & ks))
L["k_any"] = L.kind == "b_keep"
L["d_any"] = L.kind == "b_delegate"
L["k_heavy"] = L[["k_" + a for a in ACTS]].any(axis=1)
L["d_heavy"] = L[["d_" + a for a in ACTS]].any(axis=1)
L["c_any"] = L.cand & (L.kind != "b_keep")
L["c_heavy"] = L.c_any
for a, ks in CAND_ACTS.items():
    L["c_" + a] = L.c_any & L.ht.map(lambda h, ks=ks: bool(h & ks))
print("行(単位 × 文):", L.groupby("src").size().to_dict())

# ---- 単位に展開 ----
RU = L[L.repo.notna()].copy()  # リポジトリ単位
LP = L[L.src != "F2"][lambda x: x.user.notna()].copy()
f2 = L[L.src == "F2"].copy()
f2["user"] = f2.repo.map(repo_users)
f2 = f2[f2.user.notna()].explode("user")
PU = pd.concat([LP, f2], ignore_index=True)  # 人単位(F2 はそのリポジトリでセッションのある人全員)
FLAGS = ["any", "heavy"] + list(ACTS)


def unit_table(X, key):
    """単位 × 出どころの組ごとに: b_keep の有無(行為ごと)、候補の数(重複を除いた文)、b_delegate の有無。"""
    out = {}
    for sname, ss in [("F1", ["F1"]), ("F2", ["F2"]), ("F3", ["F3"]), ("F1+F2", ["F1", "F2"]), ("all", ["F1", "F2", "F3"])]:
        y = X[X.src.isin(ss)]
        y = y.drop_duplicates([key, "text"])
        g = y.groupby(key)
        t = pd.DataFrame({f"K_{a}": g["k_" + a].any() for a in FLAGS})
        for a in FLAGS:
            t[f"D_{a}"] = g["d_" + a].any()
            if a in CAND_ACTS or a in ("any", "heavy"):
                t[f"C_{a}"] = g["c_" + a].sum()
        out[sname] = t.sort_index()
    return out


R = unit_table(RU, "repo")
P = unit_table(PU, "user")


def boot(t, cl, flag):
    """人のブートストラップ。t: 単位の表、cl: 単位 → 人(クラスタ)。戻り値 dict(点・区間、補った点・区間)。"""
    rng = np.random.default_rng(SEED)
    cls = cl.loc[t.index].values
    cu, ci = np.unique(cls, return_inverse=True)
    K = t[f"K_{flag}"].values.astype(float)
    k = t[f"C_{flag}"].values if f"C_{flag}" in t else None
    nC = len(cu)
    n_c = np.bincount(ci, minlength=nC)
    K_c = np.bincount(ci, weights=K, minlength=nC)
    res = dict(n_units=len(t), n_people=nC, n_with=int(K.sum()), pct=100 * K.mean())
    W = np.stack([np.bincount(rng.integers(0, nC, nC), minlength=nC) for _ in range(B)])
    bs = 100 * (W @ K_c) / (W @ n_c)
    res["lo"], res["hi"] = np.percentile(bs, [2.5, 97.5])
    if k is not None:
        rates = rng.binomial(NREAD, RATE, B) / NREAD
        for nm, pf in [("indep", lambda r: 1 - (1 - r) ** k), ("block", lambda r: r * (k > 0))]:
            res[f"pct_corr_{nm}"] = 100 * np.mean(K + (1 - K) * pf(RATE))
            bb = np.empty(B)
            for i in range(B):
                v = K + (1 - K) * pf(rates[i])
                bb[i] = 100 * (W[i] @ np.bincount(ci, weights=v, minlength=nC)) / (W[i] @ n_c)
            res[f"lo_corr_{nm}"], res[f"hi_corr_{nm}"] = np.percentile(bb, [2.5, 97.5])
    D = t[f"D_{flag}"].values.astype(float)
    res["pct_delegate"] = 100 * D.mean()
    return res


out = []
for level, T, cl in [("repo", R, owner), ("person", P, pd.Series({x: x for x in PU.user.unique()}))]:
    for sname, t in T.items():
        t = t[t.index.isin(cl.index)]
        for a in FLAGS:
            out.append(dict(level=level, source=sname, act=a, **boot(t, cl, a)))
O = pd.DataFrame(out)
O.to_csv("data/derived/rule_units.csv", index=False)
show = O.copy()
for c in show.columns:
    if show[c].dtype == float:
        show[c] = show[c].round(1)
print("\n「誰がやるか(人に残す)」の文が 1 つでもある単位の割合(%、区間は人のブートストラップ)。corr = 見落としを補った値(indep 上側・block 下側)")
print(show[["level", "source", "act", "n_units", "n_people", "n_with", "pct", "lo", "hi", "pct_corr_block", "pct_corr_indep", "lo_corr_block", "hi_corr_indep", "pct_delegate"]].to_string(index=False))

# ---- ふるまいとの比べ(リポジトリ単位) ----
def holders(s, flag="self", minn=3):
    s = s.assign(repo=s.session_id.map(srepo)).dropna(subset=["repo"])
    g = s.groupby("repo")[flag].agg(["size", "mean"])
    g = g[g["size"] >= minn]
    return pd.Series(np.where(g["mean"] >= 0.8, "人が持つ", np.where(g["mean"] <= 0.2, "任せる", "分け合う")), index=g.index)


sc = commit_sessions(con)
with contextlib.redirect_stdout(io.StringIO()):
    sp = runpy.run_path("analyses/humanmd/self_push.py", run_name="sp")
mr = pd.read_csv("data/derived/merge_rule_written.csv").set_index("repo").group
HOLD = {"commit": holders(sc), "push": holders(sp["s"]), "merge_pr": mr}
beh = []
for a, grp in HOLD.items():
    for sname in ["all", "F1+F2"]:
        t = R[sname]
        for gname in ["人が持つ", "分け合う", "任せる"]:
            reps = grp[grp == gname].index
            tt = t[t.index.isin(reps)]
            row = dict(act=a, group=gname, text_source=sname, n_repos=len(reps), n_with_text=len(tt),
                       n_rule_act=int(tt[f"K_{a}"].sum()), n_rule_any=int(tt["K_any"].sum()), n_delegate_act=int(tt[f"D_{a}"].sum()))
            row["pct_rule_act"] = 100 * tt[f"K_{a}"].mean() if len(tt) else np.nan
            if f"C_{a}" in tt and len(tt):
                k = tt[f"C_{a}"].values
                K = tt[f"K_{a}"].values
                row["pct_corr_block"] = 100 * np.mean(K + (1 - K) * RATE * (k > 0))
                row["pct_corr_indep"] = 100 * np.mean(K + (1 - K) * (1 - (1 - RATE) ** k))
            beh.append(row)
BE = pd.DataFrame(beh)
BE.to_csv("data/derived/rule_units_behavior.csv", index=False)
print("\nふるまいで行為を持つ側ごとの、その行為の「人に残す」文があるリポジトリ(定義ファイルの文があるリポジトリのうち)")
print(BE.round(1).to_string(index=False))

# ---- 確かめ: 読む文 ----
# 読んだ結果(2026-12-07、1 人で読んだ)。番号は下の抜き出し順。値: 1 = 人に残す割り振りの規則、0 = 違う
PREC = {0: 0, 1: 1, 2: 0, 3: 1, 4: 0, 5: 0, 6: 0, 7: 1, 8: 0, 9: 0, 10: 1, 11: 0, 12: 1, 13: 1, 14: 1}
PREC_M = {0: 0, 1: 0, 2: 0, 3: 0}  # merge を人に残す規則として。0・1 は commit・push の規則(merged PR の語で merge に当たった)、2・3 は行が途中で切れて中身不明
det = RU[RU.k_any].drop_duplicates("text")
smp = det.sample(min(15, len(det)), random_state=SEED).reset_index(drop=True)
mh = set(mr[mr == "人が持つ"].index)
mt = RU[RU.k_merge_pr & RU.repo.isin(mh)].drop_duplicates(["repo", "text"]).sort_values(["repo", "text"]).reset_index(drop=True)
aud = pd.concat([smp.assign(sample="b_keep_random15", no=smp.index, ok=smp.index.map(PREC.get)),
                 mt.assign(sample="merge_holder_repos", no=mt.index, ok=mt.index.map(PREC_M.get))])
aud["acts"] = aud.ht.map(lambda h: ",".join(sorted(h)))
aud[["sample", "no", "src", "repo", "acts", "kind", "ok", "text"]].to_csv("data/derived/audit_samples/rule_units_2026-12-07.csv", index=False)
print("\n読む文(b_keep から 15、seed 0):")
for i, r in smp.iterrows():
    print(f"  {i:2d} [{r.src} {r.repo}] {PREC.get(i, '?')} | {' '.join(r.text.split())[:230]}")
print("\nmerge を人が持つリポジトリで merge・PR の b_keep に当たった文:")
for i, r in mt.iterrows():
    print(f"  {i:2d} [{r.src} {r.repo}] {PREC_M.get(i, '?')} | {' '.join(r.text.split())[:230]}")
if PREC:
    print(f"\n正しさ: 15 文中 {sum(PREC.values())}、merge を人が持つリポジトリの当たり {sum(PREC_M.values())}/{len(PREC_M)}")
